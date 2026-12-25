"""Hourly SOL/USDC paper-trading bot (bars-replay/v1), deterministic, stdlib only.

Strategy summary
----------------
The final window is only 72 hourly bars with no warm-up, seven correlated
Solana assets, a 25% per-symbol weight cap, 10 bps fee + 5 bps slippage,
and a prize gate of beating an equal-weight buy-and-hold of the universe.

1. Bar 0: buy an equal slice of every priced symbol, mirroring buy-and-hold
   so the bot is never sitting in cash while the market runs away.
2. From bar 8, every 8 bars: rotate into the three symbols with the weakest
   blended 6h/8h returns (short-horizon mean reversion, which was the only
   signal family that beat buy-and-hold across rolling 72h slices of the
   dev window; momentum variants all lost to it), 25% of equity each.
   The remaining ~25% stays in cash: it cushions drawdown and, because a
   sell's proceeds cannot fund a buy in the same reply, it is the buffer
   that lets rotation buys fill immediately instead of a bar late.
3. In the two bars after a rotation, top up any pick still more than 3% of
   equity under target once the sell proceeds have landed.

Everything is a pure function of the bars seen so far: no clock, no
environment, no randomness, so the two grading runs agree byte for byte.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars  # noqa: E402

LOOKBACKS = (6, 8)        # hours averaged for the reversion score
TOP_K = 3                 # symbols held after a rotation
TARGET_BPS = 2500         # 25% of equity per pick (the weight cap)
FIRST_ROTATION = 8        # first bar index that may rotate
ROTATE_EVERY = 8          # bars between rotations
TOPUP_BARS = 2            # bars after a rotation that may top up
TOPUP_GAP_BPS = 300       # only top up if >3% of equity under target
DEADBAND_BPS = 200        # ignore target gaps under 2% of equity
MAX_SLIPPAGE_BPS = 300    # generous vs 5 bps modelled, still bounded

# Close history per symbol, oldest first, appended once per batch.
history = {}
# Symbols chosen at the most recent rotation, and the bar it happened on.
picks = []
last_rotation = -10 ** 9
started = False


def record_bars(batch):
    """Append this batch's closes to the per-symbol history."""
    for bar in batch.get("bars", []):
        history.setdefault(bar["symbol"], []).append(int(bar["c"]))


def reversion_score(symbol):
    """Mean of the 6h and 8h returns, negated: weakest recent = highest.

    Returns None until at least the shorter lookback is available. Integer
    closes are compared as ratios, so each symbol's price scale cancels.
    """
    closes = history.get(symbol, [])
    if len(closes) <= LOOKBACKS[0]:
        return None
    total = 0.0
    for lookback in LOOKBACKS:
        span = min(lookback, len(closes) - 1)
        total += closes[-1] / closes[-1 - span] - 1.0
    return -total / len(LOOKBACKS)


def choose_picks(state):
    """The TOP_K weakest symbols by reversion score, ties broken by name."""
    scored = []
    for symbol in sorted(state.symbols):
        if state.close(symbol) is None:
            continue
        score = reversion_score(symbol)
        if score is not None:
            scored.append((score, symbol))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [symbol for _, symbol in scored[:TOP_K]]


def held_value(state, symbol):
    """Current value of the position in `symbol`, in quote units."""
    holding = state.positions.get(symbol)
    if holding is None or holding.qty <= 0:
        return 0
    return state.value(symbol, holding.qty)


def sell_order(state, symbol, notional):
    """Sell `notional` quote units' worth of `symbol` (never more than held).

    The protocol sells a quantity, so convert at the latest close and clamp
    to the held quantity; a full exit sells the whole holding exactly.
    """
    holding = state.positions.get(symbol)
    if holding is None or holding.qty <= 0:
        return None
    value = held_value(state, symbol)
    if value <= 0:
        return None
    if notional >= value:
        qty = holding.qty
    else:
        qty = holding.qty * notional // value
    if qty <= 0:
        return None
    return {"side": "sell", "symbol": symbol, "qty": qty,
            "max_slippage_bps": MAX_SLIPPAGE_BPS}


def buy_orders(state, wants):
    """Buy orders for [(symbol, gap)] scaled to the cash actually on hand.

    Sell proceeds from this same reply cannot fund buys, so the total is
    capped at 99.5% of current cash and each buy also respects the
    per-symbol weight room the shim reports.
    """
    wants = [(s, g) for s, g in wants if g > 0]
    total = sum(gap for _, gap in wants)
    if total <= 0 or state.cash <= 0:
        return []
    budget = state.cash * 995 // 1000
    orders = []
    for symbol, gap in wants:
        amount = gap if total <= budget else gap * budget // total
        amount = min(amount, state.weight_room(symbol))
        if amount > 0:
            orders.append({"side": "buy", "symbol": symbol,
                           "notional_quote_units": amount,
                           "max_slippage_bps": MAX_SLIPPAGE_BPS})
    return orders


def rotation_orders(state):
    """Sell everything outside the new picks, buy picks up to target."""
    global picks, last_rotation
    new_picks = choose_picks(state)
    if not new_picks:
        return []
    picks = new_picks
    last_rotation = state.seq - state.warmup_bars
    equity = state.equity
    target = equity * TARGET_BPS // 10000
    deadband = equity * DEADBAND_BPS // 10000
    orders = []
    for symbol in sorted(state.symbols):
        gap = (target if symbol in picks else 0) - held_value(state, symbol)
        if gap < -deadband:
            order = sell_order(state, symbol, -gap)
            if order is not None:
                orders.append(order)
    wants = []
    for symbol in picks:
        gap = target - held_value(state, symbol)
        if gap > deadband:
            wants.append((symbol, gap))
    orders.extend(buy_orders(state, wants))
    return orders


def topup_orders(state):
    """After a rotation, spend landed sell proceeds on underweight picks."""
    if not picks:
        return []
    equity = state.equity
    target = equity * TARGET_BPS // 10000
    gap_floor = equity * TOPUP_GAP_BPS // 10000
    if state.cash <= gap_floor:
        return []
    wants = []
    for symbol in picks:
        gap = target - held_value(state, symbol)
        if gap > gap_floor:
            wants.append((symbol, gap))
    return buy_orders(state, wants)


def opening_orders(state):
    """Equal slice of every priced symbol, like the buy-and-hold baseline."""
    priced = [s for s in sorted(state.symbols) if state.close(s) is not None]
    if not priced:
        return []
    slice_units = state.cash // len(priced)
    return buy_orders(state, [(s, slice_units) for s in priced])


def on_batch(state, batch):
    global started
    record_bars(batch)
    if state.warming_up:
        return []
    if not started:
        orders = opening_orders(state)
        if orders:
            started = True
        return orders
    rel = state.seq - state.warmup_bars
    if rel >= FIRST_ROTATION and (rel - FIRST_ROTATION) % ROTATE_EVERY == 0:
        return rotation_orders(state)
    if 0 < rel - last_rotation <= TOPUP_BARS:
        return topup_orders(state)
    return []


if __name__ == "__main__":
    makefun_bars.run(on_batch)
