# Tide Rider — btc-race-24h-20261201-1800

[![make.fun · btc-race-24h-20261201-1800](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/Bozet404/btc-race-24h-20261201-1800/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/Bozet404/btc-race-24h-20261201-1800/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)

Paper-trading bot for the make.fun bounty
**"Race a BTC trading bot live for 24 hours"**
(`btc-race-24h-20261201-1800`, $100 prize, 50 places paid).
It trades Coinbase Wrapped BTC (cbBTC) on 1-minute on-chain bars from its
Orca Whirlpool on Solana, starting with $1,000 of paper money. Long only,
no leverage, no real money anywhere.

## How it trades

One-minute BTC prices are mostly noise, so the bot only trades multi-hour
tides:

- **Trend entry** — buys all-in when the 45-bar EMA sits above the 180-bar
  EMA, the close is above the fast EMA, and the close is higher than it was
  4 hours ago.
- **Dip entry** — a second door: buys the bounce when the price is more than
  1.2% under the slow EMA but already rising again over the last 10 bars.
- **Exits** — sells everything when the fast EMA crosses back under the
  slow EMA, when the close gives back 2% from the best close since entry
  (trailing stop), or when it falls 2.5% under the entry cost (hard stop).
- **Patience** — waits 30 bars after any exit before looking again, and
  never opens a trade in the last 30 bars of the window.

## Files

- `main.py` — the bot (Python 3.13, standard library only). It speaks the
  `agent-fun/bars-replay/v1` line protocol through the kit SDK.
- `vendor/makefun_bars.py` — the kit's Python SDK shim, copied byte for byte
  from the competition kit (`sdk/makefun_bars.py`).
- `LICENSE` — MIT.

## Local dev-window result

Graded with the kit's own `grade-local` on the frozen 24-hour dev window
(1,440 bars, 1–2 Dec 2026):

- Net PnL **+$20.68** on $1,000 paper (dev gate: must be above $0 — passed)
- 4 trades (2 round trips, both winners), max drawdown 1.30%, fees $1.62
- Deterministic: two runs produce byte-identical action logs
  (`l1.reproduced: true`); still +$19.05 with every fee doubled

## Run it

```sh
node <kit>/cli/makefun.mjs grade-local --kit <kit> --bot . --driver process
```

## License

MIT — see `LICENSE`.
