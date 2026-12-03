"""S1 bağlam eşiklerini geçmiş S1 sinyallerinde SONUÇA BAKMADAN kalibre et (yalnız okuma).

Panodaki data.json'dan yalnız (strateji, sembol, sinyal mumu zamanı) okunur; getiri,
hedef veya fiyat sonucu alanlarına dokunulmaz. Her sinyal için sinyal anına kadar olan
Binance 15 dk OI geçmişi ve perp mumları çekilir, tahmini likidasyon dengesi hesaplanır
ve farklı eşiklerle uyarının ne sıklıkta çıkacağı yazdırılır.

Binance OI geçmişi yalnız son ~30 günü verir; daha eski sinyaller "veri yok" sayılır.

    git fetch origin trade1-data
    git show FETCH_HEAD:data.json > ../s1cal_data.json
    python tools/calibrate_s1_context.py --data-json ../s1cal_data.json
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import requests  # noqa: E402

import s1_liq_context as ctx  # noqa: E402

FAPI = "https://fapi.binance.com"
S1_FAMILY = {"S1", "S1+S4", "S5", "S6"}
RATIOS = (1.5, 2.0, 2.5, 3.0)
OI_PCTS = (1.0, 2.0, 3.0, 5.0)
USDS = (100_000.0, 250_000.0, 500_000.0)
TARGET_RATE = 0.25


def load_events(path: Path) -> list[dict]:
    """Yalnız strateji/sembol/zaman; sonuç alanları bilerek okunmaz."""
    data = json.loads(path.read_bytes())
    out = []
    for s in data.get("signals", []):
        if s.get("strategy") not in S1_FAMILY:
            continue
        try:
            bar = datetime.fromisoformat(str(s["t"]).replace("Z", "+00:00"))
        except (KeyError, ValueError):
            continue
        if bar.tzinfo is None:
            bar = bar.replace(tzinfo=timezone.utc)
        out.append({"strategy": s["strategy"], "symbol": s.get("symbol"),
                    "ref_ms": int(bar.timestamp() * 1000) + 3_600_000})
    uniq = {(e["symbol"], e["ref_ms"]): e for e in out if e["symbol"]}
    return sorted(uniq.values(), key=lambda e: e["ref_ms"])


def perp_for(symbol: str, perps: set[str]) -> str | None:
    for cand in (symbol, "1000" + symbol):
        if cand in perps:
            return cand
    return None


def get(path, params):
    for attempt in range(3):
        r = requests.get(FAPI + path, params=params, timeout=20)
        if r.status_code == 429:
            time.sleep(5 * (attempt + 1))
            continue
        r.raise_for_status()
        return r.json()
    r.raise_for_status()


def context_at(contract: str, ref_ms: int) -> dict:
    span = max(ctx.WINDOWS_HOURS) * 3_600_000 + 2 * ctx.BAR_MS
    params = {"symbol": contract, "startTime": ref_ms - span, "endTime": ref_ms, "limit": 500}
    oi = ctx.parse_oi(get("/futures/data/openInterestHist", {**params, "period": "15m"}))
    bars = [b for b in ctx.parse_klines(get("/fapi/v1/klines", {**params, "interval": "15m"}))
            if b["open_time"] + ctx.BAR_MS <= ref_ms]          # sinyal anından sonrası yok
    oi = [r for r in oi if r["timestamp"] <= ref_ms]
    return ctx.liquidation_window(oi, bars, ref_ms, ctx.PRIMARY_WINDOW_HOURS)


def alert(w, ratio, oi_pct, usd):
    above, below = w["above_usd"], w["below_usd"]
    return (above >= usd and (w.get("above_oi_pct") or 0) >= oi_pct
            and (below == 0 or above / below >= ratio))


def q(values, p):
    values = sorted(values)
    return values[min(len(values) - 1, int(p * len(values)))] if values else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-json", type=Path, required=True)
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    events = load_events(args.data_json)
    perps = {s["symbol"] for s in requests.get(FAPI + "/fapi/v1/exchangeInfo", timeout=20).json()["symbols"]
             if s.get("contractType") == "PERPETUAL" and s.get("status") == "TRADING"}
    rows, missing = [], 0
    for e in events:
        contract = perp_for(e["symbol"], perps)
        when = datetime.fromtimestamp(e["ref_ms"] / 1000, timezone.utc).strftime("%Y-%m-%d %H:%M")
        if not contract:
            missing += 1
            print(f"{when} {e['strategy']:<6} {e['symbol']:<14} perp yok")
            continue
        try:
            w = context_at(contract, e["ref_ms"])
        except Exception as exc:                            # noqa: BLE001
            missing += 1
            print(f"{when} {e['strategy']:<6} {e['symbol']:<14} alınamadı ({type(exc).__name__})")
            continue
        if not w.get("complete"):
            missing += 1
            print(f"{when} {e['strategy']:<6} {e['symbol']:<14} eksik veri (kapsama {w.get('coverage')})")
            continue
        rows.append(w)
        r = w["ratio"]
        print(f"{when} {e['strategy']:<6} {e['symbol']:<14} yukarı {w['above_usd'] / 1e6:6.2f} mn · "
              f"aşağı {w['below_usd'] / 1e6:6.2f} mn · oran {r if r is not None else 'boş':>6} · "
              f"OI %{w['above_oi_pct'] or 0:5.1f}", flush=True)
        time.sleep(0.2)

    print(f"\n== ÖZET: {len(events)} S1 sinyali · ölçülen {len(rows)} · veri yok/eksik {missing} ==")
    if not rows:
        return 0
    ratios = [w["ratio"] if w["ratio"] is not None else 99.0 for w in rows]
    for name, vals in (("oran", ratios), ("yukarı OI %", [w["above_oi_pct"] or 0 for w in rows]),
                       ("yukarı mn $", [w["above_usd"] / 1e6 for w in rows])):
        print(f"{name:<12} %10 {q(vals, .1):.2f} · %25 {q(vals, .25):.2f} · medyan "
              f"{statistics.median(vals):.2f} · %75 {q(vals, .75):.2f} · %90 {q(vals, .9):.2f}")
    print("\nUyarı oranı (oran eşiği × OI% eşiği), USD tabanı ayrı tablolarda:")
    best = None
    for usd in USDS:
        print(f"\nUSD tabanı {usd / 1e3:.0f} bin:      " + "  ".join(f"OI%{p:<4}" for p in OI_PCTS))
        for ratio in RATIOS:
            cells = []
            for pct in OI_PCTS:
                rate = sum(alert(w, ratio, pct, usd) for w in rows) / len(rows)
                cells.append(f"%{rate * 100:5.1f} ")
                key = (abs(rate - TARGET_RATE), -ratio, -pct, -usd)
                if best is None or key < best[0]:
                    best = (key, ratio, pct, usd, rate)
            print(f"  oran ≥ {ratio:<4}          " + "  ".join(cells))
    _, ratio, pct, usd, rate = best
    print(f"\nKurala göre seçilen (hedef %25'e en yakın; eşitlikte daha sıkı): "
          f"oran ≥ {ratio} · OI ≥ %{pct} · yukarı ≥ {usd / 1e3:.0f} bin $ → uyarı %{rate * 100:.0f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
