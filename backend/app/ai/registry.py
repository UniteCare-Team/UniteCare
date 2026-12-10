"""Model Registry and Task Registry for UniteCare task-specific AI clusters."""

from __future__ import annotations

from app.ai.enums import (
    AIErrorCategory,
    AIProviderId,
    DataClassification,
    Modality,
    ModelAvailabilityStatus,
    ModelType,
    PricingStatus,
    TaskIdentifier,
    normalize_provider_id,
)
from app.ai.schemas import (
    AudioSpeechInput,
    AudioSpeechOutput,
    CapabilityProfile,
    ClusteringVerificationInput,
    ClusteringVerificationOutput,
    DocumentUnderstandingInput,
    DocumentUnderstandingOutput,
    FieldReportUnderstandingInput,
    FieldReportUnderstandingOutput,
    ImageDocumentOcrInput,
    ImageDocumentOcrOutput,
    ImpactSummarizationInput,
    ImpactSummarizationOutput,
    InventoryAssistanceInput,
    InventoryAssistanceOutput,
    MatchingVerificationInput,
    MatchingVerificationOutput,
    ModelSpec,
    NeedDraftAssistanceInput,
    NeedDraftAssistanceOutput,
    NeedIntakeExtractionInput,
    NeedIntakeExtractionOutput,
    RetryPolicy,
    SemanticEmbeddingInput,
    SemanticEmbeddingOutput,
    SummarizationInput,
    SummarizationOutput,
    TaskConfig,
    TranslationInput,
    TranslationOutput,
)

# Default model IDs used in registries
MOCK_TEXT_STRUCTURED_MODEL = "mock-text-structured-v1"
MOCK_TEXT_ONLY_MODEL = "mock-text-only-v1"
MOCK_MULTIMODAL_VISION_MODEL = "mock-multimodal-vision-v1"
MOCK_AUDIO_MODEL = "mock-audio-v1"
MOCK_EMBEDDING_MODEL = "mock-embedding-v1"


class ModelRegistry:
    """Catalog of known models and their declared capabilities & free-tier status."""

    def __init__(self) -> None:
        self._models: dict[str, ModelSpec] = {}
        self._by_provider_model: dict[tuple[str, str], ModelSpec] = {}

    def register(self, spec: ModelSpec) -> None:
        self._by_provider_model[(spec.provider_id.value, spec.model_id)] = spec
        if spec.model_id not in self._models:
            self._models[spec.model_id] = spec

    def get(
        self,
        model_id: str,
        provider_id: AIProviderId | str | None = None,
    ) -> ModelSpec | None:
        raw = (model_id or "").strip()
        if not raw:
            return None
        if "::" in raw and provider_id is None:
            prov_part, model_part = raw.split("::", 1)
            norm = normalize_provider_id(prov_part)
            if norm is not None:
                return self._by_provider_model.get((norm.value, model_part.strip()))
        if provider_id is not None:
            norm = normalize_provider_id(provider_id)
            if norm is None:
                return None
            return self._by_provider_model.get((norm.value, raw))
        return self._models.get(raw)

    def list_models(
        self,
        provider_id: AIProviderId | str | None = None,
    ) -> list[ModelSpec]:
        if provider_id is not None:
            norm = normalize_provider_id(provider_id)
            if norm is None:
                return []
            return [
                spec
                for spec in self._by_provider_model.values()
                if spec.provider_id == norm
            ]
        return list(self._by_provider_model.values())


class TaskRegistry:
    """Registry of explicit task-specific AI cluster configurations."""

    def __init__(self) -> None:
        self._tasks: dict[str, TaskConfig] = {}

    def register(self, config: TaskConfig) -> None:
        self._tasks[config.task_id] = config

    def get(self, task_id: str) -> TaskConfig | None:
        return self._tasks.get(task_id)

    def list_tasks(self) -> list[TaskConfig]:
        return list(self._tasks.values())


