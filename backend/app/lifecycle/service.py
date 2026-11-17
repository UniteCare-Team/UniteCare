"""Application service orchestrating organization and branch lifecycle operations.

Coordinates:
- State machines and transition guards.
- Meaningful activity tracking and independent clocks.
- Inactivity engine and idempotent reminders.
- Standby initiation, extension review, and automatic resumption.
- Reverification and reactivation approval.
- Fail-closed branch closure evaluation and completion.
- Lifecycle audit history and event publication.
"""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from app.auth.contracts import SecurityAuditLogger
from app.lifecycle.contracts import (
    EntityLifecycleRecord,
    LifecycleEventPublisher,
    LifecycleRepository,
)
from app.lifecycle.domain.activity import (
    ActivityClock,
    ActivityEvent,
)
from app.lifecycle.domain.closure import (
    ClosureAssessment,
    ClosureReadinessEvaluator,
)
from app.lifecycle.domain.inactivity import (
    InactivityEvaluation,
    StandbyInterval,
    calculate_inactivity,
)
from app.lifecycle.domain.reactivation import (
    ReactivationRequest,
    create_reactivation_request,
)
from app.lifecycle.domain.standby import (
    StandbyRecord,
    create_standby,
)
from app.lifecycle.domain.state_machine import (
    BranchStateMachine,
    OrganizationStateMachine,
    TransitionContext,
)
from app.lifecycle.enums import (
    BranchLifecycleState,
    OrganizationLifecycleState,
    ReminderMilestone,
)
from app.lifecycle.events import (
    BRANCH_CLOSED,
    BRANCH_CLOSURE_REQUESTED,
    BRANCH_STANDBY_ENDED,
    BRANCH_STANDBY_STARTED,
    ORGANIZATION_BECAME_INACTIVE,
    ORGANIZATION_INACTIVITY_WARNING,
    ORGANIZATION_REACTIVATED,
    ORGANIZATION_REACTIVATION_REQUESTED,
    ORGANIZATION_STANDBY_ENDED,
    ORGANIZATION_STANDBY_STARTED,
    LifecycleEvent,
)
from app.lifecycle.exceptions import (
    InvalidLifecycleTransitionError,
    ReactivationNotAllowedError,
    UnauthorizedLifecycleActionError,
)


