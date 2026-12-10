"""AI-assisted document, image, and survey-notes intake for UniteCare volunteers.

Design & Safety Guarantees:
- Runs strictly on the backend (AI API keys are NEVER exposed to Android or web clients).
- Zero-cost baseline: deterministic text/PDF extraction and structured field mapping
  work completely offline/locally without any paid API.
- Optional free-tier Gemini Vision extraction when `UNITECARE_AI_PROVIDER=gemini` and
  `GEMINI_API_KEY` is configured, with graceful fallback on errors or rate limits.
- Strict non-hallucination policy: never invents beneficiary counts, family counts,
  contact details, urgency, locations, or medical/food requirements. Uncertain or
  missing fields are left blank and explicitly listed in `uncertain_fields` / `missing_fields`.
- Preserves provenance between original extracted text, AI-suggested values, and
  human-verified final submission.
"""

from __future__ import annotations

import base64
import hashlib
import logging
import re
import shutil
import subprocess
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from app.ai.dependencies import resolve_ai_gateway
from app.ai.enums import AIProviderId, DataClassification, Modality, TaskIdentifier
from app.ai.providers.gemini import DEPRECATED_GEMINI_MODELS
from app.ai.schemas import AIRequest, MultimodalAttachment
from app.core.config import Settings, get_settings
from app.needs.enums import NeedCategory, NeedUrgency

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from app.ai.gateway import UnifiedAIGateway

logger = logging.getLogger(__name__)

_PIN_RE = re.compile(r"\b(?:pin(?:\s*code)?\s*[:\-]?\s*)?([1-9]\d{5})\b", re.IGNORECASE)
_WARD_RE = re.compile(
    r"\b(?:ward(?:\s*no\.?)?|gp|gram\s+panchayat)\s*[:\-]?\s*([A-Za-z0-9\-\s]{1,40})",
    re.IGNORECASE,
)
_LANDMARK_RE = re.compile(
    r"\b(?:landmark|near|opp\.?|opposite|beside|behind)\s*[:\-]?\s*([^\n.;,]{3,80})",
    re.IGNORECASE,
)
_LOCALITY_RE = re.compile(
    r"\b(?:locality|area|village|para|mohalla|colony|nagar)\s*[:\-]?\s*([^\n.;,]{2,80})",
    re.IGNORECASE,
)
_CITY_RE = re.compile(r"\b(?:city|town)\s*[:\-]?\s*([A-Za-z\s]{2,50})", re.IGNORECASE)
_DISTRICT_RE = re.compile(
    r"\b(?:district|dist\.?)\s*[:\-]?\s*([A-Za-z\s]{2,50})", re.IGNORECASE
)
_STATE_RE = re.compile(
    r"\b(?:state|province)\s*[:\-]?\s*([A-Za-z\s]{2,50})", re.IGNORECASE
)
_PHONE_RE = re.compile(r"(?:\+91[\s-]?)?\b([6-9]\d{9})\b")
_EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
_CONTACT_NAME_RE = re.compile(
    r"\b(?:contact(?:\s+person|\s+name)?|coordinator|point\s+of\s+contact)\s*[:\-]\s*([A-Za-z.\s]{2,60})",
    re.IGNORECASE,
)
_FAMILIES_RE = re.compile(
    r"\b(\d{1,5})\s*(?:families|households|family)\b", re.IGNORECASE
)
_PEOPLE_RE = re.compile(
    r"\b(\d{1,6})\s*(?:people|persons|individuals|beneficiaries|patients|residents|children|elders)\b",
    re.IGNORECASE,
)

