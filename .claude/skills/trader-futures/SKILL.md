---
name: trader-futures
description: >-
  Futures Day Trader. Day-trades CME micro futures (MES, MNQ, MYM, M2K, MGC,
  MCL; full-size ES, NQ, YM, RTY, GC, CL only if allowed) from scan to
  ticket, sized in contracts with each contract's multiplier and tick. Scans
  every contract for overnight, prior-day and opening-range levels and
  breakouts, times the entry bar by bar, sets stop and target on the tick,
  sizes whole contracts to your max loss including slippage and fees, checks
  margin, Globex hours, entry window, daily loss and trade limits, then shows
  one ticket for Interactive Brokers that needs your yes. Paper by default.
  Use when the user says "futures", "trade MES", "micro e-mini", "trade the
  S&P futures", "Nasdaq futures", "gold futures", "crude futures", "ES",
  "NQ", "scan futures", "size a futures trade", or "futures only".
argument-hint: "[scan | check ROOT | plan | size | risk | ticket]"
---

# trader-futures

The futures version of the pack's one-trade flow, in one tool:

```
scan -> check -> plan -> size -> risk -> ticket show -> your yes -> broker -> ticket result
```

`${CLAUDE_SKILL_DIR}` below is this skill's folder (where this SKILL.md lives).
Run from the project root; files go to `trader/futures/`.

```bash
python3 "${CLAUDE_SKILL_DIR}/futures.py" specs                         # contracts, $/point, ticks, hours
python3 "${CLAUDE_SKILL_DIR}/futures.py" scan                          # every contract on your list
python3 "${CLAUDE_SKILL_DIR}/futures.py" check MES --side long         # waiting / triggered / expired
python3 "${CLAUDE_SKILL_DIR}/futures.py" plan --stop or-mid --target 2R
python3 "${CLAUDE_SKILL_DIR}/futures.py" size                          # -> trader/futures/orders.json
python3 "${CLAUDE_SKILL_DIR}/futures.py" risk                          # PASS / BLOCK
python3 "${CLAUDE_SKILL_DIR}/futures.py" ticket show
python3 "${CLAUDE_SKILL_DIR}/futures.py" ticket approve --index 1 --reply "<user's words>"
python3 "${CLAUDE_SKILL_DIR}/futures.py" ticket result --index 1 --status placed --broker-id ID --fill-price P
python3 "${CLAUDE_SKILL_DIR}/futures.py" ticket flatten --root MES --qty 1 --side long
python3 "${CLAUDE_SKILL_DIR}/futures.py" ticket log
```

`--now "2026-12-09 10:15"` pins the clock (New York). `--offline DIR` reads
`DIR/<ROOT>.json` (Yahoo chart JSON) instead of the network.

## Rules it reads

`trader/config.json`: the pack's `budget`, `cash_buffer_pct`,
`max_loss_per_trade_usd`, `max_daily_loss_usd`, `max_trades_per_day`,
`min_reward_risk`, `no_entries_after`, `flat_by`, `paper`, plus a `futures`
block (see `config.example.json` here):

| key | default | meaning |
| --- | --- | --- |
| `symbols` | the six micros | what `scan` reads |
| `max_contracts` | 1 | cap per order |
| `allow_full_size` | false | ES/NQ/YM/RTY/GC/CL are blocked unless true |
| `allow_short` | false | short entries blocked unless true |
| `slippage_ticks` | 1 | added to the loss at the stop when sizing and checking |
| `commission_per_side_usd` | 0 | the user's broker fee per contract per side |
| `margin_usd` | {} | **required** per contract, e.g. `{"MES": 2000}`, from the user's broker. Risk BLOCKs a contract with no margin set |
| `or_minutes` | 15 | opening range length from each contract's open |

Never invent a margin figure. Ask the user to read it from their broker.

### Prop firm accounts (Apex and similar) traded from TradingView

Set `"broker": "tradingview"` and a `prop` block; margin is then ignored:

