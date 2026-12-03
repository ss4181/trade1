"""S1 bağlamını canlı Binance verisiyle dene (yalnız okuma; Telegram/emir/dosya yazma yok).

Botun gerçek fetch_s1_context() fonksiyonunu çağırır. Sonuç verisine (getiri) bakmaz;
yalnız verinin gelip gelmediğini ve uyarının ne sıklıkta çıktığını gösterir.

    python tools/try_s1_context.py            # bot evreni + 24s en çok düşen 15 coin
    python tools/try_s1_context.py --limit 20 # hızlı deneme
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["TELEGRAM_BOT_TOKEN"] = ""  # .env token'ı okunmasın: Telegram kesin kapalı

import requests  # noqa: E402

import s1_liq_context as ctxmod  # noqa: E402
import signal_bot as bot  # noqa: E402


def top_losers(symbols: list[str], n: int) -> list[str]:
    rows = requests.get(bot.FUT_API + "/fapi/v1/ticker/24hr", timeout=20).json()
    perps = {bot.perp_symbol(s): s for s in symbols}
    ranked = sorted((float(r["priceChangePercent"]), perps[r["symbol"]])
                    for r in rows if r.get("symbol") in perps)
    return [s for _, s in ranked[:n]]


def fmt(ctx: dict) -> str:
    if ctx.get("status") == "unavailable":
        return f"ALINAMADI ({ctx.get('error')})"
    w = ctx["liquidation"]["24"]
    ratio = w.get("ratio")
    return (f"yukarı {w.get('above_usd', 0) / 1e6:7.2f} mn · aşağı {w.get('below_usd', 0) / 1e6:7.2f} mn · "
            f"oran {ratio if ratio is not None else '∞':>6} · OI %{w.get('above_oi_pct') or 0:5.1f} · "
            f"kapsama {w.get('coverage')} · uyarı {'EVET' if ctx['liq_alert'] else 'hayır'} · "
            f"günlük uyumsuzluk {ctx['daily_divergence']}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=0, help="Evrenden en fazla N coin (0 = hepsi)")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    universe = list(dict.fromkeys(bot.SYMBOLS))
    losers = top_losers(universe, 15)
    sample = universe[:args.limit] if args.limit else universe
    sample = list(dict.fromkeys(losers + sample))
    results, sample_card = {}, None
    for symbol in sample:
        started = time.time()
        ctx = bot.fetch_s1_context(symbol)
        results[symbol] = ctx
        print(f"{symbol:<14} {time.time() - started:4.1f}s  {fmt(ctx)}", flush=True)
        if sample_card is None and ctxmod.card_lines(ctx):
            sample_card = (symbol, ctxmod.card_lines(ctx))

    def summary(name, symbols):
        got = [results[s] for s in symbols if s in results]
        ok = [c for c in got if c.get("status") == "ok"]
        alerts = sum(c["liq_alert"] for c in ok)
        daily = sum(c.get("daily_divergence") is True for c in ok)
        bad = len(got) - len(ok)
        print(f"{name}: {len(got)} coin · tam {len(ok)} · eksik/alınamadı {bad} · "
              f"uyarı {alerts} (%{alerts / len(ok) * 100 if ok else 0:.0f}) · "
              f"günlük uyumsuzluk {daily}")

    print("\n== ÖZET (sonuç/getiri okunmadı) ==")
    summary("Tüm örnek", sample)
    summary("24s en çok düşen 15", losers)
    if sample_card:
        print(f"\nÖrnek kart satırları ({sample_card[0]}):")
        print("\n".join(sample_card[1]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
