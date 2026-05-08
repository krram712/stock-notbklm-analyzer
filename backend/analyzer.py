import io, base64, warnings, os, math
import numpy as np
import pandas as pd
import yfinance as yf
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
import matplotlib.dates as mdates
from matplotlib.patches import Rectangle, FancyBboxPatch
from matplotlib.lines import Line2D

# Disable mathtext so dollar signs in labels don't cause ParseException
matplotlib.rcParams['text.parse_math'] = False

def _clean(v):
    if isinstance(v, dict): return {k: _clean(x) for k, x in v.items()}
    if isinstance(v, list): return [_clean(x) for x in v]
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)): return None
    if isinstance(v, (np.floating, np.integer)):
        f = float(v)
        return None if (math.isnan(f) or math.isinf(f)) else f
    return v

warnings.filterwarnings('ignore')

DOCS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs')
os.makedirs(DOCS, exist_ok=True)

BG='#0d1117'; PANEL='#161b22'; BORDER='#30363d'; MUTED='#8b949e'
BLUE='#58a6ff'; GREEN='#3fb950'; RED='#ff7b72'; YELLOW='#f0c040'
PURPLE='#d2a8ff'; CYAN='#39d353'; ORANGE='#ffa657'


# ── Indicator helpers ─────────────────────────────────────────────────────────

def _rsi(c, p=14):
    d=c.diff(); g=d.where(d>0,0).rolling(p).mean()
    l=(-d.where(d<0,0)).rolling(p).mean()
    return 100 - 100/(1+g/l)

def _macd(c, f=12, s=26, sig=9):
    m=c.ewm(span=f,adjust=False).mean()-c.ewm(span=s,adjust=False).mean()
    sl=m.ewm(span=sig,adjust=False).mean()
    return m, sl, m-sl

def _bb(c, p=20, std=2):
    sma=c.rolling(p).mean(); sd=c.rolling(p).std()
    return sma, sma+std*sd, sma-std*sd

def _stoch(h, l, c, k=14, d=3):
    ll=l.rolling(k).min(); hh=h.rolling(k).max()
    kl=100*(c-ll)/(hh-ll+1e-10)
    return kl, kl.rolling(d).mean()

def _vwap(h, l, c, v):
    tp=(h+l+c)/3
    return (tp*v).cumsum()/(v.cumsum()+1e-10)

def _obv(c, v):
    return (np.sign(c.diff()).fillna(0)*v).cumsum()

def _atr(h, l, c, p=14):
    tr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    return tr.rolling(p).mean()

def _sar(high_a, low_a, af0=0.02, af_max=0.20):
    n=len(high_a); sar=np.full(n,np.nan)
    up=True; af=af0; ep=low_a[0]; sar[0]=high_a[0]
    for i in range(1,n):
        ps=sar[i-1]
        if up:
            sar[i]=ps+af*(ep-ps)
            sar[i]=min(sar[i], low_a[max(0,i-1)], low_a[max(0,i-2)])
            if low_a[i]<sar[i]: up=False;af=af0;ep=low_a[i];sar[i]=ep
            elif high_a[i]>ep:  ep=high_a[i];af=min(af+af0,af_max)
        else:
            sar[i]=ps+af*(ep-ps)
            sar[i]=max(sar[i], high_a[max(0,i-1)], high_a[max(0,i-2)])
            if high_a[i]>sar[i]: up=True;af=af0;ep=high_a[i];sar[i]=ep
            elif low_a[i]<ep:   ep=low_a[i];af=min(af+af0,af_max)
    return sar, up

def _fib(lo, hi):
    d=hi-lo
    return {'0%':hi,'23.6%':hi-0.236*d,'38.2%':hi-0.382*d,
            '50.0%':hi-0.500*d,'61.8%':hi-0.618*d,'78.6%':hi-0.786*d,'100%':lo}


# ── Candlestick pattern detection (last bar) ──────────────────────────────────

def _candle_pattern(o_a, h_a, l_a, c_a):
    if len(c_a) < 3:
        return 'Insufficient data', 'neutral'
    c1o, c1h, c1l, c1c = float(o_a[-2]), float(h_a[-2]), float(l_a[-2]), float(c_a[-2])
    c2o, c2h, c2l, c2c = float(o_a[-1]), float(h_a[-1]), float(l_a[-1]), float(c_a[-1])
    r2    = c2h - c2l
    body2 = abs(c2c - c2o)
    bull2 = c2c > c2o
    body1 = abs(c1c - c1o)
    bull1 = c1c > c1o
    if r2 < 1e-10:
        return 'Flat candle', 'neutral'
    bp = body2 / r2
    lw = min(c2o, c2c) - c2l
    uw = c2h - max(c2o, c2c)
    if bp < 0.10:
        return 'Doji (Indecision)', 'neutral'
    if lw > body2 * 2.5 and uw < body2 * 0.5 and bp > 0.12:
        return 'Hammer (Bullish Reversal)', 'bull'
    if uw > body2 * 2.5 and lw < body2 * 0.5 and bp > 0.12:
        return 'Shooting Star (Bearish)', 'bear'
    if bull2 and not bull1 and body2 > body1 and c2o < c1c and c2c > c1o:
        return 'Bullish Engulfing', 'bull'
    if not bull2 and bull1 and body2 > body1 and c2o > c1c and c2c < c1o:
        return 'Bearish Engulfing', 'bear'
    if bp > 0.85:
        return ('Bullish Marubozu (Strong)', 'bull') if bull2 else ('Bearish Marubozu (Strong)', 'bear')
    return ('Bullish Candle', 'bull') if bull2 else ('Bearish Candle', 'bear')


# ── Full 17-factor confluence scoring ─────────────────────────────────────────

