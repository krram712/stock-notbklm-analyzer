"""
Powerful Stock Analysis Chart
Indicators: Price, BB, SMA, VWAP, Fibonacci, Parabolic SAR,
            Volume, RSI, Stochastic, MACD, OBV
Output: saves PNG to docs/ folder + prints entry/exit/targets
Usage:
    python stock_chart.py AAPL 6mo
    python stock_chart.py NVDA 1y
"""

import sys
import os
import warnings
import numpy as np
import pandas as pd
import yfinance as yf
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
import matplotlib.patches as mpatches

warnings.filterwarnings('ignore')

DOCS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs")
os.makedirs(DOCS, exist_ok=True)

BG      = '#0d1117'
PANEL   = '#161b22'
BORDER  = '#30363d'
TEXT    = '#e6edf3'
MUTED   = '#8b949e'
BLUE    = '#58a6ff'
GREEN   = '#3fb950'
RED     = '#ff7b72'
YELLOW  = '#f0c040'
PURPLE  = '#d2a8ff'
CYAN    = '#39d353'
ORANGE  = '#ffa657'


# ── Indicator helpers ─────────────────────────────────────────────────────────

def rsi(close, period=14):
    d = close.diff()
    g = d.where(d > 0, 0).rolling(period).mean()
    l = (-d.where(d < 0, 0)).rolling(period).mean()
    return 100 - 100 / (1 + g / l)

def macd(close, fast=12, slow=26, signal=9):
    m = close.ewm(span=fast, adjust=False).mean() - close.ewm(span=slow, adjust=False).mean()
    s = m.ewm(span=signal, adjust=False).mean()
    return m, s, m - s

def bollinger(close, period=20, std=2):
    sma = close.rolling(period).mean()
    sd  = close.rolling(period).std()
    return sma, sma + std * sd, sma - std * sd

def stochastic(high, low, close, k=14, d=3):
    ll = low.rolling(k).min()
    hh = high.rolling(k).max()
    kl = 100 * (close - ll) / (hh - ll)
    return kl, kl.rolling(d).mean()

def vwap(high, low, close, volume):
    tp = (high + low + close) / 3
    return (tp * volume).cumsum() / volume.cumsum()

def obv(close, volume):
    direction = np.sign(close.diff()).fillna(0)
    return (direction * volume).cumsum()

def parabolic_sar(high_arr, low_arr, af_start=0.02, af_max=0.20):
    n   = len(high_arr)
    sar = np.full(n, np.nan)
    up  = True
    af  = af_start
    ep  = low_arr[0]
    sar[0] = high_arr[0]
    for i in range(1, n):
        prev_sar = sar[i-1]
        if up:
            sar[i] = prev_sar + af * (ep - prev_sar)
            sar[i] = min(sar[i], low_arr[max(0,i-1)], low_arr[max(0,i-2)])
            if low_arr[i] < sar[i]:
                up = False; af = af_start; ep = low_arr[i]; sar[i] = ep
            else:
                if high_arr[i] > ep:
                    ep = high_arr[i]; af = min(af + af_start, af_max)
        else:
            sar[i] = prev_sar + af * (ep - prev_sar)
            sar[i] = max(sar[i], high_arr[max(0,i-1)], high_arr[max(0,i-2)])
            if high_arr[i] > sar[i]:
                up = True; af = af_start; ep = high_arr[i]; sar[i] = ep
            else:
                if low_arr[i] < ep:
                    ep = low_arr[i]; af = min(af + af_start, af_max)
    return sar, up

def fibonacci_levels(swing_low, swing_high):
    d = swing_high - swing_low
    return {
        '100%  (High)': swing_high,
        '78.6%':        swing_high - 0.236 * d,
        '61.8%':        swing_high - 0.382 * d,
        '50.0%':        swing_high - 0.500 * d,
        '38.2%':        swing_high - 0.618 * d,
        '23.6%':        swing_high - 0.764 * d,
        '0%    (Low)':  swing_low,
    }

