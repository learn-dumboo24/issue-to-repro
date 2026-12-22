"""Token prices for estimating backtest spend.

Estimates are upper bounds: every prompt token is priced as uncached input, although cached
reads cost less. Prices are USD per million tokens, from the providers' published price lists;
update them when prices change. A model that is not listed cannot be run under a spend cap.
"""

from dataclasses import dataclass

from ..config import Settings


@dataclass(frozen=True)
class Price:
    input_per_mtok: float
    output_per_mtok: float


PRICES: dict[str, Price] = {
    "claude-haiku-5-5": Price(0.10, 0.50),  # prompts up to 100K tokens
    "claude-sonnet-5-5": Price(2.00, 10.00),
    "claude-opus-5-5": Price(4.00, 20.00),
    "claude-sonnet-5-6": Price(2.00, 10.00),
    "claude-opus-5-6": Price(4.00, 20.00),
}


def price_of(model: str) -> Price:
    try:
        return PRICES[model]
    except KeyError:
        raise ValueError(
            f"no price known for {model!r}; add it to backtest/pricing.py to use a spend cap"
        ) from None


CACHE_WRITE_FACTOR = 1.25  # a prompt cache write, per the published prices
CACHE_READ_FACTOR = 0.1


def call_cost_usd(
    model: str, uncached: int, cache_write: int, cache_read: int, output_tokens: int
) -> float:
    """What one call costs, from the token counts the API reports for it."""
    price = price_of(model)
    prompt = uncached + cache_write * CACHE_WRITE_FACTOR + cache_read * CACHE_READ_FACTOR
    return (prompt * price.input_per_mtok + output_tokens * price.output_per_mtok) / 1e6


def cost_usd(model: str, prompt_tokens: int, output_tokens: int) -> float:
    price = price_of(model)
    return (prompt_tokens * price.input_per_mtok + output_tokens * price.output_per_mtok) / 1e6


def team_models(settings: Settings) -> list[str]:
    return [
        settings.triager_model,
        settings.reproducer_model,
        settings.reviewer_model,
        settings.reporter_model,
    ]


def worst_case_cost(settings: Settings) -> float:
    """Most one case can cost: its whole token budget at the priciest team model's rates.

    The token budget is checked after each model call, so a case can overshoot it by one call's
    output; `anthropic_max_tokens` of output at the output price is added for that.
    """
    prices = [price_of(m) for m in team_models(settings)]
    input_rate = max(p.input_per_mtok for p in prices)
    output_rate = max(p.output_per_mtok for p in prices)
    budget = settings.backtest_max_tokens
    overshoot = settings.anthropic_max_tokens
    return (budget * input_rate + overshoot * output_rate) / 1e6