def _score(c, h, l, o, rsi_s, macd_s, sig_s, hist_s, stoch_k, stoch_d,
           sma20, sma50, sma200, bb_up, bb_lo, vwap_s, obv_s, atr_s, sar_up, v):

    p     = float(c.iloc[-1])
    r     = float(rsi_s.iloc[-1])
    m     = float(macd_s.iloc[-1])
    sig   = float(sig_s.iloc[-1])
    hist  = float(hist_s.iloc[-1])
    histp = float(hist_s.iloc[-2]) if len(hist_s) > 2 else hist
    sk    = float(stoch_k.iloc[-1])
    sdv   = float(stoch_d.iloc[-1])
    s20   = float(sma20.iloc[-1])
    s50   = float(sma50.iloc[-1])  if pd.notna(sma50.iloc[-1])  else p
    s200  = float(sma200.iloc[-1]) if pd.notna(sma200.iloc[-1]) else p
    ub    = float(bb_up.iloc[-1])
    lb    = float(bb_lo.iloc[-1])
    vw    = float(vwap_s.iloc[-1])

    score     = 0
    reasons   = []
    checklist = []

    def add(label, status, detail, pts):
        nonlocal score
        score += pts
        checklist.append({'label': label, 'status': status, 'detail': detail, 'points': pts})

    # ── TREND ─────────────────────────────────────────────────────────────────

    # 1. Price vs SMA50
    if p > s50:
        add('Price > SMA50', 'bull', f'${p:.2f} above SMA50 ${s50:.2f}  (+{((p/s50-1)*100):.1f}%)', 1)
    else:
        add('Price < SMA50', 'bear', f'${p:.2f} below SMA50 ${s50:.2f}  ({((p/s50-1)*100):.1f}%)', -1)

    # 2. Price vs SMA200
    if p > s200:
        add('Price > SMA200', 'bull', f'${p:.2f} above SMA200 ${s200:.2f}  (+{((p/s200-1)*100):.1f}%)', 1)
    else:
        add('Price < SMA200', 'bear', f'${p:.2f} below SMA200 ${s200:.2f}  ({((p/s200-1)*100):.1f}%)', -1)

    # 3. Golden / Death Cross (SMA50 vs SMA200)
    sma50_clean  = sma50.dropna()
    sma200_clean = sma200.dropna()
    if len(sma50_clean) >= 2 and len(sma200_clean) >= 2:
        if s50 > s200:
            cross   = (sma50 > sma200) & (sma50.shift(1) <= sma200.shift(1))
            recent  = bool(cross.tail(20).any())
            if recent:
                add('Golden Cross (Recent!)', 'bull', 'SMA50 just crossed above SMA200 — strong signal', 3)
                reasons.append('Golden Cross!')
            else:
                add('Golden Cross Active', 'bull', 'SMA50 above SMA200 — bull trend confirmed', 2)
                reasons.append('Golden Cross active')
        else:
            cross   = (sma50 < sma200) & (sma50.shift(1) >= sma200.shift(1))
            recent  = bool(cross.tail(20).any())
            if recent:
                add('Death Cross (Recent!)', 'bear', 'SMA50 just crossed below SMA200 — strong signal', -3)
                reasons.append('Death Cross!')
            else:
                add('Death Cross Active', 'bear', 'SMA50 below SMA200 — bear trend confirmed', -2)
                reasons.append('Death Cross active')

    # 4. Price structure: Higher Highs & Lows (uptrend) / Lower Highs & Lows (downtrend)
    win5h = h.rolling(5).max().dropna()
    win5l = l.rolling(5).min().dropna()
    if len(win5h) >= 8:
        ph = win5h.tail(6).values
        pl = win5l.tail(6).values
        hh  = all(ph[i] >= ph[i-1] for i in range(1, len(ph)))
        hl  = all(pl[i] >= pl[i-1] for i in range(1, len(pl)))
        lh  = all(ph[i] <= ph[i-1] for i in range(1, len(ph)))
        ll  = all(pl[i] <= pl[i-1] for i in range(1, len(pl)))
        if hh and hl:
            add('Higher Highs & Higher Lows', 'bull', 'Classic uptrend — each swing higher than last', 2)
            reasons.append('HH+HL uptrend')
        elif lh and ll:
            add('Lower Highs & Lower Lows', 'bear', 'Classic downtrend — each swing lower than last', -2)
            reasons.append('LH+LL downtrend')
        else:
            add('Price Structure Ranging', 'neutral', 'Mixed highs/lows — consolidation or reversal', 0)

    # 5. VWAP position
    if p > vw:
        add('Above VWAP', 'bull', f'Price ${p:.2f} > VWAP ${vw:.2f}  (+{((p/vw-1)*100):.2f}%) — institutions long', 1)
    else:
        add('Below VWAP', 'bear', f'Price ${p:.2f} < VWAP ${vw:.2f}  ({((p/vw-1)*100):.2f}%) — institutions short', -1)

    # 6. Parabolic SAR
    if sar_up:
        add('SAR Uptrend', 'bull', 'SAR dots below price — bullish trailing stop active', 1)
    else:
        add('SAR Downtrend', 'bear', 'SAR dots above price — bearish trailing stop active', -1)

    # ── MOMENTUM ──────────────────────────────────────────────────────────────

    # 7. RSI zone (core signal)
    if r < 30:
        add('RSI Oversold', 'bull', f'RSI {r:.1f} — extreme oversold, high reversal probability', 3)
        reasons.append(f'RSI oversold {r:.0f}')
    elif 40 <= r <= 65:
        add('RSI Bull Zone (40-65)', 'bull', f'RSI {r:.1f} — ideal bull momentum range', 2)
        reasons.append(f'RSI healthy {r:.0f}')
    elif r > 70:
        add('RSI Overbought', 'bear', f'RSI {r:.1f} — extreme overbought, pullback likely', -3)
        reasons.append(f'RSI overbought {r:.0f}')
    elif r > 65:
        add('RSI Elevated (65-70)', 'bear', f'RSI {r:.1f} — approaching overbought territory', -1)
    else:
        add('RSI Weak (<40)', 'bear', f'RSI {r:.1f} — below neutral, bearish bias', -1)

    # 8. RSI direction trend (5-bar slope)
    r5 = float(rsi_s.iloc[-6]) if len(rsi_s) > 6 else r
    delta = r - r5
    if delta > 2 and r < 70:
        add('RSI Rising', 'bull', f'RSI up {delta:.1f} pts over 5 bars — momentum building', 1)
        reasons.append('RSI rising')
    elif delta < -2 and r > 30:
        add('RSI Falling', 'bear', f'RSI down {abs(delta):.1f} pts over 5 bars — momentum fading', -1)
        reasons.append('RSI falling')

    # 9. RSI Divergence
    if len(c) >= 20 and len(rsi_s) >= 20:
        p20   = c.tail(20)
        r20   = rsi_s.tail(20)
        p_lo  = float(p20.iloc[:-1].min())
        p_hi  = float(p20.iloc[:-1].max())
        r_lo  = float(r20.iloc[:-1].min())
        r_hi  = float(r20.iloc[:-1].max())
        cur_p = float(p20.iloc[-1])
        cur_r = float(r20.iloc[-1])
        if cur_p < p_lo * 0.995 and cur_r > r_lo + 3:
            add('RSI Bullish Divergence', 'bull',
                'Price made new low but RSI did not — reversal signal', 2)
            reasons.append('Bullish RSI divergence')
        elif cur_p > p_hi * 1.005 and cur_r < r_hi - 3:
            add('RSI Bearish Divergence', 'bear',
                'Price made new high but RSI did not — exhaustion signal', -2)
            reasons.append('Bearish RSI divergence')

    # 10. MACD vs Signal line
    if m > sig:
        add('MACD Bullish Cross', 'bull', f'MACD {m:.3f} > Signal {sig:.3f} — buy momentum', 2)
        reasons.append('MACD bullish')
    else:
        add('MACD Bearish Cross', 'bear', f'MACD {m:.3f} < Signal {sig:.3f} — sell momentum', -2)
        reasons.append('MACD bearish')

    # 11. MACD vs zero line
    if m > 0:
        add('MACD Above Zero', 'bull', f'MACD {m:.3f} — positive territory, trend confirmed bull', 1)
    else:
        add('MACD Below Zero', 'bear', f'MACD {m:.3f} — negative territory, trend confirmed bear', -1)

    # 12. MACD histogram momentum (expanding = accelerating)
    if hist > 0 and hist > histp:
        add('MACD Histogram Expanding+', 'bull',
            f'Histogram {hist:.3f} > {histp:.3f} — buying acceleration', 1)
        reasons.append('Momentum accelerating')
    elif hist < 0 and hist < histp:
        add('MACD Histogram Expanding−', 'bear',
            f'Histogram {hist:.3f} < {histp:.3f} — selling acceleration', -1)
        reasons.append('Selling accelerating')

    # 13. Stochastic
    if sk < 20 and sdv < 20:
        add('Stoch Both Oversold (<20)', 'bull',
            f'%K {sk:.0f} & %D {sdv:.0f} — maximum oversold, high reversal probability', 2)
        reasons.append(f'Stoch oversold {sk:.0f}')
    elif sk > 80 and sdv > 80:
        add('Stoch Both Overbought (>80)', 'bear',
            f'%K {sk:.0f} & %D {sdv:.0f} — maximum overbought, high reversal probability', -2)
        reasons.append(f'Stoch overbought {sk:.0f}')
    elif sk > sdv and sk < 80:
        add('Stoch %K > %D (Bullish)', 'bull', f'%K {sk:.0f} above %D {sdv:.0f}', 1)
    elif sk < sdv and sk > 20:
        add('Stoch %K < %D (Bearish)', 'bear', f'%K {sk:.0f} below %D {sdv:.0f}', -1)

    # ── VOLUME ────────────────────────────────────────────────────────────────

    # 14. OBV trend (accumulation vs distribution)
    if len(obv_s) >= 10:
        obv_slope = float(obv_s.iloc[-1]) - float(obv_s.iloc[-10])
        if obv_slope > 0:
            add('OBV Rising (Accumulation)', 'bull',
                'Smart money buying — On-Balance Volume trending up', 1)
        else:
            add('OBV Falling (Distribution)', 'bear',
                'Smart money selling — On-Balance Volume trending down', -1)

    # 15. Volume bias: average up-day volume vs down-day volume
    if len(c) >= 20:
        rc   = c.tail(20); rv = v.tail(20)
        diff = rc.diff()
        up_v = float(rv[diff > 0].mean()) if (diff > 0).any() else 0.0
        dn_v = float(rv[diff < 0].mean()) if (diff < 0).any() else 0.0
        if up_v > 0 and dn_v > 0:
            ratio = up_v / dn_v
            if ratio > 1.25:
                add('Bullish Volume Dominance', 'bull',
                    f'Up-day avg vol {up_v/1e6:.1f}M vs Down {dn_v/1e6:.1f}M (×{ratio:.1f}x)', 2)
                reasons.append('Buying volume dominant')
            elif ratio < 0.80:
                add('Bearish Volume Dominance', 'bear',
                    f'Down-day avg vol {dn_v/1e6:.1f}M vs Up {up_v/1e6:.1f}M (÷{1/ratio:.1f}x)', -2)
                reasons.append('Selling volume dominant')
            else:
                add('Volume Balanced', 'neutral',
                    f'Up {up_v/1e6:.1f}M ≈ Down {dn_v/1e6:.1f}M — no clear bias', 0)

    # ── VOLATILITY ────────────────────────────────────────────────────────────

    # 16. Bollinger Band position
    bb_mid = (ub + lb) / 2
    if p < lb:
        add('Below BB Lower Band', 'bull',
            f'Price below lower BB — statistically oversold bounce setup', 2)
        reasons.append('Below BB lower')
    elif p > ub:
        add('Above BB Upper Band', 'bear',
            f'Price above upper BB — statistically overbought fade setup', -2)
        reasons.append('Above BB upper')
    elif p > bb_mid:
        add('Above BB Midline (SMA20)', 'bull', f'Price ${p:.2f} > SMA20 ${s20:.2f}', 1)
    else:
        add('Below BB Midline (SMA20)', 'bear', f'Price ${p:.2f} < SMA20 ${s20:.2f}', -1)

    # 17. ATR relative squeeze
    if len(atr_s) >= 20:
        atr_now = float(atr_s.iloc[-1])
        atr_avg = float(atr_s.tail(20).mean())
        if atr_avg > 0:
            if atr_now < atr_avg * 0.75:
                if score > 0:
                    add('ATR Squeeze → Bull Breakout', 'bull',
                        f'ATR ${atr_now:.2f} << avg ${atr_avg:.2f} — volatility coiling, breakout likely', 1)
                else:
                    add('ATR Squeeze → Bear Breakdown', 'bear',
                        f'ATR ${atr_now:.2f} << avg ${atr_avg:.2f} — volatility coiling, breakdown likely', -1)
            elif atr_now > atr_avg * 1.5:
                add('ATR Spike (High Volatility)', 'neutral',
                    f'ATR ${atr_now:.2f} >> avg ${atr_avg:.2f} — extreme volatility, wait for calm', 0)

    # ── CANDLESTICK PATTERN ───────────────────────────────────────────────────

    if len(o) >= 3:
        cpat, cstatus = _candle_pattern(o.values, h.values, l.values, c.values)
        pts = 1 if cstatus == 'bull' else (-1 if cstatus == 'bear' else 0)
        add(f'Candle: {cpat}', cstatus, 'Last-bar candlestick pattern', pts)
        if cstatus in ('bull', 'bear'):
            reasons.append(cpat)

    # ── CONFLUENCE SUMMARY ────────────────────────────────────────────────────

    bull_n = sum(1 for x in checklist if x['status'] == 'bull')
    bear_n = sum(1 for x in checklist if x['status'] == 'bear')
    total  = bull_n + bear_n
    conf_pct = int(bull_n / total * 100) if total > 0 else 50

    # Score → action label (range roughly ±25)
    if   score >= 16: action, color = 'STRONG BUY',  '#00ff88'
    elif score >= 9:  action, color = 'BUY',          '#3fb950'
    elif score >= 3:  action, color = 'MILD BUY',     '#7ee787'
    elif score >= -2: action, color = 'HOLD / WAIT',  '#f0c040'
    elif score >= -9: action, color = 'MILD SELL',    '#ffa657'
    elif score >= -16:action, color = 'SELL',         '#ff7b72'
    else:             action, color = 'STRONG SELL',  '#ff0000'

    return action, color, score, reasons, checklist, bull_n, bear_n, conf_pct


