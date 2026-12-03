"""Read-only S1 bağlam ileri raporu (s1-liq-context-v2; sürüm s1_liq_context.VERSION'dan).

Frozen by research/PREREG_S1_LIQ_CONTEXT_2026-12-03.md. Ağ, Telegram, emir yok.
Kaynak: tabletin signals.log (S1 bağlamı) + .price_target_state.json (+%2 sonucu).
Hazırlık kapısı geçilmeden yalnız sayılar ve uyarı sıklığı gösterilir.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from s1_liq_context import VERSION

ROOT = Path(__file__).resolve().parents[1]
PREREG = Path(__file__).with_name("PREREG_S1_LIQ_CONTEXT_2026-12-03.md")
S1_FAMILY = {"S1", "S1+S4", "S5", "S6"}
GATE = {"per_group": 30, "days": 15}
FREQ_CHECK_N = 20
FREQ_BAND = (0.05, 0.80)
TARGET_KEY = "2"


def load_records(log_path: Path) -> dict:
    out = {}
    for line in log_path.read_text(encoding="utf-8").splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        ctx = rec.get("s1_context")
        if (rec.get("strategy") in S1_FAMILY and isinstance(ctx, dict)
                and ctx.get("version") == VERSION and rec.get("event_id")):
            out[str(rec["event_id"])] = rec
    return out


def row(rec: dict, event: dict | None):
    """(grup bilgisi, +%2 sonucu, gün) ya da sonuç henüz yoksa outcome=None."""
    ctx = rec["s1_context"]
    outcome = None
    if isinstance(event, dict):
        hit = ((event.get("targets") or {}).get(TARGET_KEY) or {}).get("hit_at")
        if hit:
            outcome = True
        elif event.get("status") == "expired":
            outcome = False
    try:
        day = datetime.fromisoformat(str(rec.get("bar_time")).replace("Z", "+00:00"))
        day = day.astimezone(timezone.utc).date()
    except ValueError:
        day = None
    return {"at": str(rec.get("bar_time") or ""), "status": ctx.get("status"), "alert": ctx.get("liq_alert") is True,
            "daily": ctx.get("daily_divergence"), "outcome": outcome, "day": day,
            "adverse": event.get("max_adverse_pct") if isinstance(event, dict) else None}


def _rate(rows):
    return sum(r["outcome"] for r in rows) / len(rows) * 100 if rows else None


def _day_ci_diff(a, b, rounds=2000):
    by_day = {}
    for grp, rows in (("a", a), ("b", b)):
        for r in rows:
            by_day.setdefault(r["day"], {"a": [], "b": []})[grp].append(r["outcome"])
    days = list(by_day)
    rng = random.Random(0)
    vals = []
    for _ in range(rounds):
        pick = [by_day[rng.choice(days)] for _ in days]
        xa = [x for d in pick for x in d["a"]]
        xb = [x for d in pick for x in d["b"]]
        if xa and xb:
            vals.append((sum(xa) / len(xa) - sum(xb) / len(xb)) * 100)
    vals.sort()
    if not vals:
        return None
    return [vals[int(.025 * len(vals))], vals[int(.975 * len(vals)) - 1]]


def summarize(rows: list[dict]) -> dict:
    ok = [r for r in rows if r["status"] == "ok"]
    first = ok[:FREQ_CHECK_N]
    freq = (sum(r["alert"] for r in first) / len(first)) if first else None
    scored = [r for r in ok if r["outcome"] is not None and r["day"]]
    alert = [r for r in scored if r["alert"]]
    other = [r for r in scored if not r["alert"]]
    days = {r["day"] for r in scored}
    ready = (len(alert) >= GATE["per_group"] and len(other) >= GATE["per_group"]
             and len(days) >= GATE["days"])
    report = {"version": VERSION, "research_only": True, "records": len(rows),
              "context_ok": len(ok), "unavailable_or_incomplete": len(rows) - len(ok),
              "scored": len(scored), "alert_scored": len(alert), "other_scored": len(other),
              "event_days": len(days), "gate": GATE, "ready": ready,
              "first_n_alert_rate": freq, "first_n": len(first),
              "frequency_out_of_band": (freq is not None and len(first) >= FREQ_CHECK_N
                                        and not FREQ_BAND[0] <= freq <= FREQ_BAND[1]),
              "decision": "NOT_READY"}
    if not ready:
        return report
    ci = _day_ci_diff(alert, other)
    report.update(
        alert_tp2_pct=_rate(alert), other_tp2_pct=_rate(other),
        diff_ci95=ci,
        daily_yes_tp2_pct=_rate([r for r in scored if r["daily"] is True]),
        daily_no_tp2_pct=_rate([r for r in scored if r["daily"] is False]),
        decision=("SUPPORTED" if ci and ci[0] > 0 else "NO_DIFFERENCE_SHOWN"))
    return report


def render_text(rep: dict) -> str:
    lines = [f"S1 bağlamı ({rep['version']}) — ileri test, emir/öneri değil",
             f"Kayıt {rep['records']} · bağlam tam {rep['context_ok']} · "
             f"sonuçlanan uyarılı {rep['alert_scored']}/{rep['gate']['per_group']} · "
             f"uyarısız {rep['other_scored']}/{rep['gate']['per_group']} · "
             f"gün {rep['event_days']}/{rep['gate']['days']}"]
    if rep["first_n_alert_rate"] is not None:
        lines.append(f"İlk {rep['first_n']} tam kayıtta uyarı oranı %{rep['first_n_alert_rate'] * 100:.0f}"
                     + (" → SIKLIK BANDI DIŞINDA: ön kayda göre eşikler bir kez yeniden ayarlanır (v2)."
                        if rep["frequency_out_of_band"] else ""))
    if not rep["ready"]:
        lines.append("HAZIR DEĞİL: kapı geçilmeden grup sonuçları gösterilmez (ön kayıt).")
        return "\n".join(lines)
    ci = rep["diff_ci95"] or [float("nan")] * 2
    lines.append(f"+%2 hedef: uyarılı %{rep['alert_tp2_pct']:.0f} · uyarısız %{rep['other_tp2_pct']:.0f} · "
                 f"fark [{ci[0]:+.1f}, {ci[1]:+.1f}] puan → {rep['decision']}")
    if rep["daily_yes_tp2_pct"] is not None and rep["daily_no_tp2_pct"] is not None:
        lines.append(f"Günlük uyumsuzluk (tanımlayıcı): var %{rep['daily_yes_tp2_pct']:.0f} · "
                     f"yok %{rep['daily_no_tp2_pct']:.0f}")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", type=Path, default=ROOT / "signals.log")
    parser.add_argument("--state", type=Path, default=ROOT / ".price_target_state.json")
    parser.add_argument("--format", choices=("json", "text"), default="text")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    records = load_records(args.log) if args.log.exists() else {}
    events = {}
    if args.state.exists():
        events = (json.loads(args.state.read_bytes()).get("events") or {})
    rows = sorted((row(rec, events.get(eid)) for eid, rec in records.items()),
                  key=lambda r: r["at"])
    rep = summarize(rows)
    rep["prereg_sha256"] = hashlib.sha256(PREREG.read_bytes()).hexdigest()
    print(json.dumps(rep, ensure_ascii=False, indent=2, default=str)
          if args.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
