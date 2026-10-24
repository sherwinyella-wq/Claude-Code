"""Portfolio-level paper trading across a universe of companies.

Runs the trained agent concurrently on every company in the universe
that passes the research quality cutoff. Capital is shared across
symbols: one equity pool, per-trade size scaled by (base_risk x
agent_confidence x quality_score). Multiple positions can be open at
once (one per symbol), which is what actually multiplies returns.
"""

from dataclasses import dataclass
from typing import Dict, List, Optional

from .agent import QLearningAgent, build_state, HOLD, LONG, SHORT
from .backtest import TradeRecord
from .indicators import atr, rsi, sma
from .patterns import Bar, dominant_signal, detect_trend
from .research import quality_score, generate_research
from .risk import RiskManager, Trade
from .sentiment import score_headlines, world_risk_level
from .universe import Company


@dataclass
class PortfolioResult:
    starting_equity: float
    ending_equity: float
    trades: List[TradeRecord]
    equity_curve: List[float]
    per_ticker: Dict[str, Dict[str, float]]   # ticker -> {trades, win_rate, pnl}

    @property
    def total_return_pct(self) -> float:
        if self.starting_equity == 0:
            return 0.0
        return (self.ending_equity - self.starting_equity) / self.starting_equity * 100

    @property
    def win_rate(self) -> float:
        if not self.trades:
            return 0.0
        wins = sum(1 for t in self.trades if t.outcome == "tp")
        return wins / len(self.trades) * 100

    @property
    def max_drawdown_pct(self) -> float:
        if not self.equity_curve:
            return 0.0
        peak = self.equity_curve[0]
        worst = 0.0
        for eq in self.equity_curve:
            peak = max(peak, eq)
            if peak > 0:
                worst = max(worst, (peak - eq) / peak * 100)
        return worst