# ── Main analyze function ─────────────────────────────────────────────────────

def analyze(ticker: str, period: str = '6mo') -> dict:
    df = yf.download(ticker, period=period, progress=False, auto_adjust=True)
    if df.empty:
        raise ValueError(f'No data for {ticker}')

    o = df['Open'].squeeze();  c = df['Close'].squeeze()
    h = df['High'].squeeze();  l = df['Low'].squeeze()
    v = df['Volume'].squeeze(); dates = c.index

    sma20, bb_up, bb_lo = _bb(c)
    sma50  = c.rolling(50).mean()
    sma200 = c.rolling(200).mean()
    rsi_s  = _rsi(c)
    macd_s, sig_s, hist_s = _macd(c)
    stoch_k, stoch_d = _stoch(h, l, c)
    vwap_s = _vwap(h, l, c, v)
    obv_s  = _obv(c, v)
    atr_s  = _atr(h, l, c)
    sar_a, sar_up = _sar(h.values, l.values)
    sar_s  = pd.Series(sar_a, index=dates)

    n   = min(60, len(c))
    fib = _fib(float(c.iloc[-n:].min()), float(c.iloc[-n:].max()))

    action, a_color, score, reasons, checklist, bull_n, bear_n, conf_pct = _score(
        c, h, l, o, rsi_s, macd_s, sig_s, hist_s,
        stoch_k, stoch_d, sma20, sma50, sma200, bb_up, bb_lo,
        vwap_s, obv_s, atr_s, sar_up, v)

    price  = float(c.iloc[-1])
    atr_v  = float(atr_s.iloc[-1])
    stop   = round(price - 1.5 * atr_v, 2)
    t1     = round(price + 2.0 * atr_v, 2)
    t2     = round(price + 3.5 * atr_v, 2)
    t3     = round(price + 5.0 * atr_v, 2)
    risk   = round(price - stop, 2)
    rr     = round((t1 - price) / risk, 1) if risk > 0 else 0

    resist = float(c.rolling(10).max().dropna().tail(5).mean())
    supp   = float(c.rolling(10).min().dropna().tail(5).mean())

    # Buy/Sell crossover signals
    rsi_buy    = (rsi_s > 30) & (rsi_s.shift(1) <= 30)
    macd_buy   = (hist_s > 0) & (hist_s.shift(1) <= 0)
    stoch_buy  = (stoch_k > 20) & (stoch_k.shift(1) <= 20)
    buy_sig    = rsi_buy | macd_buy | stoch_buy

    rsi_sell   = (rsi_s < 70) & (rsi_s.shift(1) >= 70)
    macd_sell  = (hist_s < 0) & (hist_s.shift(1) >= 0)
    stoch_sell = (stoch_k < 80) & (stoch_k.shift(1) >= 80)
    sell_sig   = rsi_sell | macd_sell | stoch_sell

    def to_signals(mask):
        return [{'date': str(d.date()), 'price': round(float(c[d]), 2)}
                for d in dates[mask][-20:]]

    result = {
        'ticker':       ticker,
        'period':       period,
        'price':        price,
        'action':       action,
        'action_color': a_color,
        'score':        score,
        'reasons':      reasons,
        'confluence': {
            'bull_count': bull_n,
            'bear_count': bear_n,
            'bull_pct':   conf_pct,
            'checklist':  checklist,
        },
        'levels': {
            'stop': stop, 't1': t1, 't2': t2, 't3': t3,
            'risk': risk, 'rr': rr,
            'resistance': round(resist, 2),
            'support':    round(supp, 2),
        },
        'indicators': {
            'rsi':       round(float(rsi_s.iloc[-1]),  1),
            'macd':      round(float(macd_s.iloc[-1]), 3),
            'signal':    round(float(sig_s.iloc[-1]),  3),
            'stoch_k':   round(float(stoch_k.iloc[-1]), 1),
            'stoch_d':   round(float(stoch_d.iloc[-1]), 1),
            'atr':       round(atr_v, 2),
            'vwap':      round(float(vwap_s.iloc[-1]), 2),
            'obv':       int(obv_s.iloc[-1]),
            'sma20':     round(float(sma20.iloc[-1]),  2),
            'sma50':     round(float(sma50.iloc[-1]),  2),
            'sma200':    round(float(sma200.iloc[-1]), 2),
            'sar':       round(float(sar_s.iloc[-1]),  2),
            'sar_trend': 'uptrend' if sar_up else 'downtrend',
        },
        'fibonacci':     {k: round(fv, 2) for k, fv in fib.items()},
        'buy_signals':   to_signals(buy_sig),
        'sell_signals':  to_signals(sell_sig),
        'chart_data': {
            'dates':   [str(d.date()) for d in dates],
            'close':   [round(float(x), 2) for x in c],
            'sma20':   [round(float(x), 2) if pd.notna(x) else None for x in sma20],
            'sma50':   [round(float(x), 2) if pd.notna(x) else None for x in sma50],
            'sma200':  [round(float(x), 2) if pd.notna(x) else None for x in sma200],
            'bb_up':   [round(float(x), 2) if pd.notna(x) else None for x in bb_up],
            'bb_lo':   [round(float(x), 2) if pd.notna(x) else None for x in bb_lo],
            'vwap':    [round(float(x), 2) if pd.notna(x) else None for x in vwap_s],
            'rsi':     [round(float(x), 1) if pd.notna(x) else None for x in rsi_s],
            'macd':    [round(float(x), 3) if pd.notna(x) else None for x in macd_s],
            'signal':  [round(float(x), 3) if pd.notna(x) else None for x in sig_s],
            'hist':    [round(float(x), 3) if pd.notna(x) else None for x in hist_s],
            'stoch_k': [round(float(x), 1) if pd.notna(x) else None for x in stoch_k],
            'stoch_d': [round(float(x), 1) if pd.notna(x) else None for x in stoch_d],
            'volume':  [int(x) for x in v],
        },
    }
    return _clean(result)


