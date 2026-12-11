"""Versioned model pricing, maintained by hand (spec: "maintain versioned
model pricing configuration where manual calculation is required" - no
OpenAI SDK response includes a dollar cost, only token counts).

Verified against public OpenAI pricing pages Dec 2026. **Must be
re-checked before relying on this for real budgeting** - these numbers go
stale the moment OpenAI changes pricing, and this module does not call
out to any live pricing API.
"""

from __future__ import annotations

from dataclasses import dataclass

PRICING_VERSION = "2026-12-dec"


@dataclass(frozen=True)
class ModelPricing:
    input_per_million_usd: float
    output_per_million_usd: float


_GENERATION_PRICING: dict[str, ModelPricing] = {
    "gpt-4o-mini": ModelPricing(input_per_million_usd=0.15, output_per_million_usd=0.60),
}


def estimate_generation_cost_usd(
    model: str, *, prompt_tokens: int | None, completion_tokens: int | None
) -> float | None:
    """Returns `None` - never `0.0` - when the model is unpriced or token
    counts are missing, so an unknown cost is never indistinguishable from
    a genuinely free one.
    """
    pricing = _GENERATION_PRICING.get(model)
    if pricing is None or prompt_tokens is None or completion_tokens is None:
        return None
    return (
        prompt_tokens * pricing.input_per_million_usd
        + completion_tokens * pricing.output_per_million_usd
    ) / 1_000_000
