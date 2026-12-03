# Trade1 research and data-quality review — 2026-10-15

## Scope and evidence boundary

Read-only checks against the PC Syncthing receipt; no orders, Telegram sends,
strategy changes, new confidence estimates, fitting, or OOS peeking. Existing
unrelated working-tree changes were preserved. This review does not activate
Hyperliquid or the dormant Binance testnet pilot.

Snapshot: tablet backup manifest dated 2026-10-14 18:51:04 UTC. The full backup
verification on 2026-10-15 verified 31 files / 2,146,248,476 bytes, but still
reported `checksum_mismatch:.research_monitor_state.json`. The full backup is
therefore **NOT verified**. Later source-scoped market and S2 audits matched
their own manifest entries; that does not clear the unrelated full-backup
failure. No manifest, state file, or historical JSONL was repaired/rewritten.

## Readiness, not profitability

| Measure | PC snapshot result |
| --- | --- |
| Market rows / symbols | 183,449 / 135 |
| Research-period span | 69.0 days |
| Research hours covered | 1,542 / 1,656 = 93.1% |
| Core-field-complete research rows | 137,997 |
| OI / long-short / funding field completeness | 98.9% / 99.4% / 100.0% |
| Actual liquidation observations / event days | 1,765,435 / 45 |
| G1 / DL1 / S2 derivatives shadow events | 151 / 6 / 12 |
| Readiness result | DISCOVERY_COLLECTING; not quality-ready |

These existing readiness counts describe presence and calendar coverage, not
independent trials, timely availability, wins, or expected returns. Repeated
rows and stale samples must be considered separately below.

Earliest scheduled discovery review/freeze checkpoints, not automatic live
acceptance: OI/funding/LS **2026-11-04 18:55 UTC** (21:55 TRT); combined
G1/liquidations **2026-11-29 17:22 UTC** (20:22 TRT). Both still require the
predeclared quality checks, followed by separately declared frozen OOS testing.
Other longer research protocols are not shortened by these checkpoints.

## New repeatable market-context audit

`research/audit_market_context.py` reads only `market_archive_YYYY-MM.jsonl`,
prints allowlisted aggregate JSON to stdout, hashes the same bytes it parses,
checks source stability and matching source manifest entries, and never reads
`.env`, imports the bot, calls a network service, or writes input/output files.
Unicode contract names are retained; an ASCII-only guard would shrink the
historical universe. Missing/invalid data is counted separately from zero.

Run on the tablet after the code is available there:

```bash
cd ~/trade1
python research/audit_market_context.py --dir .
```

PC audit at 2026-10-15 10:00 UTC:

| Finding | Count / detail |
| --- | --- |
| Parsed market rows | 183,449; all 135 symbols retained |
| Malformed JSON / invalid row times / invalid numerical values | 0 / 0 / 0 |
| Unique symbol-hour observations | 172,317 |
| Extra rows within an existing symbol/hour | 11,132 |
| Extra rows with the exact same symbol/timestamp | 6,784 |
| Same timestamp, identical audited fields | 1,636 |
| Same timestamp, conflicting audited fields | 5,148 |
| OI source timestamp later than row `t` | 137,740 / 137,997 timed OI samples |
| OI source minus row time | median +75.503 seconds; maximum +300.514 seconds |
| Long/short present samples older than 15 minutes | 663 |
| Taker present samples older than 15 minutes | 669 |
| Spot timestamps older than 15 minutes with a present spot price | 0 |
| Rows with an explicit receipt clock | 0 |
| Observed field sample timestamps at/after next full hour | 0 |

The extra-row categories overlap; do not add them. "Conflicting" is relative
to the first audited observation at that exact timestamp, not proof that a
particular value is wrong. The 15-minute age is an audit diagnostic, not a new
live filter or a retroactively selected research threshold.

`explore_forward_oi.load_rows()` already retains one observation per symbol/hour:
the latest `raw_time`, with the first encountered row winning equal timestamps.
Thus the raw repeat count is not evidence that existing reported sample sizes
were inflated by that exact amount. Equal-time conflict selection needs an
explicit protocol review; this audit does not change its frozen tie-break.

`archive_market_state()` writes the batch's start time, truncated to minutes,
into `t`, while serial symbol requests finish later. The sample-time skew is
therefore consistent with the writer. It does **not** prove future leakage
into the next-hour entry design: no observed source timestamps cross that
boundary. Conversely, without a receipt clock, source times alone do not prove
that the bot received every feature before entry. Minute-level early-entry
research must not assume these legacy batches were available exactly at `t`.

Action: preserve original files. Before a new precise-entry protocol, explicitly
version collection/availability clocks and deterministic duplicate handling;
report timing-unknown and stale coverage rather than silently substituting or
dropping records. No new clock writer or historical cleaning was activated in
this change. Existing explore/evaluation scripts and frozen rules are unchanged.

## S2 input bottleneck

The separate existing `research/audit_s2_forward.py` audit found 12 unique
events across four symbols, but **0/12 complete top-position inputs**. The
funding/LS-divergence branch has only three matching events on three days.
It computed no returns. The live source reports
`blocked_missing_BINANCE_MARKET_DATA_API_KEY`; configure that value only in the
local secret/environment mechanism, never chat/logs/Pages. Passing calendar
time alone cannot repair missing top-position history or validate the branch.

## Report-state projection fix

`research_report_delivery.public_state()` previously converted an absent
historical archive snapshot into 0 rows / 0 symbols. It now projects absent or
invalid counts as `null`, preserving a genuine recorded zero as zero. A legacy
week marker is `legacy_unverified` / `legacy_period_only`, not a fabricated
Telegram acknowledgment. Scheduling, retries, archive content and live strategy
behavior are unchanged. This local fix does not prove past or future Telegram
delivery and is not yet deployed.

## Backup follow-up

PC Syncthing is running and reports its active receive-only folder up to date,
but both indexes still describe the old 24-byte research-monitor state file.
Up-to-date transport indexes do not override a SHA-256 mismatch. Exact tablet
staging contents were not inspected remotely.

On the tablet: run `python signal_bot.py --backup-now`, refresh the existing
staging copy's timestamp if needed, and rescan the tablet's backup folder. Do
not delete either archive, alter the manifest, use "Override", or use "Revert
Local Changes" as a blind repair. Repeat the PC full hash verification after
transfer. A verified complete backup is required before declaring the PC
backup task finished or performing a restore rehearsal.

## Validation and publication boundary

The offline suite includes both new test modules automatically through
`tests/run_isolated.py`. Checks cover missing versus zero, truthful legacy
delivery evidence, duplicate/conflict counts, Unicode symbols, source timing,
staleness versus absent spot values, source hash mismatch/stability, deterministic
output at a fixed clock, and no mutation or arbitrary metadata/secret leakage.
No new files from this review have been committed, pushed, or installed on the
tablet; a pull alone will not obtain them yet.