# ── Chart helpers ─────────────────────────────────────────────────────────────

def _draw_candles(ax, idx, open_s, high_s, low_s, close_s):
    """Draw OHLC candlesticks using matplotlib patches."""
    xn = mdates.date2num(idx.to_pydatetime())
    bw = (xn[1] - xn[0]) * 0.65 if len(xn) > 1 else 0.4
    for xi, o, h, l, c_val in zip(xn, open_s, high_s, low_s, close_s):
        if any(np.isnan(v) for v in [o, h, l, c_val]):
            continue
        bull  = c_val >= o
        color = GREEN if bull else RED
        # High-Low wick
        ax.plot([xi, xi], [l, h], color=color, lw=0.9, zorder=3, solid_capstyle='round')
        # Candle body
        bh = max(abs(c_val - o), (h - l) * 0.005)
        rect = Rectangle(
            (xi - bw / 2, min(o, c_val)), bw, bh,
            facecolor=color, edgecolor=color, alpha=0.88, linewidth=0, zorder=4
        )
        ax.add_patch(rect)
    ax.xaxis_date()


def _style_ax(ax):
    ax.set_facecolor(BG)
    ax.tick_params(colors=MUTED, labelsize=8)
    for sp in ax.spines.values():
        sp.set_color(BORDER)
    ax.grid(color='#1e2530', lw=0.4, alpha=0.8, linestyle='--')


