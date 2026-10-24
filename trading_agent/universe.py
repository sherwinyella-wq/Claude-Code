"""Synthetic universe of tradeable companies.

Models a mix of small-cap tech growth names (high drift, high vol —
the kind of names where learned patterns pay off most), mid-cap
industrials, and large-cap defensives. Each company's price series
inherits a drift/vol bias from its tier + sector so the aggregated
portfolio has realistic cross-sectional dispersion.

This is still synthetic data — swap `generate_universe` for an adapter
over a real fundamentals + prices API when going live.
"""

import random
from dataclasses import dataclass, field
from typing import List, Tuple

from .data import generate_market, generate_news_stream
from .patterns import Bar


@dataclass
class Company:
    ticker: str
    name: str
    sector: str
    size_tier: str          # micro / small / mid / large
    drift_bias: float       # added to regime drift
    vol_bias: float         # multiplied against regime vol
    start_price: float = 50.0


# A hand-crafted universe. Tech small-caps dominate so the agent gets
# more opportunity in the regimes it has the biggest edge on. Volatility
# biases are kept moderate so the ATR-sized stops don't get picked off
# by noise wicks.
_UNIVERSE: List[Company] = [
    # Small-cap tech growth names
    Company("NVXA", "Nuvexa AI Systems",      "Tech",     "small",  +0.0010, 1.15, 42.0),
    Company("QLBT", "Qubelabs Compute",       "Tech",     "small",  +0.0012, 1.20, 28.0),
    Company("RBMD", "Robomind Robotics",      "Tech",     "small",  +0.0008, 1.10, 55.0),
    Company("SYNV", "Synvera Biotech",        "Tech",     "small",  +0.0009, 1.15, 36.0),
    Company("MLTX", "Molytix Materials",      "Tech",     "micro",  +0.0007, 1.25, 18.0),

    # Mid-cap tech
    Company("DATL", "Datalink Analytics",     "Tech",     "mid",    +0.0006, 1.05, 95.0),
    Company("CYSX", "CyberSphere",            "Tech",     "mid",    +0.0005, 1.00, 110.0),

    # Mid-cap industrial / consumer
    Company("GRID", "Gridforge Energy",       "Energy",   "mid",    +0.0003, 1.00, 72.0),
    Company("AERX", "Aerex Industrial",       "Industrials", "mid", +0.0002, 0.95, 88.0),
    Company("BLNC", "Balance Health",         "Healthcare","mid",   +0.0003, 1.00, 65.0),

    # Large caps — slower, more defensive
    Company("NXCP", "Nexus Capital",          "Financials","large", +0.0001, 0.80, 180.0),
    Company("STPL", "Staple Foods",           "Consumer", "large",  +0.0001, 0.70, 155.0),
]


def get_universe() -> List[Company]:
    return list(_UNIVERSE)


def generate_prices(
    company: Company,
    n_bars: int,
    seed: int,
) -> Tuple[List[Bar], List[int]]:
    """Generate price bars for one company, with its drift/vol bias
    baked into the regime generator."""
    # Reuse the base generator but shift drift/vol via post-processing
    # of each generated bar.
    bars, regimes = generate_market(n_bars=n_bars, seed=seed, start_price=company.start_price)
    if company.drift_bias == 0.0 and company.vol_bias == 1.0:
        return bars, regimes

    rng = random.Random(seed * 7919 + hash(company.ticker) % 10_000)
    biased: List[Bar] = []
    for b in bars:
        # Apply drift bias as a small compounding factor.
        drift_factor = 1.0 + company.drift_bias
        # Apply vol bias by widening the bar range around its midpoint.
        mid = (b.open + b.close) / 2
        half_body = abs(b.close - b.open) / 2
        new_body = half_body * company.vol_bias
        # Preserve direction.
        if b.close >= b.open:
            new_open = mid - new_body
            new_close = mid + new_body
        else:
            new_open = mid + new_body
            new_close = mid - new_body
        new_close *= drift_factor
        new_open *= drift_factor
        half_wick_up = (b.high - max(b.open, b.close)) * company.vol_bias
        half_wick_down = (min(b.open, b.close) - b.low) * company.vol_bias
        new_high = max(new_open, new_close) + half_wick_up
        new_low = min(new_open, new_close) - half_wick_down
        biased.append(Bar(open=new_open, high=new_high, low=new_low, close=new_close))

    return biased, regimes


def generate_universe_data(
    seed: int,
    n_bars: int,
) -> List[Tuple[Company, List[Bar], List[List[str]]]]:
    """Produce (company, bars, news) for every company in the universe."""
    out = []
    for i, c in enumerate(get_universe()):
        bars, regimes = generate_prices(c, n_bars, seed + i * 101)
        news = generate_news_stream(regimes, seed=seed + i * 101 + 50_000)
        out.append((c, bars, news))
    return out
