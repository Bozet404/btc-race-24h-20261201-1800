"""Tide Rider: a slow-trend paper-trading bot for cbBTC 1-minute bars.

Idea in one paragraph: one-minute BTC prices are mostly noise, so this bot
only trades multi-hour tides. It rides an established uptrend (a medium EMA
above a slow EMA, price above both, and the close higher than four hours
ago), goes all in, and steps aside when the tide turns (EMA cross back down),
when the price gives back 2% from its peak since entry, or when it falls
2.5% under the entry cost. A second, independent door opens after sharp
dips: when the price sits more than 1.2% under the slow EMA but is already
bouncing again (higher than 10 bars ago, latest bar closed up), it buys the
bounce with the same exits guarding it. After
any exit it waits 30 bars before looking again, and it never opens a new
trade in the last 30 bars, where a round trip would only pay fees. Long
only, no leverage, no clock, no randomness, no network: every decision is
a pure function of the bars seen so far, so two runs agree exactly.

Money units: prices arrive as integers scaled by 10**5 (price_scale), cash
and notionals as integers of 0.000001 USDC (quote_scale 6), quantities as
integers of 0.00000001 BTC (qty_scale 8). The bot keeps its own history of
closes and updates its EMAs incrementally, one bar at a time.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"

# --- trend lengths, in 1-minute bars -------------------------------------
FAST_SPAN = 45        # medium EMA: the tide's near edge
SLOW_SPAN = 180       # slow EMA: the tide's far edge (3 hours)
MOMENTUM_LOOKBACK = 240  # entry needs the close above its close 4 hours ago

# --- exits ----------------------------------------------------------------
TRAIL_DROP = 0.020    # give back 2% from the best close since entry -> out
STOP_DROP = 0.025     # fall 2.5% under the entry cost -> out
COOLDOWN_BARS = 30    # bars to wait after an exit before a new entry
NO_ENTRY_LAST = 30    # never open in the final bars of the window

# --- dip door ---------------------------------------------------------------
DIP_BELOW_SLOW = 0.012   # price this far under the slow EMA counts as a dip
DIP_BOUNCE_BARS = 10     # ... and it must already be bouncing over this many bars
DIP_BOUNCE_MIN = 0.001   # ... by at least this much

MAX_SLIPPAGE_BPS = 500   # bound on the move from the latest close (5%)
WINDOW_BARS = 1440       # published window length, dev and race alike


class TideRider:
    """One bot instance: closes seen, EMAs, and the open trade's bookkeeping."""

    def __init__(self):
        self.closes = []          # closes, in raw price units, oldest first
        self._last_open = None    # the latest bar's open, same units
        self.ema_fast = None
        self.ema_slow = None
        self.peak_close = None    # best close since the current entry
        self.last_exit_bar = -10 ** 9
        self.holding = False

    def _note_close(self, open_, close):
        """Fold one new bar into the history and the two EMAs."""
        self.closes.append(close)
        self._last_open = open_
        fast_k = 2.0 / (FAST_SPAN + 1)
        slow_k = 2.0 / (SLOW_SPAN + 1)
        if self.ema_fast is None:
            self.ema_fast = float(close)
            self.ema_slow = float(close)
        else:
            self.ema_fast = close * fast_k + self.ema_fast * (1.0 - fast_k)
            self.ema_slow = close * slow_k + self.ema_slow * (1.0 - slow_k)

    def _entry_cost_price(self, state):
        """The open position's average cost, in raw price units."""
        held = state.positions.get(SYMBOL)
        if held is None or held.qty <= 0:
            return None
        # cost is in micro-USDC; undo the value() scaling to get a price.
        return held.cost * 10 ** 7 // held.qty

    def _trend_is_up(self):
        """True when the tide is up on every measure we trust."""
        n = len(self.closes)
        if n <= MOMENTUM_LOOKBACK:
            return False
        close = self.closes[-1]
        return (
            self.ema_fast > self.ema_slow
            and close > self.ema_fast
            and close > self.closes[n - 1 - MOMENTUM_LOOKBACK]
        )

    def _dip_is_bouncing(self):
        """True when the price is well under the slow EMA but turning up.

        Two confirmations, not one: the close must beat its close 10 bars
        ago, and the latest bar itself must have closed above its open, so
        a flat drift sideways under the slow EMA never counts as a bounce.
        """
        n = len(self.closes)
        if n <= DIP_BOUNCE_BARS or self.ema_slow is None:
            return False
        close = self.closes[-1]
        return (
            close < self.ema_slow * (1.0 - DIP_BELOW_SLOW)
            and close > self.closes[n - 1 - DIP_BOUNCE_BARS] * (1.0 + DIP_BOUNCE_MIN)
            and close > self._last_open
        )

    def decide(self, state, batch):
        """Return this batch's orders (possibly none)."""
        if state.warming_up:
            return []
        bars = [b for b in batch.get("bars", []) if b.get("symbol") == SYMBOL]
        if not bars:
            return []  # a minute with no bar: no new information, no orders
        close = int(bars[-1]["c"])
        self._note_close(int(bars[-1]["o"]), close)
        n = len(self.closes)

        held = state.positions.get(SYMBOL)
        have_position = held is not None and held.qty > 0
        if have_position:
            self.holding = True
            if self.peak_close is None or close > self.peak_close:
                self.peak_close = close
            tide_turned = self.ema_fast < self.ema_slow
            gave_back = close < self.peak_close * (1.0 - TRAIL_DROP)
            cost = self._entry_cost_price(state)
            stopped_out = cost is not None and close < cost * (1.0 - STOP_DROP)
            if tide_turned or gave_back or stopped_out:
                self.last_exit_bar = n
                self.peak_close = None
                self.holding = False
                return [{
                    "side": "sell",
                    "symbol": SYMBOL,
                    "qty": held.qty,
                    "max_slippage_bps": MAX_SLIPPAGE_BPS,
                }]
            return []

        self.holding = False
        if n >= WINDOW_BARS - NO_ENTRY_LAST:
            return []  # too close to the end for a round trip to pay
        if n - self.last_exit_bar <= COOLDOWN_BARS:
            return []  # let the dust settle after the last exit
        if n < SLOW_SPAN:
            return []  # the slow EMA is still finding its feet
        if self._trend_is_up() or self._dip_is_bouncing():
            cash = state.cash
            if cash <= 0:
                return []
            self.peak_close = close
            return [{
                "side": "buy",
                "symbol": SYMBOL,
                "notional_quote_units": cash,
                "max_slippage_bps": MAX_SLIPPAGE_BPS,
            }]
        return []


def on_batch(state, batch):
    return _BOT.decide(state, batch)


_BOT = TideRider()

makefun_bars.run(on_batch)