def atr(high, low, close, period=14):
    tr = pd.concat([high - low,
                    (high - close.shift()).abs(),
                    (low  - close.shift()).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean()


# ── Signal engine ─────────────────────────────────────────────────────────────

def score_signals(close, high, low, rsi_s, macd_s, sig_s, hist_s,
                  stoch_k, sma50, sma200, upper_bb, lower_bb, vwap_s):
    p     = close.iloc[-1]
    r     = rsi_s.iloc[-1]
    m     = macd_s.iloc[-1]
    sig   = sig_s.iloc[-1]
    hist  = hist_s.iloc[-1]
    h_p   = hist_s.iloc[-2] if len(hist_s) > 2 else hist
    sk    = stoch_k.iloc[-1]
    s50   = sma50.iloc[-1]
    s200  = sma200.iloc[-1]
    ub    = upper_bb.iloc[-1]
    lb    = lower_bb.iloc[-1]
    vw    = vwap_s.iloc[-1]

    score   = 0
    reasons = []

    if r < 30:    score += 3; reasons.append(f"RSI oversold {r:.0f}")
    elif r < 45:  score += 1; reasons.append(f"RSI low {r:.0f}")
    elif r > 70:  score -= 3; reasons.append(f"RSI overbought {r:.0f}")
    elif r > 58:  score -= 1; reasons.append(f"RSI high {r:.0f}")

    if m > sig:   score += 2; reasons.append("MACD bullish")
    else:         score -= 2; reasons.append("MACD bearish")

    if hist > h_p: score += 1; reasons.append("Momentum rising")
    else:          score -= 1; reasons.append("Momentum falling")

    if sk < 20:   score += 2; reasons.append(f"Stoch oversold {sk:.0f}")
    elif sk > 80: score -= 2; reasons.append(f"Stoch overbought {sk:.0f}")

    if p > s50:   score += 1; reasons.append("Above SMA50")
    else:         score -= 1; reasons.append("Below SMA50")

    if p > s200:  score += 1; reasons.append("Above SMA200")
    else:         score -= 1; reasons.append("Below SMA200")

    if p < lb:    score += 1; reasons.append("Below BB lower")
    if p > ub:    score -= 1; reasons.append("Above BB upper")

    if p > vw:    score += 1; reasons.append("Above VWAP")
    else:         score -= 1; reasons.append("Below VWAP")

    if   score >= 6:  action, color = "STRONG BUY",  GREEN
    elif score >= 3:  action, color = "BUY",          CYAN
    elif score >= -1: action, color = "HOLD / WAIT",  YELLOW
    elif score >= -4: action, color = "SELL",         RED
    else:             action, color = "STRONG SELL",  "#ff0000"

    return action, color, score, reasons


# ── Main chart ────────────────────────────────────────────────────────────────

def plot_stock(ticker="AAPL", period="6mo"):
    print(f"\nDownloading {ticker}...")
    df = yf.download(ticker, period=period, progress=False, auto_adjust=True)
    if df.empty:
        print(f"No data for {ticker}"); return

    close  = df['Close'].squeeze()
    high   = df['High'].squeeze()
    low    = df['Low'].squeeze()
    volume = df['Volume'].squeeze()
    dates  = close.index

    # Compute all indicators
    sma20,  bb_up, bb_lo = bollinger(close)
    sma50   = close.rolling(50).mean()
    sma200  = close.rolling(200).mean()
    rsi_s   = rsi(close)
    macd_s, sig_s, hist_s = macd(close)
    stoch_k, stoch_d = stochastic(high, low, close)
    vwap_s  = vwap(high, low, close, volume)
    obv_s   = obv(close, volume)
    atr_s   = atr(high, low, close)
    sar_arr, sar_up = parabolic_sar(high.values, low.values)
    sar_s   = pd.Series(sar_arr, index=dates)

    # Fibonacci
    swing_high = close.iloc[-60:].max() if len(close) >= 60 else close.max()
    swing_low  = close.iloc[-60:].min() if len(close) >= 60 else close.min()
    fib_levels = fibonacci_levels(float(swing_low), float(swing_high))

    # Buy / Sell signals
    rsi_buy    = (rsi_s > 30) & (rsi_s.shift(1) <= 30)
    macd_buy   = (hist_s > 0) & (hist_s.shift(1) <= 0)
    stoch_buy  = (stoch_k > 20) & (stoch_k.shift(1) <= 20)
    buy_sig    = rsi_buy | macd_buy | stoch_buy

    rsi_sell   = (rsi_s < 70) & (rsi_s.shift(1) >= 70)
    macd_sell  = (hist_s < 0) & (hist_s.shift(1) >= 0)
    stoch_sell = (stoch_k < 80) & (stoch_k.shift(1) >= 80)
    sell_sig   = rsi_sell | macd_sell | stoch_sell

    # Action / levels
    action, a_color, score, reasons = score_signals(
        close, high, low, rsi_s, macd_s, sig_s, hist_s,
        stoch_k, sma50, sma200, bb_up, bb_lo, vwap_s)

    price_now  = float(close.iloc[-1])
    atr_now    = float(atr_s.iloc[-1])
    stop_loss  = round(price_now - 1.5 * atr_now, 2)
    target1    = round(price_now + 2.0 * atr_now, 2)
    target2    = round(price_now + 3.5 * atr_now, 2)
    target3    = round(price_now + 5.0 * atr_now, 2)
    risk       = round(price_now - stop_loss, 2)
    rr1        = round((target1 - price_now) / risk, 1) if risk > 0 else 0

    # Support / Resistance
    resistance = float(close.rolling(10).max().dropna().tail(5).mean())
    support    = float(close.rolling(10).min().dropna().tail(5).mean())

    # ── Figure layout: 6 panels ───────────────────────────────
    fig = plt.figure(figsize=(20, 18))
    fig.patch.set_facecolor(BG)
    gs = gridspec.GridSpec(6, 1,
                           height_ratios=[5, 1, 2, 2, 2, 1.5],
                           hspace=0.06)

    axes = [fig.add_subplot(gs[i]) for i in range(6)]
    ax1, ax2, ax3, ax4, ax5, ax6 = axes

    for ax in axes:
        ax.set_facecolor(BG)
        ax.tick_params(colors=MUTED, labelsize=8)
        for sp in ax.spines.values():
            sp.set_color(BORDER)
        ax.grid(color='#21262d', linewidth=0.4, alpha=0.7)

    # ── Panel 1: Price + BB + MAs + VWAP + Fib + SAR + Signals ──
    ax1.plot(dates, close,  color=BLUE,   lw=1.6, label='Price',   zorder=4)
    ax1.plot(dates, sma20,  color=YELLOW, lw=0.9, ls='--', label='SMA20', alpha=0.85)
    ax1.plot(dates, sma50,  color=RED,    lw=0.9, ls='--', label='SMA50', alpha=0.85)
    ax1.plot(dates, sma200, color=GREEN,  lw=1.0, ls='--', label='SMA200', alpha=0.85)
    ax1.plot(dates, vwap_s, color=ORANGE, lw=1.0, ls='-',  label='VWAP', alpha=0.8)
    ax1.fill_between(dates, bb_up, bb_lo, alpha=0.06, color=BLUE)
    ax1.plot(dates, bb_up, color=BLUE, lw=0.5, alpha=0.4)
    ax1.plot(dates, bb_lo, color=BLUE, lw=0.5, alpha=0.4)

    # Parabolic SAR dots
    sar_up_idx   = sar_s[sar_up  * np.ones(len(sar_s), dtype=bool)]
    sar_down_idx = sar_s[~(sar_up * np.ones(len(sar_s), dtype=bool))]
    ax1.scatter(dates, sar_s, s=4,
                c=[GREEN if sar_up else RED for _ in dates],
                zorder=3, label='SAR', alpha=0.7)

    # Fibonacci levels
    fib_colors = [MUTED, '#b3d9ff', BLUE, YELLOW, ORANGE, RED, MUTED]
    for (label, lvl), fc in zip(fib_levels.items(), fib_colors):
        ax1.axhline(lvl, color=fc, lw=0.6, ls=':', alpha=0.6)
        ax1.text(dates[2], lvl, f' Fib {label} ${lvl:.2f}',
                 color=fc, fontsize=6, va='bottom', alpha=0.85)

    # Support / Resistance
    ax1.axhline(resistance, color=RED,   lw=0.9, ls='-.', alpha=0.7)
    ax1.axhline(support,    color=GREEN, lw=0.9, ls='-.', alpha=0.7)
    ax1.text(dates[-1], resistance, f' R ${resistance:.2f}', color=RED,   fontsize=7, va='bottom')
    ax1.text(dates[-1], support,    f' S ${support:.2f}',    color=GREEN, fontsize=7, va='top')

    # Entry / Stop / Targets
    for level, color, label in [
        (price_now, BLUE,  f'Entry ${price_now:.2f}'),
        (stop_loss, RED,   f'Stop  ${stop_loss}'),
        (target1,   GREEN, f'T1    ${target1}'),
        (target2,   CYAN,  f'T2    ${target2}'),
        (target3,   PURPLE,f'T3    ${target3}'),
    ]:
        ax1.axhline(level, color=color, lw=0.8, ls='--', alpha=0.65)
        ax1.text(dates[int(len(dates)*0.55)], level, f' {label}',
                 color=color, fontsize=7, va='bottom', fontweight='bold')

    # Buy / Sell arrows
    ax1.scatter(dates[buy_sig],  close[buy_sig]  * 0.983,
                marker='^', color=CYAN,  s=70, zorder=6, label='Buy',  alpha=0.9)
    ax1.scatter(dates[sell_sig], close[sell_sig] * 1.017,
                marker='v', color=RED,   s=70, zorder=6, label='Sell', alpha=0.9)

    ax1.set_title(
        f'{ticker}  |  ${price_now:.2f}  |  {action}  (score {score:+d})'
        f'  |  Stop ${stop_loss}  T1 ${target1}  T2 ${target2}  T3 ${target3}',
        color=a_color, fontsize=12, pad=10, fontweight='bold')
    ax1.legend(loc='upper left', facecolor=PANEL, edgecolor=BORDER,
               labelcolor=MUTED, fontsize=7, ncol=5)
    ax1.set_ylabel('Price ($)', color=MUTED, fontsize=9)
    plt.setp(ax1.get_xticklabels(), visible=False)

    # ── Panel 2: Volume ───────────────────────────────────────
    vcol = [GREEN if close.iloc[i] >= close.iloc[i-1] else RED for i in range(len(close))]
    ax2.bar(dates, volume, color=vcol, alpha=0.65, width=1)
    vol_ma = volume.rolling(20).mean()
    ax2.plot(dates, vol_ma, color=YELLOW, lw=0.8, alpha=0.7)
    ax2.set_ylabel('Vol', color=MUTED, fontsize=8)
    plt.setp(ax2.get_xticklabels(), visible=False)

    # ── Panel 3: RSI ──────────────────────────────────────────
    ax3.plot(dates, rsi_s, color=PURPLE, lw=1.2, label=f'RSI {rsi_s.iloc[-1]:.1f}')
    ax3.axhline(70, color=RED,   lw=0.8, ls='--', alpha=0.6)
    ax3.axhline(50, color=MUTED, lw=0.5, ls=':', alpha=0.5)
    ax3.axhline(30, color=GREEN, lw=0.8, ls='--', alpha=0.6)
    ax3.fill_between(dates, rsi_s, 70, where=(rsi_s >= 70), alpha=0.12, color=RED)
    ax3.fill_between(dates, rsi_s, 30, where=(rsi_s <= 30), alpha=0.12, color=GREEN)
    ax3.set_ylim(0, 100)
    ax3.set_ylabel('RSI', color=MUTED, fontsize=9)
    ax3.legend(loc='upper left', facecolor=PANEL, edgecolor=BORDER, labelcolor=MUTED, fontsize=7)
    plt.setp(ax3.get_xticklabels(), visible=False)

    # ── Panel 4: Stochastic ───────────────────────────────────
    ax4.plot(dates, stoch_k, color=BLUE,   lw=1.1, label=f'%K {stoch_k.iloc[-1]:.1f}')
    ax4.plot(dates, stoch_d, color=YELLOW, lw=1.1, label=f'%D {stoch_d.iloc[-1]:.1f}')
    ax4.axhline(80, color=RED,   lw=0.8, ls='--', alpha=0.6)
    ax4.axhline(50, color=MUTED, lw=0.5, ls=':', alpha=0.4)
    ax4.axhline(20, color=GREEN, lw=0.8, ls='--', alpha=0.6)
    ax4.fill_between(dates, stoch_k, 80, where=(stoch_k >= 80), alpha=0.1, color=RED)
    ax4.fill_between(dates, stoch_k, 20, where=(stoch_k <= 20), alpha=0.1, color=GREEN)
    ax4.set_ylim(0, 100)
    ax4.set_ylabel('Stoch', color=MUTED, fontsize=9)
    ax4.legend(loc='upper left', facecolor=PANEL, edgecolor=BORDER, labelcolor=MUTED, fontsize=7)
    plt.setp(ax4.get_xticklabels(), visible=False)

    # ── Panel 5: MACD ─────────────────────────────────────────
    ax5.plot(dates, macd_s, color=BLUE,   lw=1.2, label=f'MACD {macd_s.iloc[-1]:.2f}')
    ax5.plot(dates, sig_s,  color=YELLOW, lw=1.2, label=f'Signal {sig_s.iloc[-1]:.2f}')
    hcol = [GREEN if v >= 0 else RED for v in hist_s]
    ax5.bar(dates, hist_s, color=hcol, alpha=0.55, width=1)
    ax5.axhline(0, color=MUTED, lw=0.5)
    ax5.set_ylabel('MACD', color=MUTED, fontsize=9)
    ax5.legend(loc='upper left', facecolor=PANEL, edgecolor=BORDER, labelcolor=MUTED, fontsize=7)
    plt.setp(ax5.get_xticklabels(), visible=False)

    # ── Panel 6: OBV ──────────────────────────────────────────
    ax6.plot(dates, obv_s, color=CYAN, lw=1.1, label='OBV')
    obv_ma = obv_s.rolling(20).mean()
    ax6.plot(dates, obv_ma, color=ORANGE, lw=0.9, ls='--', label='OBV MA20', alpha=0.8)
    ax6.fill_between(dates, obv_s, obv_ma,
                     where=(obv_s >= obv_ma), alpha=0.08, color=GREEN)
    ax6.fill_between(dates, obv_s, obv_ma,
                     where=(obv_s <  obv_ma), alpha=0.08, color=RED)
    ax6.set_ylabel('OBV', color=MUTED, fontsize=9)
    ax6.legend(loc='upper left', facecolor=PANEL, edgecolor=BORDER, labelcolor=MUTED, fontsize=7)
    ax6.tick_params(colors=MUTED)

    # ── Summary footer ────────────────────────────────────────
    reason_str = '  |  '.join(reasons[:6])
    footer = (f"Signal: {action} (score {score:+d})    "
              f"Entry: ${price_now:.2f}    Stop: ${stop_loss}    "
              f"T1: ${target1}    T2: ${target2}    T3: ${target3}    "
              f"Risk: ${risk}    R:R = 1:{rr1}\n"
              f"Reasons: {reason_str}")
    fig.text(0.5, 0.002, footer, ha='center', color=MUTED, fontsize=7.5,
             fontfamily='monospace',
             bbox=dict(boxstyle='round', facecolor=PANEL, edgecolor=BORDER, alpha=0.9))

    # ── Save ──────────────────────────────────────────────────
    out_path = os.path.join(DOCS, f"{ticker}_{period}_analysis.png")
    plt.savefig(out_path, dpi=150, bbox_inches='tight', facecolor=BG)
    plt.close()

    # ── Print summary ─────────────────────────────────────────
    print(f"\n{'='*58}")
    print(f"  {ticker} — {action}  (score {score:+d})")
    print(f"{'='*58}")
    print(f"  Price      : ${price_now:.2f}")
    print(f"  Stop Loss  : ${stop_loss}   (risk  ${risk})")
    print(f"  Target 1   : ${target1}   (profit ${round(target1-price_now,2)})  R:R 1:{rr1}")
    print(f"  Target 2   : ${target2}   (profit ${round(target2-price_now,2)})")
    print(f"  Target 3   : ${target3}   (profit ${round(target3-price_now,2)})")
    print(f"  ATR (14)   : ${atr_now:.2f}")
    print(f"  RSI        : {rsi_s.iloc[-1]:.1f}")
    print(f"  Stoch %K   : {stoch_k.iloc[-1]:.1f}")
    print(f"  SAR Trend  : {'UPTREND' if sar_up else 'DOWNTREND'}")
    print(f"  Reasons    : {', '.join(reasons)}")
    print(f"{'='*58}")
    print(f"  Saved      : {out_path}")
    return out_path


# ── Batch scan ────────────────────────────────────────────────────────────────

def scan_all(tickers, period="6mo"):
    rows = []
    for t in tickers:
        try:
            df = yf.download(t, period=period, progress=False, auto_adjust=True)
            if df.empty: continue
            close  = df['Close'].squeeze()
            high   = df['High'].squeeze()
            low    = df['Low'].squeeze()
            volume = df['Volume'].squeeze()

            rsi_s            = rsi(close)
            macd_s, sig_s, hist_s = macd(close)
            stoch_k, _       = stochastic(high, low, close)
            vwap_s           = vwap(high, low, close, volume)
            _, bb_up, bb_lo  = bollinger(close)
            sma50            = close.rolling(50).mean()
            sma200           = close.rolling(200).mean()
            atr_now          = float(atr(high, low, close).iloc[-1])
            p                = float(close.iloc[-1])

            action, color, score, _ = score_signals(
                close, high, low, rsi_s, macd_s, sig_s, hist_s,
                stoch_k, sma50, sma200, bb_up, bb_lo, vwap_s)

            rows.append({
                'Ticker': t,
                'Price':  f"${p:.2f}",
                'RSI':    f"{rsi_s.iloc[-1]:.1f}",
                'Stoch':  f"{stoch_k.iloc[-1]:.1f}",
                'MACD':   'Bull' if macd_s.iloc[-1] > sig_s.iloc[-1] else 'Bear',
                'ATR':    f"${atr_now:.2f}",
                'Score':  f"{score:+d}",
                'Signal': action,
            })
        except Exception as e:
            rows.append({'Ticker': t, 'Signal': f'Error: {e}'})

    result = pd.DataFrame(rows)
    print("\n" + "="*80)
    print(result.to_string(index=False))
    print("="*80)

    out = os.path.join(DOCS, "watchlist_scan.csv")
    result.to_csv(out, index=False)
    print(f"Saved: {out}")
    return result


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    args = sys.argv[1:]

    if not args or args[0].lower() == "scan":
        watchlist = ["AAPL","GOOGL","MSFT","TSLA","NVDA","META","AMZN","NFLX","AMD","SPY"]
        period    = args[1] if len(args) > 1 else "6mo"
        scan_all(watchlist, period)
    else:
        ticker = args[0].upper()
        period = args[1] if len(args) > 1 else "6mo"
        plot_stock(ticker, period)
