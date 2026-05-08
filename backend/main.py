import subprocess, os, re
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from analyzer import analyze, chart_png, scan
from options_analyzer import analyze_options

NLM     = r"C:\Users\raghu\AppData\Local\Programs\Python\Python312\Scripts\notebooklm.exe"
NB_ID   = "b0ac938c-1696-481c-9ad1-96b4cc5ac793"  # Stock Strategies notebook
ENV     = {**os.environ, "PYTHONUTF8": "1"}

app = FastAPI(title="Stock Analysis API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DEFAULT_WATCHLIST = ["AAPL","GOOGL","MSFT","TSLA","NVDA","META","AMZN","NFLX","AMD","SPY"]

@app.get("/api/analyze/{ticker}")
def get_analysis(ticker: str, period: str = "6mo"):
    try:
        return analyze(ticker.upper(), period)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/api/chart/{ticker}")
def get_chart(ticker: str, period: str = "6mo"):
    try:
        img = chart_png(ticker.upper(), period)
        return {"ticker": ticker.upper(), "period": period, "image": img}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/api/scan")
def get_scan(tickers: str = ",".join(DEFAULT_WATCHLIST), period: str = "6mo"):
    ticker_list = [t.strip().upper() for t in tickers.split(",") if t.strip()]
    return scan(ticker_list, period)

@app.get("/api/options/{ticker}")
def get_options(ticker: str, expiry_index: int = 0):
    try:
        d = analyze(ticker.upper(), '6mo')
        return analyze_options(ticker.upper(), expiry_index, d.get('score', 0))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/api/research/{ticker}")
def get_research(ticker: str):
    ticker = ticker.upper()
    questions = [
        f"What are the best chart patterns and entry strategies for trading {ticker} or similar tech stocks?",
        f"Based on technical analysis, what RSI, MACD, and Bollinger Band signals should I watch for {ticker}?",
        f"What are the key support and resistance levels and Fibonacci retracement strategies I should know?",
        f"What risk management rules and position sizing strategies apply when trading stocks like {ticker}?",
    ]
    results = []
    for q in questions:
        try:
            r = subprocess.run(
                [NLM, "ask", q, "-n", NB_ID],
                capture_output=True, text=True, timeout=60, env=ENV
            )
            answer = r.stdout.strip() or r.stderr.strip()
            # Strip ANSI escape codes
            answer = re.sub(r'\x1b\[[0-9;]*m', '', answer)
            answer = re.sub(r'\x1b\[[0-9;]*[a-zA-Z]', '', answer)
            if answer:
                results.append({"question": q, "answer": answer})
        except subprocess.TimeoutExpired:
            results.append({"question": q, "answer": "Request timed out — NotebookLM is busy."})
        except Exception as e:
            results.append({"question": q, "answer": f"Error: {e}"})
    return {"ticker": ticker, "notebook_id": NB_ID, "research": results}

@app.get("/api/health")
def health():
    return {"status": "ok"}
