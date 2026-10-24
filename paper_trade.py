"""Paper trading simulation.

  * Train the agent on a long synthetic history (~2 years of hourly bars)
  * Then run on a fresh 3-month out-of-sample market with $100k capital
  * Track monthly P&L and show every trade

Treats each bar as one trading hour and three months as 63 trading
days * 6.5 hours = ~410 bars. Change `bars_per_month` to re-interpret
(e.g. 21 for daily bars, 390 for 1-minute bars).

Usage:
    python3 paper_trade.py
    python3 paper_trade.py --seeds 20   # distribution across 20 fresh markets
"""

import argparse
import statistics

from trading_agent import (QLearningAgent, RiskManager, Backtester,
                           generate_market, generate_news_stream)


def train_agent(seed: int, train_bars: int, epochs: int, equity: float) -> QLearningAgent:
    bars, regimes = generate_market(n_bars=train_bars, seed=seed)
    news = generate_news_stream(regimes, seed=seed + 10_000)
    agent = QLearningAgent(seed=seed)
    for _ in range(epochs):
        risk = RiskManager(account_equity=equity)
        Backtester(agent, risk, training=True).run(bars, news)
    return agent


def paper_trade(
    agent: QLearningAgent,
    market_seed: int,
    bars_per_month: int,
    months: int,
    equity: float,
    risk_per_trade: float,
    confidence_sizing: bool = True,
    drawdown_throttle: bool = True,
) -> dict:
    total_bars = bars_per_month * months + Backtester.WARMUP
    bars, regimes = generate_market(n_bars=total_bars, seed=market_seed)
    news = generate_news_stream(regimes, seed=market_seed + 20_000)

    risk = RiskManager(account_equity=equity, risk_per_trade=risk_per_trade)
    bt = Backtester(
        agent, risk, training=False,
        confidence_sizing=confidence_sizing,
        drawdown_throttle=drawdown_throttle,
    )
    result = bt.run(bars, news)

    # Equity at the end of each month, taken from the equity curve.
    monthly_equity = []
    for m in range(1, months + 1):
        idx = min(Backtester.WARMUP + m * bars_per_month, len(result.equity_curve) - 1)
        monthly_equity.append(result.equity_curve[idx])

    return {
        "trades": result.trades,
        "equity_curve": result.equity_curve,
        "monthly_equity": monthly_equity,
        "starting_equity": equity,
        "ending_equity": risk.account_equity,
        "win_rate": result.win_rate,
        "max_dd": result.max_drawdown_pct,
    }


def pct(x: float, base: float) -> float:
    return (x - base) / base * 100 if base else 0.0


def run_single(args) -> None:
    print(f"Training agent on {args.train_bars} bars x {args.epochs} epochs "
          f"(seed={args.train_seed})...")
    agent = train_agent(args.train_seed, args.train_bars, args.epochs, args.equity)

    print(f"\nPaper trading ${args.equity:,.0f} over {args.months} months "
          f"on fresh market (seed={args.market_seed})\n")

    r = paper_trade(
        agent,
        market_seed=args.market_seed,
        bars_per_month=args.bars_per_month,
        months=args.months,
        equity=args.equity,
        risk_per_trade=args.risk_per_trade,
    )

    print(f"{'month':<10}{'equity':>14}{'month_pnl':>14}{'cum_pnl':>14}{'cum_%':>10}")
    print("-" * 62)
    print(f"{'start':<10}${r['starting_equity']:>12,.0f}")
    prev = r["starting_equity"]
    for i, eq in enumerate(r["monthly_equity"], 1):
        month_pnl = eq - prev
        cum_pnl = eq - r["starting_equity"]
        print(f"{'M'+str(i):<10}${eq:>12,.0f}  ${month_pnl:>+11,.0f}  "
              f"${cum_pnl:>+11,.0f} {pct(eq, r['starting_equity']):>+8.2f}%")
        prev = eq

    end = r["ending_equity"]
    print(f"\nFinal equity:   ${end:,.2f}")
    print(f"Total P&L:      ${end - r['starting_equity']:+,.2f}  "
          f"({pct(end, r['starting_equity']):+.2f}%)")
    print(f"Trades:         {len(r['trades'])}  (win rate {r['win_rate']:.1f}%)")
    print(f"Max drawdown:   {r['max_dd']:.2f}%")

    if r["trades"]:
        print(f"\nAll {len(r['trades'])} trades:")
        print(f"{'#':>3} {'bar':>6}  {'side':<6} {'entry':>8} {'exit':>8} "
              f"{'R':>7} {'pnl':>12}")
        for i, t in enumerate(r["trades"], 1):
            side = "LONG" if t.direction > 0 else "SHORT"
            print(f"{i:>3} {t.bar_in:>4}->{t.bar_out:<4} {side:<6} "
                  f"{t.entry:>8.2f} {t.exit:>8.2f} {t.r_multiple:>+6.2f}R "
                  f"${t.pnl:>+10,.2f}")


