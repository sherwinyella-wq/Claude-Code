"""Compare risk-management variants on 3-month paper trades.

Trains an agent once, then paper-trades the frozen policy on 20 fresh
markets under each sizing variant and reports mean/median return,
drawdown, and the implied Sharpe-ish ratio (return / drawdown).

Goal: find a config that lifts return per unit of drawdown.
"""

import argparse
import statistics
from trading_agent import (QLearningAgent, RiskManager, Backtester,
                           generate_market, generate_news_stream)


def train_agent(seed: int, bars: int, epochs: int, equity: float) -> QLearningAgent:
    bars_data, regimes = generate_market(n_bars=bars, seed=seed)
    news = generate_news_stream(regimes, seed=seed + 10_000)
    agent = QLearningAgent(seed=seed)
    for _ in range(epochs):
        Backtester(agent, RiskManager(account_equity=equity), training=True).run(
            bars_data, news)
    return agent


def run_variant(agent, seeds, equity, risk_per_trade, bars_per_month, months,
                **bt_kwargs):
    returns, drawdowns, trade_counts, wins = [], [], 0, 0
    for s in range(seeds):
        bars, regimes = generate_market(
            n_bars=bars_per_month * months + Backtester.WARMUP, seed=1000 + s)
        news = generate_news_stream(regimes, seed=1000 + s + 20_000)
        risk = RiskManager(account_equity=equity, risk_per_trade=risk_per_trade)
        bt = Backtester(agent, risk, training=False, **bt_kwargs)
        r = bt.run(bars, news)
        returns.append(r.total_return_pct)
        drawdowns.append(r.max_drawdown_pct)
        trade_counts += len(r.trades)
        wins += sum(1 for t in r.trades if t.outcome == "tp")
    mean_ret = statistics.mean(returns)
    mean_dd = statistics.mean(drawdowns) or 0.01
    return {
        "mean_ret": mean_ret,
        "median_ret": statistics.median(returns),
        "mean_dd": statistics.mean(drawdowns),
        "worst_ret": min(returns),
        "best_ret": max(returns),
        "profitable": sum(1 for r in returns if r > 0),
        "trades_total": trade_counts,
        "win_rate": wins / trade_counts * 100 if trade_counts else 0.0,
        "ret_over_dd": mean_ret / mean_dd,
    }


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--seeds", type=int, default=20)
    p.add_argument("--equity", type=float, default=100_000.0)
    p.add_argument("--months", type=int, default=3)
    p.add_argument("--bars-per-month", type=int, default=140)
    p.add_argument("--train-bars", type=int, default=3300)
    p.add_argument("--epochs", type=int, default=20)
    p.add_argument("--train-seed", type=int, default=42)
    args = p.parse_args()

    print(f"Training once (seed={args.train_seed})...")
    agent = train_agent(args.train_seed, args.train_bars, args.epochs, args.equity)

    configs = [
        ("baseline @ 1.0% risk",             0.010, {}),
        ("conf+throttle @ 1.0%",             0.010, {"confidence_sizing": True,
                                                      "drawdown_throttle": True}),
        ("conf+throttle @ 1.25%",            0.0125, {"confidence_sizing": True,
                                                      "drawdown_throttle": True}),
        ("conf+throttle @ 1.5%",             0.015, {"confidence_sizing": True,
                                                      "drawdown_throttle": True}),
        ("conf+throttle @ 2.0%",             0.020, {"confidence_sizing": True,
                                                      "drawdown_throttle": True}),
        ("conf+throttle @ 1.5%, dd=3%",      0.015, {"confidence_sizing": True,
                                                      "drawdown_throttle": True,
                                                      "throttle_dd_pct": 3.0}),
    ]

    print(f"\n{'config':<32}{'ret%':>8}{'median':>9}{'dd%':>7}{'worst%':>8}"
          f"{'best%':>8}{'prof':>6}{'ret/dd':>8}{'trades':>8}{'win%':>7}")
    print("-" * 101)
    for label, rpt, bt_kwargs in configs:
        r = run_variant(agent, args.seeds, args.equity, rpt,
                        args.bars_per_month, args.months, **bt_kwargs)
        print(f"{label:<32}"
              f"{r['mean_ret']:>+7.2f} {r['median_ret']:>+8.2f} "
              f"{r['mean_dd']:>6.2f} {r['worst_ret']:>+7.2f} "
              f"{r['best_ret']:>+7.2f} {r['profitable']:>3}/{args.seeds} "
              f"{r['ret_over_dd']:>7.2f} {r['trades_total']:>8} "
              f"{r['win_rate']:>5.1f}")


if __name__ == "__main__":
    main()
