"""Paper-trade a research-vetted universe of companies with $100k.

Pipeline:
  1. Build the universe and run company research.
  2. Keep only names passing the quality cutoff; print the watchlist.
  3. Train the agent on a diverse training set from the universe.
  4. Paper-trade all qualified names concurrently over 3 months.
  5. Report monthly P&L, per-ticker contribution, and summary stats.

Usage:
    python3 portfolio_trade.py
    python3 portfolio_trade.py --seeds 20
"""

import argparse
import statistics

from trading_agent import (
    QLearningAgent, RiskManager, Backtester, PortfolioRunner,
    get_universe, generate_universe_data, generate_research, quality_score,
    build_watchlist,
)


def train_agent(seed: int, train_bars: int, epochs: int, equity: float) -> QLearningAgent:
    """Train one agent on data pooled across the whole universe."""
    universe_data = generate_universe_data(seed=seed, n_bars=train_bars)
    agent = QLearningAgent(seed=seed)
    for epoch in range(epochs):
        for _, bars, news in universe_data:
            risk = RiskManager(account_equity=equity)
            Backtester(agent, risk, training=True).run(bars, news)
    return agent


def print_watchlist(watchlist: dict) -> None:
    print(f"\n{'ticker':<7}{'name':<28}{'sector':<13}{'tier':<7}{'quality':>9}  details")
    print("-" * 95)
    for ticker, row in watchlist.items():
        c = row["company"]
        r = row["research"]
        tags = []
        tags.append(f"growth {r.revenue_growth_yoy*100:+.0f}%")
        tags.append(f"R&D {r.rd_intensity*100:.0f}%")
        tags.append(f"streak {r.earnings_surprise_streak:+d}")
        if r.insider_buying:
            tags.append("insider+")
        tags.append(f"rate {r.analyst_rating:.1f}")
        print(f"{ticker:<7}{c.name[:27]:<28}{c.sector:<13}{c.size_tier:<7}"
              f"{row['quality']:>8.2f}   {'  '.join(tags)}")


def run_single(args) -> None:
    print(f"Training agent on universe (seed={args.train_seed}, "
          f"bars={args.train_bars}, epochs={args.epochs})...")
    agent = train_agent(args.train_seed, args.train_bars, args.epochs, args.equity)

    universe = get_universe()
    watchlist = build_watchlist(universe, seed=args.research_seed, min_quality=args.min_quality)
    print(f"\nResearch screened {len(universe)} companies, "
          f"{len(watchlist)} passed quality >= {args.min_quality}")
    print_watchlist(watchlist)

    bars_total = args.bars_per_month * args.months + PortfolioRunner.WARMUP
    universe_data = generate_universe_data(seed=args.market_seed, n_bars=bars_total)

    risk = RiskManager(account_equity=args.equity, risk_per_trade=args.risk_per_trade)
    runner = PortfolioRunner(agent, risk)
    result = runner.run(universe_data, research_seed=args.research_seed,
                        min_quality=args.min_quality,
                        max_concurrent=args.max_concurrent)

    # Monthly equity snapshots.
    print(f"\nPaper trading ${args.equity:,.0f} across {len(watchlist)} names, "
          f"{args.months} months, up to {args.max_concurrent} concurrent positions")
    print(f"\n{'month':<10}{'equity':>14}{'month_pnl':>14}{'cum_pnl':>14}{'cum_%':>10}")
    print("-" * 62)
    print(f"{'start':<10}${result.starting_equity:>12,.0f}")
    prev = result.starting_equity
    for m in range(1, args.months + 1):
        idx = min(PortfolioRunner.WARMUP + m * args.bars_per_month,
                  len(result.equity_curve) - 1)
        eq = result.equity_curve[idx]
        pnl_m = eq - prev
        cum = eq - result.starting_equity
        pct = cum / result.starting_equity * 100
        print(f"{'M'+str(m):<10}${eq:>12,.0f}  ${pnl_m:>+11,.0f}  "
              f"${cum:>+11,.0f} {pct:>+8.2f}%")
        prev = eq

    print(f"\nFinal equity:   ${result.ending_equity:,.2f}")
    print(f"Total P&L:      ${result.ending_equity - result.starting_equity:+,.2f}  "
          f"({result.total_return_pct:+.2f}%)")
    print(f"Trades:         {len(result.trades)}  (win rate {result.win_rate:.1f}%)")
    print(f"Max drawdown:   {result.max_drawdown_pct:.2f}%")

    # Per-ticker breakdown
    print(f"\n{'ticker':<9}{'quality':>9}{'trades':>8}{'wins':>6}{'win%':>7}{'pnl$':>14}")
    print("-" * 53)
    rows = [(t, s) for t, s in result.per_ticker.items() if s["trades"] > 0]
    rows.sort(key=lambda row: row[1]["pnl"], reverse=True)
    for ticker, s in rows:
        wr = s["wins"] / s["trades"] * 100 if s["trades"] else 0.0
        print(f"{ticker:<9}{s['quality']:>8.2f} {s['trades']:>7} "
              f"{s['wins']:>5} {wr:>6.1f} ${s['pnl']:>+11,.2f}")


