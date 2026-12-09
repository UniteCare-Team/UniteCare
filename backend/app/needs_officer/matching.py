"""Four-layer continuous similarity & clustering engine for UniteCare Field Submissions.

Layers:
1. Deterministic location & domain matching (PIN code, locality, ward/GP, city, category,
   configurable time window, and explicit conflict detection).
2. Fuzzy landmark & locality matching (PostgreSQL pg_trgm when available, pure-Python
   trigram similarity fallback, safe English/Bengali transliteration & abbreviation normalization).
3. Zero-AI rare keyword matching (configurable English & Bengali stopword lists, extensible
   by language, weighted overlap emphasizing distinctive medical/food/material/landmark terms).
4. Optional AI semantic context matching (zero-PII payload, zero-cost local concept taxonomy
   plus optional configurable free-tier embedding provider with graceful fallback).

Core guarantee:
- The entire matching & clustering pipeline works deterministically with zero paid AI.
- Never exposes beneficiary PII or contact secrets in explanations or external payloads.
- Never auto-confirms duplicates or overwrites officer-confirmed/finalized groups.
"""

from __future__ import annotations

import json
import logging
import math
import re
import unicodedata
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.core.config import Settings, get_settings
from app.needs_officer.enums import SimilarityConfidenceBand
from app.needs_officer.models import FieldSubmission

logger = logging.getLogger(__name__)

# =============================================================================
# Configurable, Extensible Stopword Lists (English + Bengali + Extensible)
# =============================================================================

STOPWORDS_BY_LANG: dict[str, frozenset[str]] = {
    "en": frozenset(
        {
            "a",
            "an",
            "and",
            "are",
            "as",
            "at",
            "be",
            "been",
            "being",
            "by",
            "for",
            "from",
            "has",
            "have",
            "had",
            "help",
            "here",
            "immediate",
            "immediately",
            "in",
            "into",
            "is",
            "it",
            "its",
            "local",
            "many",
            "more",
            "most",
            "near",
            "nearby",
            "need",
            "needed",
            "needs",
            "no",
            "not",
            "of",
            "on",
            "or",
            "our",
            "out",
            "people",
            "person",
            "persons",
            "please",
            "report",
            "reported",
            "request",
            "requested",
            "required",
            "requires",
            "several",
            "some",
            "support",
            "that",
            "the",
            "their",
            "there",
            "these",
            "they",
            "this",
            "those",
            "to",
            "today",
            "urgent",
            "urgently",
            "very",
            "was",
            "we",
            "were",
            "who",
            "with",
            "area",
            "family",
            "families",
            "ward",
            "block",
        }
    ),
    "bn": frozenset(
        {
            "এবং",
            "ও",
            "আর",
            "এর",
            "এই",
            "সেই",
            "একটি",
            "এক",
            "কাছে",
            "নিকটে",
            "সাহায্য",
            "জরুরি",
            "দরকার",
            "প্রয়োজন",
            "মানুষ",
            "মানুষের",
            "লোক",
            "পরিবার",
            "এলাকায়",
            "এলাকা",
            "থেকে",
            "জন্য",
            "করে",
            "হয়েছে",
            "আছে",
            "খুব",
            "অনেক",
            "দয়া",
        }
    ),
}

# Safe, non-destructive place/landmark abbreviation & Bengali-English transliteration map
SAFE_PLACE_REPLACEMENTS: dict[str, str] = {
    "rd": "road",
    "st": "street",
    "ln": "lane",
    "hosp": "hospital",
    "mkt": "market",
    "bazar": "bazaar",
    "bazr": "bazaar",
    "stn": "station",
    "phc": "primary health centre",
    "chc": "community health centre",
    "gp": "gram panchayat",
    "ps": "police station",
    "po": "post office",
    "sch": "school",
    "clg": "college",
    "calcutta": "kolkata",
    "কলকাতা": "kolkata",
    "হাওড়া": "howrah",
    "বাজার": "bazaar",
    "হাসপাতাল": "hospital",
    "ক্লিনিক": "clinic",
    "রাস্তা": "road",
    "পাড়া": "para",
    "স্কুল": "school",
    "মন্দির": "mandir",
    "মসজিদ": "masjid",
    "স্টেশন": "station",
    "ষ্টেশন": "station",
    "মোড়": "more",
    "গ্রাম": "gram",
    "পঞ্চায়েত": "panchayat",
    "ওয়ার্ড": "ward",
}