| key | meaning |
| --- | --- |
| `firm` | name shown in messages, e.g. "Apex" |
| `account_size_usd` | the account size, for reference |
| `drawdown_left_usd` | **required**: dollars between the current balance and the firm's drawdown limit. The user updates it from their dashboard; it moves as the trailing drawdown trails |
| `max_contracts_firm` | the firm's contract limit for this account, in the contract being traded (micros) |
| `daily_loss_limit_usd` | the firm's daily loss limit, if the account has one |
| `close_by` | the firm's time to be flat (New York); `flat_by` must be earlier |

Risk BLOCKs when today's risk would breach the drawdown left, the daily
limit or the contract limit, and notes a single trade that risks over half
of the drawdown left. Prop rules change often: ask the user for the current
numbers from their firm's dashboard, never assume them.

The TradingView ticket lists the order panel steps: the dated symbol
(MESZ2026), side, Market, quantity, Take profit and Stop loss as prices,
and the expected stop-loss dollars. The user places it in TradingView;
there is no order API, so Claude never sends it. After they place it, ask
for the fill and run `ticket result --status placed --fill-price P`.

## The method

- Opening range: the first `or_minutes` from each contract's regular open
  (index 9:30, crude 9:00, gold 8:20 New York). Entry: the first completed
  5-minute bar that closes above the range high (long) or below the low (short).
- Stop: `or-mid` (default), `or-opposite`, `points:N`, `price:P`; rounded to
  the tick away from the entry. Target: `2R` (default), any `NR`, `price:P`.
- Size: contracts = floor(max loss / (risk points x multiplier + slippage +
  fees)), capped by `max_contracts` and by margin within the cash buffer.
  One MES contract with a 10-point stop risks $50 + $1.25 slippage, so a
  $50 max loss needs a stop under about 9.75 points. Too wide is a refusal,
  never a bigger max loss.
- Risk: stop present and on the right side, loss at the stop (from the fresh
  price if it has moved further) within max loss, reward:risk, today's
  committed risk within the daily limit, trades per day, entry window,
  flat-by, Globex open, margin known and affordable, micro or allowed,
  short allowed, same order not already placed. Closing a position is never
  blocked by day limits or the entry window.
- Contract month: the equity-index micros get the front quarterly contract
  (MESZ6) and a roll-week warning 8 days before the third-Friday expiry.
  Gold and crude show "front month": confirm the month in the broker.

## Steps

1. `scan`. Show the table and say plainly what fired. A breakout is a rule, not a prediction.
2. User picks one: `check ROOT --side long`. Only "triggered" moves on.
3. `plan`, then `size`. If size refuses, say why and stop.
4. `risk`. A BLOCK goes back to the user with the reason. Do not edit the
   config to get a PASS unless the user asks for that change in their own words.
5. `ticket show`. Show ONE ticket, ask: "Place this order? Reply yes or no."
6. `ticket approve --reply "<their reply word for word>"`. "Not recorded" means ask again.
7. Only after "Recorded your yes": send exactly the ticket's fields through the
   user's broker connector (Interactive Brokers drafts the order for their
   approval in IBKR as well). Then `ticket result`.
8. Before `flat_by`: ask the broker how many contracts are open, `ticket
   flatten`, `risk`, `ticket show`, yes, cancel the bracket's stop and target,
   send, `result`.

With no broker connector, stop at step 5: the ticket is the paper trade.

## What it never does

- Never places an order without risk PASS today, the user's yes for that one
  order, and the broker tool's own approval card. Never "yes to all".
- Never trades from a scheduled or background task.
- Never asks for, reads or repeats broker passwords or keys.
- Never switches `paper` to false or turns on full-size, short or bigger limits on its own.
- Never promises a fill: stops can fill past their price, and futures can gap
  at the Sunday open and around news.

## Safety

- Not financial advice. Futures are leveraged: a small move can lose more
  than the margin posted. Most day traders lose money.
- Data is Yahoo's free continuous front contract, delayed and unofficial.
  Check prices in the broker before acting.
- CME holidays and early closes are not modelled. Check CME's calendar.
