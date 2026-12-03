"""S3 bear-regime forward test (s3-bear-forward-v1), read-only.

Frozen by research/PREREG_S3_BEAR_REGIME_2026-12-03.md. Never imports the bot,
never sends Telegram, never places orders. The default mode reads signals.log
only and prints counts (no network, no outcomes). ``--evaluate`` fetches public
Binance spot klines with GET requests, and only after the pre-registered gate
has cut the cohort (or the window has closed without one).
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics as st
import sys
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import market_regime  # noqa: E402
from signal_outcomes import hourly_outcome  # noqa: E402

VERSION = "s3-bear-forward-v1"
PREREG = Path(__file__).with_name("PREREG_S3_BEAR_REGIME_2026-12-03.md")
HOUR = 3_600_000
DAY = 24 * HOUR
STRATEGY = "S3"
HORIZON_HOURS = 4
COST_PCT = 0.12
CONFIG_VERSION = "2026-07-24-v2"
LABELS = ("BULL", "TRANSITION", "BEAR")
GATE = {"events": 30, "days": 28, "weeks": 8}
MATURITY_MS = (HORIZON_HOURS + 1) * HOUR
MAX_UNMEASURED_SHARE = 0.10
BOOT_REPS = 2000
BOOT_BLOCK_DAYS = 7
SEEDS = {"BEAR": 20260922, "NON_BEAR": 20260923}
SPOT_KLINES = "https://api.binance.com/api/v3/klines"
TEXT = {"SUPPORTED": "DESTEKLENDİ", "REFUTED": "REDDEDİLDİ", "INCONCLUSIVE": "BELİRSİZ",
        "INSUFFICIENT_DATA": "YETERSİZ VERİ",
        "DATA_QUALITY_INSUFFICIENT": "VERİ KALİTESİ YETERSİZ"}


def _ms(text) -> int:
    dt = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("naive_time")
    return int(dt.timestamp() * 1000)


START_MS = _ms("2026-12-04T00:00:00+00:00")
END_MS = _ms("2027-07-01T00:00:00+00:00")


class NotReady(RuntimeError):
    """Evaluation refused by the pre-registered rules."""


def _iso(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat()


def _day_iso(day: int) -> str:
    return datetime.fromtimestamp(day * DAY / 1000, timezone.utc).date().isoformat()


def _week(ms: int) -> tuple[int, int]:
    year, week, _ = datetime.fromtimestamp(ms / 1000, timezone.utc).date().isocalendar()
    return year, week


def read_records(lines) -> list[dict]:
    """First S3 record per (symbol, bar_time) in file order; delivery state ignored."""
    seen, out = set(), []
    for line in lines:
        start = line.find("{")
        if start < 0:
            continue
        try:
            rec = json.loads(line[start:])
        except ValueError:
            continue
        if not isinstance(rec, dict) or rec.get("strategy") != STRATEGY:
            continue
        key = (rec.get("symbol"), rec.get("bar_time"))
        if key in seen:
            continue
        seen.add(key)
        out.append(rec)
    return out


def forward_events(records) -> tuple[list[dict], dict]:
    """Window, config freeze and frozen regime label. Outcome-blind, no network."""
    excluded, rows = Counter(), []
    for rec in records:
        try:
            bar_ms = _ms(rec["bar_time"])
        except (KeyError, TypeError, ValueError, OverflowError):
            excluded["unparseable_time"] += 1
            continue
        if bar_ms % HOUR:
            excluded["unparseable_time"] += 1
            continue
        ref_ms = bar_ms + HOUR  # signal bar close
        if START_MS <= ref_ms < END_MS:
            rows.append((ref_ms, str(rec.get("symbol") or ""), bar_ms, rec))
    rows.sort(key=lambda row: row[:2])
    window_end = END_MS
    for ref_ms, _, _, rec in rows:
        if rec.get("config_version") != CONFIG_VERSION:
            window_end = ref_ms
            break
    events = []
    for ref_ms, _, bar_ms, rec in rows:
        if ref_ms >= window_end:
            excluded["after_config_change"] += 1
            continue
        label = rec.get("market_regime")
        if label not in LABELS:
            excluded["unknown_regime"] += 1
            continue
        if (rec.get("performance_market") or "spot") != "spot":
            excluded["non_spot"] += 1
            continue
        symbol = str(rec.get("performance_symbol") or rec.get("symbol") or "").upper()
        if not symbol:
            excluded["no_symbol"] += 1
            continue
        events.append({"symbol": symbol, "bar_ms": bar_ms, "ref_ms": ref_ms, "label": label,
                       "arm": "BEAR" if label == "BEAR" else "NON_BEAR"})
    info = {"window_start": _iso(START_MS), "window_end": _iso(window_end),
            "window_end_ms": window_end,
            "window_end_reason": "config_change" if window_end < END_MS else "deadline",
            "records_in_window": len(rows), "excluded": dict(excluded)}
    return events, info


def gate_cut(events) -> dict | None:
    """First UTC day on which the cumulative arm meets the gate.

    The cohort is every event up to and including that day, so later data can
    never change the evaluated set (no optional stopping).
    """
    by_day: dict[int, list[dict]] = {}
    for event in sorted(events, key=lambda e: (e["ref_ms"], e["symbol"])):
        by_day.setdefault(event["ref_ms"] // DAY, []).append(event)
    cohort, weeks = [], set()
    for count, day in enumerate(sorted(by_day), start=1):
        cohort.extend(by_day[day])
        weeks.add(_week(day * DAY))
        if (len(cohort) >= GATE["events"] and count >= GATE["days"]
                and len(weeks) >= GATE["weeks"]):
            return {"cut_day": _day_iso(day), "cohort": list(cohort)}
    return None


def _shape(events) -> dict:
    return {"n": len(events), "days": len({e["ref_ms"] // DAY for e in events}),
            "weeks": len({_week(e["ref_ms"]) for e in events})}


def _final_ms(info: dict) -> int:
    return info["window_end_ms"] + MATURITY_MS


def counts_report(events, info, now_ms: int) -> dict:
    """Gate status from labels and timestamps only; never shows outcomes."""
    arms = {}
    for arm in ("BEAR", "NON_BEAR"):
        rows = [e for e in events if e["arm"] == arm]
        cut = gate_cut(rows)
        arms[arm] = {**_shape(rows), "gate_met": cut is not None,
                     "cut_day": cut["cut_day"] if cut else None,
                     "cohort_n": len(cut["cohort"]) if cut else None,
                     "cohort_matured": (sum(e["ref_ms"] + MATURITY_MS <= now_ms
                                            for e in cut["cohort"]) if cut else None)}
    bear = arms["BEAR"]
    allowed = ((bear["gate_met"] and bear["cohort_matured"] == bear["cohort_n"])
               or now_ms >= _final_ms(info))
    return {"version": VERSION, "mode": "counts", "research_only": True, "gate": GATE,
            "window": {k: v for k, v in info.items() if k != "window_end_ms"},
            "label_counts": dict(Counter(e["label"] for e in events)),
            "arms": arms, "evaluate_allowed": allowed, "decision": None}


def _block_samples(ref_ms, values, seed: int) -> np.ndarray:
    """Circular moving 7-calendar-day blocks; same algorithm as market_regime_review."""
    days = np.asarray(ref_ms, dtype=np.int64) // DAY
    start, end = int(days.min()), int(days.max())
    total = end - start + 1
    sums = np.bincount(days - start, weights=np.asarray(values, dtype=float), minlength=total)
    counts = np.bincount(days - start, minlength=total)
    rng = np.random.default_rng(seed)
    samples = []
    for _ in range(BOOT_REPS):
        starts = rng.integers(0, total, size=(total + BOOT_BLOCK_DAYS - 1) // BOOT_BLOCK_DAYS)
        idx = ((starts[:, None] + np.arange(BOOT_BLOCK_DAYS)) % total).ravel()[:total]
        n = counts[idx].sum()
        if n:
            samples.append(sums[idx].sum() / n)
    return np.asarray(samples, dtype=float)


def block_ci(ref_ms, values, seed: int) -> list[float]:
    return [float(v) for v in np.quantile(_block_samples(ref_ms, values, seed), [.025, .975])]


def arm_stats(rows, seed: int | None) -> dict | None:
    """Descriptive statistics; a CI only when a seed is given (gated cohorts)."""
    if not rows:
        return None
    values = [r["net_pct"] for r in rows]
    ordered = sorted(values)
    symbols = Counter(r["symbol"] for r in rows)
    months: dict[str, list[float]] = {}
    for r in rows:
        months.setdefault(_iso(r["ref_ms"])[:7], []).append(r["net_pct"])
    stats = {**_shape(rows), "mean_pct": st.mean(values), "median_pct": st.median(values),
             "win_pct": 100 * sum(v > 0 for v in values) / len(values),
             "mean_without_worst3_pct": st.mean(ordered[3:]) if len(ordered) > 3 else None,
             "worst3_pct": ordered[:3], "best3_pct": ordered[::-1][:3],
             "symbols": len(symbols),
             "top_symbol_share_pct": 100 * max(symbols.values()) / len(rows),
             "by_month": {m: {"n": len(v), "mean_pct": st.mean(v)}
                          for m, v in sorted(months.items())},
             "mean_ci95": None}
    if seed is not None:
        stats["mean_ci95"] = block_ci([r["ref_ms"] for r in rows], values, seed)
    return stats


def decide(stats: dict) -> str:
    mean, (low, high) = stats["mean_pct"], stats["mean_ci95"]
    trimmed = stats["mean_without_worst3_pct"]
    if mean < 0 and high < 0 and trimmed is not None and trimmed < 0:
        return "SUPPORTED"
    if low > 0:
        return "REFUTED"
    return "INCONCLUSIVE"


def _candles(rows) -> list[dict]:
    return [{"open_time": int(r[0]), "open": r[1], "high": r[2], "low": r[3], "close": r[4]}
            for r in rows]


def measure(events, fetch) -> tuple[list[dict], dict]:
    """Next hourly open -> 4th hourly close, long, minus 12 bp."""
    measured, failures = [], Counter()
    for event in events:
        try:
            rows = fetch(event["symbol"], event["bar_ms"], HORIZON_HOURS + 2)
            outcome = hourly_outcome(_candles(rows), event["bar_ms"], HORIZON_HOURS, "LONG")
        except (ValueError, KeyError, TypeError, IndexError, OSError) as exc:
            failures[str(exc) or type(exc).__name__] += 1
            continue
        measured.append({**event, "gross_pct": outcome["return_pct"],
                         "net_pct": outcome["return_pct"] - COST_PCT})
    return measured, dict(failures)


def _relabel(rows, btc_rows) -> dict:
    """Sensitivity: recompute btc-daily-regime-v1 at each bar close."""
    pairs = Counter()
    for row in rows:
        try:
            label = market_regime.compute_snapshot(btc_rows, as_of_ms=row["ref_ms"])["label"]
        except ValueError:
            label = "UNKNOWN"
        row["recomputed_label"] = label
        pairs[f"{row['label']}->{label}"] += 1
    same = sum(n for key, n in pairs.items() if key.split("->")[0] == key.split("->")[1])
    return {"pairs": dict(pairs), "agree": same, "total": sum(pairs.values())}


def evaluate(events, info, now_ms: int, fetch, btc_rows=None) -> dict:
    bear = [e for e in events if e["arm"] == "BEAR"]
    other = [e for e in events if e["arm"] == "NON_BEAR"]
    cut = gate_cut(bear)
    closed = now_ms >= _final_ms(info)
    if cut is None and not closed:
        raise NotReady("gate_not_met_before_deadline")
    cohort = cut["cohort"] if cut else bear
    if any(e["ref_ms"] + MATURITY_MS > now_ms for e in cohort):
        raise NotReady("cohort_not_matured")
    measured, failures = measure(cohort, fetch)
    unmeasured = len(cohort) - len(measured)
    report = {"version": VERSION, "mode": "evaluate", "research_only": True, "gate": GATE,
              "window": {k: v for k, v in info.items() if k != "window_end_ms"},
              "primary": {"cut_day": cut["cut_day"] if cut else None,
                          "cohort_n": len(cohort), "measured": len(measured),
                          "unmeasured": unmeasured, "failures": failures},
              "secondary": None, "label_agreement": None}
    if cut is None:
        report["primary"]["stats"] = arm_stats(measured, None)
        report["decision"] = "INSUFFICIENT_DATA"
    elif unmeasured > MAX_UNMEASURED_SHARE * len(cohort) or not measured:
        report["primary"]["stats"] = arm_stats(measured, None)
        report["decision"] = "DATA_QUALITY_INSUFFICIENT"
    else:
        stats = arm_stats(measured, SEEDS["BEAR"])
        report["primary"]["stats"] = stats
        report["decision"] = decide(stats)
    other_cut = gate_cut(other)
    secondary = {**_shape(other), "gate_met": other_cut is not None,
                 "cut_day": other_cut["cut_day"] if other_cut else None}
    other_measured = []
    if (cut and other_cut and report["decision"] != "DATA_QUALITY_INSUFFICIENT"
            and all(e["ref_ms"] + MATURITY_MS <= now_ms for e in other_cut["cohort"])):
        other_measured, other_failures = measure(other_cut["cohort"], fetch)
        secondary["measured"] = len(other_measured)
        secondary["failures"] = other_failures
        if other_measured:
            secondary["stats"] = arm_stats(other_measured, SEEDS["NON_BEAR"])
            b = _block_samples([r["ref_ms"] for r in measured],
                               [r["net_pct"] for r in measured], SEEDS["BEAR"])
            o = _block_samples([r["ref_ms"] for r in other_measured],
                               [r["net_pct"] for r in other_measured], SEEDS["NON_BEAR"])
            n = min(len(b), len(o))
            secondary["bear_minus_non_bear_pct"] = (
                report["primary"]["stats"]["mean_pct"] - secondary["stats"]["mean_pct"])
            secondary["difference_ci95"] = [float(v) for v in
                                            np.quantile(b[:n] - o[:n], [.025, .975])]
    report["secondary"] = secondary
    if btc_rows is not None and measured:
        report["label_agreement"] = _relabel(measured + other_measured, btc_rows)
        relabelled = [r for r in measured if r.get("recomputed_label") == "BEAR"]
        report["label_agreement"]["primary_recomputed_bear"] = (
            {"n": len(relabelled), "mean_pct": st.mean(r["net_pct"] for r in relabelled)}
            if relabelled else None)
    return report


def _get_json(params: dict):
    import requests
    for attempt in range(4):
        try:
            response = requests.get(SPOT_KLINES, params=params, timeout=20)
        except requests.RequestException:
            time.sleep(2 + 3 * attempt)
            continue
        if response.status_code == 429 or response.status_code >= 500:
            time.sleep(2 + 3 * attempt)
            continue
        response.raise_for_status()
        return response.json()
    raise OSError("binance_unavailable")


def fetch_spot_klines(symbol: str, start_ms: int, limit: int):
    time.sleep(0.05)
    return _get_json({"symbol": symbol, "interval": "1h", "startTime": start_ms,
                      "limit": limit})


def fetch_btc_daily(start_ms: int, end_ms: int) -> list:
    rows, cursor = [], start_ms
    while cursor < end_ms:
        page = _get_json({"symbol": "BTCUSDT", "interval": "1d", "startTime": cursor,
                          "endTime": end_ms - 1, "limit": 1000})
        if not page:
            break
        rows.extend(page)
        cursor = int(page[-1][0]) + DAY
    return rows


def _sha(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def _pct(value) -> str:
    return "—" if value is None else f"{value:+.2f}%"


def render_text(report: dict) -> str:
    w = report["window"]
    lines = [f"S3 ayı rejimi ileri testi ({report['version']}) — araştırma, emir/öneri değil",
             f"Pencere {w['window_start'][:10]} → {w['window_end'][:10]} "
             f"({w['window_end_reason']}) · penceredeki S3 kaydı {w['records_in_window']} · "
             f"hariç {w['excluded'] or 'yok'}"]
    if report["mode"] == "counts":
        for arm, name in (("BEAR", "AYI"), ("NON_BEAR", "AYI-DIŞI")):
            a = report["arms"][arm]
            status = (f"kapı GEÇTİ ({a['cut_day']}, kohort {a['cohort_n']}, "
                      f"olgun {a['cohort_matured']})" if a["gate_met"] else "kapı henüz yok")
            lines.append(f"{name:9s} olay {a['n']}/{GATE['events']} · gün {a['days']}/{GATE['days']}"
                         f" · hafta {a['weeks']}/{GATE['weeks']} · {status}")
        lines.append("Değerlendirme: " + ("açık (--evaluate)" if report["evaluate_allowed"] else
                                         "KAPALI — sonuçlar ön kayıt gereği gösterilmez"))
        return "\n".join(lines)
    p = report["primary"]
    lines.append(f"AYI kohortu: kesim {p['cut_day'] or 'yok'} · {p['cohort_n']} olay · "
                 f"ölçülen {p['measured']} · ölçülemeyen {p['unmeasured']} {p['failures'] or ''}")
    s = p.get("stats")
    if s:
        ci = s["mean_ci95"]
        lines.append(f"  ort {_pct(s['mean_pct'])} "
                     f"{'[' + _pct(ci[0]) + ', ' + _pct(ci[1]) + ']' if ci else '(aralık yok)'} · "
                     f"medyan {_pct(s['median_pct'])} · kazanan %{s['win_pct']:.0f} · "
                     f"en kötü 3 hariç {_pct(s['mean_without_worst3_pct'])}")
        lines.append(f"  {s['days']} gün / {s['weeks']} hafta / {s['symbols']} sembol · "
                     f"en büyük sembol payı %{s['top_symbol_share_pct']:.0f} · aylar " +
                     ", ".join(f"{m}: {v['n']} · {_pct(v['mean_pct'])}"
                               for m, v in s["by_month"].items()))
    sec = report["secondary"]
    if sec and sec.get("stats"):
        o = sec["stats"]
        lines.append(f"AYI-DIŞI (tanımlayıcı): {o['n']} olay · ort {_pct(o['mean_pct'])} "
                     f"[{_pct(o['mean_ci95'][0])}, {_pct(o['mean_ci95'][1])}] · fark "
                     f"{_pct(sec['bear_minus_non_bear_pct'])} [{_pct(sec['difference_ci95'][0])}, "
                     f"{_pct(sec['difference_ci95'][1])}]")
    elif sec:
        lines.append(f"AYI-DIŞI: {sec['n']} olay / {sec['days']} gün / {sec['weeks']} hafta · "
                     "kapı yok, fark hesaplanmadı")
    agree = report.get("label_agreement")
    if agree:
        lines.append(f"Etiket uyumu (yeniden hesap): {agree['agree']}/{agree['total']} "
                     f"{agree['pairs']}")
    lines.append(f"KARAR: {TEXT[report['decision']]}")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--signals", type=Path, required=True, help="signals.log path")
    parser.add_argument("--evaluate", action="store_true",
                        help="fetch public klines and decide (only after the gate)")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--output", type=Path, help="also write the JSON report here")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raw = args.signals.read_bytes()
    text = raw.decode("utf-8", errors="replace")
    events, info = forward_events(read_records(text.splitlines()))
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    if args.evaluate:
        try:
            if not counts_report(events, info, now_ms)["evaluate_allowed"]:
                cut = gate_cut([e for e in events if e["arm"] == "BEAR"])
                raise NotReady("cohort_not_matured" if cut else "gate_not_met_before_deadline")
            btc = fetch_btc_daily(START_MS - 400 * DAY, min(now_ms, END_MS + 2 * DAY))
            report = evaluate(events, info, now_ms, fetch_spot_klines, btc)
        except NotReady as exc:
            print(f"Değerlendirme reddedildi (ön kayıt): {exc}", file=sys.stderr)
            return 2
    else:
        report = counts_report(events, info, now_ms)
    report.update(prereg_sha256=_sha(PREREG), tool_sha256=_sha(Path(__file__)),
                  signals_sha256=hashlib.sha256(raw).hexdigest(),
                  generated_at=_iso(now_ms))
    if args.output:
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                               encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2)
          if args.format == "json" else render_text(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