# High-salience distinctive domain terms (medicines, diseases, food items, materials)
HIGH_SALIENCE_TERMS: frozenset[str] = frozenset(
    {
        "insulin",
        "metformin",
        "diabetic",
        "diabetes",
        "paracetamol",
        "antibiotic",
        "amoxicillin",
        "azithromycin",
        "inhaler",
        "nebulizer",
        "oxygen",
        "dialysis",
        "chemotherapy",
        "tuberculosis",
        "dengue",
        "malaria",
        "cholera",
        "typhoid",
        "jaundice",
        "hepatitis",
        "asthma",
        "hypertension",
        "epilepsy",
        "maternity",
        "antenatal",
        "pediatric",
        "vaccine",
        "ors",
        "glucose",
        "saline",
        "bandage",
        "antiseptic",
        "wheelchair",
        "crutches",
        "rice",
        "dal",
        "lentils",
        "atta",
        "flour",
        "oil",
        "mustard",
        "milk",
        "formula",
        "infant",
        "baby",
        "ration",
        "khichdi",
        "biscuits",
        "tarpaulin",
        "tarp",
        "blanket",
        "blankets",
        "mosquito",
        "tent",
        "chlorine",
        "bleaching",
        "sanitary",
        "pads",
        "diapers",
        "water",
        "drinking",
        "solar",
        "lantern",
        "books",
        "uniform",
        "notebooks",
    }
)

# Zero-cost semantic concept groups (bridges different words describing same need)
SEMANTIC_CONCEPT_CLUSTERS: dict[str, frozenset[str]] = {
    "diabetes_care": frozenset(
        {
            "insulin",
            "sugar",
            "diabetic",
            "diabetes",
            "metformin",
            "glucometer",
            "glucose",
        }
    ),
    "respiratory_care": frozenset(
        {"oxygen", "inhaler", "nebulizer", "asthma", "breathing", "respiratory", "copd"}
    ),
    "febrile_illness": frozenset(
        {"fever", "dengue", "malaria", "typhoid", "paracetamol", "viral", "chills"}
    ),
    "maternal_infant": frozenset(
        {
            "pregnant",
            "maternity",
            "antenatal",
            "infant",
            "newborn",
            "lactating",
            "formula",
            "baby",
        }
    ),
    "staple_food_ration": frozenset(
        {
            "rice",
            "dal",
            "lentils",
            "atta",
            "flour",
            "ration",
            "dry",
            "groceries",
            "food",
            "grains",
        }
    ),
    "cooked_meals": frozenset(
        {"cooked", "meal", "meals", "khichdi", "kitchen", "canteen", "hot"}
    ),
    "emergency_shelter": frozenset(
        {
            "tarpaulin",
            "tarp",
            "tent",
            "roof",
            "shelter",
            "homeless",
            "flooded",
            "collapsed",
        }
    ),
    "clean_water_wash": frozenset(
        {
            "water",
            "drinking",
            "tubewell",
            "handpump",
            "chlorine",
            "ors",
            "diarrhea",
            "sanitation",
        }
    ),
    "winter_clothing": frozenset(
        {"blanket", "blankets", "sweater", "woolen", "winter", "cold", "shawl"}
    ),
    "clinic_medication": frozenset(
        {
            "medicine",
            "medicines",
            "prescription",
            "pharmacy",
            "clinic",
            "hospital",
            "doctor",
            "tablets",
        }
    ),
    "education_supplies": frozenset(
        {"books", "notebooks", "school", "uniform", "stationery", "tuition", "bags"}
    ),
}

_NON_WORD_RE = re.compile(r"[^\w\s\u0980-\u09FF]+", flags=re.UNICODE)
_WHITESPACE_RE = re.compile(r"\s+")
_PIN_RE = re.compile(r"\b(\d{6})\b")


def all_stopwords(languages: tuple[str, ...] = ("en", "bn")) -> set[str]:
    merged: set[str] = set()
    for lang in languages:
        merged.update(STOPWORDS_BY_LANG.get(lang, frozenset()))
    return merged


def normalize_place_text(raw: str | None) -> str:
    """Safely normalize locality/landmark/ward text without destroying place names."""
    if not raw:
        return ""
    text = unicodedata.normalize("NFC", raw).strip().lower()
    text = _NON_WORD_RE.sub(" ", text)
    tokens = [t for t in _WHITESPACE_RE.split(text) if t]
    normalized_tokens = [SAFE_PLACE_REPLACEMENTS.get(tok, tok) for tok in tokens]
    return " ".join(normalized_tokens).strip()


