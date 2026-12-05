"""Company research / fundamental scoring.

Generates synthetic fundamentals per company and condenses them into
a quality score in [0, 1]. The portfolio layer uses that score to:

  * filter out low-quality names (score < min_quality)
  * weight position sizes (higher quality -> larger allocation)

Scoring factors loosely mirror what equity analysts actually track:
  * revenue growth YoY (higher is better for growth plays)
  * R&D intensity (bonus for tech names that spend on innovation)
  * earnings surprise streak (recent beats signal operational momentum)
  * debt-to-equity (lower is safer)
  * insider buying flag (binary — insiders know things)

For real-world use, replace `generate_research` with an adapter over
your preferred data source (Alpha Vantage, FMP, SEC EDGAR filings,
Yahoo Finance, etc.).
"""

import random
from dataclasses import dataclass
from typing import Dict, List

from .universe import Company


@dataclass
class CompanyResearch:
    ticker: str
    revenue_growth_yoy: float   # fraction, e.g. 0.35 = +35%
    rd_intensity: float         # R&D / revenue, 0-1
    earnings_surprise_streak: int   # consecutive beats, -3 to +4
    debt_to_equity: float
    insider_buying: bool
    analyst_rating: float       # 1=sell, 5=strong buy

    @property
    def is_tech(self) -> bool:
        return self.rd_intensity > 0.12


def generate_research(company: Company, seed: int = 0) -> CompanyResearch:
    """Generate plausible fundamentals keyed off tier + sector.

    Seed is combined with the ticker hash so one base `seed` deterministically
    produces the same per-ticker research in both `build_watchlist` and the
    portfolio runner, regardless of iteration order.
    """
    rng = random.Random(seed * 10_007 + hash(company.ticker) % 100_000)

    # Baselines by tier.
    if company.size_tier == "micro":
        rev_g = rng.gauss(0.35, 0.25)
        de = rng.uniform(0.0, 0.6)
    elif company.size_tier == "small":
        rev_g = rng.gauss(0.28, 0.18)
        de = rng.uniform(0.1, 0.9)
    elif company.size_tier == "mid":
        rev_g = rng.gauss(0.12, 0.10)
        de = rng.uniform(0.3, 1.2)
    else:  # large
        rev_g = rng.gauss(0.05, 0.05)
        de = rng.uniform(0.4, 1.5)

    # Tech names spend more on R&D.
    if company.sector == "Tech":
        rd = rng.uniform(0.12, 0.30)
    elif company.sector == "Healthcare":
        rd = rng.uniform(0.08, 0.20)
    else:
        rd = rng.uniform(0.01, 0.06)

    streak = rng.choice([-2, -1, 0, 0, 1, 1, 2, 2, 3, 4])
    insider_buying = rng.random() < 0.35
    rating = max(1.0, min(5.0, rng.gauss(3.5, 0.9)))

    return CompanyResearch(
        ticker=company.ticker,
        revenue_growth_yoy=rev_g,
        rd_intensity=rd,
        earnings_surprise_streak=streak,
        debt_to_equity=max(0.0, de),
        insider_buying=insider_buying,
        analyst_rating=rating,
    )


def quality_score(research: CompanyResearch, company: Company) -> float:
    """Score in [0, 1]. Growth + healthy balance sheet + momentum."""
    growth = max(0.0, min(1.0, research.revenue_growth_yoy / 0.5))
    rd = min(1.0, research.rd_intensity / 0.25) if research.is_tech else research.rd_intensity * 2
    streak = max(0.0, min(1.0, (research.earnings_surprise_streak + 2) / 6.0))
    leverage = max(0.0, 1.0 - min(1.0, research.debt_to_equity / 2.0))
    insider = 0.1 if research.insider_buying else 0.0
    rating = (research.analyst_rating - 1.0) / 4.0

    # Weighted sum.
    score = (
        0.30 * growth +
        0.15 * rd +
        0.15 * streak +
        0.15 * leverage +
        0.20 * rating +
        insider
    )

    # Tilt toward small-cap tech — these names tend to produce the
    # strongest trending patterns, which is what the agent is good at.
    if research.is_tech and company.size_tier in ("micro", "small"):
        score += 0.10

    return max(0.0, min(1.0, score))


def build_watchlist(
    companies: List[Company],
    seed: int = 0,
    min_quality: float = 0.45,
) -> Dict[str, dict]:
    """Return {ticker: {company, research, quality}} for names passing
    the quality cutoff, sorted descending by score."""
    rows = []
    for c in companies:
        r = generate_research(c, seed=seed)
        q = quality_score(r, c)
        rows.append((c, r, q))

    rows.sort(key=lambda row: row[2], reverse=True)
    out = {}
    for c, r, q in rows:
        if q < min_quality:
            continue
        out[c.ticker] = {"company": c, "research": r, "quality": q}
    return out
