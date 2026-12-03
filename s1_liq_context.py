"""S1 bağlamı (s1-liq-context-v2): günlük RSI uyumsuzluğu + tahmini likidasyon dengesi.

Ön kayıt: research/PREREG_S1_LIQ_CONTEXT_2026-12-03.md. S1 koşulunu, eşiklerini veya
bildirim kapısını DEĞİŞTİRMEZ; yalnız S1 ailesi kartına bilgi satırı ekler ve kayda yazar.

Likidasyon seviyeleri Binance'in yayınladığı bir veri DEĞİLDİR. Ücretsiz Binance
verisinden (15 dk açık pozisyon geçmişi + 15 dk perp mumları) kaba bir modelle
tahmin edilir; CoinGlass benzeri haritalar da aynı türden tahmindir:

- OI bir 15 dk adımda arttıysa artış o mumun (H+L+K)/3 fiyatında yeni pozisyon
  sayılır; yarısı long, yarısı short.
- Her yeni pozisyon sabit kaldıraç dağılımına bölünür (10x %35, 25x %30, 50x %20,
  100x %15). Long likidasyon ≈ giriş × (1 − 1/K + %0,5), short ≈ giriş × (1 + 1/K − %0,5).
- OI azaldıysa bekleyen bütün seviyeler aynı oranda küçültülür (kapanan pozisyon).
- Sonraki bir mumun dibi long seviyesine, tepesi short seviyesine değdiyse o seviye
  "temizlenmiş" sayılır ve silinir.
- Sonuç: güncel fiyatın %12 yukarısına kadar bekleyen short likidasyonları
  ("yukarı") ve %12 aşağısına kadar bekleyen long likidasyonları ("aşağı"), USD.

Parametreler sonuç verisine bakılmadan seçildi; ileri test sırasında değişmez.
"""
from __future__ import annotations

import math

import strategy_engine as core_engine

VERSION = "s1-liq-context-v2"
BAR_MS = 15 * 60_000
WINDOWS_HOURS = (12, 24, 48)
PRIMARY_WINDOW_HOURS = 24
LEVERAGE_WEIGHTS = ((10, 0.35), (25, 0.30), (50, 0.20), (100, 0.15))
MAINTENANCE = 0.005
LONG_SHARE = 0.5
BAND_PCT = 12.0
MIN_COVERAGE = 0.9
# Uyarı eşikleri (birincil 24 saatlik pencere). v2: ön kayıttaki kurala göre,
# sonuca bakmadan geçmiş S1 sinyalleriyle seçildi (v1: 2,0 · %3 · 250 bin).
MIN_RATIO = 1.5              # aşağı, yukarının en fazla 1/1,5'i
MIN_ABOVE_OI_PCT = 2.0       # yukarı, güncel açık pozisyonun en az %2'si
MIN_ABOVE_USD = 100_000.0    # ve en az 100 bin USD
DAILY_RSI_PERIOD = 14
DAILY_LOOKBACK = 30
DAILY_GAP = 3