def normalize_pin_code(raw: str | None) -> str | None:
    if not raw:
        return None
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 6:
        return digits
    cleaned = raw.strip()
    return cleaned if cleaned else None


def extract_rare_keywords(
    text: str,
    *,
    languages: tuple[str, ...] = ("en", "bn"),
) -> dict[str, float]:
    """Extract deterministic weighted keywords, filtering generic stopwords."""
    if not text:
        return {}
    norm = unicodedata.normalize("NFC", text).lower()
    norm = _NON_WORD_RE.sub(" ", norm)
    stops = all_stopwords(languages)
    weights: dict[str, float] = {}
    for raw_tok in _WHITESPACE_RE.split(norm):
        tok = SAFE_PLACE_REPLACEMENTS.get(raw_tok, raw_tok).strip()
        if not tok or len(tok) < 3:
            continue
        if tok.isdigit() and len(tok) != 6:
            continue
        if tok in stops:
            continue
        # Higher weight for distinctive domain/medical/food/material terms and longer specific words
        base_weight = (
            2.5 if tok in HIGH_SALIENCE_TERMS else (1.4 if len(tok) >= 7 else 1.0)
        )
        weights[tok] = max(weights.get(tok, 0.0), base_weight)
    return weights


def extract_semantic_concepts(text: str) -> list[str]:
    """Map non-PII text into zero-cost semantic concept tags."""
    if not text:
        return []
    norm = unicodedata.normalize("NFC", text).lower()
    norm = _NON_WORD_RE.sub(" ", norm)
    tokens = {
        SAFE_PLACE_REPLACEMENTS.get(tok, tok)
        for tok in _WHITESPACE_RE.split(norm)
        if tok
    }
    concepts: list[str] = []
    for concept_name, terms in SEMANTIC_CONCEPT_CLUSTERS.items():
        if tokens & terms:
            concepts.append(concept_name)
    return sorted(concepts)


def trigram_similarity(a: str, b: str) -> float:
    """Pure-Python pg_trgm-compatible trigram similarity (0.0 to 1.0)."""
    a_clean = normalize_place_text(a)
    b_clean = normalize_place_text(b)
    if not a_clean or not b_clean:
        return 0.0
    if a_clean == b_clean:
        return 1.0

    def _trigrams(s: str) -> set[str]:
        padded = f"  {s} "
        return {padded[i : i + 3] for i in range(max(0, len(padded) - 2))}

    ta = _trigrams(a_clean)
    tb = _trigrams(b_clean)
    if not ta or not tb:
        return 0.0
    inter = len(ta & tb)
    union = len(ta | tb)
    return inter / union if union else 0.0


def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(x * y for x, y in zip(vec_a, vec_b, strict=False))
    norm_a = math.sqrt(sum(x * x for x in vec_a))
    norm_b = math.sqrt(sum(y * y for y in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return max(0.0, min(1.0, dot / (norm_a * norm_b)))


_DEPRECATED_EMBEDDING_MODELS: frozenset[str] = frozenset(
    {
        "text-embedding-004",
        "models/text-embedding-004",
        "embedding-001",
        "models/embedding-001",
    }
)

_PII_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s-]?)?\b[6-9]\d{9}\b")
_PII_EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
_PII_ID_RE = re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")


def scrub_pii_for_embedding(text: str) -> str:
    """Remove accidental phone numbers, emails, and 12-digit IDs before external embedding."""
    cleaned = _PII_EMAIL_RE.sub(" ", text)
    cleaned = _PII_ID_RE.sub(" ", cleaned)
    cleaned = _PII_PHONE_RE.sub(" ", cleaned)
    return _WHITESPACE_RE.sub(" ", cleaned).strip()