def run_distribution(args) -> None:
    print(f"Training once (seed={args.train_seed}), then paper trading "
          f"on {args.seeds} fresh markets.\n")
    agent = train_agent(args.train_seed, args.train_bars, args.epochs, args.equity)

    pnls = []
    returns = []
    monthly_rows = []
    for s in range(args.seeds):
        r = paper_trade(
            agent, market_seed=1000 + s,
            bars_per_month=args.bars_per_month,
            months=args.months,
            equity=args.equity,
            risk_per_trade=args.risk_per_trade,
        )
        pnl = r["ending_equity"] - r["starting_equity"]
        pnls.append(pnl)
        returns.append(pct(r["ending_equity"], r["starting_equity"]))
        monthly_rows.append([pct(e, r["starting_equity"]) for e in r["monthly_equity"]])

    print(f"{'seed':>5}" + "".join(f"{'M'+str(i)+'%':>10}" for i in range(1, args.months+1))
          + f"{'end$':>12}{'pnl$':>14}")
    print("-" * (5 + 10 * args.months + 12 + 14))
    for s, (mrow, pnl) in enumerate(zip(monthly_rows, pnls)):
        row = f"{s:>5}" + "".join(f"{m:>+9.2f}%" for m in mrow)
        row += f"${args.equity + pnl:>10,.0f}  ${pnl:>+11,.0f}"
        print(row)

    print("-" * (5 + 10 * args.months + 12 + 14))
    profitable = sum(1 for p in pnls if p > 0)
    print(f"\nDISTRIBUTION OVER {args.seeds} THREE-MONTH SIMULATIONS")
    print(f"  mean 3-month return:     {statistics.mean(returns):+.2f}%")
    print(f"  median 3-month return:   {statistics.median(returns):+.2f}%")
    print(f"  stdev of returns:        {statistics.pstdev(returns):.2f}%")
    print(f"  best:                    {max(returns):+.2f}%  (${max(pnls):+,.0f})")
    print(f"  worst:                   {min(returns):+.2f}%  (${min(pnls):+,.0f})")
    print(f"  profitable:              {profitable}/{args.seeds}  "
          f"({profitable / args.seeds * 100:.0f}%)")
    print(f"  mean dollar P&L:         ${statistics.mean(pnls):+,.2f}")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--equity", type=float, default=100_000.0)
    p.add_argument("--risk-per-trade", type=float, default=0.0125)
    p.add_argument("--months", type=int, default=3)
    p.add_argument("--bars-per-month", type=int, default=140,
                   help="~140 hourly bars/month (21 trading days * 6.5 hrs)")
    p.add_argument("--train-bars", type=int, default=3300,
                   help="~2 years of hourly bars for training")
    p.add_argument("--epochs", type=int, default=20)
    p.add_argument("--train-seed", type=int, default=42)
    p.add_argument("--market-seed", type=int, default=777)
    p.add_argument("--seeds", type=int, default=0,
                   help="If >0, run distribution over N fresh markets instead of 1")
    args = p.parse_args()

    if args.seeds > 0:
        run_distribution(args)
    else:
        run_single(args)


if __name__ == "__main__":
    main()
