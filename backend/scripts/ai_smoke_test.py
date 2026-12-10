"""Manually invoked, single-request synthetic smoke-test CLI for UniteCare AI providers.

Usage (on backend host with secrets already configured in environment):
    cd backend
    uv run python -m scripts.ai_smoke_test --provider nvidia --model nvidia/nemotron-3-nano-30b-a3b
"""

from __future__ import annotations

import argparse
import json
import sys

from app.ai.smoke_test import (
    DEFAULT_SYNTHETIC_SMOKE_PROMPT,
    SmokeTestRequest,
    run_controlled_provider_smoke_test,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Run ONE synthetic, zero-billing-verified smoke-test request for an "
            "explicitly enabled AI provider and model."
        )
    )
    parser.add_argument(
        "--provider",
        required=True,
        help="Explicit provider ID: groq | gemini | openrouter | nvidia",
    )
    parser.add_argument(
        "--model",
        required=True,
        help="Explicit verified_free model ID from ModelRegistry",
    )
    parser.add_argument(
        "--prompt",
        default=DEFAULT_SYNTHETIC_SMOKE_PROMPT,
        help="Optional synthetic non-PII prompt (default safe synthetic drill text)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=8.0,
        help="Strict request timeout in seconds (1.0 - 15.0)",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=64,
        help="Strict max output tokens (16 - 128)",
    )
    args = parser.parse_args(argv)

    req = SmokeTestRequest(
        provider=args.provider,
        model=args.model,
        synthetic_prompt=args.prompt,
        timeout_seconds=args.timeout,
        max_output_tokens=args.max_tokens,
    )
    result = run_controlled_provider_smoke_test(req)
    print(json.dumps(result.model_dump(mode="json"), indent=2))
    return 0 if result.success else 1


if __name__ == "__main__":
    sys.exit(main())