class LifecycleService:
    """Core domain service for lifecycle management."""

    def __init__(
        self,
        repository: LifecycleRepository,
        closure_evaluator: ClosureReadinessEvaluator | None = None,
        event_publisher: LifecycleEventPublisher | None = None,
        audit_logger: SecurityAuditLogger | None = None,
    ) -> None:
        self.repository = repository
        self.closure_evaluator = closure_evaluator or ClosureReadinessEvaluator()
        self.event_publisher = event_publisher
        self.audit_logger = audit_logger

    def _publish_and_audit(self, event: LifecycleEvent) -> None:
        """Record lifecycle event in audit history and broadcast via publisher."""
        self.repository.record_lifecycle_event(event)

        if self.audit_logger is not None:
            self.audit_logger.log_auth_event(
                event.event_name,
                user_id=event.actor_id,
                details=event.to_audit_dict(),
            )

        if self.event_publisher is not None:
            self.event_publisher.publish_lifecycle_event(event)

    # ==========================================================================
    # Initialization and Lifecycle Standing Retrieval
    # ==========================================================================

    def ensure_organization_initialized(
        self,
        org_id: UUID,
        initial_state: OrganizationLifecycleState = OrganizationLifecycleState.ACTIVE,
        created_at: datetime | None = None,
    ) -> EntityLifecycleRecord:
        """Ensure an organization entity is tracked in lifecycle repository."""
        rec = self.repository.get_lifecycle_record(org_id)
        if rec is not None:
            if created_at is not None:
                updated_rec = EntityLifecycleRecord(
                    entity_id=rec.entity_id,
                    is_branch=rec.is_branch,
                    organization_id=rec.organization_id,
                    current_state=initial_state.value,
                    last_meaningful_activity_at=created_at,
                    updated_at=created_at,
                    created_at=created_at,
                )
                self.repository.save_lifecycle_record(updated_rec)
                return updated_rec
            return rec

        ts = created_at or datetime.now(UTC)
        new_rec = EntityLifecycleRecord(
            entity_id=org_id,
            is_branch=False,
            organization_id=org_id,
            current_state=initial_state.value,
            last_meaningful_activity_at=ts,
            updated_at=ts,
            created_at=ts,
        )
        self.repository.save_lifecycle_record(new_rec)
        return new_rec

    def ensure_branch_initialized(
        self,
        branch_id: UUID,
        org_id: UUID,
        initial_state: BranchLifecycleState = BranchLifecycleState.ACTIVE,
        created_at: datetime | None = None,
    ) -> EntityLifecycleRecord:
        """Ensure a branch entity is tracked in lifecycle repository."""
        rec = self.repository.get_lifecycle_record(branch_id)
        if rec is not None:
            if created_at is not None:
                updated_rec = EntityLifecycleRecord(
                    entity_id=rec.entity_id,
                    is_branch=rec.is_branch,
                    organization_id=rec.organization_id,
                    current_state=initial_state.value,
                    last_meaningful_activity_at=created_at,
                    updated_at=created_at,
                    created_at=created_at,
                )
                self.repository.save_lifecycle_record(updated_rec)
                return updated_rec
            return rec

        ts = created_at or datetime.now(UTC)
        new_rec = EntityLifecycleRecord(
            entity_id=branch_id,
            is_branch=True,
            organization_id=org_id,
            current_state=initial_state.value,
            last_meaningful_activity_at=ts,
            updated_at=ts,
            created_at=ts,
        )
        self.repository.save_lifecycle_record(new_rec)
        return new_rec

    def get_lifecycle_record(self, entity_id: UUID) -> EntityLifecycleRecord | None:
        """Retrieve current lifecycle record."""
        return self.repository.get_lifecycle_record(entity_id)

    # ==========================================================================
    # Activity Tracking
    # ==========================================================================

    def record_activity(self, event: ActivityEvent) -> bool:
        """Record an activity event and update clock if qualifying and new."""
        # 1. Deduplication check
        if self.repository.is_event_processed(event.event_id):
            return False

        # 2. Persist event
        self.repository.record_activity_event(event)

        target_id = (
            event.branch_id if event.is_branch_activity else event.organization_id
        )
        rec = self.repository.get_lifecycle_record(target_id)
        if rec is None:
            # Initialize if not present
            if event.is_branch_activity and event.branch_id is not None:
                rec = self.ensure_branch_initialized(
                    event.branch_id, event.organization_id
                )
            else:
                rec = self.ensure_organization_initialized(event.organization_id)

        # 3. If qualifying, update clock
        if event.is_qualifying:
            clock = ActivityClock(
                entity_id=target_id,
                is_branch=event.is_branch_activity,
                last_meaningful_activity_at=rec.last_meaningful_activity_at,
            )
            updated = clock.process_event(event)
            if updated:
                updated_rec = EntityLifecycleRecord(
                    entity_id=rec.entity_id,
                    is_branch=rec.is_branch,
                    organization_id=rec.organization_id,
                    current_state=rec.current_state,
                    last_meaningful_activity_at=clock.last_meaningful_activity_at,
                    updated_at=event.occurred_at,
                    created_at=rec.created_at,
                )
                self.repository.save_lifecycle_record(updated_rec)
                return True

        return False

    # ==========================================================================
    # Inactivity Evaluation and Scheduled Processing
    # ==========================================================================

    def evaluate_inactivity(
        self,
        entity_id: UUID,
        as_of: datetime | None = None,
    ) -> InactivityEvaluation:
        """Calculate inactivity evaluation for an entity."""
        rec = self.repository.get_lifecycle_record(entity_id)
        if rec is None:
            raise ValueError(f"Entity '{entity_id}' not found in lifecycle system.")

        eval_time = as_of or datetime.now(UTC)
        standby_history = self.repository.get_standby_history(entity_id)
        intervals = [
            StandbyInterval(s.started_at, s.resumed_at)
            for s in standby_history
            if s.resumed_at is not None
        ]

        active_standby = self.repository.get_active_standby(entity_id)
        if active_standby is not None:
            intervals.append(StandbyInterval(active_standby.started_at, None))

        is_standby = active_standby is not None or rec.current_state == "standby"
        sent_milestones_strs = self.repository.get_sent_reminders(
            entity_id, rec.last_meaningful_activity_at
        )
        sent_milestones = {ReminderMilestone(s) for s in sent_milestones_strs}

        return calculate_inactivity(
            entity_id=entity_id,
            is_branch=rec.is_branch,
            last_meaningful_activity_at=rec.last_meaningful_activity_at,
            as_of=eval_time,
            standby_intervals=intervals,
            is_currently_on_standby=is_standby,
            already_sent_milestones=sent_milestones,
        )

    def process_inactivity_cycle(
        self,
        as_of: datetime | None = None,
    ) -> list[InactivityEvaluation]:
        """Periodic scheduler job: checks inactive transitions and reminder triggers."""
        eval_time = as_of or datetime.now(UTC)
        records = self.repository.list_all_lifecycle_records()
        evaluations: list[InactivityEvaluation] = []

        for rec in records:
            # Skip closed entities - no reminders or transitions for closed
            if rec.current_state == "closed":
                continue

            evaluation = self.evaluate_inactivity(rec.entity_id, as_of=eval_time)
            evaluations.append(evaluation)

            # Check if reminder due
            if evaluation.due_milestone is not None:
                claimed = self.repository.record_reminder_sent(
                    rec.entity_id,
                    rec.last_meaningful_activity_at,
                    evaluation.due_milestone.value,
                )
                if claimed is not False:
                    self._publish_and_audit(
                        LifecycleEvent(
                            event_name=ORGANIZATION_INACTIVITY_WARNING,
                            organization_id=rec.organization_id,
                            branch_id=rec.entity_id if rec.is_branch else None,
                            actor_id=None,
                            previous_state=rec.current_state,
                            new_state=rec.current_state,
                            reason=f"Inactivity reminder: {evaluation.due_milestone.value} ({evaluation.remaining_days} days remaining)",
                            details={
                                "milestone": evaluation.due_milestone.value,
                                "remaining_days": evaluation.remaining_days,
                                "effective_elapsed_days": evaluation.effective_elapsed_days,
                            },
                        )
                    )

            # Check if eligible for inactive transition
            if (
                evaluation.eligible_for_inactive_transition
                and rec.current_state == "active"
            ):
                # Validate transition through domain policy
                if rec.is_branch:
                    BranchStateMachine.validate_transition(
                        BranchLifecycleState.ACTIVE,
                        BranchLifecycleState.INACTIVE,
                        entity_id=str(rec.entity_id),
                    )
                else:
                    OrganizationStateMachine.validate_transition(
                        OrganizationLifecycleState.ACTIVE,
                        OrganizationLifecycleState.INACTIVE,
                        entity_id=str(rec.entity_id),
                    )

                # Update state to INACTIVE atomically when supported by repository
                if hasattr(self.repository, "claim_state_transition"):
                    claimed_transition = self.repository.claim_state_transition(
                        rec.entity_id,
                        expected_previous_state="active",
                        new_state="inactive",
                        updated_at=eval_time,
                    )
                else:
                    updated_rec = EntityLifecycleRecord(
                        entity_id=rec.entity_id,
                        is_branch=rec.is_branch,
                        organization_id=rec.organization_id,
                        current_state="inactive",
                        last_meaningful_activity_at=rec.last_meaningful_activity_at,
                        updated_at=eval_time,
                        created_at=rec.created_at,
                    )
                    self.repository.save_lifecycle_record(updated_rec)
                    claimed_transition = True

                if claimed_transition:
                    self._publish_and_audit(
                        LifecycleEvent(
                            event_name=ORGANIZATION_BECAME_INACTIVE,
                            organization_id=rec.organization_id,
                            branch_id=rec.entity_id if rec.is_branch else None,
                            actor_id=None,
                            previous_state=rec.current_state,
                            new_state="inactive",
                            reason=f"Deactivated due to {evaluation.effective_elapsed_days} days of inactivity.",
                        )
                    )

        return evaluations

    # ==========================================================================
    # Standby Operations
    # ==========================================================================

    def place_standby(
        self,
        entity_id: UUID,
        is_branch: bool,
        duration_days: int,
        reason: str,
        actor_id: UUID,
        started_at: datetime | None = None,
    ) -> StandbyRecord:
        """Place organization or branch into standby."""
        rec = self.repository.get_lifecycle_record(entity_id)
        if rec is None:
            raise ValueError(f"Entity '{entity_id}' not found.")

        current_st = (
            BranchLifecycleState(rec.current_state)
            if is_branch
            else OrganizationLifecycleState(rec.current_state)
        )

        # Validate transition to STANDBY
        if is_branch:
            BranchStateMachine.validate_transition(
                current_st,  # type: ignore[arg-type]
                BranchLifecycleState.STANDBY,
                context=TransitionContext(actor_id=str(actor_id), reason=reason),
                entity_id=str(entity_id),
            )
        else:
            OrganizationStateMachine.validate_transition(
                current_st,  # type: ignore[arg-type]
                OrganizationLifecycleState.STANDBY,
                context=TransitionContext(actor_id=str(actor_id), reason=reason),
                entity_id=str(entity_id),
            )

        start_time = started_at or datetime.now(UTC)
        standby = create_standby(
            entity_id=entity_id,
            is_branch=is_branch,
            requested_by=actor_id,
            duration_days=duration_days,
            reason=reason,
            started_at=start_time,
        )
        self.repository.save_standby(standby)

        # Update lifecycle state
        updated_rec = EntityLifecycleRecord(
            entity_id=rec.entity_id,
            is_branch=rec.is_branch,
            organization_id=rec.organization_id,
            current_state="standby",
            last_meaningful_activity_at=rec.last_meaningful_activity_at,
            updated_at=start_time,
            created_at=rec.created_at,
        )
        self.repository.save_lifecycle_record(updated_rec)

        evt_name = BRANCH_STANDBY_STARTED if is_branch else ORGANIZATION_STANDBY_STARTED
        self._publish_and_audit(
            LifecycleEvent(
                event_name=evt_name,
                organization_id=rec.organization_id,
                branch_id=rec.entity_id if is_branch else None,
                actor_id=actor_id,
                previous_state=rec.current_state,
                new_state="standby",
                reason=reason,
                details={
                    "duration_days": duration_days,
                    "expires_at": standby.expires_at.isoformat(),
                },
            )
        )

        return standby

    def resume_standby(
        self,
        entity_id: UUID,
        actor_id: UUID,
        reason: str = "Resumed by administrator",
        resumed_at: datetime | None = None,
    ) -> None:
        """Manually resume operations from standby."""
        rec = self.repository.get_lifecycle_record(entity_id)
        if rec is None:
            raise ValueError(f"Entity '{entity_id}' not found.")

        active_standby = self.repository.get_active_standby(entity_id)
        if active_standby is None:
            raise ValueError(f"No active standby record found for '{entity_id}'.")

        res_time = resumed_at or datetime.now(UTC)

        # Validate transition back to ACTIVE
        if rec.is_branch:
            BranchStateMachine.validate_transition(
                BranchLifecycleState.STANDBY,
                BranchLifecycleState.ACTIVE,
                context=TransitionContext(actor_id=str(actor_id), reason=reason),
                entity_id=str(entity_id),
            )
        else:
            OrganizationStateMachine.validate_transition(
                OrganizationLifecycleState.STANDBY,
                OrganizationLifecycleState.ACTIVE,
                context=TransitionContext(actor_id=str(actor_id), reason=reason),
                entity_id=str(entity_id),
            )

        active_standby.resume(res_time, reason=reason)
        self.repository.save_standby(active_standby)

        updated_rec = EntityLifecycleRecord(
            entity_id=rec.entity_id,
            is_branch=rec.is_branch,
            organization_id=rec.organization_id,
            current_state="active",
            last_meaningful_activity_at=rec.last_meaningful_activity_at,
            updated_at=res_time,
            created_at=rec.created_at,
        )
        self.repository.save_lifecycle_record(updated_rec)

        evt_name = BRANCH_STANDBY_ENDED if rec.is_branch else ORGANIZATION_STANDBY_ENDED
        self._publish_and_audit(
            LifecycleEvent(
                event_name=evt_name,
                organization_id=rec.organization_id,
                branch_id=rec.entity_id if rec.is_branch else None,
                actor_id=actor_id,
                previous_state="standby",
                new_state="active",
                reason=reason,
            )
        )

    def process_expired_standbys(self, as_of: datetime | None = None) -> int:
        """Scan active standbys and automatically resume expired ones."""
        eval_time = as_of or datetime.now(UTC)
        records = self.repository.list_all_lifecycle_records()
        resumed_count = 0

        for rec in records:
            if rec.current_state != "standby":
                continue

            active_standby = self.repository.get_active_standby(rec.entity_id)
            if active_standby is not None and active_standby.is_expired(eval_time):
                if hasattr(self.repository, "claim_state_transition"):
                    claimed_resume = self.repository.claim_state_transition(
                        rec.entity_id,
                        expected_previous_state="standby",
                        new_state="active",
                        updated_at=eval_time,
                    )
                else:
                    updated_rec = EntityLifecycleRecord(
                        entity_id=rec.entity_id,
                        is_branch=rec.is_branch,
                        organization_id=rec.organization_id,
                        current_state="active",
                        last_meaningful_activity_at=rec.last_meaningful_activity_at,
                        updated_at=eval_time,
                        created_at=rec.created_at,
                    )
                    self.repository.save_lifecycle_record(updated_rec)
                    claimed_resume = True

                if claimed_resume:
                    active_standby.auto_resume_if_expired(eval_time)
                    self.repository.save_standby(active_standby)

                    evt_name = (
                        BRANCH_STANDBY_ENDED
                        if rec.is_branch
                        else ORGANIZATION_STANDBY_ENDED
                    )
                    self._publish_and_audit(
                        LifecycleEvent(
                            event_name=evt_name,
                            organization_id=rec.organization_id,
                            branch_id=rec.entity_id if rec.is_branch else None,
                            actor_id=None,
                            previous_state="standby",
                            new_state="active",
                            reason="Automatic resumption: scheduled standby period expired.",
                        )
                    )
                    resumed_count += 1

        return resumed_count

    def request_standby_extension(
        self,
        entity_id: UUID,
        days: int,
        reason: str,
        actor_id: UUID,
    ) -> StandbyRecord:
        """Submit an extension request for an active standby."""
        active_standby = self.repository.get_active_standby(entity_id)
        if active_standby is None:
            raise ValueError(f"No active standby record found for '{entity_id}'.")

        active_standby.request_extension(days=days, reason=reason)
        self.repository.save_standby(active_standby)
        return active_standby

    def review_standby_extension(
        self,
        entity_id: UUID,
        approved: bool,
        reviewer_id: UUID,
        notes: str | None = None,
    ) -> StandbyRecord:
        """Platform Admin review of a standby extension request."""
        active_standby = self.repository.get_active_standby(entity_id)
        if active_standby is None:
            raise ValueError(f"No active standby record found for '{entity_id}'.")

        active_standby.review_extension(
            approved=approved,
            reviewer_id=reviewer_id,
            review_notes=notes,
        )
        self.repository.save_standby(active_standby)
        return active_standby

    # ==========================================================================
    # Reactivation Operations
    # ==========================================================================

    def submit_reactivation_request(
        self,
        entity_id: UUID,
        is_branch: bool,
        requested_by: UUID,
        updated_information: dict[str, Any],
        document_reference_ids: list[str] | None = None,
    ) -> ReactivationRequest:
        """Submit reactivation request for an INACTIVE entity."""
        rec = self.repository.get_lifecycle_record(entity_id)
        if rec is None:
            raise ValueError(f"Entity '{entity_id}' not found.")
        if rec.current_state != "inactive":
            raise ReactivationNotAllowedError(
                f"Only inactive entities can request reactivation. Current status: '{rec.current_state}'."
            )

        req = create_reactivation_request(
            entity_id=entity_id,
            is_branch=is_branch,
            requested_by=requested_by,
            updated_information=updated_information,
            document_reference_ids=document_reference_ids,
        )
        self.repository.save_reactivation_request(req)

        self._publish_and_audit(
            LifecycleEvent(
                event_name=ORGANIZATION_REACTIVATION_REQUESTED,
                organization_id=rec.organization_id,
                branch_id=rec.entity_id if is_branch else None,
                actor_id=requested_by,
                previous_state=rec.current_state,
                new_state=rec.current_state,
                reason="Reactivation requested with updated documentation.",
                details={"request_id": str(req.request_id)},
            )
        )
        return req

    def complete_reverification(
        self,
        request_id: UUID,
        notes: str = "Reverification completed successfully",
        reviewer_id: UUID | None = None,
    ) -> ReactivationRequest:
        """WP6-B completion callback marking reverification fulfilled."""
        req = self.repository.get_reactivation_request(request_id)
        if req is None:
            raise ValueError(f"Reactivation request '{request_id}' not found.")

        if reviewer_id is not None and req.requested_by == reviewer_id:
            raise UnauthorizedLifecycleActionError(
                actor_id=str(reviewer_id),
                action="complete_reverification",
                target_id=str(request_id),
            )

        if hasattr(self.repository, "complete_reverification_check"):
            self.repository.complete_reverification_check(
                req, reviewer_id=reviewer_id, notes=notes
            )

        req.complete_reverification(notes=notes)
        self.repository.save_reactivation_request(req)
        return req

    def review_reactivation(
        self,
        request_id: UUID,
        approved: bool,
        reviewer_id: UUID,
        reason: str,
    ) -> ReactivationRequest:
        """Platform Admin review decision on reactivation request."""
        req = self.repository.get_reactivation_request(request_id)
        if req is None:
            raise ValueError(f"Reactivation request '{request_id}' not found.")

        rec = self.repository.get_lifecycle_record(req.entity_id)
        if rec is None:
            raise ValueError(f"Target entity '{req.entity_id}' not found.")

        if req.requested_by == reviewer_id:
            raise UnauthorizedLifecycleActionError(
                actor_id=str(reviewer_id),
                action="review_reactivation",
                target_id=str(request_id),
            )

        now_time = datetime.now(UTC)

        if approved:
            if hasattr(
                self.repository, "verify_reverification_satisfied"
            ) and not self.repository.verify_reverification_satisfied(req):
                raise ReactivationNotAllowedError(
                    "Cannot approve reactivation before authoritative WP6-B reverification has been completed."
                )

            # Domain state machine transition validation
            if req.is_branch:
                BranchStateMachine.validate_transition(
                    BranchLifecycleState.INACTIVE,
                    BranchLifecycleState.ACTIVE,
                    context=TransitionContext(
                        actor_id=str(reviewer_id), is_approved=True, reason=reason
                    ),
                    entity_id=str(req.entity_id),
                )
            else:
                OrganizationStateMachine.validate_transition(
                    OrganizationLifecycleState.INACTIVE,
                    OrganizationLifecycleState.ACTIVE,
                    context=TransitionContext(
                        actor_id=str(reviewer_id), is_approved=True, reason=reason
                    ),
                    entity_id=str(req.entity_id),
                )

            req.approve(reviewer_id=reviewer_id, reason=reason, reviewed_at=now_time)
            self.repository.save_reactivation_request(req)

            # Advance clock and update standing to ACTIVE
            updated_rec = EntityLifecycleRecord(
                entity_id=rec.entity_id,
                is_branch=rec.is_branch,
                organization_id=rec.organization_id,
                current_state="active",
                last_meaningful_activity_at=now_time,
                updated_at=now_time,
                created_at=rec.created_at,
            )
            self.repository.save_lifecycle_record(updated_rec)

            self._publish_and_audit(
                LifecycleEvent(
                    event_name=ORGANIZATION_REACTIVATED,
                    organization_id=rec.organization_id,
                    branch_id=rec.entity_id if req.is_branch else None,
                    actor_id=reviewer_id,
                    previous_state="inactive",
                    new_state="active",
                    approval_reference=str(req.request_id),
                    reason=reason,
                )
            )
        else:
            req.reject(reviewer_id=reviewer_id, reason=reason, reviewed_at=now_time)
            self.repository.save_reactivation_request(req)

        return req

    # ==========================================================================
    # Branch Closure Operations
    # ==========================================================================

    def request_branch_closure(
        self,
        branch_id: UUID,
        actor_id: UUID,
        reason: str,
    ) -> EntityLifecycleRecord:
        """Place branch into CLOSURE_PENDING state."""
        rec = self.repository.get_lifecycle_record(branch_id)
        if rec is None or not rec.is_branch:
            raise ValueError(f"Branch '{branch_id}' not found.")

        current_st = BranchLifecycleState(rec.current_state)
        BranchStateMachine.validate_transition(
            current_st,
            BranchLifecycleState.CLOSURE_PENDING,
            context=TransitionContext(actor_id=str(actor_id), reason=reason),
            entity_id=str(branch_id),
        )

        now_time = datetime.now(UTC)
        updated_rec = EntityLifecycleRecord(
            entity_id=rec.entity_id,
            is_branch=True,
            organization_id=rec.organization_id,
            current_state="closure_pending",
            last_meaningful_activity_at=rec.last_meaningful_activity_at,
            updated_at=now_time,
            created_at=rec.created_at,
        )
        self.repository.save_lifecycle_record(updated_rec)

        self._publish_and_audit(
            LifecycleEvent(
                event_name=BRANCH_CLOSURE_REQUESTED,
                organization_id=rec.organization_id,
                branch_id=branch_id,
                actor_id=actor_id,
                previous_state=rec.current_state,
                new_state="closure_pending",
                reason=reason,
            )
        )

        return updated_rec

    def evaluate_branch_closure_readiness(self, branch_id: UUID) -> ClosureAssessment:
        """Evaluate fail-closed closure obligations for a branch."""
        assessment = self.closure_evaluator.evaluate_closure_readiness(
            entity_id=branch_id,
            is_branch=True,
        )
        self.repository.save_closure_assessment(assessment)
        return assessment

    def complete_branch_closure(
        self,
        branch_id: UUID,
        actor_id: UUID,
        reason: str = "Branch closure completed successfully",
    ) -> EntityLifecycleRecord:
        """Complete branch closure after readiness verification."""
        rec = self.repository.get_lifecycle_record(branch_id)
        if rec is None or not rec.is_branch:
            raise ValueError(f"Branch '{branch_id}' not found.")

        if rec.current_state != "closure_pending":
            raise InvalidLifecycleTransitionError(
                entity_type="Branch",
                current_state=rec.current_state,
                target_state="closed",
                reason="A branch must enter closure_pending before reaching closed.",
            )

        # Fail-closed check
        assessment = self.evaluate_branch_closure_readiness(branch_id)
        assessment.assert_ready_for_closure()

        BranchStateMachine.validate_transition(
            BranchLifecycleState.CLOSURE_PENDING,
            BranchLifecycleState.CLOSED,
            context=TransitionContext(
                actor_id=str(actor_id), is_closure_ready=True, reason=reason
            ),
            entity_id=str(branch_id),
        )

        now_time = datetime.now(UTC)
        updated_rec = EntityLifecycleRecord(
            entity_id=rec.entity_id,
            is_branch=True,
            organization_id=rec.organization_id,
            current_state="closed",
            last_meaningful_activity_at=rec.last_meaningful_activity_at,
            updated_at=now_time,
            created_at=rec.created_at,
        )
        self.repository.save_lifecycle_record(updated_rec)

        self._publish_and_audit(
            LifecycleEvent(
                event_name=BRANCH_CLOSED,
                organization_id=rec.organization_id,
                branch_id=branch_id,
                actor_id=actor_id,
                previous_state="closure_pending",
                new_state="closed",
                reason=reason,
            )
        )

        return updated_rec

    def cancel_branch_closure(
        self,
        branch_id: UUID,
        actor_id: UUID,
        reason: str = "Closure cancelled",
    ) -> EntityLifecycleRecord:
        """Cancel closure and return branch from closure_pending to active."""
        rec = self.repository.get_lifecycle_record(branch_id)
        if rec is None or not rec.is_branch:
            raise ValueError(f"Branch '{branch_id}' not found.")

        if rec.current_state != "closure_pending":
            raise InvalidLifecycleTransitionError(
                entity_type="Branch",
                current_state=rec.current_state,
                target_state="active",
                reason="Only branches in closure_pending can cancel closure.",
            )

        BranchStateMachine.validate_transition(
            BranchLifecycleState.CLOSURE_PENDING,
            BranchLifecycleState.ACTIVE,
            context=TransitionContext(actor_id=str(actor_id), reason=reason),
            entity_id=str(branch_id),
        )

        now_time = datetime.now(UTC)
        updated_rec = EntityLifecycleRecord(
            entity_id=rec.entity_id,
            is_branch=True,
            organization_id=rec.organization_id,
            current_state="active",
            last_meaningful_activity_at=rec.last_meaningful_activity_at,
            updated_at=now_time,
            created_at=rec.created_at,
        )
        self.repository.save_lifecycle_record(updated_rec)
        return updated_rec