class PortfolioRunner:
    WARMUP = 30

    def __init__(
        self,
        agent: QLearningAgent,
        risk_manager: RiskManager,
        confidence_sizing: bool = True,
        drawdown_throttle: bool = True,
        quality_sizing: bool = True,
        throttle_dd_pct: float = 5.0,
        throttle_factor: float = 0.5,
    ) -> None:
        self.agent = agent
        self.risk = risk_manager
        self.confidence_sizing = confidence_sizing
        self.drawdown_throttle = drawdown_throttle
        self.quality_sizing = quality_sizing
        self.throttle_dd_pct = throttle_dd_pct
        self.throttle_factor = throttle_factor

    def run(
        self,
        universe_data: List,
        research_seed: int = 0,
        min_quality: float = 0.45,
        max_concurrent: int = 6,
    ) -> PortfolioResult:
        # Filter universe by research quality and precompute indicators.
        active = []
        for c, bars, news in universe_data:
            r = generate_research(c, seed=research_seed)
            q = quality_score(r, c)
            if q < min_quality:
                continue
            closes = [b.close for b in bars]
            highs = [b.high for b in bars]
            lows = [b.low for b in bars]
            active.append({
                "company": c,
                "research": r,
                "quality": q,
                "bars": bars,
                "closes": closes,
                "highs": highs,
                "lows": lows,
                "news": news,
                "rsi": rsi(closes, 14),
                "atr": atr(highs, lows, closes, 14),
                "sma": sma(closes, 20),
                "open_trade": None,
                "pending_state": None,
                "pending_action": None,
            })

        if not active:
            return PortfolioResult(
                starting_equity=self.risk.account_equity,
                ending_equity=self.risk.account_equity,
                trades=[], equity_curve=[self.risk.account_equity],
                per_ticker={},
            )

        n_bars = min(len(sym["bars"]) for sym in active)
        starting_equity = self.risk.account_equity
        trades: List[TradeRecord] = []
        equity_curve: List[float] = []
        per_ticker: Dict[str, Dict[str, float]] = {
            s["company"].ticker: {"trades": 0, "wins": 0, "pnl": 0.0,
                                  "quality": s["quality"]}
            for s in active
        }

        for i in range(n_bars):
            equity_curve.append(self.risk.account_equity)
            if i < self.WARMUP:
                continue

            # Portfolio-wide drawdown throttle factor.
            dd_mult = 1.0
            if self.drawdown_throttle:
                peak = max(equity_curve) if equity_curve else starting_equity
                if peak > 0:
                    dd = (peak - self.risk.account_equity) / peak * 100
                    if dd > self.throttle_dd_pct:
                        dd_mult = self.throttle_factor

            # 1) Manage open trades first.
            for sym in active:
                ot = sym["open_trade"]
                if ot is None:
                    continue
                hit = ot.is_hit(sym["highs"][i], sym["lows"][i])
                if hit is None:
                    continue
                exit_price = ot.take_profit if hit == "tp" else ot.stop_loss
                r = ot.realized_r(exit_price)
                pnl = r * abs(ot.entry - ot.stop_loss) * ot.size
                self.risk.update_equity(pnl)
                tr = TradeRecord(
                    direction=ot.direction, entry=ot.entry, exit=exit_price,
                    outcome=hit, pnl=pnl, r_multiple=r,
                    bar_in=ot.bar_index, bar_out=i,
                )
                trades.append(tr)
                stats = per_ticker[sym["company"].ticker]
                stats["trades"] += 1
                if hit == "tp":
                    stats["wins"] += 1
                stats["pnl"] += pnl
                sym["open_trade"] = None
                sym["pending_state"] = None
                sym["pending_action"] = None

            # 2) Count open positions for the concurrency cap.
            open_count = sum(1 for s in active if s["open_trade"] is not None)
            if open_count >= max_concurrent:
                continue

            # 3) Consider new entries.
            for sym in active:
                if sym["open_trade"] is not None:
                    continue
                if open_count >= max_concurrent:
                    break

                c = sym["company"]
                bars = sym["bars"]
                window = bars[: i + 1]
                signal = dominant_signal(window)
                trend = detect_trend(window)
                sent = score_headlines(sym["news"][i])
                risk_lvl = world_risk_level(sym["news"][i])
                state = build_state(trend, signal, sym["rsi"][i], sent, risk_lvl, False)

                action = self.agent.act(state, training=False)
                if action == HOLD:
                    continue
                direction = 1 if action == LONG else -1

                atr_val = sym["atr"][i]
                mean_val = sym["sma"][i]
                atr_ratio = 1.0
                atr_from_mean = 0.0
                if atr_val == atr_val and atr_val > 0 and mean_val == mean_val:
                    atr_from_mean = (sym["closes"][i] - mean_val) / atr_val

                if not self.risk.is_predictable(
                    signal, direction,
                    trend=trend, sentiment=sent, atr_ratio=atr_ratio,
                    rsi_value=sym["rsi"][i], atr_from_mean=atr_from_mean,
                ):
                    continue
                if atr_val != atr_val or atr_val <= 0:
                    continue

                size_mult = dd_mult
                if self.confidence_sizing:
                    conf = self.agent.confidence(state, action)
                    size_mult *= max(0.3, min(1.5, 0.3 + conf * 0.6))
                if self.quality_sizing:
                    # Lift size for high-quality names (0.45 -> 1.0 maps to 0.6 -> 1.4)
                    size_mult *= 0.6 + (sym["quality"] - 0.45) * (0.8 / 0.55)

                trade = self.risk.build_trade(
                    direction, sym["closes"][i], atr_val, i,
                    world_risk=risk_lvl, size_multiplier=size_mult,
                )
                if trade is None:
                    continue
                sym["open_trade"] = trade
                sym["pending_state"] = state
                sym["pending_action"] = action
                open_count += 1

        # Force-close anything open at end-of-period.
        for sym in active:
            ot = sym["open_trade"]
            if ot is None:
                continue
            last_close = sym["closes"][n_bars - 1]
            r = ot.realized_r(last_close)
            pnl = r * abs(ot.entry - ot.stop_loss) * ot.size
            self.risk.update_equity(pnl)
            trades.append(TradeRecord(
                direction=ot.direction, entry=ot.entry, exit=last_close,
                outcome="tp" if r > 0 else "sl", pnl=pnl, r_multiple=r,
                bar_in=ot.bar_index, bar_out=n_bars - 1,
            ))
            stats = per_ticker[sym["company"].ticker]
            stats["trades"] += 1
            stats["pnl"] += pnl
            if r > 0:
                stats["wins"] += 1

        equity_curve.append(self.risk.account_equity)

        return PortfolioResult(
            starting_equity=starting_equity,
            ending_equity=self.risk.account_equity,
            trades=trades, equity_curve=equity_curve,
            per_ticker=per_ticker,
        )