_CATEGORY_KEYWORDS: list[tuple[NeedCategory, tuple[str, ...]]] = [
    (
        NeedCategory.HEALTHCARE,
        (
            "medicine",
            "medical",
            "insulin",
            "clinic",
            "hospital",
            "doctor",
            "fever",
            "diabetic",
            "oxygen",
            "prescription",
            "pharmacy",
            "ambulance",
            "health",
        ),
    ),
    (
        NeedCategory.FOOD_AND_NUTRITION,
        (
            "food",
            "ration",
            "rice",
            "dal",
            "nutrition",
            "meal",
            "hungry",
            "groceries",
            "milk",
            "formula",
            "atta",
            "khichdi",
        ),
    ),
    (
        NeedCategory.DISASTER_RELIEF,
        (
            "flood",
            "cyclone",
            "storm",
            "fire",
            "relief",
            "tarpaulin",
            "evacuated",
            "waterlogged",
            "disaster",
        ),
    ),
    (
        NeedCategory.HOUSING_AND_SHELTER,
        ("shelter", "roof", "tent", "homeless", "house", "housing", "blanket"),
    ),
    (
        NeedCategory.EDUCATION,
        ("school", "books", "uniform", "tuition", "notebooks", "students", "education"),
    ),
    (
        NeedCategory.CHILD_WELFARE,
        ("orphan", "child", "children", "anganwadi", "infant"),
    ),
    (
        NeedCategory.ENVIRONMENT,
        ("water", "sanitation", "drainage", "tubewell", "toilet", "drinking water"),
    ),
]

_URGENCY_KEYWORDS: list[tuple[NeedUrgency, tuple[str, ...]]] = [
    (
        NeedUrgency.CRITICAL,
        ("critical", "life-threatening", "emergency", "immediate", "today", "severe"),
    ),
    (NeedUrgency.HIGH, ("urgent", "urgently", "high priority", "asap", "within 24")),
    (NeedUrgency.MEDIUM, ("medium", "this week", "moderate", "soon")),
    (NeedUrgency.LOW, ("low priority", "routine", "non-urgent", "planned")),
]


def _extract_text_from_pdf_bytes(raw: bytes) -> str:
    """Lightweight zero-dependency PDF text stream extractor for text-based PDFs."""
    try:
        decoded = raw.decode("latin-1", errors="ignore")
        # Extract literal strings inside PDF text blocks (...) Tj / TJ
        parts = re.findall(r"\(([^()]{2,300})\)\s*Tj", decoded)
        cleaned = " ".join(
            p.replace("\\n", " ")
            .replace("\\r", " ")
            .replace("\\(", "(")
            .replace("\\)", ")")
            for p in parts
        )
        return re.sub(r"\s+", " ", cleaned).strip()
    except UnicodeDecodeError, ValueError, TypeError:
        return ""