def _num(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _f(value):
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def _new_levels(price: float, usd: float) -> list[list]:
    levels = []
    for lev, weight in LEVERAGE_WEIGHTS:
        part = usd * weight
        levels.append([price * (1 - 1 / lev + MAINTENANCE), part * LONG_SHARE, "long"])
        levels.append([price * (1 + 1 / lev - MAINTENANCE), part * (1 - LONG_SHARE), "short"])
    return levels


def _clear(levels: list[list], bar: dict) -> list[list]:
    low, high = bar["low"], bar["high"]
    return [lv for lv in levels
            if not ((lv[2] == "long" and low <= lv[0]) or (lv[2] == "short" and high >= lv[0]))]


def liquidation_window(oi_rows: list[dict], bars: list[dict], now_ms: int,
                       window_hours: float) -> dict:
    """Tek pencere için bekleyen tahmini likidasyon USD toplamları.

    oi_rows: [{"timestamp": ms, "value": USD}] (15 dk, zaman damgası adımın sonu).
    bars:    [{"open_time": ms, "high", "low", "close"}] (15 dk perp mumları).
    """
    start = now_ms - int(window_hours * 3_600_000)
    by_open = {b["open_time"]: b for b in bars}
    rows = sorted((r for r in oi_rows if start - BAR_MS <= r["timestamp"] <= now_ms),
                  key=lambda r: r["timestamp"])
    expected = int(window_hours * 3_600_000 // BAR_MS)
    levels: list[list] = []
    used = 0
    prev = None
    last_ts = None
    for row in rows:
        bar = by_open.get(row["timestamp"] - BAR_MS)
        if prev is not None and row["timestamp"] - BAR_MS >= start and bar is not None:
            levels = _clear(levels, bar)
            delta = row["value"] - prev
            if delta > 0:
                typical = (bar["high"] + bar["low"] + bar["close"]) / 3
                levels += _new_levels(typical, delta)
            elif delta < 0 and prev > 0:
                keep = max(0.0, row["value"] / prev)
                for lv in levels:
                    lv[1] *= keep
            used += 1
        prev = row["value"]
        last_ts = row["timestamp"]
    later = sorted((b for b in bars if last_ts is not None and b["open_time"] >= last_ts),
                   key=lambda b: b["open_time"])
    for bar in later:
        levels = _clear(levels, bar)
    price = sorted(bars, key=lambda b: b["open_time"])[-1]["close"] if bars else None
    oi_now = rows[-1]["value"] if rows else None
    complete = bool(price and oi_now and expected and used / expected >= MIN_COVERAGE)
    if not price:
        return {"window_hours": window_hours, "complete": False, "coverage": 0.0}
    up_max = price * (1 + BAND_PCT / 100)
    down_min = price * (1 - BAND_PCT / 100)
    above = sum(u for p, u, s in levels if s == "short" and price < p <= up_max)
    below = sum(u for p, u, s in levels if s == "long" and down_min <= p < price)
    return {
        "window_hours": window_hours,
        "complete": complete,
        "coverage": round(used / expected, 3) if expected else 0.0,
        "price": price,
        "oi_usd": round(oi_now, 2) if oi_now else None,
        "above_usd": round(above, 2),
        "below_usd": round(below, 2),
        "ratio": round(above / below, 3) if below > 0 else None,
        "above_oi_pct": round(above / oi_now * 100, 3) if oi_now else None,
    }


def liquidation_alert(window: dict) -> bool:
    """Yukarıda belirgin short likidasyonu var, aşağısı belirgin az."""
    if not window.get("complete"):
        return False
    above, below = window.get("above_usd") or 0.0, window.get("below_usd") or 0.0
    return (above >= MIN_ABOVE_USD
            and (window.get("above_oi_pct") or 0.0) >= MIN_ABOVE_OI_PCT
            and (below == 0 or above / below >= MIN_RATIO))


def daily_divergence(daily_bars: list[dict]) -> bool | None:
    """Günlük bullish RSI uyumsuzluğu: son kapanmış ya da süren günlük mumda.

    Fiyat son 30 günün (son 3 gün hariç) dibinin altına inmiş, RSI(14) o dipteki
    değerinden yüksek. Süren günlük mumun o ana kadarki fiyatı kullanılır (ileriye
    bakış yok). Veri yetersizse None.
    """
    bars = sorted(daily_bars, key=lambda b: b["open_time"])
    if len(bars) < DAILY_RSI_PERIOD + DAILY_LOOKBACK + DAILY_GAP + 2:
        return None
    closes = [b["close"] for b in bars]
    lows = [b["low"] for b in bars]
    rsi = core_engine.wilder_rsi(closes, DAILY_RSI_PERIOD)
    last = len(bars) - 1
    return any(core_engine.bullish_divergence(lows, rsi, i, DAILY_LOOKBACK, DAILY_GAP)
               for i in (last - 1, last))


def parse_oi(rows) -> list[dict]:
    out = []
    for r in rows or []:
        ts, value = r.get("timestamp"), _f(r.get("sumOpenInterestValue"))
        if isinstance(ts, (int, float)) and value is not None:
            out.append({"timestamp": int(ts), "value": value})
    return out


def parse_klines(rows) -> list[dict]:
    out = []
    for k in rows or []:
        vals = [_f(x) for x in k[1:5]]
        if None not in vals:
            out.append({"open_time": int(k[0]), "open": vals[0], "high": vals[1],
                        "low": vals[2], "close": vals[3]})
    return out


def build(oi_rows, perp_bars, daily_bars, now_ms: int) -> dict:
    windows = {str(h): liquidation_window(oi_rows, perp_bars, now_ms, h) for h in WINDOWS_HOURS}
    primary = windows[str(PRIMARY_WINDOW_HOURS)]
    return {
        "version": VERSION,
        "status": "ok" if primary.get("complete") else "incomplete",
        "daily_divergence": daily_divergence(daily_bars) if daily_bars else None,
        "liquidation": windows,
        "liq_alert": liquidation_alert(primary),
    }


def _usd(value) -> str:
    value = float(value or 0)
    if value >= 1e9:
        return f"${value / 1e9:.1f} mlr"
    if value >= 1e6:
        return f"${value / 1e6:.1f} mn"
    return f"${value / 1e3:.0f} bin"


def card_lines(ctx) -> list[str]:
    """S1 kartı için satırlar; yalnız dikkat edilmesi gereken durumda."""
    if not isinstance(ctx, dict) or ctx.get("version") != VERSION:
        return []
    lines = []
    if ctx.get("liq_alert"):
        w = (ctx.get("liquidation") or {}).get(str(PRIMARY_WINDOW_HOURS)) or {}
        ratio = w.get("ratio")
        ratio_text = f"{ratio:.1f} kat" if _num(ratio) else "aşağısı boş"
        lines.append(f"🔥 <b>Yukarıda likidasyon yakıtı:</b> yukarı {_usd(w.get('above_usd'))} short · "
                     f"aşağı {_usd(w.get('below_usd'))} long ({ratio_text}, 24s tahmini) · "
                     "test ediliyor")
    if ctx.get("daily_divergence") is True:
        lines.append("📅 <b>Günlük uyumsuzluk:</b> var (günlük grafikte de dip zayıflıyor)")
    return lines
