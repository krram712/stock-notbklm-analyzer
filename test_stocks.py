import yfinance as yf
import pandas as pd

watchlist = ["AAPL", "GOOGL", "MSFT", "TSLA", "NVDA", "META", "AMZN", "NFLX"]

def get_indicators(ticker):
    df = yf.download(ticker, period="6mo", progress=False, auto_adjust=True)
    close = df['Close'].squeeze()

    # RSI
    delta = close.diff()
    gain = delta.where(delta > 0, 0).rolling(14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
    rsi = (100 - (100 / (1 + gain / loss))).iloc[-1]

    # MACD
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd = ema12 - ema26
    signal_line = macd.ewm(span=9, adjust=False).mean()
    macd_val = macd.iloc[-1]
    signal_val = signal_line.iloc[-1]
    macd_cross = "BUY" if macd_val > signal_val else "SELL"

    # Bollinger Bands
    sma20 = close.rolling(20).mean()
    std20 = close.rolling(20).std()
    upper = (sma20 + 2 * std20).iloc[-1]
    lower = (sma20 - 2 * std20).iloc[-1]
    price = close.iloc[-1]
    bb_signal = "LOWER BAND" if price < lower else "UPPER BAND" if price > upper else "Inside"

    # RSI label
    rsi_signal = "OVERSOLD" if rsi < 30 else "OVERBOUGHT" if rsi > 70 else "Neutral"

    return price, rsi, rsi_signal, macd_val, macd_cross, upper, lower, bb_signal


print("\n" + "=" * 85)
print(f"{'Ticker':<7} {'Price':>8}  {'RSI':>6} {'RSI Signal':>11}  {'MACD':>8} {'MACD Cross':>11}  {'BB Signal':>11}")
print("=" * 85)

for ticker in watchlist:
    try:
        price, rsi, rsi_sig, macd_val, macd_cross, upper, lower, bb_sig = get_indicators(ticker)
        print(f"{ticker:<7} ${price:>7.2f}  {rsi:>6.1f} {rsi_sig:>11}  {macd_val:>8.2f} {macd_cross:>11}  {bb_sig:>11}")
    except Exception as e:
        print(f"{ticker:<7} Error: {e}")

print("=" * 85)
print("\nLEGEND:")
print("  RSI > 70 = OVERBOUGHT (potential sell) | RSI < 30 = OVERSOLD (potential buy)")
print("  MACD BUY = MACD line crossed above signal line (bullish)")
print("  MACD SELL = MACD line crossed below signal line (bearish)")
print("  BB UPPER BAND = price at upper Bollinger Band (overbought zone)")
print("  BB LOWER BAND = price at lower Bollinger Band (oversold zone)")
print()