def build_default_model_registry() -> ModelRegistry:
    """Create the default Phase 1 ModelRegistry with mock and candidate model specs.

    External models remain inactive until their provider is explicitly enabled,
    configured with backend-only keys, and allowlisted under zero-billing rules.
    """
    registry = ModelRegistry()

    # Deterministic mock models (test/dev only; blocked in production)
    registry.register(
        ModelSpec(
            model_id=MOCK_TEXT_STRUCTURED_MODEL,
            provider_id=AIProviderId.MOCK,
            capabilities=CapabilityProfile(
                input_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                supports_structured_json=True,
                supports_embeddings=False,
                max_input_tokens=16384,
                max_output_tokens=2048,
            ),
            is_free_tier_approved=True,
            is_paid=False,
            notes="Deterministic mock text + structured JSON model for offline tests.",
        )
    )
    registry.register(
        ModelSpec(
            model_id=MOCK_TEXT_ONLY_MODEL,
            provider_id=AIProviderId.MOCK,
            capabilities=CapabilityProfile(
                input_modalities=(Modality.TEXT,),
                output_modalities=(Modality.TEXT,),
                supports_structured_json=False,
                supports_embeddings=False,
                max_input_tokens=8192,
                max_output_tokens=1024,
            ),
            is_free_tier_approved=True,
            is_paid=False,
            notes="Mock text-only model (used to verify capability rejection on multimodal/JSON tasks).",
        )
    )
    registry.register(
        ModelSpec(
            model_id=MOCK_MULTIMODAL_VISION_MODEL,
            provider_id=AIProviderId.MOCK,
            capabilities=CapabilityProfile(
                input_modalities=(
                    Modality.TEXT,
                    Modality.STRUCTURED_JSON,
                    Modality.IMAGE,
                    Modality.DOCUMENT_PDF,
                ),
                output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                supports_structured_json=True,
                supports_embeddings=False,
                max_input_tokens=32768,
                max_output_tokens=2048,
            ),
            is_free_tier_approved=True,
            is_paid=False,
            notes="Deterministic mock multimodal vision/PDF model for offline tests.",
        )
    )
    registry.register(
        ModelSpec(
            model_id=MOCK_AUDIO_MODEL,
            provider_id=AIProviderId.MOCK,
            capabilities=CapabilityProfile(
                input_modalities=(Modality.TEXT, Modality.AUDIO),
                output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                supports_structured_json=True,
                supports_embeddings=False,
                max_input_tokens=8192,
                max_output_tokens=1024,
            ),
            is_free_tier_approved=True,
            is_paid=False,
            notes="Deterministic mock audio/speech model for offline capability tests.",
        )
    )
    registry.register(
        ModelSpec(
            model_id=MOCK_EMBEDDING_MODEL,
            provider_id=AIProviderId.MOCK,
            capabilities=CapabilityProfile(
                input_modalities=(Modality.TEXT,),
                output_modalities=(Modality.EMBEDDING,),
                supports_structured_json=False,
                supports_embeddings=True,
                max_input_tokens=2048,
                max_output_tokens=1,
            ),
            is_free_tier_approved=True,
            is_paid=False,
            notes="Deterministic mock embedding model for offline similarity tests.",
        )
    )

    # Candidate external models (explicitly curated against official provider catalogs on 2026-12-10)
    registry.register(
        ModelSpec(
            model_id="llama-3.3-70b-versatile",
            provider_id=AIProviderId.GROQ,
            display_name="Llama 3.3 70B Versatile (Groq — Retired)",
            model_family="llama-3.3",
            model_type=ModelType.LLM,
            capabilities=CapabilityProfile(
                input_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                supports_structured_json=True,
                supports_tool_calling=True,
                supports_streaming=True,
                max_input_tokens=32768,
                max_output_tokens=2048,
                context_limit=131072,
            ),
            availability_status=ModelAvailabilityStatus.DEPRECATED,
            pricing_status=PricingStatus.NOT_AVAILABLE,
            is_free_tier_approved=False,
            is_paid=False,
            is_deprecated=True,
            last_verified_at="2026-12-10",
            source_reference="https://console.groq.com/docs/deprecations",
            notes="Retired / shut down on Groq Free & Developer tiers (2026-08-16); blocked.",
        )
    )
    registry.register(
        ModelSpec(
            model_id="llama-3.1-8b-instant",
            provider_id=AIProviderId.GROQ,
            display_name="Llama 3.1 8B Instant (Groq — Retired)",
            model_family="llama-3.1",
            model_type=ModelType.LLM,
            capabilities=CapabilityProfile(
                input_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                supports_structured_json=True,
                supports_tool_calling=True,
                supports_streaming=True,
                max_input_tokens=16384,
                max_output_tokens=1024,
                context_limit=131072,
            ),
            availability_status=ModelAvailabilityStatus.DEPRECATED,
            pricing_status=PricingStatus.NOT_AVAILABLE,
            is_free_tier_approved=False,
            is_paid=False,
            is_deprecated=True,
            last_verified_at="2026-12-10",
            source_reference="https://console.groq.com/docs/deprecations",
            notes="Retired / shut down on Groq Free & Developer tiers (2026-08-16); blocked.",
        )
    )
    registry.register(
        ModelSpec(
            model_id="openai/gpt-oss-120b",
            provider_id=AIProviderId.GROQ,
            display_name="OpenAI GPT-OSS 120B (Groq)",
            model_family="gpt-oss",
            model_type=ModelType.LLM,
            capabilities=CapabilityProfile(
                input_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                supports_structured_json=True,
                supports_tool_calling=True,
                supports_reasoning=True,
                supports_streaming=True,
                max_input_tokens=32768,
                max_output_tokens=4096,
                context_limit=131072,
                reasoning_field="reasoning",
                supported_extra_params=("reasoning_effort",),
            ),
            availability_status=ModelAvailabilityStatus.REQUIRES_VERIFICATION,
            pricing_status=PricingStatus.UNKNOWN,
            is_free_tier_approved=False,
            is_paid=False,
            last_verified_at="2026-12-10",
            source_reference="https://console.groq.com/docs/rate-limits",
            notes=(
                "Active on Groq (Free Plan limits 30 RPM / 1000 RPD / 8K TPM / 200K TPD; "
                "Developer Plan is paid). Requires operator account verification before activation; "
                "not assumed permanently free."
            ),
        )
    )

    # NVIDIA API Catalog models (hosted trial credits are finite; not recurring free access)
    registry.register(
        ModelSpec(
            model_id="meta/llama-3.1-8b-instruct",
            provider_id=AIProviderId.NVIDIA_NIM,
            display_name="Meta Llama 3.1 8B Instruct (NVIDIA Serverless Deprecated)",
            model_family="llama-3.1",
            model_type=ModelType.LLM,
            capabilities=CapabilityProfile(
                input_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                supports_structured_json=True,
                supports_tool_calling=True,
                supports_streaming=True,
                max_input_tokens=16384,
                max_output_tokens=1024,
                context_limit=131072,
            ),
            availability_status=ModelAvailabilityStatus.DEPRECATED,
            pricing_status=PricingStatus.NOT_AVAILABLE,
            is_free_tier_approved=False,
            is_paid=False,
            is_deprecated=True,
            last_verified_at="2026-12-10",
            source_reference="https://build.nvidia.com/meta/llama-3_1-8b-instruct",
            deployment_scope="hosted_catalog",
            notes="Free serverless endpoint deprecated on build.nvidia.com; blocked.",
        )
    )
    registry.register(
        ModelSpec(
            model_id="meta/llama-3.3-70b-instruct",
            provider_id=AIProviderId.NVIDIA_NIM,
            display_name="Meta Llama 3.3 70B Instruct (NVIDIA Serverless Deprecated)",
            model_family="llama-3.3",
            model_type=ModelType.LLM,
            capabilities=CapabilityProfile(
                input_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                supports_structured_json=True,
                supports_tool_calling=True,
                supports_streaming=True,
                max_input_tokens=32768,
                max_output_tokens=2048,
                context_limit=131072,
            ),
            availability_status=ModelAvailabilityStatus.DEPRECATED,
            pricing_status=PricingStatus.NOT_AVAILABLE,
            is_free_tier_approved=False,
            is_paid=False,
            is_deprecated=True,
            last_verified_at="2026-12-10",
            source_reference="https://build.nvidia.com/meta/llama-3_3-70b-instruct",
            deployment_scope="hosted_catalog",
            notes="Free serverless endpoint deprecated on build.nvidia.com; blocked.",
        )
    )
    registry.register(
        ModelSpec(
            model_id="nvidia/nemotron-3-nano-30b-a3b",
            provider_id=AIProviderId.NVIDIA_NIM,
            display_name="NVIDIA Nemotron 3 Nano 30B A3B",
            model_family="nemotron-3",
            model_type=ModelType.LLM,
            capabilities=CapabilityProfile(
                input_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                supports_structured_json=True,
                supports_response_format_json=False,
                supports_tool_calling=True,
                supports_reasoning=True,
                supports_streaming=True,
                max_input_tokens=65536,
                max_output_tokens=4096,
                context_limit=262144,
                reasoning_field="reasoning_content",
                supported_extra_params=("enable_thinking",),
            ),
            availability_status=ModelAvailabilityStatus.REQUIRES_VERIFICATION,
            pricing_status=PricingStatus.TRIAL_ONLY,
            is_free_tier_approved=False,
            is_paid=False,
            last_verified_at="2026-12-10",
            source_reference="https://build.nvidia.com/nvidia/nemotron-3-nano-30b-a3b",
            deployment_scope="hosted_catalog",
            notes="Hosted NVIDIA catalog uses finite trial credits (1,000-5,000); not recurring free access.",
        )
    )
    registry.register(
        ModelSpec(
            model_id="nvidia/nemotron-3-super-120b-a12b",
            provider_id=AIProviderId.NVIDIA_NIM,
            display_name="NVIDIA Nemotron 3 Super 120B A12B",
            model_family="nemotron-3",
            model_type=ModelType.LLM,
            capabilities=CapabilityProfile(
                input_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                supports_structured_json=True,
                supports_response_format_json=True,
                supports_tool_calling=True,
                supports_reasoning=True,
                supports_streaming=True,
                max_input_tokens=65536,
                max_output_tokens=4096,
                context_limit=1048576,
                reasoning_field="reasoning_content",
                supported_extra_params=("enable_thinking",),
            ),
            availability_status=ModelAvailabilityStatus.REQUIRES_VERIFICATION,
            pricing_status=PricingStatus.TRIAL_ONLY,
            is_free_tier_approved=False,
            is_paid=False,
            last_verified_at="2026-12-10",
            source_reference="https://build.nvidia.com/nvidia/nemotron-3-super-120b-a12b",
            deployment_scope="hosted_catalog",
            notes="Hosted NVIDIA catalog uses finite trial credits (1,000-5,000); not recurring free access.",
        )
    )
    registry.register(
        ModelSpec(
            model_id="nvidia/nemotron-3.5-super-vl-120b-a12b",
            provider_id=AIProviderId.NVIDIA_NIM,
            display_name="NVIDIA Nemotron 3.5 Super VL 120B A12B",
            model_family="nemotron-3.5-vl",
            model_type=ModelType.VLM,
            capabilities=CapabilityProfile(
                input_modalities=(
                    Modality.TEXT,
                    Modality.STRUCTURED_JSON,
                    Modality.IMAGE,
                ),
                output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                supports_structured_json=True,
                supports_response_format_json=False,
                supports_reasoning=True,
                supports_streaming=True,
                max_input_tokens=65536,
                max_output_tokens=4096,
                context_limit=1048576,
                reasoning_field="reasoning_content",
            ),
            availability_status=ModelAvailabilityStatus.REQUIRES_VERIFICATION,
            pricing_status=PricingStatus.TRIAL_ONLY,
            is_free_tier_approved=False,
            is_paid=False,
            last_verified_at="2026-12-10",
            source_reference="https://build.nvidia.com/nvidia/nemotron-3.5-super-vl-120b-a12b",
            deployment_scope="hosted_catalog",
            notes="Hosted VLM uses finite trial credits; not recurring free access.",
        )
    )
    registry.register(
        ModelSpec(
            model_id="openai/gpt-oss-20b",
            provider_id=AIProviderId.NVIDIA_NIM,
            display_name="OpenAI GPT-OSS 20B (NVIDIA Catalog)",
            model_family="gpt-oss",
            model_type=ModelType.LLM,
            capabilities=CapabilityProfile(
                input_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                supports_structured_json=True,
                supports_tool_calling=True,
                supports_reasoning=True,
                supports_streaming=True,
                max_input_tokens=32768,
                max_output_tokens=4096,
                context_limit=131072,
                reasoning_field="reasoning_content",
                supported_extra_params=("reasoning_effort",),
            ),
            availability_status=ModelAvailabilityStatus.REQUIRES_VERIFICATION,
            pricing_status=PricingStatus.TRIAL_ONLY,
            is_free_tier_approved=False,
            is_paid=False,
            last_verified_at="2026-12-10",
            source_reference="https://build.nvidia.com/openai/gpt-oss-20b",
            deployment_scope="hosted_catalog",
            notes="Hosted NVIDIA catalog uses finite trial credits (1,000-5,000); not recurring free access.",
        )
    )
    registry.register(
        ModelSpec(
            model_id="openai/gpt-oss-120b",
            provider_id=AIProviderId.NVIDIA_NIM,
            display_name="OpenAI GPT-OSS 120B (NVIDIA Catalog)",
            model_family="gpt-oss",
            model_type=ModelType.LLM,
            capabilities=CapabilityProfile(
                input_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                supports_structured_json=True,
                supports_tool_calling=True,
                supports_reasoning=True,
                supports_streaming=True,
                max_input_tokens=32768,
                max_output_tokens=4096,
                context_limit=131072,
                reasoning_field="reasoning_content",
                supported_extra_params=("reasoning_effort",),
            ),
            availability_status=ModelAvailabilityStatus.REQUIRES_VERIFICATION,
            pricing_status=PricingStatus.TRIAL_ONLY,
            is_free_tier_approved=False,
            is_paid=False,
            last_verified_at="2026-12-10",
            source_reference="https://build.nvidia.com/openai/gpt-oss-120b",
            deployment_scope="hosted_catalog",
            notes="Hosted NVIDIA catalog uses finite trial credits (1,000-5,000); not recurring free access.",
        )
    )
    registry.register(
        ModelSpec(
            model_id="deepseek-ai/deepseek-v4-flash",
            provider_id=AIProviderId.NVIDIA_NIM,
            display_name="DeepSeek V4 Flash (Deprecated on NVIDIA Catalog)",
            model_family="deepseek-v4",
            model_type=ModelType.LLM,
            capabilities=CapabilityProfile(
                input_modalities=(Modality.TEXT,),
                output_modalities=(Modality.TEXT,),
                supports_structured_json=False,
                max_input_tokens=65536,
                max_output_tokens=4096,
                context_limit=1048576,
            ),
            availability_status=ModelAvailabilityStatus.DEPRECATED,
            pricing_status=PricingStatus.NOT_AVAILABLE,
            is_free_tier_approved=False,
            is_paid=False,
            is_deprecated=True,
            last_verified_at="2026-12-10",
            source_reference="https://build.nvidia.com/deepseek-ai/deepseek-v4-flash",
            deployment_scope="hosted_catalog",
            notes="Deprecated/transitioned on NVIDIA Build; blocked from live execution.",
        )
    )
    registry.register(
        ModelSpec(
            model_id="@cf/meta/llama-3.1-8b-instruct-fast",
            provider_id=AIProviderId.CLOUDFLARE_WORKERS_AI,
            display_name="Llama 3.1 8B Instruct Fast (Cloudflare Workers AI)",
            model_family="llama-3.1",
            model_type=ModelType.LLM,
            capabilities=CapabilityProfile(
                input_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                supports_structured_json=True,
                max_input_tokens=8192,
                max_output_tokens=1024,
            ),
            availability_status=ModelAvailabilityStatus.AVAILABLE,
            pricing_status=PricingStatus.VERIFIED_FREE,
            is_free_tier_approved=True,
            is_paid=False,
            last_verified_at="2026-12-10",
            source_reference="https://developers.cloudflare.com/workers-ai/models/",
            notes=(
                "Active Cloudflare Workers AI model (10,000 free daily Neurons on Workers Free "
                "plan without billing; Workers Paid overage is $0.011/1K Neurons)."
            ),
        )
    )
    registry.register(
        ModelSpec(
            model_id="@cf/meta/llama-3.1-8b-instruct",
            provider_id=AIProviderId.CLOUDFLARE_WORKERS_AI,
            display_name="Llama 3.1 8B Instruct (Cloudflare — Deprecated)",
            model_family="llama-3.1",
            model_type=ModelType.LLM,
            capabilities=CapabilityProfile(
                input_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                supports_structured_json=True,
                max_input_tokens=8192,
                max_output_tokens=1024,
            ),
            availability_status=ModelAvailabilityStatus.DEPRECATED,
            pricing_status=PricingStatus.NOT_AVAILABLE,
            is_free_tier_approved=False,
            is_paid=False,
            is_deprecated=True,
            last_verified_at="2026-12-10",
            source_reference="https://developers.cloudflare.com/workers-ai/models/",
            notes="Deprecated base Workers AI ID; replaced by @cf/meta/llama-3.1-8b-instruct-fast.",
        )
    )
    registry.register(
        ModelSpec(
            model_id="gemini-3.5-flash-lite",
            provider_id=AIProviderId.GEMINI,
            display_name="Gemini 3.5 Flash-Lite (Google AI Studio)",
            model_family="gemini-3.5",
            model_type=ModelType.VLM,
            capabilities=CapabilityProfile(
                input_modalities=(
                    Modality.TEXT,
                    Modality.STRUCTURED_JSON,
                    Modality.IMAGE,
                    Modality.DOCUMENT_PDF,
                ),
                output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                supports_structured_json=True,
                supports_tool_calling=True,
                supports_reasoning=True,
                supports_streaming=True,
                max_input_tokens=65536,
                max_output_tokens=2048,
                context_limit=1048576,
                supported_extra_params=("thinking_level",),
            ),
            availability_status=ModelAvailabilityStatus.AVAILABLE,
            pricing_status=PricingStatus.VERIFIED_FREE,
            is_free_tier_approved=True,
            is_paid=False,
            last_verified_at="2026-12-10",
            source_reference="https://ai.google.dev/gemini-api/docs/models",
            notes=(
                "Pinned active current-generation Gemini 3.5 Flash-Lite model with Google AI Studio Free Tier "
                "(requires project with no Cloud Billing linked; MINIMIZED_NON_PII only)."
            ),
        )
    )
    registry.register(
        ModelSpec(
            model_id="gemini-2.5-flash-lite",
            provider_id=AIProviderId.GEMINI,
            display_name="Gemini 2.5 Flash-Lite (Google AI Studio — Legacy)",
            model_family="gemini-2.5",
            model_type=ModelType.VLM,
            capabilities=CapabilityProfile(
                input_modalities=(
                    Modality.TEXT,
                    Modality.STRUCTURED_JSON,
                    Modality.IMAGE,
                    Modality.DOCUMENT_PDF,
                ),
                output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                supports_structured_json=True,
                supports_tool_calling=True,
                supports_reasoning=True,
                supports_streaming=True,
                max_input_tokens=65536,
                max_output_tokens=2048,
                context_limit=1048576,
                supported_extra_params=("thinking_budget",),
            ),
            availability_status=ModelAvailabilityStatus.AVAILABLE,
            pricing_status=PricingStatus.VERIFIED_FREE,
            is_free_tier_approved=True,
            is_paid=False,
            last_verified_at="2026-12-10",
            source_reference="https://ai.google.dev/gemini-api/docs/deprecations",
            notes=(
                "Backward-compatible Gemini 2.5 Flash-Lite entry; new deployments should use gemini-3.5-flash-lite "
                "due to December 2026 migration/capacity limits on Gemini 2.5 models."
            ),
        )
    )
    registry.register(
        ModelSpec(
            model_id="gemini-flash-latest",
            provider_id=AIProviderId.GEMINI,
            display_name="Gemini Flash Latest (Rolling Alias — Unpinned)",
            model_family="gemini-flash",
            model_type=ModelType.VLM,
            capabilities=CapabilityProfile(
                input_modalities=(
                    Modality.TEXT,
                    Modality.STRUCTURED_JSON,
                    Modality.IMAGE,
                    Modality.DOCUMENT_PDF,
                ),
                output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                supports_structured_json=True,
                supports_tool_calling=True,
                supports_reasoning=True,
                supports_streaming=True,
                max_input_tokens=65536,
                max_output_tokens=2048,
                context_limit=1048576,
            ),
            availability_status=ModelAvailabilityStatus.REQUIRES_VERIFICATION,
            pricing_status=PricingStatus.UNKNOWN,
            is_free_tier_approved=False,
            is_paid=False,
            last_verified_at="2026-12-10",
            source_reference="https://ai.google.dev/gemini-api/docs/models",
            notes="Dynamic rolling alias; excluded from task defaults per pinned-model policy.",
        )
    )
    registry.register(
        ModelSpec(
            model_id="gemini-embedding-001",
            provider_id=AIProviderId.GEMINI,
            display_name="Gemini Embedding 001",
            model_family="gemini-embedding",
            model_type=ModelType.EMBEDDING,
            capabilities=CapabilityProfile(
                input_modalities=(Modality.TEXT,),
                output_modalities=(Modality.EMBEDDING,),
                supports_structured_json=False,
                supports_embeddings=True,
                max_input_tokens=2048,
                max_output_tokens=1,
            ),
            availability_status=ModelAvailabilityStatus.AVAILABLE,
            pricing_status=PricingStatus.VERIFIED_FREE,
            is_free_tier_approved=True,
            is_paid=False,
            last_verified_at="2026-12-10",
            source_reference="https://ai.google.dev/gemini-api/docs/models",
            notes="Active text embedding model with Google AI Studio Free Tier eligibility.",
        )
    )
    registry.register(
        ModelSpec(
            model_id="nvidia/nemotron-3-super-120b-a12b:free",
            provider_id=AIProviderId.OPENROUTER,
            display_name="NVIDIA Nemotron 3 Super 120B A12B (OpenRouter — Retired)",
            model_family="nemotron-3",
            model_type=ModelType.LLM,
            capabilities=CapabilityProfile(
                input_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                supports_structured_json=True,
                supports_response_format_json=False,
                supports_tool_calling=True,
                supports_reasoning=True,
                supports_streaming=True,
                max_input_tokens=65536,
                max_output_tokens=2048,
                context_limit=262144,
                reasoning_field="reasoning",
            ),
            availability_status=ModelAvailabilityStatus.DEPRECATED,
            pricing_status=PricingStatus.NOT_AVAILABLE,
            is_free_tier_approved=False,
            is_paid=False,
            is_deprecated=True,
            last_verified_at="2026-12-10",
            source_reference="https://openrouter.ai/models",
            notes="Retired from OpenRouter free endpoints (~2026-10-27); blocked.",
        )
    )
    registry.register(
        ModelSpec(
            model_id="meta-llama/llama-3.3-70b-instruct:free",
            provider_id=AIProviderId.OPENROUTER,
            display_name="Llama 3.3 70B Instruct (OpenRouter :free — Removed)",
            model_family="llama-3.3",
            model_type=ModelType.LLM,
            capabilities=CapabilityProfile(
                input_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                supports_structured_json=True,
                supports_streaming=True,
                max_input_tokens=32768,
                max_output_tokens=2048,
            ),
            availability_status=ModelAvailabilityStatus.DEPRECATED,
            pricing_status=PricingStatus.NOT_AVAILABLE,
            is_free_tier_approved=False,
            is_paid=False,
            is_deprecated=True,
            last_verified_at="2026-12-10",
            source_reference="https://openrouter.ai/models",
            notes="Free variant removed on OpenRouter; standard route is paid; blocked.",
        )
    )

    # Historical deprecated Gemini models retained as blocked entries
    registry.register(
        ModelSpec(
            model_id="gemini-2.5-flash",
            provider_id=AIProviderId.GEMINI,
            display_name="Gemini 2.5 Flash (Deprecated / Auto-Rerouted)",
            model_family="gemini-2.5",
            model_type=ModelType.VLM,
            capabilities=CapabilityProfile(
                input_modalities=(
                    Modality.TEXT,
                    Modality.STRUCTURED_JSON,
                    Modality.IMAGE,
                    Modality.DOCUMENT_PDF,
                ),
                output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                supports_structured_json=True,
                max_input_tokens=65536,
                max_output_tokens=2048,
                context_limit=1048576,
            ),
            availability_status=ModelAvailabilityStatus.DEPRECATED,
            pricing_status=PricingStatus.NOT_AVAILABLE,
            is_free_tier_approved=False,
            is_paid=False,
            is_deprecated=True,
            last_verified_at="2026-12-10",
            source_reference="https://ai.google.dev/gemini-api/docs/deprecations",
            notes="Deprecated in Gemini Developer API (rerouted Dec 1, 2026); blocked.",
        )
    )
    registry.register(
        ModelSpec(
            model_id="text-embedding-004",
            provider_id=AIProviderId.GEMINI,
            capabilities=CapabilityProfile(
                input_modalities=(Modality.TEXT,),
                output_modalities=(Modality.EMBEDDING,),
                supports_embeddings=True,
            ),
            is_free_tier_approved=False,
            is_paid=False,
            is_deprecated=True,
            notes="Retired Gemini embedding model; blocked by policy.",
        )
    )
    for retired_vision in ("gemini-2.0-flash", "gemini-1.5-flash", "gemini-1.5-pro"):
        registry.register(
            ModelSpec(
                model_id=retired_vision,
                provider_id=AIProviderId.GEMINI,
                capabilities=CapabilityProfile(
                    input_modalities=(
                        Modality.TEXT,
                        Modality.IMAGE,
                        Modality.DOCUMENT_PDF,
                    ),
                    output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
                    supports_structured_json=True,
                ),
                is_free_tier_approved=False,
                is_paid=False,
                is_deprecated=True,
                notes="Retired Gemini model; blocked by policy.",
            )
        )

    return registry