def run_distribution(args) -> None:
    print(f"Training once (seed={args.train_seed}), running {args.seeds} fresh markets...")
    agent = train_agent(args.train_seed, args.train_bars, args.epochs, args.equity)

    pnls, returns, drawdowns, trade_counts = [], [], [], []
    for s in range(args.seeds):
        bars_total = args.bars_per_month * args.months + PortfolioRunner.WARMUP
        universe_data = generate_universe_data(seed=1000 + s, n_bars=bars_total)
        risk = RiskManager(account_equity=args.equity, risk_per_trade=args.risk_per_trade)
        runner = PortfolioRunner(agent, risk)
        r = runner.run(universe_data, research_seed=args.research_seed,
                       min_quality=args.min_quality,
                       max_concurrent=args.max_concurrent)
        pnls.append(r.ending_equity - r.starting_equity)
        returns.append(r.total_return_pct)
        drawdowns.append(r.max_drawdown_pct)
        trade_counts.append(len(r.trades))
        print(f"  seed {s:>3}: pnl=${pnls[-1]:>+10,.0f}  ret={returns[-1]:>+6.2f}%  "
              f"dd={drawdowns[-1]:>5.2f}%  trades={trade_counts[-1]:>3}")

    profitable = sum(1 for p in pnls if p > 0)
    print(f"\nDISTRIBUTION OVER {args.seeds} THREE-MONTH SIMULATIONS")
    print(f"  mean 3-month return:     {statistics.mean(returns):+.2f}%  "
          f"(${statistics.mean(pnls):+,.0f})")
    print(f"  median 3-month return:   {statistics.median(returns):+.2f}%  "
          f"(${statistics.median(pnls):+,.0f})")
    print(f"  stdev of returns:        {statistics.pstdev(returns):.2f}%")
    print(f"  mean drawdown:           {statistics.mean(drawdowns):.2f}%")
    print(f"  best:                    {max(returns):+.2f}%  (${max(pnls):+,.0f})")
    print(f"  worst:                   {min(returns):+.2f}%  (${min(pnls):+,.0f})")
    print(f"  profitable:              {profitable}/{args.seeds}")
    print(f"  mean trades/period:      {statistics.mean(trade_counts):.1f}")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--equity", type=float, default=100_000.0)
    p.add_argument("--risk-per-trade", type=float, default=0.025)
    p.add_argument("--months", type=int, default=3)
    p.add_argument("--bars-per-month", type=int, default=140)
    p.add_argument("--train-bars", type=int, default=3000)
    p.add_argument("--epochs", type=int, default=10)
    p.add_argument("--train-seed", type=int, default=42)
    p.add_argument("--market-seed", type=int, default=6)
    p.add_argument("--research-seed", type=int, default=7)
    p.add_argument("--min-quality", type=float, default=0.45)
    p.add_argument("--max-concurrent", type=int, default=8)
    p.add_argument("--seeds", type=int, default=0,
                   help="If >0, run distribution over N fresh markets")
    args = p.parse_args()

    if args.seeds > 0:
        run_distribution(args)
    else:
        run_single(args)


if __name__ == "__main__":
    main()
