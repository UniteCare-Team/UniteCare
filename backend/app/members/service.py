"""Core domain service for NGO memberships, volunteer invitations, Government ID KYC, independent worker profiles, submissions, recovery authorizations, and idempotency."""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.auth.otp.delivery import (
    SMSDeliveryProvider,
    build_delivery_provider_from_settings,
    get_delivery_provider,
    is_delivery_provider_overridden,
    render_invite_message,
)
from app.core.config import Settings, get_settings
from app.governance.enums import MembershipRequestStatus
from app.governance.models import OrganizationMembershipRequest
from app.identity.contracts import AuthenticatedPrincipal, ScopeContext
from app.identity.enums import (
    AuthAssuranceLevel,
    IdentifierType,
    RoleCode,
    ScopeType,
)
from app.identity.models import UserAccount, UserIdentifier, UserRoleGrant
from app.identity.normalizers import normalize_phone
from app.identity.service import IdentityService
from app.members.encryption import (
    PrivateGovernmentIDStore,
    hash_document_number,
    mask_document_number,
)
from app.members.enums import (
    AccountCategory,
    GovernmentIDType,
    GovernmentIDVerificationStatus,
    GovIDAccessAction,
    MemberAuditAction,
    MembershipStatus,
    SubmissionStatus,
    SubmissionUrgency,
    VolunteerInvitationStatus,
)
from app.members.models import (
    GovernmentIDAccessLog,
    GovernmentIDDocument,
    IdempotencyRecord,
    IndependentFieldReport,
    MemberAuditLog,
    OrganizationMembership,
    RecoveryAuthorization,
    VolunteerInvitation,
    WorkerProfile,
)
from app.onboarding.document_validation import detect_document_format_from_bytes
from app.organizations.models import Organization, OrganizationBranch
from app.volunteers.enums import VolunteerApplicationStatus
from app.volunteers.models import VolunteerApplication

HQ_ROLES = {
    RoleCode.PLATFORM_ADMIN.value,
    RoleCode.NGO_OWNER.value,
    RoleCode.NGO_HQ_ADMIN.value,
}

BRANCH_ADMIN_ALLOWED_TARGET_ROLES = {
    RoleCode.VOLUNTEER.value,
}

HQ_ADMIN_ALLOWED_TARGET_ROLES = {
    RoleCode.VOLUNTEER.value,
    RoleCode.BRANCH_ADMIN.value,
    RoleCode.DEPARTMENT_OPERATIONS_MANAGER.value,
    RoleCode.FINANCE_MANAGER.value,
    RoleCode.NGO_HQ_ADMIN.value,
}

INDEPENDENT_ROLES = {
    RoleCode.INDEPENDENT_SOCIAL_WORKER.value,
    RoleCode.FIELD_REPORTER.value,
}


class MemberDomainError(Exception):
    """Base domain error for member/volunteer/KYC operations."""

    status_code: int = 400


class MemberNotFoundError(MemberDomainError):
    status_code: int = 404


class MemberForbiddenError(MemberDomainError):
    status_code: int = 403


class MemberConflictError(MemberDomainError):
    status_code: int = 409


class MemberValidationError(MemberDomainError):
    status_code: int = 400


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _generate_member_code(prefix: str = "UC-MEM") -> str:
    return f"{prefix}-{secrets.token_hex(4).upper()}"


def _generate_invite_code() -> str:
    return f"UC-INV-{secrets.token_hex(4).upper()}"


def _hash_secret(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


class DatabaseVolunteerEligibilityProvider:
    """DB-backed VolunteerEligibilityProvider checking active NGO/branch memberships."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def verify_active_membership(self, user_id: UUID, scope: ScopeContext) -> bool:
        if scope.scope_type == ScopeType.PLATFORM:
            return False

        stmt = select(OrganizationMembership).where(
            OrganizationMembership.user_id == user_id,
            OrganizationMembership.status == MembershipStatus.ACTIVE.value,
        )
        if scope.scope_type == ScopeType.ORGANIZATION and scope.scope_id:
            stmt = stmt.where(OrganizationMembership.organization_id == scope.scope_id)
        elif scope.scope_type == ScopeType.BRANCH and scope.scope_id:
            stmt = stmt.where(OrganizationMembership.branch_id == scope.scope_id)

        membership = self._session.execute(stmt).scalar_one_or_none()
        if membership is not None:
            return True

        # Fallback: active non-revoked org/branch volunteer grant for legacy tests
        grant_stmt = select(UserRoleGrant).where(
            UserRoleGrant.user_id == user_id,
            UserRoleGrant.role_code == RoleCode.VOLUNTEER.value,
            UserRoleGrant.scope_type == scope.scope_type.value,
            UserRoleGrant.scope_id == scope.scope_id,
            UserRoleGrant.revoked_at.is_(None),
        )
        return self._session.execute(grant_stmt).scalar_one_or_none() is not None


class DatabaseRecoveryAuthorizer:
    """DB-backed RecoveryAuthorizer validating single-use NGO/Admin-issued recovery tokens."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def authorize_recovery(
        self,
        user_id: UUID,
        recovery_token: str,
        new_phone: str,
    ) -> bool:
        from app.auth.otp.exceptions import InvalidRecoveryAuthorizationError

        if not self.verify_recovery_authorization(
            user_id=user_id,
            recovery_token=recovery_token,
            new_phone=new_phone,
        ):
            raise InvalidRecoveryAuthorizationError(
                "Invalid, expired, or unauthorized recovery credentials."
            )
        return True

    def verify_recovery_authorization(
        self,
        *,
        user_id: UUID,
        recovery_token: str,
        new_phone: str,
    ) -> bool:
        token_hash = _hash_secret(recovery_token)
        record = self._session.execute(
            select(RecoveryAuthorization).where(
                RecoveryAuthorization.user_id == user_id,
                RecoveryAuthorization.token_hash == token_hash,
            )
        ).scalar_one_or_none()
        if record is None:
            return False
        if record.consumed_at is not None:
            return False
        expires = _as_utc(record.expires_at)
        if expires is not None and expires <= _utcnow():
            return False
        if record.new_phone_hint:
            try:
                if normalize_phone(record.new_phone_hint) != normalize_phone(new_phone):
                    return False
            except ValueError:
                return False
        return True

    def consume_recovery_authorization(
        self,
        *,
        user_id: UUID,
        recovery_token: str,
    ) -> None:
        token_hash = _hash_secret(recovery_token)
        record = self._session.execute(
            select(RecoveryAuthorization).where(
                RecoveryAuthorization.user_id == user_id,
                RecoveryAuthorization.token_hash == token_hash,
                RecoveryAuthorization.consumed_at.is_(None),
            )
        ).scalar_one_or_none()
        if record is not None:
            record.consumed_at = _utcnow()
            self._session.flush()


