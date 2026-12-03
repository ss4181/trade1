"""S1 bağlamı (s1-liq-context-v2): likidasyon modeli, günlük uyumsuzluk, kart. Offline."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "research")]
import s1_liq_context as ctx  # noqa: E402

BAR = ctx.BAR_MS
NOW = 1_800_000_000_000 // BAR * BAR


def flat_series(hours=48, price=100.0, oi=10_000_000.0, steps=None):
    """15 dk mumlar + OI satırları; steps: {index: (oi_value, high, low)}."""
    n = int(hours * 4) + 1
    bars, rows = [], []
    for i in range(n):
        open_t = NOW - (n - i) * BAR
        high, low, value = price * 1.001, price * 0.999, oi
        if steps and i in steps:
            value, high, low = steps[i]
            oi = value
        bars.append({"open_time": open_t, "open": price, "high": high, "low": low,
                     "close": price})
        rows.append({"timestamp": open_t + BAR, "value": value})
    return rows, bars


class ModelTests(unittest.TestCase):
    def test_oi_increase_creates_levels_on_both_sides(self):
        rows, bars = flat_series(steps={100: (12_000_000.0, 100.1, 99.9)})
        w = ctx.liquidation_window(rows, bars, NOW, 24)
        self.assertTrue(w["complete"])
        # 2M yeni pozisyon: yarısı short (yukarı), yarısı long (aşağı)
        self.assertAlmostEqual(w["above_usd"], 1_000_000, delta=1)
        self.assertAlmostEqual(w["below_usd"], 1_000_000, delta=1)
        self.assertAlmostEqual(w["ratio"], 1.0, places=3)

    def test_price_touch_clears_levels(self):
        # Artıştan sonra fiyat %5 düşüp dipte kalırsa 25x/50x/100x longlar temizlenir.
        steps = {100: (12_000_000.0, 100.1, 99.9)}
        steps.update({i: (12_000_000.0, 100.1, 95.0) for i in range(101, 110)})
        rows, bars = flat_series(steps=steps)
        w = ctx.liquidation_window(rows, bars, NOW, 24)
        self.assertAlmostEqual(w["below_usd"], 1_000_000 * 0.35, delta=1)  # yalnız 10x kaldı
        self.assertAlmostEqual(w["above_usd"], 1_000_000, delta=1)
        self.assertTrue(ctx.liquidation_alert({**w, "above_oi_pct": 8.3}))

    def test_oi_drop_scales_and_window_excludes_old_positions(self):
        steps = {100: (12_000_000.0, 100.1, 99.9), 150: (6_000_000.0, 100.1, 99.9)}
        rows, bars = flat_series(steps=steps)
        w24 = ctx.liquidation_window(rows, bars, NOW, 24)
        self.assertAlmostEqual(w24["above_usd"], 500_000, delta=1)
        w12 = ctx.liquidation_window(rows, bars, NOW, 12)   # artış 12 saatten önce
        self.assertEqual(w12["above_usd"], 0)

    def test_gaps_mark_incomplete_and_never_alert(self):
        rows, bars = flat_series()
        w = ctx.liquidation_window(rows[::3], bars, NOW, 24)
        self.assertFalse(w["complete"])
        self.assertFalse(ctx.liquidation_alert({**w, "above_usd": 9e9, "above_oi_pct": 99}))
        self.assertFalse(ctx.liquidation_window([], [], NOW, 24)["complete"])

    def test_alert_thresholds(self):
        # v2: oran ≥ 1,5 · yukarı ≥ OI'nin %2'si · yukarı ≥ 100 bin USD
        base = {"complete": True, "above_usd": 1_000_000, "below_usd": 400_000,
                "above_oi_pct": 5.0}
        self.assertTrue(ctx.liquidation_alert(base))
        self.assertTrue(ctx.liquidation_alert({**base, "below_usd": 650_000}))    # oran 1,54
        self.assertFalse(ctx.liquidation_alert({**base, "below_usd": 700_000}))   # oran 1,43 < 1,5
        self.assertTrue(ctx.liquidation_alert(
            {**base, "above_usd": 1_500_000, "below_usd": 1_000_000}))            # tam 1,5
        self.assertTrue(ctx.liquidation_alert({**base, "above_oi_pct": 2.0}))     # tam %2
        self.assertFalse(ctx.liquidation_alert({**base, "above_oi_pct": 1.9}))    # OI'nin %2'si altı
        self.assertTrue(ctx.liquidation_alert({**base, "above_usd": 100_000, "below_usd": 0}))
        self.assertFalse(ctx.liquidation_alert({**base, "above_usd": 90_000, "below_usd": 0}))
        self.assertTrue(ctx.liquidation_alert({**base, "below_usd": 0}))


def daily(lows_tail, n=60):
    bars = []
    for i in range(n):
        price = 100 - i * 0.2
        bars.append({"open_time": i * 86_400_000, "open": price, "high": price + 1,
                     "low": price - 1, "close": price})
    for k, (low, close) in enumerate(lows_tail):
        i = n - len(lows_tail) + k
        bars[i].update(low=low, close=close)
    return bars


class DailyDivergenceTests(unittest.TestCase):
    def test_lower_low_with_stronger_rsi_is_divergence(self):
        # Sert düşüş (eski dip, RSI çok düşük), toparlanma, sonra hafif yeni dip.
        tail = [(80, 81), (70, 71), (72, 78), (76, 82), (78, 84), (79, 85), (69, 80)]
        self.assertTrue(ctx.daily_divergence(daily(tail)))

    def test_no_new_low_is_not_divergence_and_short_data_is_none(self):
        self.assertFalse(ctx.daily_divergence(daily([(95, 96), (96, 97)])))
        self.assertIsNone(ctx.daily_divergence(daily([], n=20)))


class CardTests(unittest.TestCase):
    def ctx(self, **kw):
        w = {"complete": True, "above_usd": 2_400_000, "below_usd": 600_000, "ratio": 4.0,
             "above_oi_pct": 6.0}
        base = {"version": ctx.VERSION, "liq_alert": True, "daily_divergence": True,
                "liquidation": {"24": w}}
        return {**base, **kw}

    def test_lines_only_when_relevant(self):
        lines = ctx.card_lines(self.ctx())
        self.assertIn("yukarı $2.4 mn short", lines[0])
        self.assertIn("4.0 kat", lines[0])
        self.assertIn("Günlük uyumsuzluk", lines[1])
        self.assertEqual(ctx.card_lines(self.ctx(liq_alert=False, daily_divergence=False)), [])
        self.assertEqual(ctx.card_lines({"version": ctx.VERSION, "status": "unavailable"}), [])
        self.assertEqual(ctx.card_lines(None), [])

    def test_s1_card_shows_context_after_deadline(self):
        import signal_bot as bot
        sig = {"strategy": "S1", "symbol": "AAAUSDT", "direction": "LONG", "price": 1.0,
               "horizon_hours": 24, "s1_context": self.ctx()}
        text = bot._telegram_signal_text(sig)
        self.assertIn("Yukarıda likidasyon yakıtı", text)
        self.assertLess(text.index("Süre sınırı"), text.index("likidasyon yakıtı"))
        self.assertNotIn("likidasyon", bot._telegram_signal_text({**sig, "s1_context": None}))

    def test_fetch_failure_never_raises(self):
        import signal_bot as bot
        original = bot._futures_get

        def boom(*a, **k):
            raise bot.MarketRateLimitError("gate")
        bot._futures_get = boom
        try:
            out = bot.fetch_s1_context("AAAUSDT")
        finally:
            bot._futures_get = original
        self.assertEqual(out["status"], "unavailable")
        self.assertEqual(ctx.card_lines(out), [])


class ReportTests(unittest.TestCase):
    def rows(self, n, alert_rate=0.5, days=20):
        from datetime import date
        out = []
        for i in range(n):
            alert = i < n * alert_rate
            out.append({"at": f"{i:04d}", "status": "ok", "alert": alert, "daily": None,
                        "outcome": alert, "day": date(2027, 1, 1 + i % days), "adverse": None})
        return out

    def test_gate_hides_results(self):
        import review_s1_liq_context as review
        rep = review.summarize(self.rows(40))
        self.assertFalse(rep["ready"])
        self.assertNotIn("alert_tp2_pct", rep)
        self.assertIn("HAZIR DEĞİL", review.render_text(rep))

    def test_frequency_band_flag_is_outcome_blind(self):
        import review_s1_liq_context as review
        rep = review.summarize([{**r, "outcome": None} for r in self.rows(25, alert_rate=0.9)])
        self.assertTrue(rep["frequency_out_of_band"])
        self.assertEqual(rep["scored"], 0)

    def test_join_uses_target_hit_and_expiry(self):
        import review_s1_liq_context as review
        rec = {"bar_time": "2027-01-02T03:00:00+00:00",
               "s1_context": {"status": "ok", "liq_alert": True, "daily_divergence": True}}
        self.assertTrue(review.row(rec, {"targets": {"2": {"hit_at": "x"}}})["outcome"])
        self.assertFalse(review.row(rec, {"targets": {"2": {}}, "status": "expired"})["outcome"])
        self.assertIsNone(review.row(rec, {"targets": {}, "status": "active"})["outcome"])
        self.assertIsNone(review.row(rec, None)["outcome"])


if __name__ == "__main__":
    unittest.main()
