import { useState, useEffect } from 'react'
import { getScan } from './api'
import WatchlistTable from './components/WatchlistTable'
import StockDetail from './components/StockDetail'
import { RefreshCw, Search, TrendingUp } from 'lucide-react'

const DEFAULT = ['AAPL','GOOGL','MSFT','TSLA','NVDA','META','AMZN','NFLX','AMD','SPY']
const PERIODS  = ['1mo','3mo','6mo','1y','2y','5y']

const HISTORY_KEY = 'signal_history_v1'

function loadHistory() {
  try { return JSON.parse(localStorage.getItem(HISTORY_KEY) || '{}') } catch { return {} }
}

function saveHistory(rows, period) {
  const prev = loadHistory()
  const ts   = Date.now()
  rows.forEach(r => {
    if (!r.ticker || r.action === 'ERROR') return
    const key = `${r.ticker}_${period}`
    const entry = { score: r.score, bull_pct: r.bull_pct, action: r.action, ts }
    const arr   = (prev[key] || []).slice(-6)  // keep last 7 readings
    // only append if score actually changed or >4h since last
    const last  = arr[arr.length - 1]
    if (!last || last.score !== entry.score || ts - last.ts > 4 * 3600 * 1000) {
      arr.push(entry)
    }
    prev[key] = arr
  })
  localStorage.setItem(HISTORY_KEY, JSON.stringify(prev))
  return prev
}

export default function App() {
  const [rows,      setRows]     = useState([])
  const [history,   setHistory]  = useState({})
  const [selected,  setSelected] = useState('AAPL')
  const [period,    setPeriod]   = useState('6mo')
  const [loading,   setLoading]  = useState(false)
  const [search,    setSearch]   = useState('')
  const [custom,    setCustom]   = useState('')
  const [tickers,   setTickers]  = useState(DEFAULT)
  const [lastUpdate,setLastUpdate] = useState(null)

  const loadScan = (t = tickers, p = period) => {
    setLoading(true)
    getScan(t, p)
      .then(r => {
        setRows(r.data)
        setLastUpdate(new Date().toLocaleTimeString())
        setHistory(saveHistory(r.data, p))
      })
      .catch(console.error)
      .finally(() => setLoading(false))
  }

  useEffect(() => { setHistory(loadHistory()); loadScan() }, [])

  const addTicker = () => {
    const t = custom.trim().toUpperCase()
    if (!t || tickers.includes(t)) return
    const next = [...tickers, t]
    setTickers(next); setCustom(''); loadScan(next)
  }

  const filtered = rows.filter(r =>
    r.ticker?.includes(search.toUpperCase()) ||
    r.action?.includes(search.toUpperCase())
  )

  const buys  = rows.filter(r => r.action?.includes('BUY')).length
  const sells = rows.filter(r => r.action?.includes('SELL')).length

  return (
    <div className="min-h-screen bg-bg text-white">
      {/* Navbar */}
      <nav className="border-b border-border bg-panel px-6 py-3 flex items-center gap-4">
        <TrendingUp className="text-blue" size={22} />
        <h1 className="text-lg font-bold tracking-tight">Stock Analysis Engine</h1>
        <span className="text-muted text-xs">Powered by NotebookLM Research</span>
        <div className="ml-auto flex items-center gap-3">
          {lastUpdate && <span className="text-muted text-xs">Updated {lastUpdate}</span>}
          <button onClick={() => loadScan()} disabled={loading}
            className="flex items-center gap-1.5 text-xs bg-border/50 hover:bg-border px-3 py-1.5 rounded-lg transition-colors disabled:opacity-50">
            <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
            Refresh
          </button>
        </div>
      </nav>

      <div className="flex flex-col lg:flex-row h-[calc(100vh-53px)]">
        {/* Left panel: watchlist */}
        <div className="lg:w-[52%] flex flex-col border-r border-border overflow-hidden">
          {/* Controls */}
          <div className="p-4 flex flex-col gap-3 border-b border-border">
            {/* Summary pills */}
            <div className="flex gap-2">
              {[['BUY', buys, 'bg-green/20 text-green border-green/30'],
                ['SELL', sells, 'bg-red/20 text-red border-red/30'],
                ['HOLD', rows.length-buys-sells, 'bg-yellow/20 text-yellow border-yellow/30']
              ].map(([label, count, cls]) => (
                <span key={label} className={`text-xs border px-3 py-1 rounded-full font-bold ${cls}`}>
                  {count} {label}
                </span>
              ))}
              <select value={period} onChange={e => { setPeriod(e.target.value); loadScan(tickers, e.target.value) }}
                className="ml-auto bg-panel border border-border text-sm px-3 py-1 rounded-lg text-white focus:outline-none focus:border-blue">
                {PERIODS.map(p => <option key={p} value={p}>{p}</option>)}
              </select>
            </div>
            {/* Search */}
            <div className="flex gap-2">
              <div className="relative flex-1">
                <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
                <input value={search} onChange={e => setSearch(e.target.value)}
                  placeholder="Filter tickers or signals…"
                  className="w-full bg-bg border border-border rounded-lg pl-9 pr-3 py-1.5 text-sm focus:outline-none focus:border-blue placeholder:text-muted" />
              </div>
              <input value={custom} onChange={e => setCustom(e.target.value.toUpperCase())}
                onKeyDown={e => e.key === 'Enter' && addTicker()}
                placeholder="Add ticker…"
                className="w-28 bg-bg border border-border rounded-lg px-3 py-1.5 text-sm focus:outline-none focus:border-blue placeholder:text-muted" />
              <button onClick={addTicker}
                className="bg-blue/20 hover:bg-blue/30 border border-blue/40 text-blue text-sm px-3 py-1.5 rounded-lg transition-colors">
                Add
              </button>
            </div>
          </div>

          {/* Table */}
          <div className="flex-1 overflow-auto p-4">
            {loading && !rows.length
              ? <div className="flex items-center justify-center h-32 text-muted text-sm animate-pulse">Scanning {tickers.length} stocks…</div>
              : <WatchlistTable rows={filtered} onSelect={setSelected} selected={selected} history={history} period={period} />
            }
          </div>
        </div>

        {/* Right panel: detail */}
        <div className="lg:w-[48%] flex-1 overflow-auto p-4">
          <StockDetail ticker={selected} period={period} />
        </div>
      </div>
    </div>
  )
}