def _try_local_tesseract_ocr(raw: bytes, file_name: str) -> str | None:
    """Use local open-source Tesseract OCR if installed on the server (zero-cost)."""
    tesseract_bin = shutil.which("tesseract")
    if not tesseract_bin:
        return None
    suffix = Path(file_name or "upload.png").suffix or ".png"
    try:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=True) as tmp:
            tmp.write(raw)
            tmp.flush()
            proc = subprocess.run(
                [tesseract_bin, tmp.name, "stdout", "-l", "eng"],
                capture_output=True,
                text=True,
                timeout=12,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return proc.stdout.strip()
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning("Local tesseract OCR failed cleanly: %s", exc)
    return None


_DEPRECATED_VISION_MODELS: frozenset[str] = frozenset(
    {
        "gemini-2.5-flash",
        "gemini-2.0-flash",
        "gemini-1.5-flash",
        "gemini-1.5-pro",
        "gemini-pro-vision",
    }
)

_RESTRICTED_IDENTITY_FILENAME_RE = re.compile(
    r"(?:aadhaar|aadhar|passport|pan[_\-\s]?card|voter[_\-\s]?id|gov[_\-\s]?id|kyc|driving[_\-\s]?licen[cs]e|identity[_\-\s]?doc|ssn)",
    re.IGNORECASE,
)


def _infer_intake_classification(
    file_name: str | None,
    explicit_classification: DataClassification | None,
) -> DataClassification:
    if explicit_classification is not None:
        return explicit_classification
    if file_name and _RESTRICTED_IDENTITY_FILENAME_RE.search(file_name):
        return DataClassification.RESTRICTED_IDENTITY
    return DataClassification.MINIMIZED_NON_PII


def _try_gemini_vision_ocr(
    raw: bytes,
    mime_type: str,
    settings: Settings,
    *,
    file_name: str | None = None,
    user_ai_assist_enabled: bool | None = None,
    data_classification: DataClassification | None = None,
    db: Session | None = None,
    gateway: UnifiedAIGateway | None = None,
) -> tuple[str | None, dict[str, Any] | None]:
    """Route optional external Vision OCR strictly through the Unified AI Gateway."""
    if (
        not settings.ai_enabled
        or not settings.ai_image_document_ocr_enabled
        or user_ai_assist_enabled is False
    ):
        return None, None

    configured_model = (settings.ai_model or "").strip()
    if configured_model and (
        configured_model.lower() in _DEPRECATED_VISION_MODELS
        or configured_model.lower() in DEPRECATED_GEMINI_MODELS
    ):
        logger.warning(
            "Configured AI vision model '%s' is retired; skipping external Vision OCR.",
            configured_model,
        )
        return None, None

    classification = _infer_intake_classification(file_name, data_classification)
    modality = (
        Modality.DOCUMENT_PDF if mime_type == "application/pdf" else Modality.IMAGE
    )
    b64 = base64.b64encode(raw).decode("ascii")
    sha_prefix = hashlib.sha256(raw).hexdigest()[:16]

    gw = resolve_ai_gateway(settings=settings, db=db, gateway=gateway)
    response = gw.execute(
        AIRequest(
            task_id=TaskIdentifier.IMAGE_DOCUMENT_OCR.value,
            payload={
                "instruction": (
                    "Transcribe all readable text from this field survey document "
                    "or handwritten note accurately. Do not invent or guess missing "
                    "numbers, names, or locations. Return plain text only."
                ),
                "language_hint": "en",
            },
            attachments=[
                MultimodalAttachment(
                    modality=modality,
                    mime_type=mime_type,
                    size_bytes=max(1, len(raw)),
                    content_base64=b64,
                    sha256_prefix=sha_prefix,
                )
            ],
            data_classification=classification,
            user_ai_assist_enabled=user_ai_assist_enabled,
            preferred_model=configured_model or None,
        )
    )
    if not response.success or not response.structured_output:
        if response.error_category:
            logger.info(
                "External AI Vision OCR skipped or unavailable via gateway: category=%s",
                response.error_category.value,
            )
        return None, response.provenance

    transcribed = str(response.structured_output.get("transcribed_text") or "").strip()
    if not transcribed:
        return None, response.provenance
    return transcribed, response.provenance


def extract_intake_fields(
    *,
    raw_text: str | None = None,
    file_name: str | None = None,
    mime_type: str | None = None,
    file_content_base64: str | None = None,
    settings: Settings | None = None,
    user_ai_assist_enabled: bool | None = None,
    data_classification: DataClassification | None = None,
    db: Session | None = None,
    gateway: UnifiedAIGateway | None = None,
) -> dict[str, Any]:
    """Extract structured volunteer form fields from notes, documents, or images.

    Intended flow:
    1. Deterministic text & PDF text-stream extraction runs first.
    2. Local Tesseract OCR runs before external AI for images when available.
    3. External AI OCR runs ONLY via UnifiedAIGateway when enabled, user preference
       permits it, privacy classification allows it, and quota/cooldown allow it.
    4. Never invents facts not present in source text; human confirmation is required.
    """
    cfg = settings or get_settings()
    extracted_parts: list[str] = []
    extraction_mode = "deterministic_text_parser"
    warnings: list[str] = []
    gateway_provenance: dict[str, Any] | None = None

    if raw_text and raw_text.strip():
        extracted_parts.append(raw_text.strip())

    if file_content_base64:
        try:
            raw_bytes = base64.b64decode(file_content_base64, validate=True)
        except Exception as exc:
            raise ValueError(
                "Invalid base64 file content for intake extraction."
            ) from exc

        mime = (mime_type or "").lower().split(";")[0].strip()
        if mime == "text/plain" or (file_name or "").lower().endswith(".txt"):
            extracted_parts.append(raw_bytes.decode("utf-8", errors="ignore").strip())
        elif mime == "application/pdf" or (file_name or "").lower().endswith(".pdf"):
            pdf_text = _extract_text_from_pdf_bytes(raw_bytes)
            if pdf_text:
                extracted_parts.append(pdf_text)
                extraction_mode = "pdf_text_extractor"
            else:
                ai_text, gw_prov = _try_gemini_vision_ocr(
                    raw_bytes,
                    "application/pdf",
                    cfg,
                    file_name=file_name,
                    user_ai_assist_enabled=user_ai_assist_enabled,
                    data_classification=data_classification,
                    db=db,
                    gateway=gateway,
                )
                gateway_provenance = gw_prov
                if ai_text:
                    extracted_parts.append(ai_text)
                    prov_id = (gw_prov or {}).get("provider_id")
                    extraction_mode = (
                        "gemini_vision_ocr"
                        if prov_id == AIProviderId.GEMINI.value
                        else f"ai_gateway_{prov_id or 'external'}_ocr"
                    )
                else:
                    warnings.append(
                        "Scanned/image PDF could not be OCR-read automatically; file is preserved as evidence. Please enter or paste details manually."
                    )
        elif mime.startswith("image/"):
            # Local OCR runs first (zero-cost, stays on backend)
            local_ocr = _try_local_tesseract_ocr(raw_bytes, file_name or "scan.png")
            if local_ocr:
                extracted_parts.append(local_ocr)
                extraction_mode = "local_tesseract_ocr"
            else:
                ai_text, gw_prov = _try_gemini_vision_ocr(
                    raw_bytes,
                    mime,
                    cfg,
                    file_name=file_name,
                    user_ai_assist_enabled=user_ai_assist_enabled,
                    data_classification=data_classification,
                    db=db,
                    gateway=gateway,
                )
                gateway_provenance = gw_prov
                if ai_text:
                    extracted_parts.append(ai_text)
                    prov_id = (gw_prov or {}).get("provider_id")
                    extraction_mode = (
                        "gemini_vision_ocr"
                        if prov_id == AIProviderId.GEMINI.value
                        else f"ai_gateway_{prov_id or 'external'}_ocr"
                    )
                else:
                    warnings.append(
                        "Image attached as evidence, but automatic OCR is not configured on this server. Please review and fill form fields manually."
                    )

    combined_text = "\n".join(p for p in extracted_parts if p).strip()
    lower_text = combined_text.lower()

    suggested: dict[str, Any] = {
        "title": None,
        "description": None,
        "locality": None,
        "pin_code": None,
        "ward_or_gp": None,
        "landmark": None,
        "address_line": None,
        "city": None,
        "district": None,
        "state_province": None,
        "urgency": None,
        "category": None,
        "beneficiary_contact_name": None,
        "beneficiary_contact_phone": None,
        "beneficiary_contact_email": None,
        "additional_feedback": None,
        "affected_people_count": None,
        "affected_families_count": None,
        "beneficiary_family_info": None,
    }
    confidence: dict[str, str] = {}
    uncertain_fields: list[str] = []

    if combined_text:
        lines = [ln.strip() for ln in combined_text.splitlines() if ln.strip()]
        if lines:
            first_line = re.sub(
                r"^(?:title|subject|issue)\s*[:\-]\s*",
                "",
                lines[0],
                flags=re.IGNORECASE,
            ).strip()
            if len(first_line) >= 3:
                suggested["title"] = first_line[:200]
                confidence["title"] = "medium"
                uncertain_fields.append("title")
        if len(combined_text) >= 10:
            suggested["description"] = combined_text[:4000]
            confidence["description"] = "medium"

        # Structured Location extraction (strictly from source text only)
        if m := _PIN_RE.search(combined_text):
            suggested["pin_code"] = m.group(1)
            confidence["pin_code"] = "high"
        if m := _WARD_RE.search(combined_text):
            suggested["ward_or_gp"] = m.group(1).strip(" ,.;:")[:120]
            confidence["ward_or_gp"] = "medium"
        if m := _LANDMARK_RE.search(combined_text):
            suggested["landmark"] = m.group(1).strip(" ,.;:")[:255]
            confidence["landmark"] = "medium"
        if m := _LOCALITY_RE.search(combined_text):
            suggested["locality"] = m.group(1).strip(" ,.;:")[:150]
            confidence["locality"] = "medium"
        if m := _CITY_RE.search(combined_text):
            suggested["city"] = m.group(1).strip(" ,.;:")[:100]
            confidence["city"] = "medium"
        if m := _DISTRICT_RE.search(combined_text):
            suggested["district"] = m.group(1).strip(" ,.;:")[:100]
            confidence["district"] = "medium"
        if m := _STATE_RE.search(combined_text):
            suggested["state_province"] = m.group(1).strip(" ,.;:")[:100]
            confidence["state_province"] = "medium"

        # Category (only when domain keywords clearly appear)
        cat_hits: list[tuple[int, NeedCategory]] = []
        for cat, kws in _CATEGORY_KEYWORDS:
            score = sum(1 for kw in kws if kw in lower_text)
            if score > 0:
                cat_hits.append((score, cat))
        if cat_hits:
            cat_hits.sort(key=lambda x: x[0], reverse=True)
            suggested["category"] = cat_hits[0][1].value
            confidence["category"] = "high" if cat_hits[0][0] >= 2 else "medium"
            if len(cat_hits) > 1 and cat_hits[0][0] == cat_hits[1][0]:
                uncertain_fields.append("category")
                warnings.append(
                    "Multiple need domains detected in notes; please confirm the primary category."
                )

        # Urgency (only when explicitly mentioned — never guessed!)
        for urg, kws in _URGENCY_KEYWORDS:
            if any(kw in lower_text for kw in kws):
                suggested["urgency"] = urg.value
                confidence["urgency"] = "medium"
                uncertain_fields.append("urgency")
                break

        # Contact Details (strictly extracted if present; marked private)
        if m := _CONTACT_NAME_RE.search(combined_text):
            suggested["beneficiary_contact_name"] = m.group(1).strip(" ,.;:")[:255]
            confidence["beneficiary_contact_name"] = "medium"
            uncertain_fields.append("beneficiary_contact_name")
        if m := _PHONE_RE.search(combined_text):
            suggested["beneficiary_contact_phone"] = m.group(1)
            confidence["beneficiary_contact_phone"] = "high"
        if m := _EMAIL_RE.search(combined_text):
            suggested["beneficiary_contact_email"] = m.group(1).lower()
            confidence["beneficiary_contact_email"] = "high"

        # Beneficiary & Family counts (strictly explicit numbers only; conflicts flagged!)
        fam_matches = [int(x) for x in _FAMILIES_RE.findall(combined_text)]
        if len(set(fam_matches)) == 1:
            suggested["affected_families_count"] = fam_matches[0]
            confidence["affected_families_count"] = "high"
        elif len(set(fam_matches)) > 1:
            uncertain_fields.append("affected_families_count")
            warnings.append(
                f"Conflicting family counts found in source text ({', '.join(str(v) for v in sorted(set(fam_matches)))}); left blank for your confirmation."
            )

        ppl_matches = [int(x) for x in _PEOPLE_RE.findall(combined_text)]
        if len(set(ppl_matches)) == 1:
            suggested["affected_people_count"] = ppl_matches[0]
            confidence["affected_people_count"] = "high"
        elif len(set(ppl_matches)) > 1:
            uncertain_fields.append("affected_people_count")
            warnings.append(
                f"Conflicting beneficiary counts found in source text ({', '.join(str(v) for v in sorted(set(ppl_matches)))}); left blank for your confirmation."
            )

    required_fields = [
        "title",
        "description",
        "locality",
        "pin_code",
        "urgency",
        "category",
    ]
    missing_fields = [f for f in required_fields if not suggested.get(f)]

    text_hash = (
        hashlib.sha256(combined_text.encode("utf-8")).hexdigest()[:16]
        if combined_text
        else None
    )

    provenance = {
        "extraction_mode": extraction_mode,
        "extracted_at": datetime.now(UTC).isoformat(),
        "source_file_name": file_name,
        "source_mime_type": mime_type,
        "extracted_text_sha256_prefix": text_hash,
        "ai_suggested_values": {k: v for k, v in suggested.items() if v is not None},
        "uncertain_fields": sorted(set(uncertain_fields)),
        "requires_human_confirmation": True,
        **(
            {"user_ai_assist_enabled": user_ai_assist_enabled}
            if user_ai_assist_enabled is not None
            else {}
        ),
        **({"ai_gateway_provenance": gateway_provenance} if gateway_provenance else {}),
    }

    return {
        "extracted_text": combined_text,
        "suggested_fields": suggested,
        "field_confidence": confidence,
        "uncertain_fields": sorted(set(uncertain_fields)),
        "missing_fields": missing_fields,
        "warnings": warnings,
        "intake_provenance": provenance,
    }
