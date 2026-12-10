"""SQLAlchemy repository helpers for AssistanceDelivery, Evidence, Verification, Impact, and AuditLog."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.deliveries.enums import ACTIVE_ALLOCATED_DELIVERY_STATUSES, DeliveryStatus
from app.deliveries.models import (
    AssistanceDelivery,
    DeliveryAuditLog,
    DeliveryEvidence,
    NeedImpactRecord,
)


class DeliveryRepository:
    """Data-access layer with explicit row locking and eager provenance queries."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(
        self,
        delivery_id: UUID,
        *,
        for_update: bool = False,
        load_details: bool = True,
    ) -> AssistanceDelivery | None:
        stmt = select(AssistanceDelivery).where(AssistanceDelivery.id == delivery_id)
        if load_details:
            stmt = stmt.options(
                selectinload(AssistanceDelivery.evidence_items),
                selectinload(AssistanceDelivery.verifications),
            )
        if for_update:
            stmt = stmt.with_for_update()
        return self._session.execute(stmt).scalar_one_or_none()

    def get_evidence_by_id(
        self, delivery_id: UUID, evidence_id: UUID
    ) -> DeliveryEvidence | None:
        stmt = (
            select(DeliveryEvidence)
            .where(DeliveryEvidence.id == evidence_id)
            .where(DeliveryEvidence.delivery_id == delivery_id)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_deliveries_for_collaboration(
        self,
        collaboration_id: UUID,
        *,
        for_update: bool = False,
    ) -> list[AssistanceDelivery]:
        stmt = select(AssistanceDelivery).where(
            AssistanceDelivery.collaboration_id == collaboration_id
        )
        if for_update:
            stmt = stmt.with_for_update()
        return list(self._session.execute(stmt).scalars().all())

    def list_deliveries(
        self,
        *,
        organization_id: UUID | None = None,
        branch_ids: frozenset[UUID] | None = None,
        need_id: UUID | None = None,
        collaboration_id: UUID | None = None,
        volunteer_assignment_id: UUID | None = None,
        status_filter: DeliveryStatus | None = None,
        assigned_volunteer_user_id: UUID | None = None,
    ) -> list[AssistanceDelivery]:
        stmt = select(AssistanceDelivery).options(
            selectinload(AssistanceDelivery.evidence_items)
        )
        if organization_id is not None:
            stmt = stmt.where(AssistanceDelivery.organization_id == organization_id)
        if branch_ids is not None:
            stmt = stmt.where(AssistanceDelivery.branch_id.in_(branch_ids))
        if need_id is not None:
            stmt = stmt.where(AssistanceDelivery.need_id == need_id)
        if collaboration_id is not None:
            stmt = stmt.where(AssistanceDelivery.collaboration_id == collaboration_id)
        if volunteer_assignment_id is not None:
            stmt = stmt.where(
                AssistanceDelivery.volunteer_assignment_id == volunteer_assignment_id
            )
        if status_filter is not None:
            stmt = stmt.where(AssistanceDelivery.status == status_filter.value)
        if assigned_volunteer_user_id is not None:
            from app.members.models import VolunteerAssignment

            stmt = stmt.join(
                VolunteerAssignment,
                AssistanceDelivery.volunteer_assignment_id == VolunteerAssignment.id,
            ).where(VolunteerAssignment.assigned_user_id == assigned_volunteer_user_id)
        stmt = stmt.order_by(AssistanceDelivery.created_at.desc())
        return list(self._session.execute(stmt).scalars().all())

    def list_audit_logs(self, delivery_id: UUID) -> list[DeliveryAuditLog]:
        stmt = (
            select(DeliveryAuditLog)
            .where(DeliveryAuditLog.delivery_id == delivery_id)
            .order_by(DeliveryAuditLog.created_at.desc())
        )
        return list(self._session.execute(stmt).scalars().all())

    def list_impact_records_for_delivery(
        self, delivery_id: UUID
    ) -> list[NeedImpactRecord]:
        stmt = (
            select(NeedImpactRecord)
            .where(NeedImpactRecord.delivery_id == delivery_id)
            .order_by(NeedImpactRecord.created_at.desc())
        )
        return list(self._session.execute(stmt).scalars().all())

    def get_active_impact_record_for_delivery(
        self, delivery_id: UUID
    ) -> NeedImpactRecord | None:
        stmt = (
            select(NeedImpactRecord)
            .where(NeedImpactRecord.delivery_id == delivery_id)
            .where(NeedImpactRecord.is_reversed.is_(False))
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_active_impact_records(
        self,
        *,
        organization_id: UUID | None = None,
        branch_ids: frozenset[UUID] | None = None,
        branch_id: UUID | None = None,
        need_id: UUID | None = None,
        collaboration_id: UUID | None = None,
        category: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> list[NeedImpactRecord]:
        stmt = select(NeedImpactRecord).where(NeedImpactRecord.is_reversed.is_(False))
        if organization_id is not None:
            stmt = stmt.where(NeedImpactRecord.organization_id == organization_id)
        if branch_ids is not None:
            stmt = stmt.where(NeedImpactRecord.branch_id.in_(branch_ids))
        if branch_id is not None:
            stmt = stmt.where(NeedImpactRecord.branch_id == branch_id)
        if need_id is not None:
            stmt = stmt.where(NeedImpactRecord.need_id == need_id)
        if collaboration_id is not None:
            stmt = stmt.where(NeedImpactRecord.collaboration_id == collaboration_id)
        if category is not None:
            stmt = stmt.where(NeedImpactRecord.category == category)
        if date_from is not None:
            stmt = stmt.where(NeedImpactRecord.delivered_at >= date_from)
        if date_to is not None:
            stmt = stmt.where(NeedImpactRecord.delivered_at <= date_to)
        stmt = stmt.order_by(NeedImpactRecord.verified_at.desc())
        return list(self._session.execute(stmt).scalars().all())

    def sum_allocated_quantity_for_resource(
        self,
        collaboration_id: UUID,
        *,
        resource_name: str,
        unit: str,
        exclude_delivery_id: UUID | None = None,
    ) -> float:
        target_name = resource_name.strip().lower()
        target_unit = unit.strip().lower()
        active_values = {s.value for s in ACTIVE_ALLOCATED_DELIVERY_STATUSES}
        deliveries = self.list_deliveries_for_collaboration(collaboration_id)
        total = 0.0
        for d in deliveries:
            if exclude_delivery_id is not None and d.id == exclude_delivery_id:
                continue
            if d.status not in active_values:
                continue
            if (
                d.resource_name.strip().lower() != target_name
                or d.unit.strip().lower() != target_unit
            ):
                continue
            if d.status in (
                DeliveryStatus.VERIFIED.value,
                DeliveryStatus.PARTIALLY_DELIVERED.value,
            ):
                total += float(d.verified_delivered_quantity or 0.0)
            else:
                total += float(d.expected_quantity or 0.0)
        return total

    def add(self, instance: object) -> None:
        self._session.add(instance)
