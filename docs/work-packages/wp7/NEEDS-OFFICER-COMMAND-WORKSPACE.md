# WP7 Upgrade — Needs Officer Operational Command Workspace (Food & Medical MVP)

## Overview

The Needs Officer Workspace (`/officer/overview` and `/officer/submissions/[id]`) has been upgraded into a responsive **three-pane verification & triage command workspace** tailored for UniteCare's two initial MVP domains:

1. **Food & Nutrition** (`food_and_nutrition`)
2. **Healthcare & Medical Assistance** (`healthcare`)

All enhancements reuse UniteCare's existing RBAC (`NeedsOfficerAuthorizationResolver`), NGO/branch tenant isolation, `FieldSubmission`, `CommunityNeed` (`ngo_internal`), `NeedCollaboration`, `NgoNeedApprovalPolicy`, private attachment storage, and `NeedsOfficerAuditLog`.

## Key Architecture & Workflow Guarantees

### 1. Three-Pane Responsive Workspace (`NeedsCommandWorkspace`)
- **Persistent Top Summary Strip & Domain Pills**: Real backend counts (`total_open_queue`, `food_nutrition_count`, `healthcare_medical_count`, `duplicate_review_pending_count`, `work_order_ready_count`) filter the queue on click.
- **Left Pane (`NeedsTriageQueuePane`)**: Search, Food/Medical domain quick filters, urgency, status, verification state, duplicate review state, pagination, and operational `triage_priority` ordering (combines human urgency, actionability, clinical escalation, affected scale, and wait duration—never relying purely on submission time and never elevating all medical cases to `Critical`).
- **Center Pane (`NeedInvestigationWorkspace`)**:
  - **Non-linear 4-stage Workflow Stepper (`WorkflowStepper`)**: `1. Incoming & Triage`, `2. Duplicate Review`, `3. Verification`, `4. Work Order`, allowing return for clarification (`request-clarification`).
  - **Overview Tab**: Report details, anonymized alias (`beneficiary_alias`), clarification history, and **AI Suggested — Requires Human Review** panel (rendered strictly when `ai_extraction_result` exists, with human Accept/Edit/Reject tracking).
  - **Evidence Tab**: Private on-demand attachment viewer restricting inline display to verified images and PDFs (`Content-Security-Policy: sandbox; default-src 'none'`, `X-Content-Type-Options: nosniff`). Supporting EXIF/GPS metadata is shown only when present as non-conclusive context.
  - **Contact Log Tab**: Persisted `submission_verification_logs` (`POST /api/v1/needs-officer/submissions/{id}/contact-logs`) and private NGO-internal beneficiary contact fields.
  - **Duplicate Review Tab**: Matches intra-NGO candidate reports (`duplicate_candidates`) with non-destructive merge (`POST /actions/duplicate-review`) preserving original records, submitter attribution, and human-reconciled affected scale without double-counting.
  - **Domain Verification Tab**: Separates **Administrative Verification**, **Field Evidence Verification**, **Contact Confirmation**, and Healthcare **Request Clinical Review** escalation (`POST /clinical-review`) without treating officers as clinicians.
  - **Audit Timeline Tab**: Immutable chronological trail from `needs_officer_audit_logs`.
- **Right Pane (`WorkOrderPane`)**: Locked in both UI and backend (`HTTP 409 Conflict`) until required duplicate, administrative, evidence, contact, and (when applicable) clinical checks pass. Approving (`POST /actions/approve-work-order`) creates/updates an internal `CommunityNeed`, evaluates `NgoNeedApprovalPolicy`, and hands off approved work orders into `My Active Needs` (`NeedCollaboration`) while keeping physical inventory reservation and dispatch separate.

## Database Migration

- Forward-only Alembic migration: `0015_needs_officer_workspace_upgrade` (revises `0014_volunteer_onboarding_applications`).
- Adds operational domain, verification, duplicate review, clinical review, private contact, and JSON domain verification columns to `field_submissions`, `work_order_data` to `community_needs`, and creates `submission_verification_logs`.
