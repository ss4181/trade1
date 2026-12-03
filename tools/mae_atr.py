#!/usr/bin/env python3
"""
MAE/ATR analizi: ATR tabanli stop carpani secimi + riske dayali boyutlandirma Monte Carlo.

Kullanim:
  python mae_atr.py POSITION_HISTORY.csv [--tf 5m] [--period 14] [--tz 3] [--risk 0.0135]
Gereksinim: pip install pandas numpy requests
Binance public endpoint kullanir (API anahtari gerekmez). Mumlar mae_cache/ altinda onbelleklenir.
"""
import argparse, os, sys, time
import numpy as np, pandas as pd, requests

BASE = "https://fapi.binance.com/fapi/v1/klines"
TF_MIN = {"1m": 1, "3m": 3, "5m": 5, "15m": 15, "30m": 30, "1h": 60}
SLIP, FEE = 0.003, 0.0007          # stop kaymasi, gidis-donus komisyon
STOP_FLOOR, STOP_CAP = 0.008, 0.05  # min stop mesafesi, ustunde islem yok
CACHE = "mae_cache"


def fetch(symbol, interval, start_ms, end_ms):
    os.makedirs(CACHE, exist_ok=True)
    f = f"{CACHE}/{symbol}_{interval}_{start_ms}_{end_ms}.pkl"
    if os.path.exists(f):
        return pd.read_pickle(f)
    rows, cur = [], start_ms
    while cur < end_ms:
        for attempt in range(4):
            try:
                r = requests.get(BASE, params=dict(symbol=symbol, interval=interval,
                                 startTime=cur, endTime=end_ms, limit=1500), timeout=15)
                if r.status_code == 429:
                    time.sleep(5); continue
                r.raise_for_status(); break
            except Exception as e:
                if attempt == 3: raise
                time.sleep(2)
        d = r.json()
        if not d: break
        rows += d
        cur = d[-1][0] + 1
        if len(d) < 1500: break
        time.sleep(0.15)
    df = pd.DataFrame(rows, columns=["t", "o", "h", "l", "c", "v", "ct", "qv", "n", "tb", "tq", "i"])
    df = df[["t", "o", "h", "l", "c"]].astype(float)
    df.to_pickle(f)
    return df


def atr_at(df, period, entry_ms, tf_ms):
    """Girisden once KAPANMIS son `period` mumun Wilder ATR'si."""
    d = df[df.t + tf_ms <= entry_ms].tail(period * 4)
    if len(d) < period + 1:
        return np.nan
    pc = d.c.shift()
    tr = pd.concat([d.h - d.l, (d.h - pc).abs(), (d.l - pc).abs()], axis=1).max(axis=1).iloc[1:]
    return tr.ewm(alpha=1 / period, adjust=False).mean().iloc[-1]


def analyze(path, tf, period, tz, fetcher=fetch):
    p = pd.read_csv(path)
    p["Opened"] = pd.to_datetime(p.Opened) - pd.Timedelta(hours=tz)
    p["Closed"] = pd.to_datetime(p.Closed) - pd.Timedelta(hours=tz)
    tf_ms = TF_MIN[tf] * 60_000
    out = []
    for i, x in p.iterrows():
        o = int(x.Opened.timestamp() * 1000); c = int(x.Closed.timestamp() * 1000)
        try:
            k1 = fetcher(x.Symbol, "1m", o - 60_000, c + 60_000)
            kt = fetcher(x.Symbol, tf, o - tf_ms * (period * 4 + 2), o)
        except Exception as e:
            print(f"[atla] {x.Symbol} {x.Opened}: {e}", file=sys.stderr); continue
        w = k1[(k1.t >= o - 60_000) & (k1.t <= c)]
        if w.empty: continue
        a = atr_at(kt, period, o, tf_ms)
        ent, side = x["Entry Price"], x["Position Side"]
        if side == "Long":
            mae = max(0.0, (ent - w.l.min()) / ent); ret = (x["Avg. Close Price"] - ent) / ent
        else:
            mae = max(0.0, (w.h.max() - ent) / ent); ret = (ent - x["Avg. Close Price"]) / ent
        out.append(dict(sym=x.Symbol, side=side, ret=ret, mae=mae, atrp=a / ent))
        if len(out) % 20 == 0: print(f"{len(out)}/{len(p)} islendi", file=sys.stderr)
    return pd.DataFrame(out).dropna()


def simulate(d, mult, risk, seed=0, months=24, tpm=53, N=3000, cap_lev=1.0):
    rng = np.random.default_rng(seed)
    dist = np.clip(mult * d.atrp.values, STOP_FLOOR, None)
    ok = dist <= STOP_CAP
    stopped = d.mae.values >= dist
    per_notional = np.where(stopped, -(dist + SLIP), d.ret.values) - FEE   # notional bazli getiri
    lev = np.minimum(risk / (dist + SLIP + FEE), cap_lev)                  # notional / kasa
    x = (lev * per_notional)[ok]                                           # kasa bazli getiri
    wins_stopped = (stopped & (d.ret.values > 0))[ok].sum() / max(1, (d.ret.values[ok] > 0).sum())
    if len(x) < 20: return None
    idx = rng.integers(0, len(x), (N, months * tpm))
    eq = np.cumprod(1 + x[idx], axis=1)
    dd = (1 - eq / np.maximum.accumulate(eq, axis=1)).max(1)
    m = eq[:, -1] ** (1 / months) - 1
    gp, gl = x[x > 0].sum(), -x[x < 0].sum()
    return dict(mult=mult, kalan=f"{ok.mean():.0%}", kazanan_stop=f"{wins_stopped:.0%}",
                stop_orani=f"{stopped[ok].mean():.0%}", ort_islem=f"{x.mean()*100:.3f}%",
                PF=round(gp / gl, 2) if gl else np.inf, aylik_med=f"{np.median(m)*100:.1f}%",
                aylik_p5=f"{np.percentile(m,5)*100:.1f}%", DD_p95=f"{np.percentile(dd,95)*100:.1f}%",
                P_DD15=f"{(dd>.15).mean():.2f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv"); ap.add_argument("--tf", default="5m"); ap.add_argument("--period", type=int, default=14)
    ap.add_argument("--tz", type=float, default=3, help="CSV saat dilimi (UTC+X)")
    ap.add_argument("--risk", type=float, default=0.0135, help="islem basi risk (kasa orani)")
    a = ap.parse_args()
    d = analyze(a.csv, a.tf, a.period, a.tz)
    d.to_csv(f"mae_atr_{a.tf}_{a.period}.csv", index=False)
    d["mae_atr"] = d.mae / d.atrp
    w = d[d.ret > 0]
    print(f"\n{len(d)} islem | ATR({a.tf},{a.period}) medyan %{d.atrp.median()*100:.2f}")
    print("Kazananlarin MAE/ATR yuzdelikleri:", w.mae_atr.quantile([.5, .75, .9, .95]).round(2).to_dict())
    print("Kaybedenlerin MAE/ATR yuzdelikleri:", d[d.ret <= 0].mae_atr.quantile([.5, .75, .9]).round(2).to_dict())
    res = [r for r in (simulate(d, m, a.risk) for m in [1, 1.25, 1.5, 2, 2.5, 3, 4]) if r]
    print("\n" + pd.DataFrame(res).to_string(index=False))
    print("\nOkuma: 'kazanan_stop' dusuk, 'P_DD15' ~0 ve aylik_med hedefte olan en dar carpan secilir.")


if __name__ == "__main__":
    main()