def fetch_optional_embedding(
    non_pii_text: str,
    settings: Settings | None = None,
) -> list[float] | None:
    """Fetch an optional free-tier embedding vector strictly from PII-scrubbed text.

    Uses configurable `ai_embedding_model` (default `gemini-embedding-001`).
    Never raises and never blocks submission if disabled, unconfigured, deprecated,
    rate-limited (429), quota-exhausted, or temporarily unreachable.
    """
    cfg = settings or get_settings()
    if not cfg.ai_enabled or not cfg.semantic_matching_enabled:
        return None
    if cfg.ai_provider.strip().lower() != "gemini" or not cfg.gemini_api_key:
        return None

    raw_model = (cfg.ai_embedding_model or "").strip()
    if not raw_model:
        return None
    if raw_model.lower() in _DEPRECATED_EMBEDDING_MODELS:
        logger.warning(
            "Configured embedding model '%s' is deprecated/retired; falling back to deterministic matching.",
            raw_model,
        )
        return None

    cleaned = scrub_pii_for_embedding(non_pii_text)
    if not cleaned:
        return None

    model_name = raw_model if raw_model.startswith("models/") else f"models/{raw_model}"
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/{model_name}:embedContent"
        f"?key={cfg.gemini_api_key}"
    )
    payload = json.dumps(
        {
            "model": model_name,
            "content": {"parts": [{"text": cleaned[:2000]}]},
            "taskType": "SEMANTIC_SIMILARITY",
            "outputDimensionality": cfg.ai_embedding_output_dimensionality,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(
            req, timeout=cfg.ai_request_timeout_seconds
        ) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            values = data.get("embedding", {}).get("values")
            if isinstance(values, list) and values:
                return [float(v) for v in values]
    except urllib.error.HTTPError as exc:
        logger.warning(
            "Optional semantic embedding provider returned HTTP %s (rate limit/quota/model error); falling back cleanly.",
            exc.code,
        )
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError) as exc:
        logger.warning(
            "Optional semantic embedding provider unavailable; falling back to deterministic matching: %s",
            exc,
        )
    return None


def build_normalized_matching_data(
    sub: FieldSubmission,
    *,
    settings: Settings | None = None,
    compute_embedding: bool = True,
) -> dict[str, Any]:
    """Compute normalized matching features stored separately from raw volunteer text.

    Excludes beneficiary contact PII (name, phone, email) and exact street address.
    """
    pin = normalize_pin_code(sub.pin_code)
    if not pin and sub.address_line:
        m = _PIN_RE.search(sub.address_line)
        if m:
            pin = m.group(1)

    norm_locality = normalize_place_text(sub.locality)
    norm_ward = normalize_place_text(sub.ward_or_gp)
    norm_landmark = normalize_place_text(sub.landmark)
    norm_city = normalize_place_text(sub.city)
    norm_district = normalize_place_text(sub.district)

    # Privacy-safe text for keyword & semantic analysis (strictly no PII/contacts)
    non_pii_text = " ".join(
        p
        for p in [
            sub.title or "",
            sub.description or "",
            sub.landmark or "",
            sub.locality or "",
            sub.additional_feedback or "",
        ]
        if p
    )
    keywords = extract_rare_keywords(non_pii_text)
    concepts = extract_semantic_concepts(non_pii_text)

    embedding: list[float] | None = None
    if compute_embedding:
        embedding = fetch_optional_embedding(non_pii_text, settings=settings)

    return {
        "pin_code": pin,
        "locality_norm": norm_locality,
        "ward_norm": norm_ward,
        "landmark_norm": norm_landmark,
        "city_norm": norm_city,
        "district_norm": norm_district,
        "category": sub.category or "other",
        "rare_keywords": keywords,
        "semantic_concepts": concepts,
        "embedding_available": embedding is not None,
        "semantic_embedding": embedding,
        "normalized_at": datetime.now(UTC).isoformat(),
    }


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


@dataclass
class SimilarityEvaluation:
    """Result of comparing two FieldSubmissions across all four layers."""

    score: float
    confidence_band: SimilarityConfidenceBand
    layer_scores: dict[str, float]
    explanations: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    matched_keywords: list[str] = field(default_factory=list)


def evaluate_submission_pair(
    sub_a: FieldSubmission,
    sub_b: FieldSubmission,
    *,
    norm_a: dict[str, Any] | None = None,
    norm_b: dict[str, Any] | None = None,
    settings: Settings | None = None,
    pg_landmark_sim: float | None = None,
    pg_locality_sim: float | None = None,
) -> SimilarityEvaluation:
    """Compute layered similarity score, confidence band, explanations, and conflicts."""
    cfg = settings or get_settings()
    na = (
        norm_a
        or sub_a.normalized_matching_data
        or build_normalized_matching_data(sub_a, settings=cfg, compute_embedding=False)
    )
    nb = (
        norm_b
        or sub_b.normalized_matching_data
        or build_normalized_matching_data(sub_b, settings=cfg, compute_embedding=False)
    )

    explanations: list[str] = []
    conflicts: list[str] = []

    # -------------------------------------------------------------------------
    # Layer 1: Deterministic Location, Domain & Time Compatibility
    # -------------------------------------------------------------------------
    loc_score = 0.0
    pin_a, pin_b = na.get("pin_code"), nb.get("pin_code")
    loc_a, loc_b = na.get("locality_norm") or "", nb.get("locality_norm") or ""
    ward_a, ward_b = na.get("ward_norm") or "", nb.get("ward_norm") or ""
    city_a, city_b = na.get("city_norm") or "", nb.get("city_norm") or ""
    dist_a, dist_b = na.get("district_norm") or "", nb.get("district_norm") or ""

    if pin_a and pin_b and pin_a == pin_b:
        loc_score += 0.45
        explanations.append(f"Same PIN code ({pin_a})")
    elif pin_a and pin_b and pin_a != pin_b:
        conflicts.append(f"Different PIN codes ({pin_a} vs {pin_b})")

    if ward_a and ward_b and ward_a == ward_b:
        loc_score += 0.25
        explanations.append(f"Same ward / GP ({sub_a.ward_or_gp or ward_a})")

    if loc_a and loc_b and loc_a == loc_b:
        loc_score += 0.30
        explanations.append(f"Same locality ({sub_a.locality or loc_a})")
    elif city_a and city_b and city_a == city_b:
        loc_score += 0.15
        explanations.append(f"Same city ({sub_a.city})")
    elif dist_a and dist_b and dist_a == dist_b:
        loc_score += 0.10

    cat_a = na.get("category") or sub_a.category or "other"
    cat_b = nb.get("category") or sub_b.category or "other"
    same_domain = cat_a == cat_b and cat_a != "other"
    if same_domain:
        loc_score = min(1.0, loc_score + 0.20)
        explanations.append(f"Same domain ({cat_a.replace('_', ' ')})")
    elif cat_a != cat_b and "other" not in (cat_a, cat_b):
        conflicts.append(
            f"Different need domains ({cat_a.replace('_', ' ')} vs {cat_b.replace('_', ' ')})"
        )

    loc_score = min(1.0, loc_score)

    # Time proximity factor (configurable window, gentle decay — not hardcoded 48h)
    ts_a = _ensure_utc(sub_a.submitted_at)
    ts_b = _ensure_utc(sub_b.submitted_at)
    time_proximity = 0.5
    if ts_a and ts_b:
        delta_days = abs((ts_a - ts_b).total_seconds()) / 86400.0
        window = max(1.0, float(cfg.similarity_time_window_days))
        if delta_days <= 2.0:
            time_proximity = 1.0
            explanations.append("Submitted within 48 hours of each other")
        elif delta_days <= window:
            time_proximity = max(0.25, 1.0 - (delta_days / window) * 0.75)
        else:
            time_proximity = 0.1

    # -------------------------------------------------------------------------
    # Layer 2: Fuzzy Landmark & Locality Similarity
    # -------------------------------------------------------------------------
    lm_a = na.get("landmark_norm") or ""
    lm_b = nb.get("landmark_norm") or ""
    landmark_sim = (
        pg_landmark_sim
        if pg_landmark_sim is not None
        else trigram_similarity(lm_a, lm_b)
    )
    locality_sim = (
        pg_locality_sim
        if pg_locality_sim is not None
        else trigram_similarity(loc_a, loc_b)
    )
    fuzzy_place_score = max(landmark_sim, locality_sim * 0.85)
    if landmark_sim >= 0.45 and lm_a and lm_b:
        explanations.append("Similar landmark")
    elif locality_sim >= 0.55 and loc_a != loc_b and loc_a and loc_b:
        explanations.append("Similar locality spelling")

    # -------------------------------------------------------------------------
    # Layer 3: Zero-AI Rare Keyword Weighted Overlap
    # -------------------------------------------------------------------------
    kw_a: dict[str, float] = na.get("rare_keywords") or {}
    kw_b: dict[str, float] = nb.get("rare_keywords") or {}
    shared_kw = sorted(set(kw_a.keys()) & set(kw_b.keys()))
    keyword_score = 0.0
    if kw_a and kw_b and shared_kw:
        shared_weight = sum(min(kw_a[k], kw_b[k]) for k in shared_kw)
        denom = math.sqrt(
            sum(v * v for v in kw_a.values()) * sum(v * v for v in kw_b.values())
        )
        keyword_score = min(1.0, shared_weight / denom) if denom > 0 else 0.0
        top_kw = sorted(shared_kw, key=lambda k: kw_a.get(k, 1.0), reverse=True)[:4]
        if top_kw:
            explanations.append(f"Matching distinctive keywords: {', '.join(top_kw)}")

    # -------------------------------------------------------------------------
    # Layer 4: Optional Semantic Context Matching (Local Concepts + Optional Embedding)
    # -------------------------------------------------------------------------
    concepts_a = set(na.get("semantic_concepts") or [])
    concepts_b = set(nb.get("semantic_concepts") or [])
    concept_overlap = 0.0
    if concepts_a and concepts_b:
        shared_concepts = sorted(concepts_a & concepts_b)
        if shared_concepts:
            concept_overlap = len(shared_concepts) / max(
                len(concepts_a), len(concepts_b)
            )
            explanations.append(
                f"Similar need context ({', '.join(c.replace('_', ' ') for c in shared_concepts[:2])})"
            )

    emb_sim = 0.0
    emb_a = na.get("semantic_embedding")
    emb_b = nb.get("semantic_embedding")
    if isinstance(emb_a, list) and isinstance(emb_b, list):
        emb_sim = _cosine_similarity(emb_a, emb_b)
        if emb_sim >= 0.72 and not (concepts_a & concepts_b):
            explanations.append("Similar semantic context (AI embedding)")

    semantic_score = max(concept_overlap, emb_sim)

    # -------------------------------------------------------------------------
    # Conflict Detection (Never blindly merge conflicting reports!)
    # -------------------------------------------------------------------------
    conflict_penalty = 0.0
    if (
        sub_a.affected_families_count is not None
        and sub_b.affected_families_count is not None
        and sub_a.affected_families_count != sub_b.affected_families_count
    ):
        ratio = max(sub_a.affected_families_count, sub_b.affected_families_count) / max(
            1, min(sub_a.affected_families_count, sub_b.affected_families_count)
        )
        conflicts.append(
            f"Conflicting family counts ({sub_a.affected_families_count} vs {sub_b.affected_families_count})"
        )
        if ratio >= 2.0:
            conflict_penalty += 0.06

    if (
        sub_a.affected_people_count is not None
        and sub_b.affected_people_count is not None
        and sub_a.affected_people_count != sub_b.affected_people_count
    ):
        conflicts.append(
            f"Conflicting beneficiary counts ({sub_a.affected_people_count} vs {sub_b.affected_people_count})"
        )
        conflict_penalty += 0.04

    if sub_a.urgency != sub_b.urgency:
        conflicts.append(f"Different urgency ({sub_a.urgency} vs {sub_b.urgency})")

    if cat_a != cat_b and "other" not in (cat_a, cat_b):
        conflict_penalty += 0.18

    # -------------------------------------------------------------------------
    # Configurable Weighted Combination
    # -------------------------------------------------------------------------
    w_loc = cfg.similarity_weight_location
    w_lm = cfg.similarity_weight_landmark
    w_kw = cfg.similarity_weight_keywords
    w_sem = cfg.similarity_weight_semantic
    total_w = max(0.01, w_loc + w_lm + w_kw + w_sem)

    raw_score = (
        w_loc * loc_score
        + w_lm * fuzzy_place_score
        + w_kw * keyword_score
        + w_sem * semantic_score
    ) / total_w

    # Apply mild time proximity modulation (0.85..1.05) and conflict penalty
    time_factor = 0.85 + 0.20 * time_proximity
    final_score = max(
        0.0, min(1.0, round(raw_score * time_factor - conflict_penalty, 4))
    )

    if final_score >= cfg.similarity_high_threshold:
        band = SimilarityConfidenceBand.HIGH_SIMILARITY
    elif final_score >= cfg.similarity_possible_threshold:
        band = SimilarityConfidenceBand.POSSIBLE_RELATIONSHIP
    else:
        band = SimilarityConfidenceBand.LOW_SIMILARITY

    return SimilarityEvaluation(
        score=final_score,
        confidence_band=band,
        layer_scores={
            "location": round(loc_score, 4),
            "landmark_fuzzy": round(fuzzy_place_score, 4),
            "rare_keywords": round(keyword_score, 4),
            "semantic": round(semantic_score, 4),
            "time_proximity": round(time_proximity, 4),
            "conflict_penalty": round(conflict_penalty, 4),
        },
        explanations=explanations,
        conflicts=conflicts,
        matched_keywords=shared_kw[:8],
    )