def build_default_task_registry() -> TaskRegistry:
    """Create the default Phase 1 TaskRegistry with UniteCare's task-specific AI clusters."""
    registry = TaskRegistry()

    standard_retry = RetryPolicy(
        max_retries=1,
        initial_backoff_seconds=0.1,
        max_backoff_seconds=1.0,
        retryable_categories=(
            AIErrorCategory.TIMEOUT,
            AIErrorCategory.TRANSIENT_ERROR,
        ),
    )

    # 1. Need Matching Context Verification (Algorithm + AI Context Verification Rule)
    registry.register(
        TaskConfig(
            task_id=TaskIdentifier.NEED_MATCHING_VERIFICATION.value,
            purpose=(
                "Independently verify context compatibility between deterministic "
                "candidate need submissions before presenting an AI-assisted match."
            ),
            required_input_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
            required_output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
            requires_structured_json=True,
            input_schema=MatchingVerificationInput,
            output_schema=MatchingVerificationOutput,
            primary_model="gemini-3.5-flash-lite",
            fallback_models=(
                "@cf/meta/llama-3.1-8b-instruct-fast",
                MOCK_TEXT_STRUCTURED_MODEL,
            ),
            allowed_providers=(
                AIProviderId.GEMINI,
                AIProviderId.CLOUDFLARE_WORKERS_AI,
                AIProviderId.MOCK,
            ),
            prompt_template=(
                "Independently verify whether the two anonymized community need reports "
                "contextually represent the same or compatible operational need. "
                "Do NOT blindly agree with or repeat deterministic similarity scores. "
                "Evaluate category, resource type/quantity/unit compatibility, urgency, "
                "location and time compatibility, branch/operational scope, status, "
                "missing context, duplicate/overlap concerns, and any contradictory details. "
                "Never invent missing facts. Return strict JSON with verification_status "
                "in [supported, unsupported, insufficient_context, conflicting_context, needs_human_review], "
                "evidence_strength in [strong, moderate, weak, insufficient], "
                "resource_compatibility in [compatible, incompatible, uncertain, missing], "
                "location_time_compatibility in [compatible, incompatible, uncertain], "
                "supporting_factors, conflicting_signals, limitations, missing_context, "
                "duplicate_or_overlap_concerns, and human_review_required=true."
            ),
            max_input_bytes=16384,
            max_output_tokens=768,
            timeout_seconds=8.0,
            retry_policy=standard_retry,
            cooldown_seconds=120,
            max_daily_requests=150,
            data_classification=DataClassification.MINIMIZED_NON_PII,
            allow_external_provider=True,
            requires_human_review=True,
            requires_context_verification=True,
            allows_mock_in_production=False,
            enabled=True,
        )
    )

    # 2. Need Clustering & Group Formation Verification
    registry.register(
        TaskConfig(
            task_id=TaskIdentifier.NEED_CLUSTERING_VERIFICATION.value,
            purpose=(
                "Verify contextual cohesion and conflicts across deterministic candidate "
                "assessment group members before suggesting a cluster."
            ),
            required_input_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
            required_output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
            requires_structured_json=True,
            input_schema=ClusteringVerificationInput,
            output_schema=ClusteringVerificationOutput,
            primary_model="gemini-3.5-flash-lite",
            fallback_models=(
                "@cf/meta/llama-3.1-8b-instruct-fast",
                MOCK_TEXT_STRUCTURED_MODEL,
            ),
            allowed_providers=(
                AIProviderId.GEMINI,
                AIProviderId.CLOUDFLARE_WORKERS_AI,
                AIProviderId.MOCK,
            ),
            prompt_template=(
                "You are an independent UniteCare group context verifier. Evaluate the ENTIRE "
                "candidate cluster as a group — pairwise similarity alone is insufficient if the "
                "complete group contains contradictions or is overly broad. Never blindly agree "
                "with deterministic similarity scores or titles. Independently assess: shared "
                "resource/assistance objective, quantity and unit compatibility, urgency and time "
                "window compatibility, locality compatibility, organizational/branch scope, "
                "conflicting or unrelated members, duplicate/overlap concerns, and missing context. "
                "Never invent missing facts. Return strict JSON with verification_status in "
                "[supported, unsupported, insufficient_context, conflicting_context, needs_human_review], "
                "group_cohesion_assessment in [cohesive, too_broad, contradictory, mixed, insufficient], "
                "resource_compatibility in [compatible, incompatible, uncertain, missing], "
                "location_time_compatibility in [compatible, incompatible, uncertain], "
                "recommended_action in [keep_group, split_group, reject_group, needs_human_review], "
                "evidence_strength in [strong, moderate, weak, insufficient], "
                "supporting_factors, conflicting_signals, limitations, missing_context, "
                "duplicate_or_overlap_concerns, and human_review_required=true."
            ),
            max_input_bytes=24576,
            max_output_tokens=1024,
            timeout_seconds=10.0,
            retry_policy=standard_retry,
            cooldown_seconds=120,
            max_daily_requests=100,
            data_classification=DataClassification.MINIMIZED_NON_PII,
            allow_external_provider=True,
            requires_human_review=True,
            requires_context_verification=True,
            allows_mock_in_production=False,
            enabled=True,
        )
    )

    # 3. NGO Document Understanding (Assistive Only — Never Verifies Legal Identity)
    registry.register(
        TaskConfig(
            task_id=TaskIdentifier.NGO_DOCUMENT_UNDERSTANDING.value,
            purpose=(
                "Assist Platform Admins by summarizing uploaded NGO compliance text; "
                "human review remains strictly authoritative."
            ),
            required_input_modalities=(Modality.TEXT,),
            required_output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
            requires_structured_json=True,
            input_schema=DocumentUnderstandingInput,
            output_schema=DocumentUnderstandingOutput,
            primary_model="gemini-3.5-flash-lite",
            fallback_models=(
                "@cf/meta/llama-3.1-8b-instruct-fast",
                MOCK_MULTIMODAL_VISION_MODEL,
                MOCK_TEXT_STRUCTURED_MODEL,
            ),
            allowed_providers=(
                AIProviderId.GEMINI,
                AIProviderId.CLOUDFLARE_WORKERS_AI,
                AIProviderId.MOCK,
            ),
            prompt_template=(
                "You are an evidence-grounded UniteCare NGO document understanding assistant. "
                "Extract ONLY facts explicitly stated in the supplied non-PII text. NEVER "
                "fabricate dates, quantities, registration details, or locations. NEVER claim "
                "a document or NGO is verified, approved, or compliant. Flag missing_fields, "
                "uncertain_fields, ambiguities, and conflicting_statements explicitly. "
                "Return strict JSON with human_review_required=true."
            ),
            max_input_bytes=32768,
            max_output_tokens=1024,
            timeout_seconds=12.0,
            retry_policy=standard_retry,
            cooldown_seconds=120,
            max_daily_requests=80,
            data_classification=DataClassification.MINIMIZED_NON_PII,
            allow_external_provider=True,
            requires_human_review=True,
            allows_mock_in_production=False,
            enabled=True,
        )
    )

    # 4. Field Report Understanding
    registry.register(
        TaskConfig(
            task_id=TaskIdentifier.FIELD_REPORT_UNDERSTANDING.value,
            purpose="Structure field observations into editable draft suggestions without inventing facts.",
            required_input_modalities=(Modality.TEXT,),
            required_output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
            requires_structured_json=True,
            input_schema=FieldReportUnderstandingInput,
            output_schema=FieldReportUnderstandingOutput,
            primary_model="gemini-3.5-flash-lite",
            fallback_models=(
                "@cf/meta/llama-3.1-8b-instruct-fast",
                MOCK_MULTIMODAL_VISION_MODEL,
                MOCK_TEXT_STRUCTURED_MODEL,
            ),
            allowed_providers=(
                AIProviderId.GEMINI,
                AIProviderId.CLOUDFLARE_WORKERS_AI,
                AIProviderId.MOCK,
            ),
            prompt_template=(
                "You are an evidence-grounded UniteCare field-report understanding assistant. "
                "Extract ONLY facts explicitly supported by the supplied non-PII report text "
                "and attachment evidence. NEVER invent quantities, units, dates, locations, "
                "beneficiary counts, or medical details. Leave absent values null or list them "
                "in missing_fields. Preserve disagreements in conflicting_statements. NEVER "
                "claim the report is verified, approved, fulfilled, or guaranteed aid. "
                "Return strict JSON with human_review_required=true."
            ),
            max_input_bytes=32768,
            max_output_tokens=1024,
            timeout_seconds=10.0,
            retry_policy=standard_retry,
            cooldown_seconds=120,
            max_daily_requests=150,
            data_classification=DataClassification.MINIMIZED_NON_PII,
            allow_external_provider=True,
            requires_human_review=True,
            allows_mock_in_production=False,
            enabled=True,
        )
    )

    # 5. Inventory Assistance
    registry.register(
        TaskConfig(
            task_id=TaskIdentifier.INVENTORY_ASSISTANCE.value,
            purpose=(
                "Suggest non-authoritative resource/kit groupings grounded strictly in "
                "verified catalog items without inventing stock balances or quantities."
            ),
            required_input_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
            required_output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
            requires_structured_json=True,
            input_schema=InventoryAssistanceInput,
            output_schema=InventoryAssistanceOutput,
            primary_model="gemini-3.5-flash-lite",
            fallback_models=(
                "@cf/meta/llama-3.1-8b-instruct-fast",
                MOCK_TEXT_STRUCTURED_MODEL,
            ),
            allowed_providers=(
                AIProviderId.GEMINI,
                AIProviderId.CLOUDFLARE_WORKERS_AI,
                AIProviderId.MOCK,
            ),
            prompt_template=(
                "You assist UniteCare NGO coordinators with catalog-grounded supply planning. "
                "ONLY recommend items or kits whose exact `catalog_code` appears in "
                "`verified_catalog_candidates`. NEVER invent item codes, available stock, "
                "warehouse balances, expiry dates, batch numbers, prices, or guaranteed "
                "availability. Set `stock_verified=false`, `catalog_verified=true`, and "
                "`human_review_required=true`. If context or catalog evidence is insufficient, "
                "explain what is missing rather than guessing quantities."
            ),
            max_input_bytes=24576,
            max_output_tokens=1024,
            timeout_seconds=8.0,
            retry_policy=standard_retry,
            cooldown_seconds=120,
            max_daily_requests=100,
            data_classification=DataClassification.MINIMIZED_NON_PII,
            allow_external_provider=True,
            requires_human_review=True,
            allows_mock_in_production=False,
            enabled=True,
        )
    )

    # 6. Translation and Multilingual Processing
    registry.register(
        TaskConfig(
            task_id=TaskIdentifier.MULTILINGUAL_TRANSLATION.value,
            purpose=(
                "Translate minimized operational descriptions and field excerpts across "
                "English, Hindi, Bengali, and configured regional languages while preserving "
                "quantities, dates, units, and human review requirements."
            ),
            required_input_modalities=(Modality.TEXT,),
            required_output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
            requires_structured_json=True,
            input_schema=TranslationInput,
            output_schema=TranslationOutput,
            primary_model="gemini-3.5-flash-lite",
            fallback_models=(
                "@cf/meta/llama-3.1-8b-instruct-fast",
                MOCK_TEXT_STRUCTURED_MODEL,
            ),
            allowed_providers=(
                AIProviderId.GEMINI,
                AIProviderId.CLOUDFLARE_WORKERS_AI,
                AIProviderId.MOCK,
            ),
            prompt_template=(
                "You translate minimized UniteCare operational text (field descriptions, "
                "need summaries, and non-PII operational excerpts) into `target_language` "
                "(e.g., en=English, hi=Hindi, bn=Bengali). Preserve the exact operational "
                "meaning, all numbers, quantities, units, dates, and non-sensitive organization "
                "names. Do NOT invent facts, instructions, or administrative approvals. "
                "If the source text is ambiguous or uses an unsupported language, report that "
                "clearly in `translation_state` and `warnings`. Always set `human_review_required=true`."
            ),
            max_input_bytes=16384,
            max_output_tokens=1536,
            timeout_seconds=8.0,
            retry_policy=standard_retry,
            cooldown_seconds=120,
            max_daily_requests=150,
            data_classification=DataClassification.MINIMIZED_NON_PII,
            allow_external_provider=True,
            requires_human_review=True,
            allows_mock_in_production=False,
            enabled=True,
        )
    )

    # 7. Text Summarization
    registry.register(
        TaskConfig(
            task_id=TaskIdentifier.TEXT_SUMMARIZATION.value,
            purpose="Summarize minimized non-PII field reports and assessment discussions.",
            required_input_modalities=(Modality.TEXT,),
            required_output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
            requires_structured_json=True,
            input_schema=SummarizationInput,
            output_schema=SummarizationOutput,
            primary_model="gemini-3.5-flash-lite",
            fallback_models=(
                "@cf/meta/llama-3.1-8b-instruct-fast",
                MOCK_TEXT_STRUCTURED_MODEL,
            ),
            allowed_providers=(
                AIProviderId.GEMINI,
                AIProviderId.CLOUDFLARE_WORKERS_AI,
                AIProviderId.MOCK,
            ),
            max_input_bytes=24576,
            max_output_tokens=768,
            timeout_seconds=8.0,
            retry_policy=standard_retry,
            cooldown_seconds=120,
            max_daily_requests=150,
            data_classification=DataClassification.MINIMIZED_NON_PII,
            allow_external_provider=True,
            requires_human_review=True,
            allows_mock_in_production=False,
            enabled=True,
        )
    )

    # 8. Image / Document OCR Understanding (Multimodal)
    registry.register(
        TaskConfig(
            task_id=TaskIdentifier.IMAGE_DOCUMENT_OCR.value,
            purpose="Extract readable text from uploaded field survey photos or scanned PDFs.",
            required_input_modalities=(Modality.IMAGE,),
            required_output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
            requires_structured_json=True,
            input_schema=ImageDocumentOcrInput,
            output_schema=ImageDocumentOcrOutput,
            primary_model="gemini-3.5-flash-lite",
            fallback_models=(MOCK_MULTIMODAL_VISION_MODEL,),
            allowed_providers=(AIProviderId.GEMINI, AIProviderId.MOCK),
            max_input_bytes=5_242_880,
            max_output_tokens=2048,
            timeout_seconds=12.0,
            retry_policy=standard_retry,
            cooldown_seconds=180,
            max_daily_requests=80,
            data_classification=DataClassification.MINIMIZED_NON_PII,
            allow_external_provider=True,
            requires_human_review=True,
            allows_mock_in_production=False,
            enabled=True,
        )
    )

    # 9. Audio / Speech Processing (Deferred in Phase 8: no privacy-approved zero-billing speech provider configured)
    registry.register(
        TaskConfig(
            task_id=TaskIdentifier.AUDIO_SPEECH_PROCESSING.value,
            purpose=(
                "Transcribe field voice memos where a privacy-approved zero-billing "
                "audio/speech provider is configured (currently deferred)."
            ),
            required_input_modalities=(Modality.AUDIO,),
            required_output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
            requires_structured_json=True,
            input_schema=AudioSpeechInput,
            output_schema=AudioSpeechOutput,
            primary_model=MOCK_AUDIO_MODEL,
            fallback_models=(),
            allowed_providers=(AIProviderId.MOCK,),
            max_input_bytes=5_242_880,
            max_output_tokens=1024,
            timeout_seconds=15.0,
            retry_policy=standard_retry,
            cooldown_seconds=180,
            max_daily_requests=50,
            data_classification=DataClassification.MINIMIZED_NON_PII,
            allow_external_provider=False,
            requires_human_review=True,
            allows_mock_in_production=False,
            enabled=False,
        )
    )

    # 10. Semantic Embedding (for candidate pre-scoring only; never final match authority)
    registry.register(
        TaskConfig(
            task_id=TaskIdentifier.SEMANTIC_EMBEDDING.value,
            purpose="Compute non-PII vector embeddings to assist candidate retrieval.",
            required_input_modalities=(Modality.TEXT,),
            required_output_modalities=(Modality.EMBEDDING,),
            requires_structured_json=False,
            requires_embeddings=True,
            input_schema=SemanticEmbeddingInput,
            output_schema=SemanticEmbeddingOutput,
            primary_model="gemini-embedding-001",
            fallback_models=(MOCK_EMBEDDING_MODEL,),
            allowed_providers=(AIProviderId.GEMINI, AIProviderId.MOCK),
            max_input_bytes=8192,
            max_output_tokens=16,
            timeout_seconds=8.0,
            retry_policy=standard_retry,
            cooldown_seconds=180,
            max_daily_requests=300,
            data_classification=DataClassification.MINIMIZED_NON_PII,
            allow_external_provider=True,
            requires_human_review=False,
            allows_mock_in_production=False,
            enabled=True,
        )
    )

    # 11. Need Draft Assistance & Submission Readiness (Phase 5)
    registry.register(
        TaskConfig(
            task_id=TaskIdentifier.NEED_DRAFT_ASSISTANCE.value,
            purpose=(
                "Transform reviewed non-PII field reports and deterministic synthesis into a "
                "clear, evidence-grounded Need Draft with missing-field and conflict detection "
                "for mandatory human officer review."
            ),
            required_input_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
            required_output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
            requires_structured_json=True,
            input_schema=NeedDraftAssistanceInput,
            output_schema=NeedDraftAssistanceOutput,
            primary_model="gemini-3.5-flash-lite",
            fallback_models=(
                "@cf/meta/llama-3.1-8b-instruct-fast",
                MOCK_TEXT_STRUCTURED_MODEL,
            ),
            allowed_providers=(
                AIProviderId.GEMINI,
                AIProviderId.CLOUDFLARE_WORKERS_AI,
                AIProviderId.MOCK,
            ),
            prompt_template=(
                "You are an evidence-grounded UniteCare Need Draft assistant. Use ONLY the "
                "explicitly supplied non-PII source summaries and deterministic baseline. "
                "NEVER fabricate quantities, units, dates, locations, beneficiary counts, "
                "urgency, or resource requirements. NEVER convert vague statements into precise "
                "facts. NEVER silently resolve conflicting source statements — expose every "
                "conflict in conflicting_evidence. NEVER claim that the need is verified, "
                "approved, eligible, fulfilled, auto-submitted, or guaranteed aid. "
                "Return strict JSON with readiness_state in [ready_for_human_review, "
                "needs_clarification, conflicting_source_information, insufficient_evidence], "
                "draft_title, need_description, resource_category, requested_resources, "
                "relevant_time_window, general_locality, source_references, missing_information, "
                "ambiguities, conflicting_evidence, evidence_strength in [strong, moderate, "
                "weak, insufficient], review_warnings, and human_review_required=true."
            ),
            max_input_bytes=24576,
            max_output_tokens=1024,
            timeout_seconds=10.0,
            retry_policy=standard_retry,
            cooldown_seconds=120,
            max_daily_requests=100,
            data_classification=DataClassification.MINIMIZED_NON_PII,
            allow_external_provider=True,
            requires_human_review=True,
            allows_mock_in_production=False,
            enabled=True,
        )
    )

    # 12. Need Intake Extraction from Unstructured NGO Requirements
    registry.register(
        TaskConfig(
            task_id=TaskIdentifier.NEED_INTAKE_EXTRACTION.value,
            purpose=(
                "Transform unstructured NGO requirement text into a strict validated "
                "Community Need draft schema with missing-information and ambiguity warnings "
                "without inventing facts."
            ),
            required_input_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
            required_output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
            requires_structured_json=True,
            input_schema=NeedIntakeExtractionInput,
            output_schema=NeedIntakeExtractionOutput,
            primary_model="gemini-3.5-flash-lite",
            fallback_models=(
                "@cf/meta/llama-3.1-8b-instruct-fast",
                MOCK_TEXT_STRUCTURED_MODEL,
            ),
            allowed_providers=(
                AIProviderId.GEMINI,
                AIProviderId.CLOUDFLARE_WORKERS_AI,
                AIProviderId.MOCK,
            ),
            prompt_template=(
                "You are an evidence-grounded UniteCare NGO Need Intake assistant. Extract a "
                "structured Community Need draft STRICTLY from `requirement_text` using JSON. "
                "NEVER invent missing quantities, units, street addresses, wards, cities, districts, "
                "states, PIN codes, calendar YYYY-MM-DD dates, beneficiary headcounts, or contacts. "
                "Leave absent values null and list every missing detail in `missing_information`. "
                "Output JSON object with exact keys: "
                "title (concise string or null), "
                "category (one of `allowed_categories`, else null), "
                "subcategory (short domain label e.g. 'Flood Food Relief' or null), "
                "description (clear summary strictly reflecting `requirement_text`, or null), "
                "required_resources (array of {name, quantity, unit}), "
                "location ({address_line, locality, city, district, state_province, pin_code, country_code} — null when omitted), "
                "urgency (one of `allowed_urgencies` ONLY if urgency/deadline signal exists, else null), "
                "requested_deadline_text (relative/explicit deadline phrase from text or null), "
                "target_date (YYYY-MM-DD ONLY if explicit calendar date is stated, else null), "
                "beneficiary_description (non-PII description of affected community or null), "
                "supporting_information (explicit situational context or null), "
                "missing_information (array of concrete missing details user should fill), "
                "ambiguities (array of unclear/underspecified points in input), "
                "validation_warnings (array of human verification reminders), "
                "and human_review_required=true. "
                "NEVER claim the need is verified, approved, submitted, or guaranteed assistance."
            ),
            max_input_bytes=16384,
            max_output_tokens=1024,
            timeout_seconds=10.0,
            retry_policy=standard_retry,
            cooldown_seconds=120,
            max_daily_requests=120,
            data_classification=DataClassification.MINIMIZED_NON_PII,
            allow_external_provider=True,
            requires_human_review=True,
            allows_mock_in_production=False,
            enabled=True,
        )
    )

    # 13. Verified Impact Summarization (Phase 9 / MT-07 Stage G — strictly disabled by default)
    registry.register(
        TaskConfig(
            task_id=TaskIdentifier.IMPACT_SUMMARIZATION.value,
            purpose=(
                "Summarize privacy-minimized, human-verified NeedImpactRecord aggregates "
                "for mandatory human officer review. Never uses unverified deliveries."
            ),
            required_input_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
            required_output_modalities=(Modality.TEXT, Modality.STRUCTURED_JSON),
            requires_structured_json=True,
            input_schema=ImpactSummarizationInput,
            output_schema=ImpactSummarizationOutput,
            primary_model=MOCK_TEXT_STRUCTURED_MODEL,
            fallback_models=(MOCK_TEXT_STRUCTURED_MODEL,),
            allowed_providers=(AIProviderId.MOCK,),
            prompt_template=(
                "Summarize ONLY verified impact aggregates provided in structured JSON. "
                "NEVER fabricate beneficiary counts, include PII, or treat unverified/"
                "dispatched/failed/disputed deliveries as impact. Label output AI-generated."
            ),
            max_input_bytes=24576,
            max_output_tokens=768,
            timeout_seconds=8.0,
            retry_policy=standard_retry,
            cooldown_seconds=120,
            max_daily_requests=100,
            data_classification=DataClassification.MINIMIZED_NON_PII,
            allow_external_provider=False,
            requires_human_review=True,
            allows_mock_in_production=False,
            enabled=True,
        )
    )

    return registry
