# Indicative USD price per 1M tokens (input, output) per model — update if the
# provider's published pricing changes. A model not listed here returns an unknown
# cost (None) rather than guessing, consistent with the app's zero-hallucination
# principle: an admin should never see a $ figure that wasn't actually computed.
PRICING_USD_PER_1M_TOKENS: dict[str, tuple[float, float]] = {
    "gemini-3.1-flash-lite": (0.0375, 0.15),
    "gemini-2.0-flash": (0.10, 0.40),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
}

# Discounted price per 1M cached (prompt-cache-hit) input tokens — only for models with
# a confirmed automatic caching discount (OpenAI: 50% off standard input). A model
# absent here bills all its input tokens at the full rate even if cached_tokens is
# passed in, rather than guessing a discount that was never verified.
CACHED_INPUT_PRICING_USD_PER_1M_TOKENS: dict[str, float] = {
    "gpt-4o-mini": 0.075,
    "gpt-4o": 1.25,
}

def compute_cost_usd(
    model: str,
    prompt_tokens: int | None,
    completion_tokens: int | None,
    cached_tokens: int | None = None,
) -> float | None:
    """USD cost for one turn, or None if the model's price isn't known or token counts
    weren't reported by the provider — never estimated from the total alone. When the
    provider reports prompt-cache-hit tokens (cached_tokens) and this model has a known
    cached price, that portion of prompt_tokens is billed at the discounted rate instead
    of the standard input rate."""
    pricing = PRICING_USD_PER_1M_TOKENS.get(model)
    if pricing is None or prompt_tokens is None or completion_tokens is None:
        return None
    input_price_per_1m, output_price_per_1m = pricing

    cached = min(cached_tokens or 0, prompt_tokens)
    cached_price_per_1m = CACHED_INPUT_PRICING_USD_PER_1M_TOKENS.get(model)
    if cached and cached_price_per_1m is not None:
        uncached = prompt_tokens - cached
        input_cost = (uncached / 1_000_000) * input_price_per_1m + (cached / 1_000_000) * cached_price_per_1m
    else:
        input_cost = (prompt_tokens / 1_000_000) * input_price_per_1m
    cost = input_cost + (completion_tokens / 1_000_000) * output_price_per_1m
    return round(cost, 6)