def _label(ax, text, color=MUTED, size=8, side='left'):
    ax.text(0.01 if side == 'left' else 0.99, 0.96, text,
            transform=ax.transAxes, color=color, fontsize=size,
            va='top', ha='left' if side == 'left' else 'right',
            fontweight='bold',
            bbox=dict(boxstyle='round,pad=0.3', facecolor=PANEL, edgecolor=BORDER, alpha=0.85))


# ── Chart PNG ─────────────────────────────────────────────────────────────────

def chart_png(ticker: str, period: str = '6mo') -> str:
    data = analyze(ticker, period)
    cd   = data['chart_data']
    idx  = pd.to_datetime(cd['dates'])

    # Re-download OHLC for candlesticks (chart_data only has close)
    raw  = yf.download(ticker, period=period, progress=False, auto_adjust=True)
    open_s  = raw['Open'].squeeze()
    high_s  = raw['High'].squeeze()
    low_s   = raw['Low'].squeeze()
    close_s = raw['Close'].squeeze()
    raw_idx = close_s.index

    close  = pd.Series(cd['close'],   index=idx)
    sma20  = pd.Series(cd['sma20'],   index=idx, dtype=float)
    sma50  = pd.Series(cd['sma50'],   index=idx, dtype=float)
    sma200 = pd.Series(cd['sma200'],  index=idx, dtype=float)
    bb_up  = pd.Series(cd['bb_up'],   index=idx, dtype=float)
    bb_lo  = pd.Series(cd['bb_lo'],   index=idx, dtype=float)
    vwap_s = pd.Series(cd['vwap'],    index=idx, dtype=float)
    rsi_s  = pd.Series(cd['rsi'],     index=idx, dtype=float)
    macd_s = pd.Series(cd['macd'],    index=idx, dtype=float)
    sig_s  = pd.Series(cd['signal'],  index=idx, dtype=float)
    hist_s = pd.Series(cd['hist'],    index=idx, dtype=float)
    sk     = pd.Series(cd['stoch_k'], index=idx, dtype=float)
    sdv    = pd.Series(cd['stoch_d'], index=idx, dtype=float)
    vol    = pd.Series(cd['volume'],  index=idx)
    sar_v  = pd.Series(_sar(high_s.values, low_s.values)[0], index=raw_idx)

    fib     = data['fibonacci']
    lvls    = data['levels']
    action  = data['action']
    a_color = data['action_color']
    price   = data['price']
    score   = data['score']
    conf    = data['confluence']
    bull_pct = conf['bull_pct']
    ind     = data['indicators']
    buys    = pd.to_datetime([s['date'] for s in data['buy_signals']])
    sells   = pd.to_datetime([s['date'] for s in data['sell_signals']])

    # ── Layout: 6 panels ──────────────────────────────────────────────────────
    fig = plt.figure(figsize=(22, 22), constrained_layout=False)
    fig.patch.set_facecolor(BG)
    gs  = gridspec.GridSpec(6, 1,
                            height_ratios=[6, 1.2, 1.8, 1.8, 1.8, 1.8],
                            hspace=0.04,
                            left=0.07, right=0.97, top=0.94, bottom=0.04)
    ax1 = fig.add_subplot(gs[0])   # Candlestick + overlays
    ax2 = fig.add_subplot(gs[1])   # Volume
    ax3 = fig.add_subplot(gs[2])   # RSI
    ax4 = fig.add_subplot(gs[3])   # MACD
    ax5 = fig.add_subplot(gs[4])   # Stochastic
    ax6 = fig.add_subplot(gs[5])   # OBV
    axes = [ax1, ax2, ax3, ax4, ax5, ax6]
    for ax in axes:
        _style_ax(ax)

    # ── Panel 1: Candlesticks ─────────────────────────────────────────────────
    _draw_candles(ax1, raw_idx, open_s.values, high_s.values, low_s.values, close_s.values)

    # Bollinger Bands (shaded channel)
    ax1.fill_between(idx, bb_up, bb_lo, alpha=0.07, color=BLUE, zorder=1)
    ax1.plot(idx, bb_up,  color=BLUE,   lw=0.7,  alpha=0.45, ls='--', zorder=2)
    ax1.plot(idx, bb_lo,  color=BLUE,   lw=0.7,  alpha=0.45, ls='--', zorder=2)
    ax1.plot(idx, sma20,  color=YELLOW, lw=0.9,  alpha=0.75, ls='--', label='SMA20',  zorder=2)
    ax1.plot(idx, sma50,  color=ORANGE, lw=1.1,  alpha=0.80, ls='--', label='SMA50',  zorder=2)
    ax1.plot(idx, sma200, color=GREEN,  lw=1.3,  alpha=0.85, ls='--', label='SMA200', zorder=2)
    ax1.plot(idx, vwap_s, color=CYAN,   lw=1.1,  alpha=0.80,          label='VWAP',   zorder=2)

    # Parabolic SAR dots
    sar_bull = sar_v[sar_v < close_s]
    sar_bear = sar_v[sar_v > close_s]
    ax1.scatter(sar_bull.index, sar_bull.values, s=6, color=GREEN, zorder=5, alpha=0.7)
    ax1.scatter(sar_bear.index, sar_bear.values, s=6, color=RED,   zorder=5, alpha=0.7)

    # Fibonacci levels
    fib_colors = [MUTED, '#9ecfff', BLUE, YELLOW, ORANGE, RED, MUTED]
    for (flbl, flvl), fc in zip(fib.items(), fib_colors):
        ax1.axhline(flvl, color=fc, lw=0.55, ls=':', alpha=0.55, zorder=1)
        ax1.text(idx[-1], flvl, f'  Fib {flbl}  {flvl:.2f}',
                 color=fc, fontsize=6.5, va='center', alpha=0.8)

    # Support / Resistance
    ax1.axhline(lvls['resistance'], color=RED,   lw=0.8, ls='-.', alpha=0.6)
    ax1.axhline(lvls['support'],    color=GREEN, lw=0.8, ls='-.', alpha=0.6)

    # Entry / Stop / Targets (right-edge labels)
    trade_levels = [
        (price,        BLUE,   f'Entry  {price:.2f}'),
        (lvls['stop'], RED,    f'Stop   {lvls["stop"]}'),
        (lvls['t1'],   GREEN,  f'T1     {lvls["t1"]}'),
        (lvls['t2'],   CYAN,   f'T2     {lvls["t2"]}'),
        (lvls['t3'],   PURPLE, f'T3     {lvls["t3"]}'),
    ]
    for lvl, clr, lbl in trade_levels:
        ax1.axhline(lvl, color=clr, lw=0.9, ls='--', alpha=0.7, zorder=1)
        ax1.text(idx[-1], lvl, f'  {lbl}', color=clr, fontsize=7.5,
                 va='bottom', fontweight='bold')

    # Buy / Sell signal markers
    if len(buys):
        bpx = [float(close[close.index == d].iloc[0]) for d in buys if d in close.index]
        bdx = [d for d in buys if d in close.index]
        if bdx:
            ax1.scatter(bdx, [p * 0.982 for p in bpx],
                        marker='^', color=CYAN, s=90, zorder=7, label='Buy Signal')
    if len(sells):
        spx = [float(close[close.index == d].iloc[0]) for d in sells if d in close.index]
        sdx = [d for d in sells if d in close.index]
        if sdx:
            ax1.scatter(sdx, [p * 1.018 for p in spx],
                        marker='v', color=RED, s=90, zorder=7, label='Sell Signal')

    # Title block
    ax1.set_title(
        f'{ticker}   {price:.2f}   {action}  ({score:+d})   '
        f'{bull_pct}% Bull Confluence   '
        f'R:R 1:{lvls["rr"]}   ATR {ind["atr"]}   {period}',
        color=a_color, fontsize=12, pad=8, fontweight='bold', loc='left')

    ax1.legend(loc='upper left', facecolor=PANEL, edgecolor=BORDER,
               labelcolor=MUTED, fontsize=7, ncol=6, framealpha=0.85)
    ax1.set_ylabel('Price', color=MUTED, fontsize=9)
    ax1.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f'{x:.0f}'))
    plt.setp(ax1.get_xticklabels(), visible=False)

    # Inline indicator badge (top-right of price panel)
    badge = (f'RSI {ind["rsi"]:.0f}  |  MACD {ind["macd"]:.2f}  |  '
             f'Stoch {ind["stoch_k"]:.0f}/{ind["stoch_d"]:.0f}  |  '
             f'VWAP {ind["vwap"]:.2f}  |  SAR {ind["sar_trend"].upper()}')
    _label(ax1, badge, color=MUTED, size=7.5, side='right')

    # ── Panel 2: Volume ───────────────────────────────────────────────────────
    vcol = [GREEN if i == 0 or close.iloc[i] >= close.iloc[i-1] else RED
            for i in range(len(close))]
    ax2.bar(idx, vol, color=vcol, alpha=0.6, width=0.8)
    ax2.plot(idx, vol.rolling(20).mean(), color=YELLOW, lw=1.0, alpha=0.75)
    ax2.yaxis.set_major_formatter(plt.FuncFormatter(
        lambda x, _: f'{x/1e6:.0f}M' if x >= 1e6 else f'{x/1e3:.0f}K'))
    _label(ax2, 'VOLUME', color=MUTED, size=7.5)
    plt.setp(ax2.get_xticklabels(), visible=False)

    # ── Panel 3: RSI ──────────────────────────────────────────────────────────
    ax3.plot(idx, rsi_s, color=PURPLE, lw=1.3, zorder=3)
    ax3.axhline(70, color=RED,   lw=0.8, ls='--', alpha=0.55)
    ax3.axhline(60, color=MUTED, lw=0.4, ls=':',  alpha=0.35)
    ax3.axhline(50, color=MUTED, lw=0.6, ls=':',  alpha=0.5)
    ax3.axhline(40, color=MUTED, lw=0.4, ls=':',  alpha=0.35)
    ax3.axhline(30, color=GREEN, lw=0.8, ls='--', alpha=0.55)
    ax3.fill_between(idx, rsi_s, 70, where=(rsi_s >= 70), alpha=0.14, color=RED)
    ax3.fill_between(idx, rsi_s, 30, where=(rsi_s <= 30), alpha=0.14, color=GREEN)
    ax3.fill_between(idx, rsi_s, 50, where=(rsi_s >= 50), alpha=0.04, color=GREEN)
    ax3.fill_between(idx, rsi_s, 50, where=(rsi_s <  50), alpha=0.04, color=RED)
    ax3.set_ylim(0, 100)
    rsi_now = float(rsi_s.dropna().iloc[-1])
    rsi_col = RED if rsi_now > 70 else (GREEN if rsi_now < 30 else PURPLE)
    _label(ax3, f'RSI(14)  {rsi_now:.1f}', color=rsi_col, size=8)
    plt.setp(ax3.get_xticklabels(), visible=False)

    # ── Panel 4: MACD ─────────────────────────────────────────────────────────
    ax4.plot(idx, macd_s, color=BLUE,   lw=1.3, label='MACD', zorder=3)
    ax4.plot(idx, sig_s,  color=YELLOW, lw=1.3, label='Signal', zorder=3)
    hcol = [GREEN if hv >= 0 else RED for hv in hist_s]
    ax4.bar(idx, hist_s, color=hcol, alpha=0.55, width=0.8, zorder=2)
    ax4.axhline(0, color=MUTED, lw=0.6, alpha=0.6)
    ax4.fill_between(idx, hist_s, 0, where=(hist_s >= 0), alpha=0.08, color=GREEN)
    ax4.fill_between(idx, hist_s, 0, where=(hist_s <  0), alpha=0.08, color=RED)
    macd_now = float(macd_s.dropna().iloc[-1])
    sig_now  = float(sig_s.dropna().iloc[-1])
    macd_col = GREEN if macd_now > sig_now else RED
    _label(ax4, f'MACD(12,26,9)  {macd_now:.3f} / Sig {sig_now:.3f}', color=macd_col, size=8)
    ax4.legend(loc='upper right', facecolor=PANEL, edgecolor=BORDER,
               labelcolor=MUTED, fontsize=7, framealpha=0.8)
    plt.setp(ax4.get_xticklabels(), visible=False)

    # ── Panel 5: Stochastic ───────────────────────────────────────────────────
    ax5.plot(idx, sk,  color=BLUE,   lw=1.2, label=f'%K', zorder=3)
    ax5.plot(idx, sdv, color=YELLOW, lw=1.2, label=f'%D', ls='--', zorder=3)
    ax5.axhline(80, color=RED,   lw=0.8, ls='--', alpha=0.55)
    ax5.axhline(50, color=MUTED, lw=0.4, ls=':',  alpha=0.4)
    ax5.axhline(20, color=GREEN, lw=0.8, ls='--', alpha=0.55)
    ax5.fill_between(idx, sk, 80, where=(sk >= 80), alpha=0.12, color=RED)
    ax5.fill_between(idx, sk, 20, where=(sk <= 20), alpha=0.12, color=GREEN)
    ax5.set_ylim(0, 100)
    sk_now = float(sk.dropna().iloc[-1]); sd_now = float(sdv.dropna().iloc[-1])
    stoch_col = RED if sk_now > 80 else (GREEN if sk_now < 20 else BLUE)
    _label(ax5, f'Stoch(14,3)  %K {sk_now:.0f}  %D {sd_now:.0f}', color=stoch_col, size=8)
    ax5.legend(loc='upper right', facecolor=PANEL, edgecolor=BORDER,
               labelcolor=MUTED, fontsize=7, framealpha=0.8)
    plt.setp(ax5.get_xticklabels(), visible=False)

    # ── Panel 6: OBV ─────────────────────────────────────────────────────────
    obv_s  = _obv(close, vol)
    obv_ma = obv_s.rolling(20).mean()
    obv_col = GREEN if float(obv_s.iloc[-1]) > float(obv_s.iloc[-10]) else RED
    ax6.fill_between(idx, obv_s, obv_s.iloc[0], alpha=0.18, color=obv_col)
    ax6.plot(idx, obv_s,  color=obv_col, lw=1.2, zorder=3)
    ax6.plot(idx, obv_ma, color=YELLOW,  lw=0.9, ls='--', alpha=0.75, zorder=2)
    ax6.yaxis.set_major_formatter(plt.FuncFormatter(
        lambda x, _: f'{x/1e6:.1f}M' if abs(x) >= 1e6 else f'{x/1e3:.0f}K'))
    obv_trend = 'Accumulation' if obv_col == GREEN else 'Distribution'
    _label(ax6, f'OBV  {obv_trend}', color=obv_col, size=8)
    ax6.xaxis.set_major_formatter(mdates.DateFormatter('%b %d'))
    ax6.xaxis.set_major_locator(mdates.AutoDateLocator())
    plt.setp(ax6.get_xticklabels(), rotation=0, color=MUTED, fontsize=8)

    # ── Footer signal bar ─────────────────────────────────────────────────────
    reasons_txt = '  |  '.join(data['reasons'][:7])
    footer = (f"Signal: {action} ({score:+d})   Bull Confluence: {bull_pct}%  "
              f"({conf['bull_count']} bull / {conf['bear_count']} bear)   "
              f"Entry {price:.2f}   Stop {lvls['stop']}   "
              f"T1 {lvls['t1']}   T2 {lvls['t2']}   T3 {lvls['t3']}   R:R 1:{lvls['rr']}\n"
              f"{reasons_txt}")
    fig.text(0.5, 0.005, footer,
             ha='center', color=MUTED, fontsize=7.5, fontfamily='monospace',
             bbox=dict(boxstyle='round', facecolor=PANEL, edgecolor=BORDER, alpha=0.92))

    # ── Save ──────────────────────────────────────────────────────────────────
    out_path = os.path.join(DOCS, f"{ticker}_{period}_analysis.png")
    plt.savefig(out_path, dpi=140, bbox_inches='tight', facecolor=BG)
    buf = io.BytesIO()
    plt.savefig(buf, format='png', dpi=140, bbox_inches='tight', facecolor=BG)
    plt.close()
    buf.seek(0)
    return base64.b64encode(buf.read()).decode('utf-8')


# ── Watchlist scan ────────────────────────────────────────────────────────────

def scan(tickers: list, period: str = '6mo') -> list:
    rows = []
    for t in tickers:
        try:
            d = analyze(t, period)
            rows.append({
                'ticker':    d['ticker'],
                'price':     d['price'],
                'action':    d['action'],
                'color':     d['action_color'],
                'score':     d['score'],
                'bull_pct':  d['confluence']['bull_pct'],
                'rsi':       d['indicators']['rsi'],
                'stoch_k':   d['indicators']['stoch_k'],
                'macd_bull': d['indicators']['macd'] > d['indicators']['signal'],
                'sar_trend': d['indicators']['sar_trend'],
                'stop':      d['levels']['stop'],
                't1':        d['levels']['t1'],
                'risk':      d['levels']['risk'],
                'rr':        d['levels']['rr'],
            })
        except Exception as e:
            rows.append({'ticker': t, 'action': 'ERROR', 'color': '#666', 'score': 0, 'bull_pct': 50, 'error': str(e)})
    return sorted(rows, key=lambda x: x.get('score', 0), reverse=True)
