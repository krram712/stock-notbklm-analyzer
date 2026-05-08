import math
import numpy as np
import pandas as pd
import yfinance as yf
from analyzer import _clean


def _max_pain(calls: pd.DataFrame, puts: pd.DataFrame, strikes: list) -> float:
    """Strike where total ITM value of all open options is minimized (max pain for buyers)."""
    min_total = float('inf')
    pain_strike = strikes[len(strikes) // 2] if strikes else 0
    for s in strikes:
        call_val = float(calls.apply(
            lambda r: float(r['openInterest'] or 0) * max(0.0, s - float(r['strike'])), axis=1
        ).sum()) if not calls.empty else 0.0
        put_val = float(puts.apply(
            lambda r: float(r['openInterest'] or 0) * max(0.0, float(r['strike']) - s), axis=1
        ).sum()) if not puts.empty else 0.0
        total = call_val + put_val
        if total < min_total:
            min_total = total
            pain_strike = s
    return float(pain_strike)


def _iv_rank(ticker_obj, current_iv: float) -> float:
    """Approximate IV rank using 1-year historical realized volatility range."""
    try:
        hist = yf.download(ticker_obj.ticker, period='1y', interval='1wk',
                           progress=False, auto_adjust=True)
        if hist.empty or len(hist) < 10:
            return 50.0
        close = hist['Close'].squeeze()
        # Weekly returns → annualized vol
        rets = close.pct_change().dropna()
        rolling_vol = rets.rolling(4).std() * math.sqrt(52) * 100  # annualized %
        rv_min = float(rolling_vol.min())
        rv_max = float(rolling_vol.max())
        if rv_max <= rv_min:
            return 50.0
        rank = (current_iv - rv_min) / (rv_max - rv_min) * 100
        return round(max(0.0, min(100.0, rank)), 1)
    except Exception:
        return 50.0


def _chain_rows(df: pd.DataFrame, price: float, opt_type: str, limit: int = 12) -> list:
    """Convert options chain DataFrame to clean dict list, sorted by proximity to ATM."""
    if df.empty:
        return []
    df = df.copy().fillna(0)
    df['distance'] = (df['strike'] - price).abs()
    df = df.sort_values('distance').head(limit)
    rows = []
    for _, r in df.iterrows():
        bid = float(r.get('bid', 0))
        ask = float(r.get('ask', 0))
        mid = round((bid + ask) / 2, 2) if bid > 0 or ask > 0 else round(float(r.get('lastPrice', 0)), 2)
        iv  = round(float(r.get('impliedVolatility', 0)) * 100, 1)
        vol = int(r.get('volume', 0) or 0)
        oi  = int(r.get('openInterest', 0) or 0)
        rows.append({
            'type':   opt_type,
            'strike': float(r['strike']),
            'bid':    round(bid, 2),
            'ask':    round(ask, 2),
            'mid':    mid,
            'iv':     iv,
            'volume': vol,
            'oi':     oi,
            'itm':    bool(r.get('inTheMoney', False)),
            'vol_oi': round(vol / (oi + 1), 2),
        })
    return rows


def _unusual(calls: pd.DataFrame, puts: pd.DataFrame, expiry: str) -> list:
    """Detect unusual options activity: volume significantly above open interest."""
    results = []
    for df, opt_type in [(calls, 'CALL'), (puts, 'PUT')]:
        if df.empty:
            continue
        df = df.copy().fillna(0)
        df['vol_oi'] = df['volume'] / (df['openInterest'] + 1)
        flagged = df[
            (df['volume'] > 50) &
            ((df['vol_oi'] > 1.0) | (df['volume'] > 300))
        ].sort_values('volume', ascending=False).head(4)
        for _, r in flagged.iterrows():
            results.append({
                'type':   opt_type,
                'strike': float(r['strike']),
                'expiry': expiry,
                'iv':     round(float(r.get('impliedVolatility', 0)) * 100, 1),
                'volume': int(r.get('volume', 0) or 0),
                'oi':     int(r.get('openInterest', 0) or 0),
                'vol_oi': round(float(r['vol_oi']), 1),
                'bid':    round(float(r.get('bid', 0)), 2),
                'ask':    round(float(r.get('ask', 0)), 2),
                'itm':    bool(r.get('inTheMoney', False)),
            })
    return sorted(results, key=lambda x: x['volume'], reverse=True)


def _recommended(calls: pd.DataFrame, puts: pd.DataFrame,
                 price: float, score: int, expiry: str) -> list:
    """Return 1-3 recommended option plays based on current stock signal."""
    plays = []

    if score >= 9:
        # STRONG BUY → Long ATM call or Bull Call Spread
        atm = calls[abs(calls['strike'] - price) == abs(calls['strike'] - price).min()]
        if not atm.empty:
            r    = atm.iloc[0]
            bid  = float(r.get('bid', 0)); ask = float(r.get('ask', 0))
            mid  = round((bid + ask) / 2, 2)
            plays.append({
                'strategy':    'Long ATM Call',
                'type':        'CALL',
                'strike':      float(r['strike']),
                'expiry':      expiry,
                'cost':        mid,
                'max_loss':    mid,
                'max_profit':  'Unlimited',
                'breakeven':   round(float(r['strike']) + mid, 2),
                'rationale':   f'Strong bullish signal (score {score:+d}). ATM call gives full upside with defined risk.',
                'color':       '#00ff88',
                'bid': round(bid, 2), 'ask': round(ask, 2),
            })
        # Bull Call Spread (cheaper alternative)
        otm = calls[calls['strike'] > price * 1.03]
        if not atm.empty and not otm.empty:
            short = otm.sort_values('strike').iloc[0]
            debit = round(mid - (float(short.get('bid', 0)) + float(short.get('ask', 0))) / 2, 2)
            width = round(float(short['strike']) - float(atm.iloc[0]['strike']), 0)
            plays.append({
                'strategy':    'Bull Call Spread',
                'type':        'CALL SPREAD',
                'strike':      f"{float(atm.iloc[0]['strike']):.0f}/{float(short['strike']):.0f}",
                'expiry':      expiry,
                'cost':        round(debit, 2),
                'max_loss':    round(debit, 2),
                'max_profit':  round(width - debit, 2) if debit > 0 else round(width, 2),
                'breakeven':   round(float(atm.iloc[0]['strike']) + debit, 2),
                'rationale':   'Cheaper than naked call. Defined risk, profits if stock moves to short strike.',
                'color':       '#3fb950',
                'bid': None, 'ask': None,
            })

    elif score >= 3:
        # MILD BUY → Bull Call Spread only
        atm   = calls[(calls['strike'] >= price * 0.99) & (calls['strike'] <= price * 1.03)]
        short = calls[calls['strike'] > price * 1.05]
        if not atm.empty and not short.empty:
            r     = atm.sort_values('strike').iloc[0]
            sh    = short.sort_values('strike').iloc[0]
            bid_l = float(r.get('bid', 0)); ask_l = float(r.get('ask', 0))
            debit = round((bid_l + ask_l) / 2 - (float(sh.get('bid', 0)) + float(sh.get('ask', 0))) / 2, 2)
            width = round(float(sh['strike']) - float(r['strike']), 0)
            plays.append({
                'strategy':    'Bull Call Spread',
                'type':        'CALL SPREAD',
                'strike':      f"{float(r['strike']):.0f}/{float(sh['strike']):.0f}",
                'expiry':      expiry,
                'cost':        round(debit, 2),
                'max_loss':    round(debit, 2),
                'max_profit':  round(width - debit, 2) if debit > 0 else None,
                'breakeven':   round(float(r['strike']) + debit, 2),
                'rationale':   f'Mild bullish signal (score {score:+d}). Spread reduces cost vs naked call.',
                'color':       '#7ee787',
                'bid': round(bid_l, 2), 'ask': round(ask_l, 2),
            })

    elif score <= -9:
        # SELL/STRONG SELL → Long ATM Put
        atm = puts[abs(puts['strike'] - price) == abs(puts['strike'] - price).min()]
        if not atm.empty:
            r   = atm.iloc[0]
            bid = float(r.get('bid', 0)); ask = float(r.get('ask', 0))
            mid = round((bid + ask) / 2, 2)
            plays.append({
                'strategy':    'Long ATM Put',
                'type':        'PUT',
                'strike':      float(r['strike']),
                'expiry':      expiry,
                'cost':        mid,
                'max_loss':    mid,
                'max_profit':  round(float(r['strike']) - mid, 2),
                'breakeven':   round(float(r['strike']) - mid, 2),
                'rationale':   f'Strong bearish signal (score {score:+d}). ATM put profits from downside.',
                'color':       '#ff0000',
                'bid': round(bid, 2), 'ask': round(ask, 2),
            })

    elif score <= -3:
        # MILD SELL → Bear Put Spread
        atm   = puts[(puts['strike'] <= price * 1.01) & (puts['strike'] >= price * 0.97)]
        short = puts[puts['strike'] < price * 0.95]
        if not atm.empty and not short.empty:
            r     = atm.sort_values('strike', ascending=False).iloc[0]
            sh    = short.sort_values('strike', ascending=False).iloc[0]
            bid_l = float(r.get('bid', 0)); ask_l = float(r.get('ask', 0))
            debit = round((bid_l + ask_l) / 2 - (float(sh.get('bid', 0)) + float(sh.get('ask', 0))) / 2, 2)
            width = round(float(r['strike']) - float(sh['strike']), 0)
            plays.append({
                'strategy':    'Bear Put Spread',
                'type':        'PUT SPREAD',
                'strike':      f"{float(r['strike']):.0f}/{float(sh['strike']):.0f}",
                'expiry':      expiry,
                'cost':        round(debit, 2),
                'max_loss':    round(debit, 2),
                'max_profit':  round(width - debit, 2) if debit > 0 else None,
                'breakeven':   round(float(r['strike']) - debit, 2),
                'rationale':   f'Mild bearish signal (score {score:+d}). Spread limits cost vs naked put.',
                'color':       '#ff7b72',
                'bid': round(bid_l, 2), 'ask': round(ask_l, 2),
            })

    else:
        # HOLD → Covered Call idea
        short = calls[calls['strike'] > price * 1.04]
        if not short.empty:
            r     = short.sort_values('strike').iloc[0]
            bid_s = float(r.get('bid', 0)); ask_s = float(r.get('ask', 0))
            credit = round((bid_s + ask_s) / 2, 2)
            plays.append({
                'strategy':    'Covered Call (if you own shares)',
                'type':        'SHORT CALL',
                'strike':      float(r['strike']),
                'expiry':      expiry,
                'cost':        None,
                'max_loss':    None,
                'max_profit':  credit,
                'breakeven':   None,
                'rationale':   'Signal is neutral. Sell OTM call against shares to collect premium income.',
                'color':       '#f0c040',
                'bid': round(bid_s, 2), 'ask': round(ask_s, 2),
            })

    return plays


def analyze_options(ticker: str, expiry_index: int = 0, stock_score: int = 0) -> dict:
    t = yf.Ticker(ticker)

    try:
        expirations = t.options
    except Exception as e:
        raise ValueError(f'No options data for {ticker}: {e}')
    if not expirations:
        raise ValueError(f'No options available for {ticker}')

    exp_idx  = min(expiry_index, len(expirations) - 1)
    expiry   = expirations[exp_idx]
    chain    = t.option_chain(expiry)
    calls    = chain.calls.copy()
    puts     = chain.puts.copy()

    # Current price
    try:
        price = float(t.fast_info.last_price)
    except Exception:
        price = float(calls['strike'].median()) if not calls.empty else 0.0

    # All strikes
    strikes = sorted(set(
        [float(s) for s in calls['strike'].tolist()] +
        [float(s) for s in puts['strike'].tolist()]
    ))

    # ATM strike
    atm_strike = min(strikes, key=lambda x: abs(x - price)) if strikes else price

    # ATM IV (from ATM call)
    atm_calls = calls[abs(calls['strike'] - price) == abs(calls['strike'] - price).min()]
    current_iv = round(float(atm_calls['impliedVolatility'].iloc[0]) * 100, 1) \
                 if not atm_calls.empty and float(atm_calls['impliedVolatility'].iloc[0]) > 0 \
                 else None

    # IV Rank
    iv_rank = _iv_rank(t, current_iv) if current_iv else 50.0

    # IV strategy hint
    if iv_rank >= 60:
        iv_hint = 'IV HIGH — prefer selling premium (credit spreads, covered calls, cash-secured puts)'
        iv_color = '#ff7b72'
    elif iv_rank <= 25:
        iv_hint = 'IV LOW — prefer buying premium (long calls/puts, debit spreads)'
        iv_color = '#3fb950'
    else:
        iv_hint = 'IV MODERATE — both buying and selling viable; prefer defined-risk spreads'
        iv_color = '#f0c040'

    # Max Pain
    max_pain = _max_pain(calls, puts, strikes)

    # Put/Call ratios
    call_vol = int(calls['volume'].fillna(0).sum())
    put_vol  = int(puts['volume'].fillna(0).sum())
    call_oi  = int(calls['openInterest'].fillna(0).sum())
    put_oi   = int(puts['openInterest'].fillna(0).sum())
    pc_vol   = round(put_vol / (call_vol + 1), 2)
    pc_oi    = round(put_oi  / (call_oi  + 1), 2)

    if pc_vol > 1.3:
        pc_signal, pc_color = 'Bearish (heavy put buying)', '#ff7b72'
    elif pc_vol < 0.6:
        pc_signal, pc_color = 'Bullish (heavy call buying)', '#3fb950'
    else:
        pc_signal, pc_color = 'Neutral', '#f0c040'

    # Options chain rows (near ATM)
    call_rows   = _chain_rows(calls, price, 'CALL')
    put_rows    = _chain_rows(puts,  price, 'PUT')

    # Unusual activity
    unusual     = _unusual(calls, puts, expiry)

    # Recommended plays
    recommended = _recommended(calls, puts, price, stock_score, expiry)

    # Expected move (1 SD from ATM straddle price)
    atm_put = puts[abs(puts['strike'] - price) == abs(puts['strike'] - price).min()]
    if not atm_calls.empty and not atm_put.empty:
        straddle_price = (
            (float(atm_calls['bid'].iloc[0]) + float(atm_calls['ask'].iloc[0])) / 2 +
            (float(atm_put['bid'].iloc[0])   + float(atm_put['ask'].iloc[0]))   / 2
        )
        exp_move    = round(straddle_price, 2)
        exp_move_pct = round(straddle_price / price * 100, 1) if price > 0 else 0
    else:
        exp_move = exp_move_pct = None

    result = {
        'ticker':       ticker,
        'price':        round(price, 2),
        'expiry':       expiry,
        'expirations':  list(expirations[:10]),
        'current_iv':   current_iv,
        'iv_rank':      iv_rank,
        'iv_hint':      iv_hint,
        'iv_color':     iv_color,
        'max_pain':     round(max_pain, 2),
        'atm_strike':   round(atm_strike, 2),
        'expected_move':      exp_move,
        'expected_move_pct':  exp_move_pct,
        'put_call_vol':  pc_vol,
        'put_call_oi':   pc_oi,
        'pc_signal':     pc_signal,
        'pc_color':      pc_color,
        'call_volume':   call_vol,
        'put_volume':    put_vol,
        'call_oi':       call_oi,
        'put_oi':        put_oi,
        'calls':         call_rows,
        'puts':          put_rows,
        'unusual':       unusual,
        'recommended':   recommended,
    }
    return _clean(result)
