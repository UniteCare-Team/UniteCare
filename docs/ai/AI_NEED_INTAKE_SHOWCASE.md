# UniteCare — AI-Assisted NGO Need Intake Showcase Guide

## 1. Provider Selection & Zero-Billing Configuration

- **Primary Model:** `gemini-3.5-flash-lite` via Google Gemini Developer API (`GeminiProviderAdapter`, using `thinkingLevel=MINIMAL` and structured JSON; `gemini-2.5-flash-lite` kept for backward compatibility)
  - Free-tier condition: API key must come from a Google AI Studio project with **no Cloud Billing account linked** (Google enforces hard rate/quota limits with HTTP 429 rather than billing overages).
- **Fallback Model:** `@cf/meta/llama-3.1-8b-instruct-fast` via Cloudflare Workers AI (`CloudflareWorkersAIAdapter`)
  - Free-tier condition: Must run on a **Cloudflare Workers Free** account (hard stop at 10,000 Neurons/day with $0 billing).
- **Safety Defaults:** `AI_ENABLED=false` and `AI_NEED_INTAKE_EXTRACTION_ENABLED=false` in source code. Mock providers are rejected in `staging` and `production`.

### Exact Controlled Staging Environment Variables (Render Free Service: `unitecare-backend`)

Configure these server-side environment variables in Render Dashboard (`unitecare-backend` -> Environment) without exposing any keys to frontend/mobile clients:

- **Master & Task Showcase Switches (enables ONLY Need Intake AI; leaves summarization, OCR, matching, etc. OFF):**
  - `UNITECARE_AI_ENABLED=true`
  - `UNITECARE_AI_NEED_INTAKE_EXTRACTION_ENABLED=true`
  - `UNITECARE_AI_ALLOW_PAID_MODELS=false`
  - `UNITECARE_AI_ALLOW_BILLING_UPGRADE=false`
  - `UNITECARE_AI_ALLOW_AUTOMATIC_CREDIT_PURCHASE=false`
  - `UNITECARE_AI_ALLOW_MOCK_PROVIDER=false`
- **Primary Zero-Billing Provider (Google AI Studio — no Cloud Billing linked):**
  - `GEMINI_ENABLED=true`
  - `GEMINI_DEFAULT_MODEL=gemini-3.5-flash-lite`
  - `GEMINI_API_KEY=<google-ai-studio-free-project-secret>`
  - `UNITECARE_AI_GEMINI_DAILY_REQUEST_LIMIT=100`
- **Optional Free Fallback Provider (Cloudflare Workers Free plan only):**
  - `CLOUDFLARE_ENABLED=true`
  - `CLOUDFLARE_DEFAULT_MODEL=@cf/meta/llama-3.1-8b-instruct-fast`
  - `CLOUDFLARE_ACCOUNT_ID=<cloudflare-account-id>`
  - `CLOUDFLARE_AI_API_TOKEN=<workers-ai-token>`

---

## 2. Presentation Demonstration Walkthrough

1. Sign in to NGO Portal (`https://...workers.dev/login`) as an authorized Needs Officer.
2. Open **AI Need Intake** from the Needs Officer sidebar (`AI Need Intake`), Officer Overview (`AI-Assisted Need Intake`), or `/officer/drafts/new?intake=ai`.
3. Paste the complete synthetic requirement:
   > `Our community centre in Kolkata needs 200 food packets for families affected by flooding. We need delivery within two days. Please arrange assistance.`
4. Click **Extract with AI** and observe the loading state followed by structured extraction (`Flood Relief Food Packets — Kolkata Community Centre`, category `food_and_nutrition`, urgency `high`, resource `200 Food Packets`, city `Kolkata`, requested deadline `within two days`) via `gemini` / `gemini-3.5-flash-lite`.
5. Inspect the **Missing Information** and **Ambiguities** panels confirming that AI flagged missing fields (exact street address/locality, state/province, PIN code, NGO contact details, exact calendar target date, exact family count) instead of inventing them.
6. Test incomplete/ambiguous edge case: clear and submit `"Need urgent help near the river bank soon."` to demonstrate AI leaves city/resources empty and lists every missing detail explicitly.
7. Return to the Kolkata flood extraction, observe the amber **`Suggested — Review Required`** badges on populated fields, edit the title or complete missing fields (Street Address, `West Bengal`, NGO Contact Details) to see badges transition to **`Edited by Officer`**.
8. Click **Save Draft** to persist the `draft` in PostgreSQL (never auto-published).
9. Click **Submit for Approval**, review the comparison/checklist modal, check the mandatory confirmation box, and click **Confirm & Submit for Approval**.
10. Inspect the resulting record in `/officer/approvals/<id>` showing `pending_approval` status, `AI Provenance`, human-edited fields, and full `Audit Trail` (`draft.created`, `draft.updated`, `need.submitted_for_approval`).
