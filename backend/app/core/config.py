"""Application configuration using Pydantic Settings.

Centralizes configuration for the UniteCare backend service.
Supports environment-based configuration with 'UNITECARE_' prefix,
except for DATABASE_URL which is mapped without prefix.
"""

import base64
import json
from functools import lru_cache

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central application settings model."""

    model_config = SettingsConfigDict(
        env_prefix="UNITECARE_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Core Application Settings
    app_name: str = "UniteCare"
    app_version: str = "0.1.0"
    environment: str = "development"
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"

    # Database Settings
    # Mapped directly to DATABASE_URL without the UNITECARE_ prefix
    # Excluded from repr and serialization to avoid leaking credentials
    database_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("DATABASE_URL", "UNITECARE_DATABASE_URL"),
        repr=False,
        exclude=True,
    )
    # Direct migration database connection URL for Alembic DDL migrations (bypasses transaction poolers)
    migration_database_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "MIGRATION_DATABASE_URL", "UNITECARE_MIGRATION_DATABASE_URL"
        ),
        repr=False,
        exclude=True,
    )

    # Private compliance-document storage
    document_storage_backend: str = Field(
        default="local",
        validation_alias=AliasChoices(
            "UNITECARE_DOCUMENT_STORAGE_BACKEND", "DOCUMENT_STORAGE_BACKEND"
        ),
    )
    supabase_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("SUPABASE_URL", "UNITECARE_SUPABASE_URL"),
        repr=False,
        exclude=True,
    )
    supabase_service_role_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "SUPABASE_SERVICE_ROLE_KEY", "UNITECARE_SUPABASE_SERVICE_ROLE_KEY"
        ),
        repr=False,
        exclude=True,
    )
    supabase_storage_bucket: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "SUPABASE_STORAGE_BUCKET", "UNITECARE_SUPABASE_STORAGE_BUCKET"
        ),
    )
    # Auth & Password Policy (WP5-B)
    auth_password_min_length: int = 8
    auth_password_max_length: int = 128

    # Argon2id Hashing Parameters (OWASP Recommended)
    argon2_time_cost: int = 3
    argon2_memory_cost: int = 65536  # 64 MiB
    argon2_parallelism: int = 4
    argon2_hash_len: int = 32
    argon2_salt_len: int = 16

    # MFA & Key Encryption Settings
    mfa_current_key_version: str = "v1"
    mfa_encryption_keys: dict[str, str] = Field(
        default_factory=dict,
        validation_alias=AliasChoices(
            "UNITECARE_MFA_ENCRYPTION_KEYS", "MFA_ENCRYPTION_KEYS"
        ),
        repr=False,
        exclude=True,
    )
    mfa_challenge_ttl_seconds: int = (
        300  # Default challenge TTL: 5 minutes (300 seconds)
    )
    mfa_enrollment_challenge_ttl_seconds: int = (
        600  # Initial enrollment challenge TTL: 10 minutes (600 seconds)
    )
    mfa_login_challenge_ttl_seconds: int = (
        300  # Login challenge TTL: 5 minutes (300 seconds)
    )
    mfa_reauth_window_seconds: int = (
        300  # Recent re-auth window: 5 minutes (300 seconds)
    )
    mfa_challenge_max_attempts: int = 5

    # Token Lifetimes
    password_reset_token_ttl_seconds: int = 900  # 15 minutes
    invitation_token_ttl_seconds: int = 172800  # 48 hours

    # Rate Limiting Settings
    rate_limit_ip_max: int = 25
    rate_limit_ip_window_seconds: int = 900  # 15 minutes
    rate_limit_target_ip_max: int = 5
    rate_limit_target_ip_window_seconds: int = 900  # 15 minutes
    rate_limit_hmac_secret: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "UNITECARE_RATE_LIMIT_HMAC_SECRET", "RATE_LIMIT_HMAC_SECRET"
        ),
        repr=False,
        exclude=True,
    )

    # First-Time Platform Admin Bootstrap Secret
    bootstrap_secret: str | None = Field(
        default=None,
        validation_alias=AliasChoices("UNITECARE_BOOTSTRAP_SECRET", "BOOTSTRAP_SECRET"),
        repr=False,
        exclude=True,
    )
    trusted_proxies: str | list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices("UNITECARE_TRUSTED_PROXIES", "TRUSTED_PROXIES"),
    )

    # Email Delivery Backend Selection
    email_backend: str = Field(
        default="console",
        validation_alias=AliasChoices("UNITECARE_EMAIL_BACKEND", "EMAIL_BACKEND"),
    )

    # WP5-C Mobile OTP Authentication Settings
    otp_length: int = Field(default=6, ge=4, le=10)
    otp_expiry_seconds: int = Field(default=300, ge=60, le=3600)  # 5 minutes
    otp_max_attempts: int = Field(default=5, ge=1, le=10)
    otp_resend_cooldown_seconds: int = Field(default=30, ge=10, le=600)
    otp_rate_limit_per_phone_window: int = Field(default=5, ge=1, le=100)
    otp_rate_limit_window_minutes: int = Field(default=15, ge=1, le=1440)
    otp_rate_limit_daily: int = Field(default=10, ge=1, le=200)
    otp_rate_limit_source_daily: int = Field(default=30, ge=1, le=500)
    otp_delivery_provider: str = Field(
        default="unavailable",
        validation_alias=AliasChoices(
            "UNITECARE_OTP_DELIVERY_PROVIDER", "OTP_DELIVERY_PROVIDER"
        ),
    )
    otp_delivery_timeout_seconds: float = Field(default=5.0, ge=0.5, le=30.0)
    otp_default_country_code: str = Field(
        default="+91",
        validation_alias=AliasChoices(
            "UNITECARE_OTP_DEFAULT_COUNTRY_CODE", "OTP_DEFAULT_COUNTRY_CODE"
        ),
    )
    otp_hmac_secret: str = Field(
        default="unitecare-dev-otp-hmac-secret-change-in-prod-secure-key",
        validation_alias=AliasChoices(
            "OTP_HMAC_SECRET",
            "UNITECARE_OTP_HMAC_SECRET",
        ),
        repr=False,
        exclude=True,
    )

    # Real SMS Provider Credentials (server-side only, never exposed to clients)
    sms_sender_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices("UNITECARE_SMS_SENDER_ID", "SMS_SENDER_ID"),
    )
    sms_dlt_entity_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "UNITECARE_SMS_DLT_ENTITY_ID", "SMS_DLT_ENTITY_ID"
        ),
    )
    sms_dlt_template_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "UNITECARE_SMS_DLT_TEMPLATE_ID", "SMS_DLT_TEMPLATE_ID"
        ),
    )
    # MSG91 (India DLT-compliant transactional OTP)
    msg91_auth_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("UNITECARE_MSG91_AUTH_KEY", "MSG91_AUTH_KEY"),
        repr=False,
        exclude=True,
    )
    msg91_template_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "UNITECARE_MSG91_TEMPLATE_ID", "MSG91_TEMPLATE_ID"
        ),
    )
    # Fast2SMS (India DLT-compliant transactional OTP)
    fast2sms_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("UNITECARE_FAST2SMS_API_KEY", "FAST2SMS_API_KEY"),
        repr=False,
        exclude=True,
    )
    # Twilio (Global SMS)
    twilio_account_sid: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "UNITECARE_TWILIO_ACCOUNT_SID", "TWILIO_ACCOUNT_SID"
        ),
        repr=False,
    )
    twilio_auth_token: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "UNITECARE_TWILIO_AUTH_TOKEN", "TWILIO_AUTH_TOKEN"
        ),
        repr=False,
        exclude=True,
    )
    twilio_from_number: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "UNITECARE_TWILIO_FROM_NUMBER", "TWILIO_FROM_NUMBER"
        ),
    )
    twilio_messaging_service_sid: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "UNITECARE_TWILIO_MESSAGING_SERVICE_SID", "TWILIO_MESSAGING_SERVICE_SID"
        ),
    )
    # AWS SNS (Global + India DLT SMS via boto3)
    aws_sns_region: str = Field(
        default="ap-south-1",
        validation_alias=AliasChoices("UNITECARE_AWS_SNS_REGION", "AWS_SNS_REGION"),
    )
    aws_sns_access_key_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "UNITECARE_AWS_SNS_ACCESS_KEY_ID", "AWS_SNS_ACCESS_KEY_ID"
        ),
        repr=False,
    )
    aws_sns_secret_access_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "UNITECARE_AWS_SNS_SECRET_ACCESS_KEY", "AWS_SNS_SECRET_ACCESS_KEY"
        ),
        repr=False,
        exclude=True,
    )
    # TextBee (Android SMS gateway)
    textbee_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("UNITECARE_TEXTBEE_API_KEY", "TEXTBEE_API_KEY"),
        repr=False,
        exclude=True,
    )
    textbee_device_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "UNITECARE_TEXTBEE_DEVICE_ID", "TEXTBEE_DEVICE_ID"
        ),
    )

    # Government ID Encryption Key (AES-256-GCM at rest)
    gov_id_encryption_secret: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "UNITECARE_GOV_ID_ENCRYPTION_SECRET", "GOV_ID_ENCRYPTION_SECRET"
        ),
        repr=False,
        exclude=True,
    )
    gov_id_retention_days: int = Field(
        default=365,
        ge=30,
        le=3650,
        validation_alias=AliasChoices(
            "UNITECARE_GOV_ID_RETENTION_DAYS", "GOV_ID_RETENTION_DAYS"
        ),
    )

    # WP5-D Session CSRF Protection
    csrf_secret_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("UNITECARE_CSRF_SECRET_KEY", "CSRF_SECRET_KEY"),
        repr=False,
        exclude=True,
    )
    csrf_trusted_origins: str | list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices(
            "UNITECARE_CSRF_TRUSTED_ORIGINS", "CSRF_TRUSTED_ORIGINS"
        ),
    )

    # CORS Allowed Origins
    cors_allowed_origins: str | list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices(
            "UNITECARE_CORS_ALLOWED_ORIGINS", "CORS_ALLOWED_ORIGINS"
        ),
    )

    @field_validator(
        "trusted_proxies",
        "csrf_trusted_origins",
        "cors_allowed_origins",
        "ai_enabled_providers",
        "ai_allowed_models",
        "ai_disabled_models",
        "ai_enabled_tasks",
        "ai_disabled_tasks",
        "ai_nvidia_nim_allowed_models",
        "ai_groq_allowed_models",
        "ai_cloudflare_allowed_models",
        "ai_openrouter_allowed_models",
        "ai_gemini_allowed_models",
        "ai_multilingual_additional_languages",
        mode="after",
    )
    @classmethod
    def _parse_string_list(cls, v: str | list[str]) -> list[str]:
        if isinstance(v, str):
            v_stripped = v.strip()
            if v_stripped.startswith("[") and v_stripped.endswith("]"):
                try:
                    parsed = json.loads(v_stripped)
                    if isinstance(parsed, list):
                        return [str(x).strip() for x in parsed if str(x).strip()]
                except ValueError, TypeError:
                    return [
                        x.strip()
                        for x in v_stripped.strip("[]").split(",")
                        if x.strip()
                    ]
            return [x.strip() for x in v_stripped.split(",") if x.strip()]
        if isinstance(v, list):
            return [str(x).strip() for x in v if str(x).strip()]
        return []

    # Storage Settings (Local Disk & Cloudflare R2 / S3-compatible)
    storage_backend: str = Field(
        default="local",
        validation_alias=AliasChoices("UNITECARE_STORAGE_BACKEND", "STORAGE_BACKEND"),
    )
    document_storage_dir: str = Field(
        default="storage/documents",
        validation_alias=AliasChoices(
            "UNITECARE_DOCUMENT_STORAGE_DIR",
            "DOCUMENT_STORAGE_DIR",
            "STORAGE_ROOT_DIR",
        ),
    )
    r2_account_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices("R2_ACCOUNT_ID", "UNITECARE_R2_ACCOUNT_ID"),
        repr=False,
    )
    r2_access_key_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices("R2_ACCESS_KEY_ID", "UNITECARE_R2_ACCESS_KEY_ID"),
        repr=False,
    )
    r2_secret_access_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "R2_SECRET_ACCESS_KEY", "UNITECARE_R2_SECRET_ACCESS_KEY"
        ),
        repr=False,
        exclude=True,
    )
    r2_bucket_name: str | None = Field(
        default=None,
        validation_alias=AliasChoices("R2_BUCKET_NAME", "UNITECARE_R2_BUCKET_NAME"),
    )
    r2_endpoint_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("R2_ENDPOINT_URL", "UNITECARE_R2_ENDPOINT_URL"),
    )
    r2_region: str = Field(
        default="auto",
        validation_alias=AliasChoices("R2_REGION", "UNITECARE_R2_REGION"),
    )

    # Testing & Security Isolation
    expose_test_tokens: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "UNITECARE_EXPOSE_TEST_TOKENS", "EXPOSE_TEST_TOKENS"
        ),
    )

    # Continuous Similarity Matching & Optional Zero-Cost AI Configuration
    similarity_time_window_days: int = Field(default=30, ge=1, le=365)
    similarity_weight_location: float = Field(default=0.35, ge=0.0, le=1.0)
    similarity_weight_landmark: float = Field(default=0.25, ge=0.0, le=1.0)
    similarity_weight_keywords: float = Field(default=0.25, ge=0.0, le=1.0)
    similarity_weight_semantic: float = Field(default=0.15, ge=0.0, le=1.0)
    similarity_high_threshold: float = Field(default=0.68, ge=0.1, le=1.0)
    similarity_possible_threshold: float = Field(default=0.42, ge=0.05, le=0.95)
    similarity_max_candidates: int = Field(default=100, ge=10, le=500)
    similarity_background_reconcile_seconds: int = Field(default=60, ge=10, le=3600)
    similarity_stale_job_minutes: int = Field(default=10, ge=1, le=120)

    # Unified AI Gateway & Strict Zero-Billing Policy Settings (server-side only)
    ai_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices("UNITECARE_AI_ENABLED", "AI_ENABLED"),
    )
    ai_matching_verification_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "UNITECARE_AI_MATCHING_VERIFICATION_ENABLED",
            "AI_MATCHING_VERIFICATION_ENABLED",
        ),
    )
    ai_matching_verification_ttl_hours: int = Field(
        default=168,
        ge=1,
        le=720,
        validation_alias=AliasChoices(
            "UNITECARE_AI_MATCHING_VERIFICATION_TTL_HOURS",
            "AI_MATCHING_VERIFICATION_TTL_HOURS",
        ),
    )
    ai_matching_verification_max_candidates_per_job: int = Field(
        default=5,
        ge=1,
        le=25,
        validation_alias=AliasChoices(
            "UNITECARE_AI_MATCHING_VERIFICATION_MAX_CANDIDATES_PER_JOB",
            "AI_MATCHING_VERIFICATION_MAX_CANDIDATES_PER_JOB",
        ),
    )
    ai_cluster_verification_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "UNITECARE_AI_CLUSTER_VERIFICATION_ENABLED",
            "AI_CLUSTER_VERIFICATION_ENABLED",
        ),
    )
    ai_cluster_verification_ttl_hours: int = Field(
        default=168,
        ge=1,
        le=720,
        validation_alias=AliasChoices(
            "UNITECARE_AI_CLUSTER_VERIFICATION_TTL_HOURS",
            "AI_CLUSTER_VERIFICATION_TTL_HOURS",
        ),
    )
    ai_cluster_verification_max_clusters_per_job: int = Field(
        default=3,
        ge=1,
        le=20,
        validation_alias=AliasChoices(
            "UNITECARE_AI_CLUSTER_VERIFICATION_MAX_CLUSTERS_PER_JOB",
            "AI_CLUSTER_VERIFICATION_MAX_CLUSTERS_PER_JOB",
        ),
    )
    ai_cluster_max_members: int = Field(
        default=25,
        ge=2,
        le=50,
        validation_alias=AliasChoices(
            "UNITECARE_AI_CLUSTER_MAX_MEMBERS",
            "AI_CLUSTER_MAX_MEMBERS",
        ),
    )
    ai_need_draft_assistance_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "UNITECARE_AI_NEED_DRAFT_ASSISTANCE_ENABLED",
            "AI_NEED_DRAFT_ASSISTANCE_ENABLED",
        ),
    )
    ai_need_draft_max_source_chars: int = Field(
        default=12000,
        ge=1000,
        le=50000,
        validation_alias=AliasChoices(
            "UNITECARE_AI_NEED_DRAFT_MAX_SOURCE_CHARS",
            "AI_NEED_DRAFT_MAX_SOURCE_CHARS",
        ),
    )
    ai_need_draft_max_output_chars: int = Field(
        default=4000,
        ge=500,
        le=12000,
        validation_alias=AliasChoices(
            "UNITECARE_AI_NEED_DRAFT_MAX_OUTPUT_CHARS",
            "AI_NEED_DRAFT_MAX_OUTPUT_CHARS",
        ),
    )
    ai_need_draft_max_attempts: int = Field(
        default=2,
        ge=1,
        le=3,
        validation_alias=AliasChoices(
            "UNITECARE_AI_NEED_DRAFT_MAX_ATTEMPTS",
            "AI_NEED_DRAFT_MAX_ATTEMPTS",
        ),
    )
    ai_need_draft_ttl_hours: int = Field(
        default=168,
        ge=1,
        le=720,
        validation_alias=AliasChoices(
            "UNITECARE_AI_NEED_DRAFT_TTL_HOURS",
            "AI_NEED_DRAFT_TTL_HOURS",
        ),
    )
    ai_need_draft_regeneration_cooldown_seconds: int = Field(
        default=10,
        ge=0,
        le=300,
        validation_alias=AliasChoices(
            "UNITECARE_AI_NEED_DRAFT_REGENERATION_COOLDOWN_SECONDS",
            "AI_NEED_DRAFT_REGENERATION_COOLDOWN_SECONDS",
        ),
    )
    ai_ngo_document_field_report_understanding_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "UNITECARE_AI_NGO_DOCUMENT_FIELD_REPORT_UNDERSTANDING_ENABLED",
            "AI_NGO_DOCUMENT_FIELD_REPORT_UNDERSTANDING_ENABLED",
        ),
    )
    ai_document_understanding_max_source_chars: int = Field(
        default=12000,
        ge=1000,
        le=50000,
        validation_alias=AliasChoices(
            "UNITECARE_AI_DOCUMENT_UNDERSTANDING_MAX_SOURCE_CHARS",
            "AI_DOCUMENT_UNDERSTANDING_MAX_SOURCE_CHARS",
        ),
    )
    ai_document_understanding_ttl_hours: int = Field(
        default=168,
        ge=1,
        le=720,
        validation_alias=AliasChoices(
            "UNITECARE_AI_DOCUMENT_UNDERSTANDING_TTL_HOURS",
            "AI_DOCUMENT_UNDERSTANDING_TTL_HOURS",
        ),
    )
    ai_document_understanding_regeneration_cooldown_seconds: int = Field(
        default=10,
        ge=0,
        le=300,
        validation_alias=AliasChoices(
            "UNITECARE_AI_DOCUMENT_UNDERSTANDING_REGENERATION_COOLDOWN_SECONDS",
            "AI_DOCUMENT_UNDERSTANDING_REGENERATION_COOLDOWN_SECONDS",
        ),
    )
    ai_inventory_assistance_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "UNITECARE_AI_INVENTORY_ASSISTANCE_ENABLED",
            "AI_INVENTORY_ASSISTANCE_ENABLED",
        ),
    )
    ai_inventory_assistance_max_source_chars: int = Field(
        default=8000,
        ge=500,
        le=30000,
        validation_alias=AliasChoices(
            "UNITECARE_AI_INVENTORY_ASSISTANCE_MAX_SOURCE_CHARS",
            "AI_INVENTORY_ASSISTANCE_MAX_SOURCE_CHARS",
        ),
    )
    ai_inventory_assistance_max_items: int = Field(
        default=12,
        ge=1,
        le=30,
        validation_alias=AliasChoices(
            "UNITECARE_AI_INVENTORY_ASSISTANCE_MAX_ITEMS",
            "AI_INVENTORY_ASSISTANCE_MAX_ITEMS",
        ),
    )
    ai_inventory_assistance_ttl_hours: int = Field(
        default=168,
        ge=1,
        le=720,
        validation_alias=AliasChoices(
            "UNITECARE_AI_INVENTORY_ASSISTANCE_TTL_HOURS",
            "AI_INVENTORY_ASSISTANCE_TTL_HOURS",
        ),
    )
    ai_inventory_assistance_regeneration_cooldown_seconds: int = Field(
        default=10,
        ge=0,
        le=300,
        validation_alias=AliasChoices(
            "UNITECARE_AI_INVENTORY_ASSISTANCE_REGENERATION_COOLDOWN_SECONDS",
            "AI_INVENTORY_ASSISTANCE_REGENERATION_COOLDOWN_SECONDS",
        ),
    )
    ai_multilingual_translation_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "UNITECARE_AI_MULTILINGUAL_TRANSLATION_ENABLED",
            "AI_MULTILINGUAL_TRANSLATION_ENABLED",
        ),
    )
    ai_multilingual_translation_max_source_chars: int = Field(
        default=4000,
        ge=200,
        le=10000,
        validation_alias=AliasChoices(
            "UNITECARE_AI_MULTILINGUAL_TRANSLATION_MAX_SOURCE_CHARS",
            "AI_MULTILINGUAL_TRANSLATION_MAX_SOURCE_CHARS",
        ),
    )
    ai_multilingual_translation_ttl_hours: int = Field(
        default=168,
        ge=1,
        le=720,
        validation_alias=AliasChoices(
            "UNITECARE_AI_MULTILINGUAL_TRANSLATION_TTL_HOURS",
            "AI_MULTILINGUAL_TRANSLATION_TTL_HOURS",
        ),
    )
    ai_multilingual_translation_regeneration_cooldown_seconds: int = Field(
        default=10,
        ge=0,
        le=300,
        validation_alias=AliasChoices(
            "UNITECARE_AI_MULTILINGUAL_TRANSLATION_REGENERATION_COOLDOWN_SECONDS",
            "AI_MULTILINGUAL_TRANSLATION_REGENERATION_COOLDOWN_SECONDS",
        ),
    )
    ai_multilingual_additional_languages: str | list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices(
            "UNITECARE_AI_MULTILINGUAL_ADDITIONAL_LANGUAGES",
            "AI_MULTILINGUAL_ADDITIONAL_LANGUAGES",
        ),
    )
    ai_audio_speech_processing_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "UNITECARE_AI_AUDIO_SPEECH_PROCESSING_ENABLED",
            "AI_AUDIO_SPEECH_PROCESSING_ENABLED",
        ),
    )
    ai_text_summarization_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "UNITECARE_AI_TEXT_SUMMARIZATION_ENABLED",
            "AI_TEXT_SUMMARIZATION_ENABLED",
        ),
    )
    ai_image_document_ocr_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "UNITECARE_AI_IMAGE_DOCUMENT_OCR_ENABLED",
            "AI_IMAGE_DOCUMENT_OCR_ENABLED",
        ),
    )
    ai_impact_summarization_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "UNITECARE_AI_IMPACT_SUMMARIZATION_ENABLED",
            "AI_IMPACT_SUMMARIZATION_ENABLED",
        ),
    )
    ai_need_intake_extraction_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "UNITECARE_AI_NEED_INTAKE_EXTRACTION_ENABLED",
            "AI_NEED_INTAKE_EXTRACTION_ENABLED",
        ),
    )
    ai_need_intake_max_chars: int = Field(
        default=4000,
        ge=200,
        le=10000,
        validation_alias=AliasChoices(
            "UNITECARE_AI_NEED_INTAKE_MAX_CHARS",
            "AI_NEED_INTAKE_MAX_CHARS",
        ),
    )
    ai_allow_paid_models: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "UNITECARE_AI_ALLOW_PAID_MODELS", "AI_ALLOW_PAID_MODELS"
        ),
    )
    ai_allow_billing_upgrade: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "UNITECARE_AI_ALLOW_BILLING_UPGRADE", "AI_ALLOW_BILLING_UPGRADE"
        ),
    )
    ai_allow_automatic_credit_purchase: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "UNITECARE_AI_ALLOW_AUTOMATIC_CREDIT_PURCHASE",
            "AI_ALLOW_AUTOMATIC_CREDIT_PURCHASE",
        ),
    )
    ai_allow_mock_provider: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "UNITECARE_AI_ALLOW_MOCK_PROVIDER", "AI_ALLOW_MOCK_PROVIDER"
        ),
    )
    ai_enabled_providers: str | list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices(
            "UNITECARE_AI_ENABLED_PROVIDERS", "AI_ENABLED_PROVIDERS"
        ),
    )
    groq_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices("GROQ_ENABLED", "UNITECARE_GROQ_ENABLED"),
    )
    gemini_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices("GEMINI_ENABLED", "UNITECARE_GEMINI_ENABLED"),
    )
    openrouter_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "OPENROUTER_ENABLED", "UNITECARE_OPENROUTER_ENABLED"
        ),
    )
    nvidia_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "NVIDIA_ENABLED",
            "UNITECARE_NVIDIA_ENABLED",
            "NVIDIA_NIM_ENABLED",
            "UNITECARE_NVIDIA_NIM_ENABLED",
        ),
    )
    cloudflare_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "CLOUDFLARE_ENABLED",
            "UNITECARE_CLOUDFLARE_ENABLED",
            "CLOUDFLARE_WORKERS_AI_ENABLED",
            "UNITECARE_CLOUDFLARE_WORKERS_AI_ENABLED",
        ),
    )
    ai_allowed_models: str | list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices(
            "UNITECARE_AI_ALLOWED_MODELS", "AI_ALLOWED_MODELS"
        ),
    )
    ai_disabled_models: str | list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices(
            "UNITECARE_AI_DISABLED_MODELS", "AI_DISABLED_MODELS"
        ),
    )
    ai_nvidia_nim_allowed_models: str | list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices(
            "UNITECARE_AI_NVIDIA_NIM_ALLOWED_MODELS", "AI_NVIDIA_NIM_ALLOWED_MODELS"
        ),
    )
    ai_groq_allowed_models: str | list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices(
            "UNITECARE_AI_GROQ_ALLOWED_MODELS", "AI_GROQ_ALLOWED_MODELS"
        ),
    )
    ai_cloudflare_allowed_models: str | list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices(
            "UNITECARE_AI_CLOUDFLARE_ALLOWED_MODELS", "AI_CLOUDFLARE_ALLOWED_MODELS"
        ),
    )
    ai_openrouter_allowed_models: str | list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices(
            "UNITECARE_AI_OPENROUTER_ALLOWED_MODELS", "AI_OPENROUTER_ALLOWED_MODELS"
        ),
    )
    ai_gemini_allowed_models: str | list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices(
            "UNITECARE_AI_GEMINI_ALLOWED_MODELS", "AI_GEMINI_ALLOWED_MODELS"
        ),
    )
    ai_enabled_tasks: str | list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices("UNITECARE_AI_ENABLED_TASKS", "AI_ENABLED_TASKS"),
    )
    ai_disabled_tasks: str | list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices(
            "UNITECARE_AI_DISABLED_TASKS", "AI_DISABLED_TASKS"
        ),
    )
    ai_task_model_overrides: dict[str, str] = Field(
        default_factory=dict,
        validation_alias=AliasChoices(
            "UNITECARE_AI_TASK_MODEL_OVERRIDES", "AI_TASK_MODEL_OVERRIDES"
        ),
    )
    ai_task_routing: dict[str, dict[str, str]] = Field(
        default_factory=dict,
        validation_alias=AliasChoices(
            "UNITECARE_AI_TASK_ROUTING",
            "AI_TASK_ROUTING",
            "UNITECARE_AI_MODEL_ROUTING",
            "AI_MODEL_ROUTING",
        ),
    )
    ai_provider_daily_request_limit: int = Field(
        default=200,
        ge=1,
        le=100000,
        validation_alias=AliasChoices(
            "UNITECARE_AI_PROVIDER_DAILY_REQUEST_LIMIT",
            "AI_PROVIDER_DAILY_REQUEST_LIMIT",
        ),
    )
    ai_nvidia_nim_daily_request_limit: int | None = Field(
        default=None,
        ge=1,
        le=100000,
        validation_alias=AliasChoices(
            "UNITECARE_AI_NVIDIA_NIM_DAILY_REQUEST_LIMIT",
            "AI_NVIDIA_NIM_DAILY_REQUEST_LIMIT",
        ),
    )
    ai_groq_daily_request_limit: int | None = Field(
        default=None,
        ge=1,
        le=100000,
        validation_alias=AliasChoices(
            "UNITECARE_AI_GROQ_DAILY_REQUEST_LIMIT",
            "AI_GROQ_DAILY_REQUEST_LIMIT",
        ),
    )
    ai_cloudflare_daily_request_limit: int | None = Field(
        default=None,
        ge=1,
        le=100000,
        validation_alias=AliasChoices(
            "UNITECARE_AI_CLOUDFLARE_DAILY_REQUEST_LIMIT",
            "AI_CLOUDFLARE_DAILY_REQUEST_LIMIT",
        ),
    )
    ai_openrouter_daily_request_limit: int | None = Field(
        default=50,
        ge=1,
        le=100000,
        validation_alias=AliasChoices(
            "UNITECARE_AI_OPENROUTER_DAILY_REQUEST_LIMIT",
            "AI_OPENROUTER_DAILY_REQUEST_LIMIT",
        ),
    )
    ai_gemini_daily_request_limit: int | None = Field(
        default=None,
        ge=1,
        le=100000,
        validation_alias=AliasChoices(
            "UNITECARE_AI_GEMINI_DAILY_REQUEST_LIMIT",
            "AI_GEMINI_DAILY_REQUEST_LIMIT",
        ),
    )
    ai_task_daily_request_limit: int = Field(
        default=100,
        ge=1,
        le=100000,
        validation_alias=AliasChoices(
            "UNITECARE_AI_TASK_DAILY_REQUEST_LIMIT",
            "AI_TASK_DAILY_REQUEST_LIMIT",
        ),
    )
    ai_max_input_bytes: int = Field(
        default=32768,
        ge=256,
        le=10_485_760,
        validation_alias=AliasChoices(
            "UNITECARE_AI_MAX_INPUT_BYTES", "AI_MAX_INPUT_BYTES"
        ),
    )
    ai_max_output_tokens: int = Field(
        default=1024,
        ge=16,
        le=8192,
        validation_alias=AliasChoices(
            "UNITECARE_AI_MAX_OUTPUT_TOKENS", "AI_MAX_OUTPUT_TOKENS"
        ),
    )
    ai_cooldown_seconds: int = Field(
        default=120,
        ge=1,
        le=3600,
        validation_alias=AliasChoices(
            "UNITECARE_AI_COOLDOWN_SECONDS", "AI_COOLDOWN_SECONDS"
        ),
    )
    ai_cooldown_failure_threshold: int = Field(
        default=3,
        ge=1,
        le=20,
        validation_alias=AliasChoices(
            "UNITECARE_AI_COOLDOWN_FAILURE_THRESHOLD",
            "AI_COOLDOWN_FAILURE_THRESHOLD",
        ),
    )
    ai_max_retries: int = Field(
        default=1,
        ge=0,
        le=3,
        validation_alias=AliasChoices("UNITECARE_AI_MAX_RETRIES", "AI_MAX_RETRIES"),
    )
    ai_openrouter_site_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "OPENROUTER_HTTP_REFERER",
            "UNITECARE_OPENROUTER_HTTP_REFERER",
            "UNITECARE_AI_OPENROUTER_SITE_URL",
            "AI_OPENROUTER_SITE_URL",
        ),
    )
    ai_openrouter_app_name: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "OPENROUTER_APP_TITLE",
            "UNITECARE_OPENROUTER_APP_TITLE",
            "UNITECARE_AI_OPENROUTER_APP_NAME",
            "AI_OPENROUTER_APP_NAME",
        ),
    )
    groq_base_url: str = Field(
        default="https://api.groq.com/openai/v1",
        validation_alias=AliasChoices("GROQ_BASE_URL", "UNITECARE_GROQ_BASE_URL"),
    )
    groq_default_model: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "GROQ_DEFAULT_MODEL", "UNITECARE_GROQ_DEFAULT_MODEL"
        ),
    )
    gemini_default_model: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "GEMINI_DEFAULT_MODEL", "UNITECARE_GEMINI_DEFAULT_MODEL"
        ),
    )
    openrouter_base_url: str = Field(
        default="https://openrouter.ai/api/v1",
        validation_alias=AliasChoices(
            "OPENROUTER_BASE_URL", "UNITECARE_OPENROUTER_BASE_URL"
        ),
    )
    openrouter_default_model: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "OPENROUTER_DEFAULT_MODEL", "UNITECARE_OPENROUTER_DEFAULT_MODEL"
        ),
    )
    nvidia_base_url: str = Field(
        default="https://integrate.api.nvidia.com/v1",
        validation_alias=AliasChoices(
            "NVIDIA_BASE_URL",
            "UNITECARE_NVIDIA_BASE_URL",
            "NVIDIA_NIM_BASE_URL",
            "UNITECARE_NVIDIA_NIM_BASE_URL",
        ),
    )
    nvidia_default_model: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "NVIDIA_DEFAULT_MODEL",
            "UNITECARE_NVIDIA_DEFAULT_MODEL",
            "NVIDIA_NIM_DEFAULT_MODEL",
            "UNITECARE_NVIDIA_NIM_DEFAULT_MODEL",
        ),
    )
    cloudflare_default_model: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "CLOUDFLARE_DEFAULT_MODEL",
            "UNITECARE_CLOUDFLARE_DEFAULT_MODEL",
            "CLOUDFLARE_WORKERS_AI_DEFAULT_MODEL",
            "UNITECARE_CLOUDFLARE_WORKERS_AI_DEFAULT_MODEL",
        ),
    )
    # Isolated configuration boundary for any future self-hosted NVIDIA NIM endpoint
    nvidia_self_hosted_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "NVIDIA_SELF_HOSTED_ENABLED", "UNITECARE_NVIDIA_SELF_HOSTED_ENABLED"
        ),
    )
    nvidia_self_hosted_base_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "NVIDIA_SELF_HOSTED_BASE_URL", "UNITECARE_NVIDIA_SELF_HOSTED_BASE_URL"
        ),
    )
    nvidia_self_hosted_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "NVIDIA_SELF_HOSTED_API_KEY", "UNITECARE_NVIDIA_SELF_HOSTED_API_KEY"
        ),
        repr=False,
        exclude=True,
    )

    # Optional Zero-Cost AI / Semantic / OCR Provider Settings (server-side only)
    ai_provider: str = Field(
        default="local",
        validation_alias=AliasChoices("UNITECARE_AI_PROVIDER", "AI_PROVIDER"),
    )
    ai_model: str | None = Field(
        default=None,
        validation_alias=AliasChoices("UNITECARE_AI_MODEL", "AI_MODEL"),
    )
    ai_embedding_model: str = Field(
        default="gemini-embedding-001",
        validation_alias=AliasChoices(
            "UNITECARE_AI_EMBEDDING_MODEL", "AI_EMBEDDING_MODEL"
        ),
    )
    ai_embedding_output_dimensionality: int = Field(
        default=768,
        ge=128,
        le=3072,
        validation_alias=AliasChoices(
            "UNITECARE_AI_EMBEDDING_DIM", "AI_EMBEDDING_OUTPUT_DIMENSIONALITY"
        ),
    )
    semantic_matching_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "UNITECARE_SEMANTIC_MATCHING_ENABLED", "SEMANTIC_MATCHING_ENABLED"
        ),
    )
    gemini_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("GEMINI_API_KEY", "UNITECARE_GEMINI_API_KEY"),
        repr=False,
        exclude=True,
    )
    nvidia_nim_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "NVIDIA_API_KEY",
            "UNITECARE_NVIDIA_API_KEY",
            "NVIDIA_NIM_API_KEY",
            "UNITECARE_NVIDIA_NIM_API_KEY",
        ),
        repr=False,
        exclude=True,
    )
    groq_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("GROQ_API_KEY", "UNITECARE_GROQ_API_KEY"),
        repr=False,
        exclude=True,
    )
    cloudflare_ai_api_token: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "CLOUDFLARE_AI_API_TOKEN", "UNITECARE_CLOUDFLARE_AI_API_TOKEN"
        ),
        repr=False,
        exclude=True,
    )
    cloudflare_account_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "CLOUDFLARE_ACCOUNT_ID", "UNITECARE_CLOUDFLARE_ACCOUNT_ID"
        ),
        repr=False,
        exclude=True,
    )
    openrouter_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "OPENROUTER_API_KEY", "UNITECARE_OPENROUTER_API_KEY"
        ),
        repr=False,
        exclude=True,
    )
    ai_request_timeout_seconds: float = Field(
        default=8.0,
        ge=0.1,
        le=30.0,
        validation_alias=AliasChoices(
            "UNITECARE_AI_REQUEST_TIMEOUT_SECONDS",
            "AI_REQUEST_TIMEOUT_SECONDS",
        ),
    )

    @model_validator(mode="after")
    def validate_ai_zero_billing_and_mock_safety(self) -> Settings:
        """Enforce strict zero-billing invariants and forbid mock AI in staging/production."""
        if self.ai_allow_mock_provider and (self.is_production or self.is_staging):
            raise ValueError(
                f"Security violation: AI_ALLOW_MOCK_PROVIDER is strictly forbidden in "
                f"'{self.environment}' environment."
            )
        if self.ai_allow_paid_models and (self.is_production or self.is_staging):
            raise ValueError(
                f"Zero-billing policy violation: AI_ALLOW_PAID_MODELS is strictly forbidden in "
                f"'{self.environment}' environment."
            )
        if self.ai_allow_billing_upgrade or self.ai_allow_automatic_credit_purchase:
            raise ValueError(
                "Zero-billing policy violation: AI_ALLOW_BILLING_UPGRADE and "
                "AI_ALLOW_AUTOMATIC_CREDIT_PURCHASE must remain false."
            )
        if self.nvidia_self_hosted_enabled and not (
            self.nvidia_self_hosted_base_url
            and self.nvidia_self_hosted_base_url.strip()
        ):
            raise ValueError(
                "Configuration error: NVIDIA_SELF_HOSTED_BASE_URL must be configured "
                "explicitly when NVIDIA_SELF_HOSTED_ENABLED=true."
            )
        return self

    @model_validator(mode="after")
    def validate_test_token_disclosure(self) -> Settings:
        """Ensure test token disclosure can NEVER be enabled in staging or production."""
        if self.expose_test_tokens and (
            self.is_production or self.is_staging or not self.is_test
        ):
            raise ValueError(
                f"Security violation: EXPOSE_TEST_TOKENS is strictly forbidden in "
                f"'{self.environment}' environment. It may only be enabled when environment is 'test'."
            )
        return self

    @model_validator(mode="after")
    def validate_document_storage_configuration(self) -> Settings:
        """Validate and normalize the selected private document-storage provider."""

        def _strip_quotes(raw: str) -> str:
            cleaned = raw.strip()
            if (
                len(cleaned) >= 2
                and cleaned[0] == cleaned[-1]
                and cleaned[0] in {'"', "'"}
            ):
                cleaned = cleaned[1:-1].strip()
            return cleaned

        if isinstance(self.supabase_url, str):
            cleaned_url = _strip_quotes(self.supabase_url).rstrip("/")
            for suffix in (
                "/storage/v1/object",
                "/storage/v1/bucket",
                "/storage/v1/s3",
                "/storage/v1",
            ):
                if cleaned_url.endswith(suffix):
                    cleaned_url = cleaned_url[: -len(suffix)].rstrip("/")
                    break
            self.supabase_url = cleaned_url or None
        if isinstance(self.supabase_service_role_key, str):
            cleaned_key = _strip_quotes(self.supabase_service_role_key)
            if cleaned_key.lower().startswith("bearer "):
                cleaned_key = cleaned_key[7:].strip()
            self.supabase_service_role_key = cleaned_key or None
        if isinstance(self.supabase_storage_bucket, str):
            self.supabase_storage_bucket = (
                _strip_quotes(self.supabase_storage_bucket) or None
            )

        backend = self.document_storage_backend.strip().lower()
        legacy_backend = self.storage_backend.strip().lower()
        if backend not in {"local", "supabase"}:
            raise ValueError("DOCUMENT_STORAGE_BACKEND must be 'local' or 'supabase'.")
        if backend == "supabase" or legacy_backend == "supabase":
            if not self.supabase_url or not self.supabase_url.startswith("https://"):
                raise ValueError(
                    "SUPABASE_URL must be configured with an HTTPS project URL."
                )
            lower_url = self.supabase_url.lower()
            if (
                "supabase.com/dashboard" in lower_url
                or "app.supabase.com/" in lower_url
            ):
                raise ValueError(
                    "SUPABASE_URL must be the Supabase Project API URL "
                    "(https://<project-ref>.supabase.co), not the dashboard URL."
                )
            if not self.supabase_service_role_key:
                raise ValueError(
                    "SUPABASE_SERVICE_ROLE_KEY is required for private server-side storage."
                )
            if not self.supabase_storage_bucket:
                raise ValueError(
                    "SUPABASE_STORAGE_BUCKET is required for private Supabase storage and "
                    "must match the exact internal bucket ID from Supabase Storage "
                    "(e.g., the internal bucket ID for 'Unite Care Documents')."
                )
        return self

    @model_validator(mode="after")
    def validate_production_secrets(self) -> Settings:
        """Reject insecure default secrets in production."""
        if self.is_production:
            insecure_secret = "unitecare-dev-otp-hmac-secret-change-in-prod-secure-key"
            if (
                not self.otp_hmac_secret
                or self.otp_hmac_secret == insecure_secret
                or len(self.otp_hmac_secret) < 32
            ):
                raise ValueError(
                    "Insecure or missing OTP_HMAC_SECRET in production environment. "
                    "A secure secret of at least 32 characters is required."
                )

            if not self.csrf_secret_key or len(self.csrf_secret_key) < 32:
                raise ValueError(
                    "Missing or insecure CSRF_SECRET_KEY in production. "
                    "A secure secret of at least 32 characters is required."
                )

            if not self.csrf_trusted_origins:
                raise ValueError(
                    "CSRF_TRUSTED_ORIGINS must be configured in production."
                )

            if self.bootstrap_secret and len(self.bootstrap_secret.strip()) < 32:
                raise ValueError(
                    "Insecure UNITECARE_BOOTSTRAP_SECRET in production. "
                    "A secure secret of at least 32 characters is required."
                )

        return self

    @model_validator(mode="after")
    def validate_production_security_configuration(self) -> Settings:
        """Enforce strict production configuration validation."""
        if self.is_production:
            if not self.mfa_encryption_keys:
                raise ValueError(
                    "Production configuration error: MFA encryption keys (MFA_ENCRYPTION_KEYS) "
                    "must be provided."
                )
            if self.mfa_current_key_version not in self.mfa_encryption_keys:
                raise ValueError(
                    f"Production configuration error: Current MFA key version '{self.mfa_current_key_version}' "
                    f"not found in MFA_ENCRYPTION_KEYS."
                )
            for ver, raw_key in self.mfa_encryption_keys.items():
                try:
                    decoded = base64.b64decode(raw_key)
                    if len(decoded) != 32:
                        raise ValueError(
                            f"Key '{ver}' must decode to exactly 32 bytes (got {len(decoded)})."
                        )
                except Exception as exc:
                    raise ValueError(
                        f"Production configuration error: MFA key '{ver}' is not valid 32-byte Base64: {exc}"
                    ) from exc

            if (
                not self.rate_limit_hmac_secret
                or len(self.rate_limit_hmac_secret.strip()) < 32
            ):
                raise ValueError(
                    "Production configuration error: Rate limit HMAC secret (RATE_LIMIT_HMAC_SECRET) "
                    "must be configured with at least 32 characters in production."
                )

            if self.email_backend.strip().lower() in ("console", "memory"):
                raise ValueError(
                    f"Production configuration error: Insecure email backend '{self.email_backend}' "
                    "cannot be used in production."
                )

            if self.otp_delivery_provider.strip().lower() in (
                "unavailable",
                "mock",
                "test",
                "",
            ):
                raise ValueError(
                    f"Production configuration error: Real OTP delivery provider required in production, "
                    f"got '{self.otp_delivery_provider}'."
                )

            if self.otp_delivery_provider.strip().lower() == "textbee" and not (
                self.textbee_api_key and self.textbee_api_key.strip()
            ):
                raise ValueError(
                    "Production configuration error: TEXTBEE_API_KEY must be configured "
                    "when OTP_DELIVERY_PROVIDER is set to 'textbee'."
                )

        return self

    def get_mfa_key_ring(self) -> dict[str, bytes]:
        """Return the decoded 32-byte binary key ring for AES-256-GCM operations."""
        if not self.mfa_encryption_keys:
            # Fallback 32-byte zero key for isolated local development and tests
            return {"v1": b"\x00" * 32}

        ring: dict[str, bytes] = {}
        for ver, key_b64 in self.mfa_encryption_keys.items():
            decoded = base64.b64decode(key_b64)
            if len(decoded) != 32:
                raise ValueError(
                    f"MFA key '{ver}' must be exactly 32 bytes (got {len(decoded)})."
                )
            ring[ver] = decoded
        return ring

    def get_mfa_encryption_key(self, version: str | None = None) -> bytes:
        """Return the active or specified version's 32-byte binary key."""
        target_version = version or self.mfa_current_key_version
        ring = self.get_mfa_key_ring()
        if target_version not in ring:
            raise KeyError(
                f"MFA key version '{target_version}' not found in active key ring."
            )
        return ring[target_version]

    @property
    def is_production(self) -> bool:
        """Return True if the current environment is production."""
        return self.environment.strip().lower() in {"production", "prod"}

    @property
    def is_staging(self) -> bool:
        """Return True if the current environment is staging."""
        return self.environment.strip().lower() in {"staging", "stage"}

    @property
    def is_test(self) -> bool:
        """Return True if the current environment is test."""
        return self.environment.strip().lower() in {"test", "testing"}

    @property
    def can_expose_test_tokens(self) -> bool:
        """Safe property: Never exposed in staging or production.

        Permitted in development or when explicitly enabled in test.
        """
        if self.is_production or self.is_staging:
            return False
        if self.is_test:
            return self.expose_test_tokens
        return self.is_development

    @property
    def is_development(self) -> bool:
        """Return True if the current environment is development."""
        return self.environment.strip().lower() in {"development", "dev"}

    @property
    def docs_url(self) -> str | None:
        """OpenAPI Swagger UI documentation URL (enabled only in development)."""
        return "/docs" if self.is_development else None

    @property
    def redoc_url(self) -> str | None:
        """ReDoc documentation URL (enabled only in development)."""
        return "/redoc" if self.is_development else None

    @property
    def openapi_url(self) -> str | None:
        """OpenAPI schema JSON endpoint URL (enabled only in development)."""
        return "/openapi.json" if self.is_development else None


@lru_cache
def get_settings() -> Settings:
    """Return a cached instance of application settings."""
    return Settings()
