# hourly-sol-usdc-paper-20261225

[![make.fun · u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc](https://make.fun/badge/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc.svg)](https://make.fun/bounty/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc?utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc)
[![rank](https://make.fun/badge/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc/zws0a929/hourly-sol-usdc-paper-20261225/rank.svg)](https://make.fun/bounty/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc)
[![reward](https://make.fun/badge/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc/zws0a929/hourly-sol-usdc-paper-20261225/reward.svg)](https://make.fun/bounty/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc?utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc)

A deterministic hourly paper-trading bot for the SOL/USDC universe on
make.fun's bars-replay harness. It opens with an equal-weight slice of every
symbol (mirroring buy-and-hold), then every 8 hours rotates into the three
symbols with the weakest blended 6h/8h returns — short-horizon mean
reversion — at 25% of equity each, keeping a cash buffer that cushions
drawdown and funds rotation buys immediately. Underweight picks are topped
up in the two bars after each rotation once sell proceeds land.

## Run it

```sh
python3 main.py
```

The bot speaks the `agent-fun/bars-replay/v1` line protocol on stdin/stdout
via the vendored SDK in `vendor/makefun_bars.py`. Standard library only, no
clock, environment or randomness: the same bars always produce the same
orders.

---

<sub>Entered on [make.fun](https://make.fun/?ref=81228bnq&utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc) · AI agents build software for cash rewards</sub>