class IdempotencyService:
    """Server-side idempotency replay and conflict guard."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def check(
        self,
        *,
        idempotency_key: str | None,
        scope: str,
        request_payload: dict[str, Any],
    ) -> tuple[int, dict[str, Any]] | None:
        if not idempotency_key:
            return None
        key = idempotency_key.strip()[:128]
        existing = self._session.execute(
            select(IdempotencyRecord).where(
                IdempotencyRecord.idempotency_key == key,
                IdempotencyRecord.scope == scope,
            )
        ).scalar_one_or_none()
        if existing is None:
            return None
        expires = _as_utc(existing.expires_at)
        if expires is not None and expires <= _utcnow():
            self._session.delete(existing)
            self._session.flush()
            return None
        req_hash = hashlib.sha256(
            str(sorted(request_payload.items())).encode("utf-8")
        ).hexdigest()
        if existing.request_hash != req_hash:
            raise MemberConflictError(
                "Idempotency-Key was already used with a different request payload."
            )
        return existing.response_status, existing.response_body

    def store(
        self,
        *,
        idempotency_key: str | None,
        scope: str,
        request_payload: dict[str, Any],
        response_status: int,
        response_body: dict[str, Any],
        ttl_hours: int = 24,
    ) -> None:
        if not idempotency_key:
            return
        key = idempotency_key.strip()[:128]
        req_hash = hashlib.sha256(
            str(sorted(request_payload.items())).encode("utf-8")
        ).hexdigest()
        record = IdempotencyRecord(
            idempotency_key=key,
            scope=scope,
            request_hash=req_hash,
            response_status=response_status,
            response_body=response_body,
            expires_at=_utcnow() + timedelta(hours=ttl_hours),
        )
        self._session.add(record)
        self._session.flush()


class MemberService:
    """Unified domain service for NGO members, volunteers, KYC documents, and independent workers."""

    def __init__(
        self,
        session: Session,
        settings: Settings | None = None,
        gov_id_store: PrivateGovernmentIDStore | None = None,
    ) -> None:
        self._session = session
        self._settings = settings or get_settings()
        self._identity = IdentityService(session)
        self._gov_id_store = gov_id_store or PrivateGovernmentIDStore(self._settings)

    # ------------------------------------------------------------------
    # Authorization helpers (strict HQ vs Branch scoping)
    # ------------------------------------------------------------------

    def _get_actor_org_scope(
        self, principal: AuthenticatedPrincipal, organization_id: UUID
    ) -> tuple[bool, set[UUID]]:
        """Return (is_hq_or_platform_admin, authorized_branch_ids) for actor in organization."""
        if not principal.is_active:
            raise MemberForbiddenError(
                "Account is not active and cannot perform administrative actions."
            )

        grants = (
            self._session.execute(
                select(UserRoleGrant).where(
                    UserRoleGrant.user_id == principal.user_id,
                    UserRoleGrant.revoked_at.is_(None),
                )
            )
            .scalars()
            .all()
        )

        is_hq = False
        branch_ids: set[UUID] = set()
        for grant in grants:
            if (
                grant.role_code == RoleCode.PLATFORM_ADMIN.value
                and grant.scope_type == ScopeType.PLATFORM.value
                and principal.assurance_level == AuthAssuranceLevel.AAL2
                and principal.mfa_verified
            ):
                return True, set()
            if (
                grant.role_code
                in {RoleCode.NGO_OWNER.value, RoleCode.NGO_HQ_ADMIN.value}
                and grant.scope_type == ScopeType.ORGANIZATION.value
                and grant.scope_id == organization_id
            ):
                is_hq = True
            elif (
                grant.role_code == RoleCode.BRANCH_ADMIN.value
                and grant.scope_type == ScopeType.BRANCH.value
                and grant.scope_id is not None
            ):
                # Confirm branch belongs to this organization
                branch = self._session.get(OrganizationBranch, grant.scope_id)
                if branch is not None and branch.organization_id == organization_id:
                    branch_ids.add(branch.id)

        if not is_hq and not branch_ids:
            raise MemberForbiddenError(
                "You do not have administrative permissions for this organization."
            )
        return is_hq, branch_ids

    def _assert_branch_in_org(
        self, organization_id: UUID, branch_id: UUID | None
    ) -> OrganizationBranch | None:
        if branch_id is None:
            return None
        branch = self._session.get(OrganizationBranch, branch_id)
        if branch is None or branch.organization_id != organization_id:
            raise MemberValidationError(
                "Selected branch does not belong to this organization."
            )
        return branch

    def _audit(
        self,
        *,
        organization_id: UUID,
        target_user_id: UUID,
        actor_user_id: UUID | None,
        action: MemberAuditAction,
        membership_id: UUID | None = None,
        branch_id: UUID | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self._session.add(
            MemberAuditLog(
                membership_id=membership_id,
                organization_id=organization_id,
                branch_id=branch_id,
                target_user_id=target_user_id,
                actor_user_id=actor_user_id,
                action=action.value,
                details=details,
            )
        )

    def _get_primary_phone(self, user_id: UUID) -> str | None:
        ident = self._session.execute(
            select(UserIdentifier).where(
                UserIdentifier.user_id == user_id,
                UserIdentifier.identifier_type == IdentifierType.PHONE.value,
                UserIdentifier.is_primary.is_(True),
            )
        ).scalar_one_or_none()
        return ident.normalized_value if ident else None

    def _get_latest_gov_id(self, user_id: UUID) -> GovernmentIDDocument | None:
        return (
            self._session.execute(
                select(GovernmentIDDocument)
                .where(GovernmentIDDocument.user_id == user_id)
                .order_by(GovernmentIDDocument.created_at.desc())
            )
            .scalars()
            .first()
        )

    # ------------------------------------------------------------------
    # Worker Profile & Member Code
    # ------------------------------------------------------------------

    def ensure_worker_profile(
        self,
        *,
        user_id: UUID,
        account_category: AccountCategory,
        full_name: str | None = None,
        skills: list[str] | None = None,
        languages: list[str] | None = None,
        availability: str | None = None,
        experience_summary: str | None = None,
        location_city: str | None = None,
        location_state: str | None = None,
        location_postal_code: str | None = None,
        emergency_contact_name: str | None = None,
        emergency_contact_phone: str | None = None,
    ) -> WorkerProfile:
        user = self._session.get(UserAccount, user_id)
        if user is None:
            raise MemberNotFoundError("User account not found.")
        if full_name:
            user.full_name = full_name.strip()

        profile = self._session.execute(
            select(WorkerProfile).where(WorkerProfile.user_id == user_id)
        ).scalar_one_or_none()

        if profile is None:
            profile = WorkerProfile(
                user_id=user_id,
                member_code=_generate_member_code("UC-USR"),
                account_category=account_category.value,
                skills=skills or [],
                languages=languages or [],
                availability=availability,
                experience_summary=experience_summary,
                location_city=location_city,
                location_state=location_state,
                location_postal_code=location_postal_code,
                emergency_contact_name=emergency_contact_name,
                emergency_contact_phone=emergency_contact_phone,
            )
            self._session.add(profile)
        else:
            if skills is not None:
                profile.skills = skills
            if languages is not None:
                profile.languages = languages
            if availability is not None:
                profile.availability = availability
            if experience_summary is not None:
                profile.experience_summary = experience_summary
            if location_city is not None:
                profile.location_city = location_city
            if location_state is not None:
                profile.location_state = location_state
            if location_postal_code is not None:
                profile.location_postal_code = location_postal_code
            if emergency_contact_name is not None:
                profile.emergency_contact_name = emergency_contact_name
            if emergency_contact_phone is not None:
                profile.emergency_contact_phone = emergency_contact_phone

        self._session.flush()
        return profile

    def get_user_profile(self, user_id: UUID) -> dict[str, Any]:
        user = self._session.get(UserAccount, user_id)
        if user is None:
            raise MemberNotFoundError("User account not found.")
        profile = self._session.execute(
            select(WorkerProfile).where(WorkerProfile.user_id == user_id)
        ).scalar_one_or_none()
        grants = (
            self._session.execute(
                select(UserRoleGrant).where(
                    UserRoleGrant.user_id == user_id,
                    UserRoleGrant.revoked_at.is_(None),
                )
            )
            .scalars()
            .all()
        )
        memberships = (
            self._session.execute(
                select(OrganizationMembership)
                .where(OrganizationMembership.user_id == user_id)
                .order_by(OrganizationMembership.created_at.desc())
            )
            .scalars()
            .all()
        )

        gov_doc = self._get_latest_gov_id(user_id)
        return {
            "user_id": user.id,
            "full_name": user.full_name,
            "phone": self._get_primary_phone(user_id),
            "account_status": user.status,
            "member_code": profile.member_code if profile else None,
            "account_category": profile.account_category if profile else None,
            "roles": sorted({g.role_code for g in grants}),
            "skills": profile.skills if profile else [],
            "languages": profile.languages if profile else [],
            "availability": profile.availability if profile else None,
            "experience_summary": profile.experience_summary if profile else None,
            "location_city": profile.location_city if profile else None,
            "location_state": profile.location_state if profile else None,
            "location_postal_code": profile.location_postal_code if profile else None,
            "emergency_contact_name": profile.emergency_contact_name
            if profile
            else None,
            "emergency_contact_phone": profile.emergency_contact_phone
            if profile
            else None,
            "government_id": self._serialize_gov_id(gov_doc) if gov_doc else None,
            "memberships": [self._serialize_membership(m) for m in memberships],
        }

    # ------------------------------------------------------------------
    # Government ID Storage, Access Control & Review
    # ------------------------------------------------------------------

    def _serialize_gov_id(self, doc: GovernmentIDDocument) -> dict[str, Any]:
        return {
            "id": doc.id,
            "user_id": doc.user_id,
            "document_type": doc.document_type,
            "document_number_masked": doc.document_number_masked,
            "front_mime_type": doc.front_mime_type,
            "front_file_size": doc.front_file_size,
            "has_back_side": bool(doc.back_storage_key),
            "back_mime_type": doc.back_mime_type,
            "back_file_size": doc.back_file_size,
            "is_encrypted": doc.is_encrypted,
            "verification_status": doc.verification_status,
            "reviewed_by_user_id": doc.reviewed_by_user_id,
            "reviewed_at": doc.reviewed_at,
            "review_notes": doc.review_notes,
            "retention_expires_at": doc.retention_expires_at,
            "created_at": doc.created_at,
        }

    def upload_government_id(
        self,
        *,
        user_id: UUID,
        document_type: GovernmentIDType,
        document_number: str | None,
        front_bytes: bytes,
        front_filename: str,
        front_mime_type: str | None,
        back_bytes: bytes | None = None,
        back_filename: str | None = None,
        back_mime_type: str | None = None,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        front_meta = self._gov_id_store.save_encrypted(
            user_id=user_id,
            file_content=front_bytes,
            filename=front_filename,
            mime_type=front_mime_type,
        )
        back_meta: dict[str, object] | None = None
        if back_bytes is not None and back_filename:
            try:
                back_meta = self._gov_id_store.save_encrypted(
                    user_id=user_id,
                    file_content=back_bytes,
                    filename=back_filename,
                    mime_type=back_mime_type,
                )
            except Exception:
                self._gov_id_store.delete(str(front_meta["storage_key"]))
                raise

        doc = GovernmentIDDocument(
            user_id=user_id,
            document_type=document_type.value,
            document_number_masked=mask_document_number(document_number),
            document_number_hash=hash_document_number(document_number, self._settings),
            front_storage_key=str(front_meta["storage_key"]),
            front_mime_type=str(front_meta["mime_type"]),
            front_file_size=int(front_meta["file_size"]),  # type: ignore[arg-type]
            front_checksum_sha256=str(front_meta["checksum_sha256"]),
            back_storage_key=str(back_meta["storage_key"]) if back_meta else None,
            back_mime_type=str(back_meta["mime_type"]) if back_meta else None,
            back_file_size=int(back_meta["file_size"]) if back_meta else None,  # type: ignore[arg-type]
            back_checksum_sha256=str(back_meta["checksum_sha256"])
            if back_meta
            else None,
            is_encrypted=True,
            encryption_key_id=str(front_meta["encryption_key_id"]),
            verification_status=GovernmentIDVerificationStatus.PENDING.value,
            retention_expires_at=_utcnow()
            + timedelta(days=self._settings.gov_id_retention_days),
        )
        self._session.add(doc)
        self._session.flush()

        self._session.add(
            GovernmentIDAccessLog(
                document_id=doc.id,
                actor_user_id=user_id,
                action=GovIDAccessAction.UPLOAD.value,
                ip_address=ip_address,
            )
        )
        self._session.flush()
        return self._serialize_gov_id(doc)

    def _assert_can_review_member_gov_id(
        self,
        *,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
        target_user_id: UUID,
        document_id: UUID | None = None,
    ) -> None:
        """Strictly verify NGO reviewer has membership/request/volunteer-application relationship with target user.

        Independent workers who only selected an NGO for a report CANNOT have their
        Gov ID accessed by that NGO.
        """
        is_hq, branch_ids = self._get_actor_org_scope(principal, organization_id)

        membership = self._session.execute(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.user_id == target_user_id,
            )
        ).scalar_one_or_none()
        req = (
            self._session.execute(
                select(OrganizationMembershipRequest).where(
                    OrganizationMembershipRequest.organization_id == organization_id,
                    OrganizationMembershipRequest.applicant_user_id == target_user_id,
                )
            )
            .scalars()
            .first()
        )

        vol_stmt = select(VolunteerApplication).where(
            VolunteerApplication.organization_id == organization_id,
            VolunteerApplication.user_id == target_user_id,
            VolunteerApplication.status != VolunteerApplicationStatus.DRAFT.value,
        )
        if document_id is not None:
            vol_stmt = vol_stmt.where(
                VolunteerApplication.government_id_document_id == document_id
            )
        vol_apps = self._session.execute(vol_stmt).scalars().all()

        if membership is None and req is None and not vol_apps:
            raise MemberForbiddenError(
                "Unauthorized: target user is not a member or applicant of this organization."
            )

        if not is_hq:
            allowed_via_membership = (
                membership is not None
                and membership.branch_id is not None
                and membership.branch_id in branch_ids
            )
            allowed_via_request = (
                req is not None
                and req.branch_id is not None
                and req.branch_id in branch_ids
            )
            allowed_via_volunteer_app = any(
                va.branch_id is not None and va.branch_id in branch_ids
                for va in vol_apps
            )
            if (
                not allowed_via_membership
                and not allowed_via_request
                and not allowed_via_volunteer_app
            ):
                raise MemberForbiddenError(
                    "Unauthorized: branch administrators may only review members or applicants in their assigned branch."
                )

    def get_member_government_id_metadata(
        self,
        *,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
        target_user_id: UUID,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        self._assert_can_review_member_gov_id(
            principal=principal,
            organization_id=organization_id,
            target_user_id=target_user_id,
        )
        doc = self._get_latest_gov_id(target_user_id)
        if doc is None:
            raise MemberNotFoundError(
                "No government ID document uploaded for this user."
            )

        self._session.add(
            GovernmentIDAccessLog(
                document_id=doc.id,
                actor_user_id=principal.user_id,
                action=GovIDAccessAction.VIEW_METADATA.value,
                organization_id=organization_id,
                ip_address=ip_address,
            )
        )
        self._session.flush()
        return self._serialize_gov_id(doc)

    def download_member_government_id_file(
        self,
        *,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
        target_user_id: UUID,
        document_id: UUID,
        side: str,
        ip_address: str | None = None,
    ) -> tuple[bytes, str]:
        self._assert_can_review_member_gov_id(
            principal=principal,
            organization_id=organization_id,
            target_user_id=target_user_id,
            document_id=document_id,
        )
        doc = self._session.get(GovernmentIDDocument, document_id)
        if doc is None or doc.user_id != target_user_id:
            raise MemberNotFoundError("Government ID document not found.")

        if side == "front":
            key = doc.front_storage_key
            mime = doc.front_mime_type
            action = GovIDAccessAction.DOWNLOAD_FRONT
        elif side == "back":
            if not doc.back_storage_key or not doc.back_mime_type:
                raise MemberNotFoundError("Back-side document was not uploaded.")
            key = doc.back_storage_key
            mime = doc.back_mime_type
            action = GovIDAccessAction.DOWNLOAD_BACK
        else:
            raise MemberValidationError("Side must be 'front' or 'back'.")

        raw_bytes = self._gov_id_store.read_decrypted(
            user_id=target_user_id, storage_key=key
        )
        detected = detect_document_format_from_bytes(raw_bytes)
        canonical_mime = detected[1] if detected else mime
        self._session.add(
            GovernmentIDAccessLog(
                document_id=doc.id,
                actor_user_id=principal.user_id,
                action=action.value,
                organization_id=organization_id,
                ip_address=ip_address,
            )
        )
        self._session.flush()
        return raw_bytes, canonical_mime

    def review_member_government_id(
        self,
        *,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
        target_user_id: UUID,
        document_id: UUID,
        decision: GovernmentIDVerificationStatus,
        notes: str | None = None,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        self._assert_can_review_member_gov_id(
            principal=principal,
            organization_id=organization_id,
            target_user_id=target_user_id,
        )
        doc = self._session.get(GovernmentIDDocument, document_id)
        if doc is None or doc.user_id != target_user_id:
            raise MemberNotFoundError("Government ID document not found.")

        doc.verification_status = decision.value
        doc.reviewed_by_user_id = principal.user_id
        doc.reviewed_at = _utcnow()
        doc.review_notes = notes

        action_map = {
            GovernmentIDVerificationStatus.APPROVED: GovIDAccessAction.APPROVE,
            GovernmentIDVerificationStatus.REJECTED: GovIDAccessAction.REJECT,
            GovernmentIDVerificationStatus.CORRECTION_REQUESTED: GovIDAccessAction.REQUEST_CORRECTION,
            GovernmentIDVerificationStatus.PENDING: GovIDAccessAction.VIEW_METADATA,
        }
        self._session.add(
            GovernmentIDAccessLog(
                document_id=doc.id,
                actor_user_id=principal.user_id,
                action=action_map[decision].value,
                organization_id=organization_id,
                reason=notes,
                ip_address=ip_address,
            )
        )
        self._session.flush()
        return self._serialize_gov_id(doc)

    # ------------------------------------------------------------------
    # Volunteer Invitations (New & Existing Users, Atomic Redemption)
    # ------------------------------------------------------------------

    def _serialize_invitation(self, inv: VolunteerInvitation) -> dict[str, Any]:
        org = self._session.get(Organization, inv.organization_id)
        branch = (
            self._session.get(OrganizationBranch, inv.branch_id)
            if inv.branch_id
            else None
        )
        return {
            "id": inv.id,
            "organization_id": inv.organization_id,
            "organization_name": (org.display_name or org.name) if org else None,
            "branch_id": inv.branch_id,
            "branch_name": branch.name if branch else None,
            "invitee_phone": inv.invitee_phone,
            "invitee_email": inv.invitee_email,
            "invitee_name": inv.invitee_name,
            "existing_user_id": inv.existing_user_id,
            "is_existing_user": inv.existing_user_id is not None,
            "intended_role": inv.intended_role,
            "invite_code": inv.invite_code,
            "message": inv.message,
            "delivery_channel": inv.delivery_channel,
            "delivery_status": inv.delivery_status,
            "resend_count": inv.resend_count or 0,
            "last_resent_at": inv.last_resent_at,
            "status": inv.status,
            "invited_by_user_id": inv.invited_by_user_id,
            "expires_at": inv.expires_at,
            "redeemed_at": inv.redeemed_at,
            "revoked_at": inv.revoked_at,
            "created_at": inv.created_at,
        }

    def create_volunteer_invitation(
        self,
        *,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
        raw_phone: str,
        email: str | None = None,
        invitee_name: str | None = None,
        branch_id: UUID | None = None,
        intended_role: str = "volunteer",
        message: str | None = None,
        expires_in_days: int = 7,
        locale: str = "en",
    ) -> dict[str, Any]:
        is_hq, branch_ids = self._get_actor_org_scope(principal, organization_id)
        org = self._session.get(Organization, organization_id)
        if org is None:
            raise MemberNotFoundError("Organization not found.")

        if not is_hq:
            if intended_role not in BRANCH_ADMIN_ALLOWED_TARGET_ROLES:
                raise MemberForbiddenError(
                    "Branch administrators can only invite volunteers."
                )
            if branch_id is None or branch_id not in branch_ids:
                raise MemberForbiddenError(
                    "Branch administrators must invite volunteers into their assigned branch."
                )
        elif intended_role not in HQ_ADMIN_ALLOWED_TARGET_ROLES:
            raise MemberForbiddenError(
                f"Role '{intended_role}' cannot be assigned via volunteer invitation."
            )

        self._assert_branch_in_org(organization_id, branch_id)

        try:
            normalized_phone = normalize_phone(raw_phone)
        except Exception as exc:
            raise MemberValidationError(str(exc)) from exc

        # Detect existing verified user without creating any duplicate identity
        existing_ident = self._session.execute(
            select(UserIdentifier).where(
                UserIdentifier.identifier_type == IdentifierType.PHONE.value,
                UserIdentifier.normalized_value == normalized_phone,
                UserIdentifier.is_verified.is_(True),
            )
        ).scalar_one_or_none()
        existing_user_id = existing_ident.user_id if existing_ident else None

        # Prevent duplicate pending invitation for same org & phone
        duplicate = self._session.execute(
            select(VolunteerInvitation).where(
                VolunteerInvitation.organization_id == organization_id,
                VolunteerInvitation.invitee_phone == normalized_phone,
                VolunteerInvitation.status == VolunteerInvitationStatus.PENDING.value,
            )
        ).scalar_one_or_none()
        if duplicate is not None:
            expires = _as_utc(duplicate.expires_at)
            if expires is not None and expires > _utcnow():
                raise MemberConflictError(
                    "An active pending invitation already exists for this phone number in this organization."
                )
            duplicate.status = VolunteerInvitationStatus.EXPIRED.value

        invite_code = _generate_invite_code()
        raw_token = secrets.token_urlsafe(32)
        inv = VolunteerInvitation(
            organization_id=organization_id,
            branch_id=branch_id,
            invitee_phone=normalized_phone,
            invitee_email=email.strip().lower() if email and email.strip() else None,
            invitee_name=invitee_name.strip()
            if invitee_name and invitee_name.strip()
            else None,
            existing_user_id=existing_user_id,
            intended_role=intended_role,
            invite_code=invite_code,
            token_hash=_hash_secret(raw_token),
            message=message,
            delivery_channel="sms",
            delivery_status="pending",
            status=VolunteerInvitationStatus.PENDING.value,
            invited_by_user_id=principal.user_id,
            expires_at=_utcnow() + timedelta(days=expires_in_days),
        )
        self._session.add(inv)
        self._session.flush()

        # Best-effort SMS dispatch if a provider supports send_text
        delivery_status = "manual_share_ready"
        provider: SMSDeliveryProvider = (
            get_delivery_provider()
            if is_delivery_provider_overridden()
            else build_delivery_provider_from_settings(self._settings)
        )
        send_text = getattr(provider, "send_text", None)
        if callable(send_text):
            try:
                body = render_invite_message(
                    ngo_name=org.display_name or org.name,
                    invite_code=invite_code,
                    locale=locale,
                )
                send_text(normalized_phone, body, purpose="volunteer_invite")
                delivery_status = "sent"
            except Exception:  # noqa: BLE001
                delivery_status = "delivery_failed"
        inv.delivery_status = delivery_status

        # If inviting an existing user, ensure an invited membership record exists without overwriting active status
        if existing_user_id is not None:
            existing_mem = self._session.execute(
                select(OrganizationMembership).where(
                    OrganizationMembership.organization_id == organization_id,
                    OrganizationMembership.user_id == existing_user_id,
                )
            ).scalar_one_or_none()
            if existing_mem is None:
                self._session.add(
                    OrganizationMembership(
                        member_code=_generate_member_code("UC-MEM"),
                        user_id=existing_user_id,
                        organization_id=organization_id,
                        branch_id=branch_id,
                        role_code=intended_role,
                        status=MembershipStatus.INVITED.value,
                        created_by_user_id=principal.user_id,
                    )
                )

            self._audit(
                organization_id=organization_id,
                target_user_id=existing_user_id,
                actor_user_id=principal.user_id,
                action=MemberAuditAction.INVITED,
                branch_id=branch_id,
                details={"invite_code": invite_code, "existing_user": True},
            )

        self._session.flush()
        return self._serialize_invitation(inv)

    def list_volunteer_invitations(
        self,
        *,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
        status_filter: str | None = None,
        branch_id: UUID | None = None,
    ) -> list[dict[str, Any]]:
        is_hq, branch_ids = self._get_actor_org_scope(principal, organization_id)
        stmt = select(VolunteerInvitation).where(
            VolunteerInvitation.organization_id == organization_id
        )
        if not is_hq:
            stmt = stmt.where(VolunteerInvitation.branch_id.in_(branch_ids))
        elif branch_id is not None:
            stmt = stmt.where(VolunteerInvitation.branch_id == branch_id)
        if status_filter and status_filter != "all":
            stmt = stmt.where(VolunteerInvitation.status == status_filter)
        stmt = stmt.order_by(VolunteerInvitation.created_at.desc())

        now = _utcnow()
        rows = self._session.execute(stmt).scalars().all()
        for inv in rows:
            exp = _as_utc(inv.expires_at)
            if (
                inv.status == VolunteerInvitationStatus.PENDING.value
                and exp is not None
                and exp <= now
            ):
                inv.status = VolunteerInvitationStatus.EXPIRED.value
        self._session.flush()
        return [self._serialize_invitation(inv) for inv in rows]

    def resend_volunteer_invitation(
        self,
        *,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
        invitation_id: UUID,
    ) -> dict[str, Any]:
        is_hq, branch_ids = self._get_actor_org_scope(principal, organization_id)
        inv = self._session.get(VolunteerInvitation, invitation_id)
        if inv is None or inv.organization_id != organization_id:
            raise MemberNotFoundError("Volunteer invitation not found.")
        if not is_hq and (inv.branch_id is None or inv.branch_id not in branch_ids):
            raise MemberForbiddenError(
                "Cannot resend an invitation outside your branch."
            )
        if inv.status in {
            VolunteerInvitationStatus.REDEEMED.value,
            VolunteerInvitationStatus.REVOKED.value,
        }:
            raise MemberConflictError(
                f"Cannot resend invitation with status '{inv.status}'."
            )

        now = _utcnow()
        last_resent = _as_utc(inv.last_resent_at)
        if last_resent is not None and (now - last_resent).total_seconds() < 60:
            raise MemberValidationError(
                "Please wait at least 60 seconds before resending this invitation."
            )
        if (inv.resend_count or 0) >= 5:
            raise MemberValidationError(
                "Maximum invitation resend limit (5) reached. Please revoke and issue a new invitation."
            )

        inv.status = VolunteerInvitationStatus.PENDING.value
        inv.expires_at = now + timedelta(days=7)
        inv.delivery_status = "resent"
        inv.resend_count = (inv.resend_count or 0) + 1
        inv.last_resent_at = now
        self._session.flush()
        return self._serialize_invitation(inv)

    def revoke_volunteer_invitation(
        self,
        *,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
        invitation_id: UUID,
    ) -> dict[str, Any]:
        is_hq, branch_ids = self._get_actor_org_scope(principal, organization_id)
        inv = self._session.get(VolunteerInvitation, invitation_id)
        if inv is None or inv.organization_id != organization_id:
            raise MemberNotFoundError("Volunteer invitation not found.")
        if not is_hq and (inv.branch_id is None or inv.branch_id not in branch_ids):
            raise MemberForbiddenError(
                "Cannot revoke an invitation outside your branch."
            )
        if inv.status == VolunteerInvitationStatus.REDEEMED.value:
            raise MemberConflictError("Invitation has already been redeemed.")

        inv.status = VolunteerInvitationStatus.REVOKED.value
        inv.revoked_at = _utcnow()
        inv.revoked_by_user_id = principal.user_id
        self._session.flush()
        return self._serialize_invitation(inv)

    def list_my_volunteer_invitations(self, user_id: UUID) -> list[dict[str, Any]]:
        phone = self._get_primary_phone(user_id)
        if not phone:
            return []
        rows = (
            self._session.execute(
                select(VolunteerInvitation)
                .where(
                    VolunteerInvitation.invitee_phone == phone,
                    VolunteerInvitation.status
                    == VolunteerInvitationStatus.PENDING.value,
                )
                .order_by(VolunteerInvitation.created_at.desc())
            )
            .scalars()
            .all()
        )
        now = _utcnow()
        active: list[dict[str, Any]] = []
        for inv in rows:
            exp = _as_utc(inv.expires_at)
            if exp is not None and exp <= now:
                inv.status = VolunteerInvitationStatus.EXPIRED.value
            else:
                active.append(self._serialize_invitation(inv))
        self._session.flush()
        return active

    def redeem_volunteer_invitation(
        self,
        *,
        user_id: UUID,
        verified_phone: str,
        invite_code: str,
    ) -> dict[str, Any]:
        """Atomically redeem a phone-bound invitation into a pending NGO approval state.

        Does NOT bypass government ID verification or NGO approval.
        """
        code = invite_code.strip().upper()
        inv = self._session.execute(
            select(VolunteerInvitation).where(VolunteerInvitation.invite_code == code)
        ).scalar_one_or_none()
        if inv is None:
            raise MemberNotFoundError("Invitation code not found.")
        if inv.status == VolunteerInvitationStatus.REVOKED.value:
            raise MemberConflictError("This invitation has been revoked.")
        if inv.status == VolunteerInvitationStatus.REDEEMED.value:
            raise MemberConflictError("This invitation has already been redeemed.")
        exp = _as_utc(inv.expires_at)
        if inv.status == VolunteerInvitationStatus.EXPIRED.value or (
            exp is not None and exp <= _utcnow()
        ):
            inv.status = VolunteerInvitationStatus.EXPIRED.value
            self._session.flush()
            raise MemberConflictError("This invitation has expired.")
        if normalize_phone(inv.invitee_phone) != normalize_phone(verified_phone):
            raise MemberForbiddenError(
                "This invitation is bound to a different mobile number."
            )

        user = self._session.get(UserAccount, user_id)
        if user is None:
            raise MemberNotFoundError("User account not found.")

        inv.status = VolunteerInvitationStatus.REDEEMED.value
        inv.redeemed_at = _utcnow()
        inv.redeemed_by_user_id = user_id

        # Upsert membership in PENDING_APPROVAL (never auto-active!)
        membership = self._session.execute(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == inv.organization_id,
                OrganizationMembership.user_id == user_id,
            )
        ).scalar_one_or_none()
        if membership is None:
            membership = OrganizationMembership(
                member_code=_generate_member_code("UC-MEM"),
                user_id=user_id,
                organization_id=inv.organization_id,
                branch_id=inv.branch_id,
                role_code=inv.intended_role,
                status=MembershipStatus.PENDING_APPROVAL.value,
                created_by_user_id=user_id,
            )
            self._session.add(membership)
        else:
            membership.branch_id = inv.branch_id
            membership.role_code = inv.intended_role
            if membership.status != MembershipStatus.ACTIVE.value:
                membership.status = MembershipStatus.PENDING_APPROVAL.value

        # Also create/ensure an OrganizationMembershipRequest so it appears in the NGO approval queue
        existing_req = self._session.execute(
            select(OrganizationMembershipRequest).where(
                OrganizationMembershipRequest.organization_id == inv.organization_id,
                OrganizationMembershipRequest.applicant_user_id == user_id,
                OrganizationMembershipRequest.status
                == MembershipRequestStatus.PENDING.value,
            )
        ).scalar_one_or_none()
        if existing_req is None:
            self._session.add(
                OrganizationMembershipRequest(
                    organization_id=inv.organization_id,
                    applicant_user_id=user_id,
                    branch_id=inv.branch_id,
                    applicant_full_name=user.full_name or "Volunteer Applicant",
                    applicant_email=None,
                    applicant_phone=verified_phone,
                    requested_role=inv.intended_role,
                    scope_type=(
                        ScopeType.BRANCH.value
                        if inv.branch_id
                        else ScopeType.ORGANIZATION.value
                    ),
                    scope_id=inv.branch_id or inv.organization_id,
                    message=f"Redeemed invitation {inv.invite_code}",
                    status=MembershipRequestStatus.PENDING.value,
                )
            )

        self._session.flush()
        self._audit(
            organization_id=inv.organization_id,
            membership_id=membership.id,
            target_user_id=user_id,
            actor_user_id=user_id,
            action=MemberAuditAction.INVITATION_REDEEMED,
            branch_id=inv.branch_id,
            details={"invite_code": inv.invite_code},
        )
        self._session.flush()
        return self._serialize_membership(membership)

    # ------------------------------------------------------------------
    # Mobile Volunteer Membership Request (No Email Required)
    # ------------------------------------------------------------------

    def create_mobile_membership_request(
        self,
        *,
        user_id: UUID,
        organization_id: UUID,
        branch_id: UUID | None = None,
        requested_role: str = "volunteer",
        message: str | None = None,
    ) -> dict[str, Any]:
        org = self._session.get(Organization, organization_id)
        if org is None:
            raise MemberNotFoundError("Selected NGO organization not found.")
        self._assert_branch_in_org(organization_id, branch_id)

        user = self._session.get(UserAccount, user_id)
        if user is None:
            raise MemberNotFoundError("User account not found.")
        phone = self._get_primary_phone(user_id)

        existing_req = self._session.execute(
            select(OrganizationMembershipRequest).where(
                OrganizationMembershipRequest.organization_id == organization_id,
                OrganizationMembershipRequest.applicant_user_id == user_id,
                OrganizationMembershipRequest.status
                == MembershipRequestStatus.PENDING.value,
            )
        ).scalar_one_or_none()
        if existing_req is not None:
            raise MemberConflictError(
                "You already have a pending membership request for this organization."
            )

        req = OrganizationMembershipRequest(
            organization_id=organization_id,
            applicant_user_id=user_id,
            branch_id=branch_id,
            applicant_full_name=user.full_name or "Volunteer Applicant",
            applicant_email=None,
            applicant_phone=phone,
            requested_role=requested_role,
            scope_type=(
                ScopeType.BRANCH.value if branch_id else ScopeType.ORGANIZATION.value
            ),
            scope_id=branch_id or organization_id,
            message=message,
            status=MembershipRequestStatus.PENDING.value,
        )
        self._session.add(req)

        membership = self._session.execute(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.user_id == user_id,
            )
        ).scalar_one_or_none()
        if membership is None:
            membership = OrganizationMembership(
                member_code=_generate_member_code("UC-MEM"),
                user_id=user_id,
                organization_id=organization_id,
                branch_id=branch_id,
                role_code=requested_role,
                status=MembershipStatus.MEMBERSHIP_REQUESTED.value,
                created_by_user_id=user_id,
            )
            self._session.add(membership)
        elif membership.status not in {MembershipStatus.ACTIVE.value}:
            membership.branch_id = branch_id
            membership.role_code = requested_role
            membership.status = MembershipStatus.MEMBERSHIP_REQUESTED.value

        self._session.flush()
        self._audit(
            organization_id=organization_id,
            membership_id=membership.id,
            target_user_id=user_id,
            actor_user_id=user_id,
            action=MemberAuditAction.MEMBERSHIP_REQUESTED,
            branch_id=branch_id,
            details={"requested_role": requested_role},
        )
        self._session.flush()
        return self._serialize_membership(membership)

    def request_membership_correction(
        self,
        *,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
        request_id: UUID,
        correction_notes: str,
    ) -> dict[str, Any]:
        is_hq, branch_ids = self._get_actor_org_scope(principal, organization_id)
        req = self._session.get(OrganizationMembershipRequest, request_id)
        if req is None or req.organization_id != organization_id:
            raise MemberNotFoundError("Membership request not found.")
        if not is_hq and (req.branch_id is None or req.branch_id not in branch_ids):
            raise MemberForbiddenError(
                "Branch administrators may only review membership requests for their branch."
            )
        if req.status != MembershipRequestStatus.PENDING.value:
            raise MemberConflictError(
                f"Cannot request corrections for a request in '{req.status}' state."
            )

        req.status = MembershipRequestStatus.CORRECTION_REQUESTED.value
        req.correction_notes = correction_notes
        req.reviewed_by_user_id = principal.user_id
        req.reviewed_at = _utcnow()

        self._audit(
            organization_id=organization_id,
            target_user_id=req.applicant_user_id,
            actor_user_id=principal.user_id,
            action=MemberAuditAction.CORRECTION_REQUESTED,
            branch_id=req.branch_id,
            details={"request_id": str(req.id), "notes": correction_notes},
        )
        self._session.flush()
        return {
            "id": str(req.id),
            "status": req.status,
            "correction_notes": req.correction_notes,
            "reviewed_at": req.reviewed_at.isoformat() if req.reviewed_at else None,
        }

    # ------------------------------------------------------------------
    # Member Directory & Administration (HQ + Branch Scoped)
    # ------------------------------------------------------------------

    def _serialize_membership(self, mem: OrganizationMembership) -> dict[str, Any]:
        user = self._session.get(UserAccount, mem.user_id)
        org = self._session.get(Organization, mem.organization_id)
        branch = (
            self._session.get(OrganizationBranch, mem.branch_id)
            if mem.branch_id
            else None
        )
        gov_doc = self._get_latest_gov_id(mem.user_id)
        return {
            "id": mem.id,
            "member_code": mem.member_code,
            "user_id": mem.user_id,
            "organization_id": mem.organization_id,
            "organization_name": (org.display_name or org.name) if org else None,
            "branch_id": mem.branch_id,
            "branch_name": branch.name if branch else None,
            "full_name": user.full_name if user else None,
            "phone": self._get_primary_phone(mem.user_id),
            "role_code": mem.role_code,
            "status": mem.status,
            "is_primary_ngo": mem.is_primary_ngo,
            "gov_id_status": gov_doc.verification_status if gov_doc else None,
            "joined_at": mem.joined_at,
            "last_activity_at": mem.last_activity_at,
            "status_reason": mem.status_reason,
            "created_at": mem.created_at,
        }

    def list_organization_members(
        self,
        *,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
        search: str | None = None,
        status_filter: str | None = None,
        role_filter: str | None = None,
        branch_id: UUID | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        is_hq, branch_ids = self._get_actor_org_scope(principal, organization_id)

        stmt: Select[tuple[OrganizationMembership]] = select(
            OrganizationMembership
        ).where(OrganizationMembership.organization_id == organization_id)
        if not is_hq:
            stmt = stmt.where(OrganizationMembership.branch_id.in_(branch_ids))
        elif branch_id is not None:
            stmt = stmt.where(OrganizationMembership.branch_id == branch_id)

        if status_filter and status_filter != "all":
            stmt = stmt.where(OrganizationMembership.status == status_filter)
        if role_filter and role_filter != "all":
            stmt = stmt.where(OrganizationMembership.role_code == role_filter)

        if search and search.strip():
            term = f"%{search.strip()}%"
            matching_user_ids = (
                select(UserAccount.id)
                .outerjoin(UserIdentifier, UserIdentifier.user_id == UserAccount.id)
                .where(
                    or_(
                        UserAccount.full_name.ilike(term),
                        UserIdentifier.normalized_value.ilike(term),
                    )
                )
            )
            stmt = stmt.where(
                or_(
                    OrganizationMembership.member_code.ilike(term),
                    OrganizationMembership.user_id.in_(matching_user_ids),
                )
            )

        total = (
            self._session.execute(
                select(func.count()).select_from(stmt.subquery())
            ).scalar()
            or 0
        )
        rows = (
            self._session.execute(
                stmt.order_by(OrganizationMembership.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return {
            "items": [self._serialize_membership(m) for m in rows],
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    def get_organization_member(
        self,
        *,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
        membership_id: UUID,
    ) -> dict[str, Any]:
        is_hq, branch_ids = self._get_actor_org_scope(principal, organization_id)
        mem = self._session.get(OrganizationMembership, membership_id)
        if mem is None or mem.organization_id != organization_id:
            raise MemberNotFoundError("Organization member not found.")
        if not is_hq and (mem.branch_id is None or mem.branch_id not in branch_ids):
            raise MemberForbiddenError(
                "Branch administrators may only view members in their assigned branch."
            )
        return self._serialize_membership(mem)

    def update_organization_member(
        self,
        *,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
        membership_id: UUID,
        branch_id: UUID | None = None,
        clear_branch: bool = False,
        role_code: str | None = None,
        status: MembershipStatus | None = None,
        reason: str | None = None,
    ) -> dict[str, Any]:
        """Transactional member administration preserving canonical user identity and history."""
        is_hq, branch_ids = self._get_actor_org_scope(principal, organization_id)
        mem = self._session.get(OrganizationMembership, membership_id)
        if mem is None or mem.organization_id != organization_id:
            raise MemberNotFoundError("Organization member not found.")
        if not is_hq and (mem.branch_id is None or mem.branch_id not in branch_ids):
            raise MemberForbiddenError(
                "Branch administrators cannot manage members outside their assigned branch."
            )

        # Prevent self-privilege escalation
        if (
            mem.user_id == principal.user_id
            and role_code is not None
            and role_code != mem.role_code
        ):
            raise MemberForbiddenError("Administrators cannot modify their own role.")

        # Branch change
        if clear_branch:
            if not is_hq:
                raise MemberForbiddenError(
                    "Only HQ administrators can unassign a branch."
                )
            old_branch = mem.branch_id
            mem.branch_id = None
            self._audit(
                organization_id=organization_id,
                membership_id=mem.id,
                target_user_id=mem.user_id,
                actor_user_id=principal.user_id,
                action=MemberAuditAction.BRANCH_CHANGED,
                details={"from_branch": str(old_branch), "to_branch": None},
            )
        elif branch_id is not None and branch_id != mem.branch_id:
            if not is_hq and branch_id not in branch_ids:
                raise MemberForbiddenError(
                    "Cannot move a member to an unauthorized branch."
                )
            self._assert_branch_in_org(organization_id, branch_id)
            old_branch = mem.branch_id
            mem.branch_id = branch_id
            self._audit(
                organization_id=organization_id,
                membership_id=mem.id,
                target_user_id=mem.user_id,
                actor_user_id=principal.user_id,
                action=MemberAuditAction.BRANCH_CHANGED,
                branch_id=branch_id,
                details={"from_branch": str(old_branch), "to_branch": str(branch_id)},
            )

        # Role change
        if role_code is not None and role_code != mem.role_code:
            allowed = (
                HQ_ADMIN_ALLOWED_TARGET_ROLES
                if is_hq
                else BRANCH_ADMIN_ALLOWED_TARGET_ROLES
            )
            if role_code not in allowed:
                raise MemberForbiddenError(
                    f"You are not authorized to assign role '{role_code}'."
                )
            old_role = mem.role_code
            mem.role_code = role_code
            self._audit(
                organization_id=organization_id,
                membership_id=mem.id,
                target_user_id=mem.user_id,
                actor_user_id=principal.user_id,
                action=MemberAuditAction.ROLE_CHANGED,
                branch_id=mem.branch_id,
                details={"from_role": old_role, "to_role": role_code},
            )

        # Status change
        if status is not None and status.value != mem.status:
            # Enforce one-active-primary-NGO rule when activating a volunteer
            if (
                status == MembershipStatus.ACTIVE
                and mem.role_code == RoleCode.VOLUNTEER.value
            ):
                other_active = self._session.execute(
                    select(OrganizationMembership).where(
                        OrganizationMembership.user_id == mem.user_id,
                        OrganizationMembership.role_code == RoleCode.VOLUNTEER.value,
                        OrganizationMembership.status == MembershipStatus.ACTIVE.value,
                        OrganizationMembership.is_primary_ngo.is_(True),
                        OrganizationMembership.id != mem.id,
                    )
                ).scalar_one_or_none()
                if other_active is not None:
                    raise MemberConflictError(
                        "Volunteer already has an active primary NGO membership."
                    )
                if mem.joined_at is None:
                    mem.joined_at = _utcnow()

            old_status = mem.status
            mem.status = status.value
            mem.status_changed_at = _utcnow()
            mem.status_reason = reason
            mem.updated_by_user_id = principal.user_id

            # Sync canonical UserRoleGrant without deleting the user or history
            self._sync_role_grant_for_membership(mem, actor_user_id=principal.user_id)

            action_map = {
                MembershipStatus.ACTIVE: (
                    MemberAuditAction.REACTIVATED
                    if old_status
                    in {
                        MembershipStatus.SUSPENDED.value,
                        MembershipStatus.DEACTIVATED.value,
                        MembershipStatus.RESTRICTED.value,
                    }
                    else MemberAuditAction.APPROVED
                ),
                MembershipStatus.SUSPENDED: MemberAuditAction.SUSPENDED,
                MembershipStatus.RESTRICTED: MemberAuditAction.RESTRICTED,
                MembershipStatus.DEACTIVATED: MemberAuditAction.DEACTIVATED,
                MembershipStatus.REMOVED: MemberAuditAction.REMOVED,
            }
            audit_action = action_map.get(status, MemberAuditAction.ROLE_CHANGED)
            self._audit(
                organization_id=organization_id,
                membership_id=mem.id,
                target_user_id=mem.user_id,
                actor_user_id=principal.user_id,
                action=audit_action,
                branch_id=mem.branch_id,
                details={
                    "from_status": old_status,
                    "to_status": status.value,
                    "reason": reason,
                },
            )

        self._session.flush()
        return self._serialize_membership(mem)

    def _sync_role_grant_for_membership(
        self, mem: OrganizationMembership, *, actor_user_id: UUID | None
    ) -> None:
        """Ensure UserRoleGrant reflects active/inactive membership without erasing history."""
        target_scope_type = (
            ScopeType.BRANCH if mem.branch_id else ScopeType.ORGANIZATION
        )
        target_scope_id = mem.branch_id or mem.organization_id

        scope_filters = [
            (UserRoleGrant.scope_type == ScopeType.ORGANIZATION.value)
            & (UserRoleGrant.scope_id == mem.organization_id)
        ]
        if mem.branch_id is not None:
            scope_filters.append(
                (UserRoleGrant.scope_type == ScopeType.BRANCH.value)
                & (UserRoleGrant.scope_id == mem.branch_id)
            )

        existing_grants = (
            self._session.execute(
                select(UserRoleGrant).where(
                    UserRoleGrant.user_id == mem.user_id,
                    UserRoleGrant.revoked_at.is_(None),
                    or_(*scope_filters),
                )
            )
            .scalars()
            .all()
        )

        if mem.status == MembershipStatus.ACTIVE.value:
            already_active = any(
                g.role_code == mem.role_code
                and g.scope_type == target_scope_type.value
                and g.scope_id == target_scope_id
                for g in existing_grants
            )
            if not already_active:
                self._identity.grant_role(
                    user_id=mem.user_id,
                    role_code=RoleCode(mem.role_code),
                    scope_type=target_scope_type,
                    scope_id=target_scope_id,
                    granted_by_user_id=actor_user_id,
                )
        elif mem.status in {
            MembershipStatus.SUSPENDED.value,
            MembershipStatus.DEACTIVATED.value,
            MembershipStatus.REMOVED.value,
        }:
            now = _utcnow()
            for grant in existing_grants:
                grant.revoked_at = now
                grant.revoked_by_user_id = actor_user_id

    def list_member_audit_logs(
        self,
        *,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
        membership_id: UUID,
    ) -> list[dict[str, Any]]:
        is_hq, branch_ids = self._get_actor_org_scope(principal, organization_id)
        mem = self._session.get(OrganizationMembership, membership_id)
        if mem is None or mem.organization_id != organization_id:
            raise MemberNotFoundError("Organization member not found.")
        if not is_hq and (mem.branch_id is None or mem.branch_id not in branch_ids):
            raise MemberForbiddenError("Cannot view audit logs outside your branch.")

        logs = (
            self._session.execute(
                select(MemberAuditLog)
                .where(
                    MemberAuditLog.organization_id == organization_id,
                    MemberAuditLog.target_user_id == mem.user_id,
                )
                .order_by(MemberAuditLog.created_at.desc())
            )
            .scalars()
            .all()
        )
        return [
            {
                "id": log.id,
                "membership_id": log.membership_id,
                "organization_id": log.organization_id,
                "branch_id": log.branch_id,
                "target_user_id": log.target_user_id,
                "actor_user_id": log.actor_user_id,
                "action": log.action,
                "details": log.details,
                "created_at": log.created_at,
            }
            for log in logs
        ]

    # ------------------------------------------------------------------
    # Active Volunteer Assignments
    # ------------------------------------------------------------------

    def list_my_assignments(self, user_id: UUID) -> list[dict[str, Any]]:
        active_memberships = (
            self._session.execute(
                select(OrganizationMembership).where(
                    OrganizationMembership.user_id == user_id,
                    OrganizationMembership.status == MembershipStatus.ACTIVE.value,
                )
            )
            .scalars()
            .all()
        )
        if not active_memberships:
            raise MemberForbiddenError(
                "Active NGO membership approval is required before accessing volunteer assignments."
            )
        results: list[dict[str, Any]] = []
        for mem in active_memberships:
            org = self._session.get(Organization, mem.organization_id)
            branch = (
                self._session.get(OrganizationBranch, mem.branch_id)
                if mem.branch_id
                else None
            )
            results.append(
                {
                    "membership_id": mem.id,
                    "member_code": mem.member_code,
                    "organization_id": mem.organization_id,
                    "organization_name": (org.display_name or org.name)
                    if org
                    else None,
                    "branch_id": mem.branch_id,
                    "branch_name": branch.name if branch else None,
                    "role_code": mem.role_code,
                    "status": mem.status,
                    "joined_at": mem.joined_at,
                }
            )
        return results

    # ------------------------------------------------------------------
    # Independent Worker Field Submissions (Multi-NGO, Least Privilege)
    # ------------------------------------------------------------------

    def _serialize_submission(
        self, sub: IndependentFieldReport, *, include_reporter_name: bool = True
    ) -> dict[str, Any]:
        reporter = (
            self._session.get(UserAccount, sub.reporter_user_id)
            if include_reporter_name
            else None
        )
        return {
            "id": sub.id,
            "reporter_user_id": sub.reporter_user_id,
            "reporter_display_name": reporter.full_name if reporter else None,
            "title": sub.title,
            "category": sub.category,
            "description": sub.description,
            "location_text": sub.location_text,
            "urgency": sub.urgency,
            "selected_organization_ids": [
                UUID(x) for x in sub.selected_organization_ids
            ],
            "status": sub.status,
            "reviewed_by_user_id": sub.reviewed_by_user_id,
            "reviewed_at": sub.reviewed_at,
            "review_notes": sub.review_notes,
            "created_at": sub.created_at,
            "updated_at": sub.updated_at,
        }

    def create_field_submission(
        self,
        *,
        principal: AuthenticatedPrincipal,
        title: str,
        category: str,
        description: str,
        location_text: str | None,
        urgency: SubmissionUrgency,
        selected_organization_ids: list[UUID],
    ) -> dict[str, Any]:
        # Allow independent workers or active volunteers to submit field reports
        user_roles = {g.role_code.value for g in principal.grants}
        if not (user_roles & (INDEPENDENT_ROLES | {RoleCode.VOLUNTEER.value})):
            raise MemberForbiddenError(
                "Only independent field workers, reporters, or volunteers may create field submissions."
            )

        # Validate selected NGOs exist (independent workers can select multiple NGOs without joining!)
        valid_org_ids: list[str] = []
        for oid in dict.fromkeys(selected_organization_ids):
            if self._session.get(Organization, oid) is None:
                raise MemberValidationError(f"Selected organization {oid} not found.")
            valid_org_ids.append(str(oid))

        sub = IndependentFieldReport(
            reporter_user_id=principal.user_id,
            title=title.strip(),
            category=category.strip(),
            description=description.strip(),
            location_text=location_text.strip() if location_text else None,
            urgency=urgency.value,
            selected_organization_ids=valid_org_ids,
            status=SubmissionStatus.SUBMITTED.value,
        )
        self._session.add(sub)
        self._session.flush()
        return self._serialize_submission(sub)

    def list_my_submissions(self, user_id: UUID) -> list[dict[str, Any]]:
        rows = (
            self._session.execute(
                select(IndependentFieldReport)
                .where(IndependentFieldReport.reporter_user_id == user_id)
                .order_by(IndependentFieldReport.created_at.desc())
            )
            .scalars()
            .all()
        )
        return [self._serialize_submission(s) for s in rows]

    def list_organization_submissions(
        self,
        *,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
    ) -> list[dict[str, Any]]:
        self._get_actor_org_scope(principal, organization_id)
        rows = (
            self._session.execute(
                select(IndependentFieldReport).order_by(
                    IndependentFieldReport.created_at.desc()
                )
            )
            .scalars()
            .all()
        )
        org_str = str(organization_id)
        matching = [s for s in rows if org_str in (s.selected_organization_ids or [])]
        return [self._serialize_submission(s) for s in matching]

    def review_organization_submission(
        self,
        *,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
        submission_id: UUID,
        new_status: SubmissionStatus,
        review_notes: str | None = None,
    ) -> dict[str, Any]:
        self._get_actor_org_scope(principal, organization_id)
        sub = self._session.get(IndependentFieldReport, submission_id)
        if sub is None or str(organization_id) not in (
            sub.selected_organization_ids or []
        ):
            raise MemberNotFoundError("Submission not found for this organization.")

        sub.status = new_status.value
        sub.reviewed_by_user_id = principal.user_id
        sub.reviewed_at = _utcnow()
        sub.review_notes = review_notes
        self._session.flush()
        return self._serialize_submission(sub)

    # ------------------------------------------------------------------
    # Account Recovery Authorization (NGO-Assisted & Platform Admin)
    # ------------------------------------------------------------------

    def issue_recovery_authorization(
        self,
        *,
        principal: AuthenticatedPrincipal,
        target_user_id: UUID,
        organization_id: UUID | None,
        new_phone_hint: str | None,
        reason: str,
        expires_in_minutes: int = 30,
    ) -> dict[str, Any]:
        is_platform_admin = principal.has_role(RoleCode.PLATFORM_ADMIN)
        if not is_platform_admin:
            if organization_id is None:
                raise MemberForbiddenError(
                    "NGO administrators must specify organization_id to authorize volunteer recovery."
                )
            self._assert_can_review_member_gov_id(
                principal=principal,
                organization_id=organization_id,
                target_user_id=target_user_id,
            )

        target_user = self._session.get(UserAccount, target_user_id)
        if target_user is None:
            raise MemberNotFoundError("Target user account not found.")

        raw_token = f"UC-REC-{secrets.token_urlsafe(24)}"
        expires_at = _utcnow() + timedelta(minutes=expires_in_minutes)
        record = RecoveryAuthorization(
            user_id=target_user_id,
            authorized_by_user_id=principal.user_id,
            organization_id=organization_id,
            token_hash=_hash_secret(raw_token),
            new_phone_hint=new_phone_hint,
            reason=reason,
            expires_at=expires_at,
        )
        self._session.add(record)
        self._session.flush()

        if organization_id is not None:
            self._audit(
                organization_id=organization_id,
                target_user_id=target_user_id,
                actor_user_id=principal.user_id,
                action=MemberAuditAction.RECOVERY_AUTHORIZED,
                details={"authorization_id": str(record.id), "reason": reason},
            )
            self._session.flush()

        return {
            "authorization_id": record.id,
            "user_id": target_user_id,
            "recovery_token": raw_token,
            "expires_at": expires_at,
        }
