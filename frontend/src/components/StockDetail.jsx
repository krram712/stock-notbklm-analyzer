import { useState, useEffect } from 'react'
import { getAnalysis, getChart } from '../api'
import axios from 'axios'
import SignalBadge from './SignalBadge'
import StatCard from './StatCard'

const HISTORY_KEY = 'signal_history_v1'
function getTickerHistory(ticker, period) {
  try {
    const h = JSON.parse(localStorage.getItem(HISTORY_KEY) || '{}')
    return h[`${ticker}_${period}`] || []
  } catch { return [] }
}
import { LineChart, Line, AreaChart, Area, BarChart, Bar,
         XAxis, YAxis, Tooltip, ResponsiveContainer, ReferenceLine, Legend } from 'recharts'

const TT = {
  contentStyle: { background: '#161b22', border: '1px solid #30363d', borderRadius: 6, fontSize: 11 },
  itemStyle: { color: '#8b949e' },
}

const STATUS_COLOR = { bull: 'text-green', bear: 'text-red', neutral: 'text-muted' }
const STATUS_BG    = { bull: 'border-green/30 bg-green/5', bear: 'border-red/30 bg-red/5', neutral: 'border-border/40 bg-border/10' }
const STATUS_ICON  = { bull: '▲', bear: '▼', neutral: '─' }
const STATUS_ICON_BG = { bull: 'bg-green/20 text-green', bear: 'bg-red/20 text-red', neutral: 'bg-muted/20 text-muted' }

function ConfluenceGauge({ conf, action, color }) {
  const pct  = conf.bull_pct
  const bull = conf.bull_count
  const bear = conf.bear_count

  const gaugeColor = pct >= 70
    ? 'from-green to-[#00ff88]'
    : pct >= 55
    ? 'from-[#7ee787] to-green'
    : pct <= 30
    ? 'from-red to-[#ff0000]'
    : pct <= 45
    ? 'from-[#ffa657] to-red'
    : 'from-yellow to-[#ffd700]'

  return (
    <div className="bg-panel border border-border rounded-xl p-5 flex flex-col gap-3">
      {/* Header row */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="text-red font-bold text-sm">BEAR {bear}</span>
          <span className="text-muted text-xs">checks</span>
        </div>
        <div className="text-center">
          <div className="text-3xl font-black font-mono" style={{ color }}>
            {pct}%
          </div>
          <div className="text-xs text-muted uppercase tracking-widest">Bullish Confluence</div>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-muted text-xs">checks</span>
          <span className="text-green font-bold text-sm">BULL {bull}</span>
        </div>
      </div>

      {/* Gauge bar */}
      <div className="relative h-5 rounded-full bg-red/20 overflow-hidden border border-border">
        <div
          className={`h-full rounded-full bg-gradient-to-r ${gaugeColor} transition-all duration-700`}
          style={{ width: `${pct}%` }}
        />
        {/* 50% center marker */}
        <div className="absolute top-0 left-1/2 h-full w-px bg-white/20" />
      </div>

      {/* Labels */}
      <div className="flex justify-between text-xs text-muted">
        <span>0% Strong Bear</span>
        <span className="text-white/40">Neutral</span>
        <span>100% Strong Bull</span>
      </div>

      {/* Action label + score */}
      <div className="flex items-center justify-center gap-3 pt-1">
        <span className="text-sm font-bold px-4 py-1.5 rounded-full border"
              style={{ color, borderColor: color + '55', background: color + '15' }}>
          {action}
        </span>
        <span className="text-muted text-xs font-mono">
          Score {conf.bull_count + conf.bear_count > 0
            ? `${conf.bull_count}↑ ${conf.bear_count}↓`
            : '—'}
        </span>
      </div>
    </div>
  )
}

function ChecklistItem({ item }) {
  return (
    <div className={`flex items-center gap-3 p-3 rounded-lg border ${STATUS_BG[item.status]}`}>
      <div className={`w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold shrink-0 ${STATUS_ICON_BG[item.status]}`}>
        {STATUS_ICON[item.status]}
      </div>
      <div className="flex-1 min-w-0">
        <p className={`text-sm font-semibold ${STATUS_COLOR[item.status]}`}>{item.label}</p>
        <p className="text-xs text-muted truncate">{item.detail}</p>
      </div>
      <div className={`text-sm font-mono font-bold shrink-0 ${item.points > 0 ? 'text-green' : item.points < 0 ? 'text-red' : 'text-muted'}`}>
        {item.points > 0 ? `+${item.points}` : item.points === 0 ? '±0' : item.points}
      </div>
    </div>
  )
}

export default function StockDetail({ ticker, period }) {
  const [data,        setData]       = useState(null)
  const [chart,       setChart]      = useState(null)
  const [research,    setResearch]   = useState(null)
  const [options,     setOptions]    = useState(null)
  const [optsLoading, setOptsLoading] = useState(false)
  const [optsExpIdx,  setOptsExpIdx] = useState(0)
  const [resLoading,  setResLoading] = useState(false)
  const [loading,     setLoading]    = useState(false)
  const [tab,         setTab]        = useState('chart')
  const [lightbox,    setLightbox]   = useState(false)
  const [sigHistory,  setSigHistory] = useState([])
  const [inPosition,  setInPosition] = useState(false)

  useEffect(() => {
    if (!ticker) return
    setLoading(true); setData(null); setChart(null); setResearch(null)
    setSigHistory(getTickerHistory(ticker, period))
    getAnalysis(ticker, period)
      .then(r => setData(r.data))
      .catch(console.error)
      .finally(() => setLoading(false))
  }, [ticker, period])

  const loadResearch = () => {
    if (research || resLoading) return
    setResLoading(true)
    axios.get(`/api/research/${ticker}`)
      .then(r => setResearch(r.data.research))
      .catch(e => setResearch([{ question: 'Error', answer: e.message }]))
      .finally(() => setResLoading(false))
  }

  const loadOptions = (expIdx = optsExpIdx) => {
    setOptsLoading(true); setOptions(null)
    axios.get(`/api/options/${ticker}?expiry_index=${expIdx}`)
      .then(r => setOptions(r.data))
      .catch(e => setOptions({ error: e.response?.data?.detail || e.message }))
      .finally(() => setOptsLoading(false))
  }

  useEffect(() => { if (tab === 'research') loadResearch() }, [tab, ticker])
  useEffect(() => { if (tab === 'options') loadOptions(optsExpIdx) }, [tab, ticker])

  const loadChart = () => {
    if (chart) return
    getChart(ticker, period).then(r => setChart(r.data.image))
  }

  useEffect(() => { if (tab === 'png') loadChart() }, [tab])

  if (!ticker) return (
    <div className="flex items-center justify-center h-64 text-muted text-sm">
      Select a ticker from the watchlist
    </div>
  )

  if (loading) return (
    <div className="flex items-center justify-center h-64 text-muted text-sm animate-pulse">
      Loading {ticker}…
    </div>
  )

  if (!data) return null

  const cd   = data.chart_data
  const pts  = cd.dates.map((d, i) => ({
    date: d, close: cd.close[i], sma20: cd.sma20[i], sma50: cd.sma50[i],
    bb_up: cd.bb_up[i], bb_lo: cd.bb_lo[i], vwap: cd.vwap[i],
    rsi: cd.rsi[i], stoch_k: cd.stoch_k[i], stoch_d: cd.stoch_d[i],
    macd: cd.macd[i], signal: cd.signal[i], hist: cd.hist[i], volume: cd.volume[i],
  }))

  const ind    = data.indicators
  const lvls   = data.levels
  const conf   = data.confluence
  const tabs   = ['chart', 'confluence', 'options', 'indicators', 'fibonacci', 'signals', 'research', 'png']

  // Signal history analysis
  const prevReading  = sigHistory.length >= 2 ? sigHistory[sigHistory.length - 2] : null
  const scoreDelta   = prevReading != null ? data.score - prevReading.score : null
  const scoreTrend   = scoreDelta == null ? 'new'
                     : scoreDelta > 2  ? 'strengthening'
                     : scoreDelta < -2 ? 'weakening'
                     : 'stable'

  // What the current signal means for someone already IN vs watching
  const isNetBull    = data.score >= 3
  const isNetBear    = data.score <= -3
  const positionGuide = inPosition ? (
    isNetBull && scoreTrend === 'strengthening'
      ? { msg: 'Signal strengthening — hold your position. Consider adding at pullback to support.',  color: '#00ff88', icon: '✅' }
    : isNetBull && scoreTrend === 'stable'
      ? { msg: 'Signal stable — maintain position. Use your stop loss and watch T1/T2 targets.',      color: '#3fb950', icon: '🟢' }
    : isNetBull && scoreTrend === 'weakening'
      ? { msg: 'Signal weakening but still bullish — tighten your stop toward entry. Don\'t add.',   color: '#f0c040', icon: '⚠️' }
    : !isNetBull && !isNetBear
      ? { msg: 'Signal gone neutral (HOLD) — this means STAY IN until stop or target hits. NOT an exit signal.', color: '#f0c040', icon: '🟡' }
    : isNetBear && scoreTrend === 'weakening'
      ? { msg: 'Signal turned bearish — consider exiting or tightening stop to break-even.',          color: '#ff7b72', icon: '🔴' }
    : { msg: 'Strong bearish signal — review your stop. If price near stop, exit to protect capital.',color: '#ff0000', icon: '🚨' }
  ) : (
    isNetBull && scoreTrend === 'strengthening'
      ? { msg: 'Score rising + bullish — strong entry candidate. Wait for confirmation candle.',      color: '#00ff88', icon: '🚀' }
    : isNetBull && scoreTrend === 'stable'
      ? { msg: 'Bullish signal holding steady — valid entry, set stop at the Stop level below.',      color: '#3fb950', icon: '✅' }
    : isNetBull && scoreTrend === 'weakening'
      ? { msg: 'Bullish but score falling — signal degrading. Wait for it to stabilize before entry.',color: '#f0c040', icon: '⏳' }
    : scoreTrend === 'new'
      ? { msg: 'First reading — no comparison yet. Come back after next refresh to see trend.',       color: '#8b949e', icon: 'ℹ️' }
    : { msg: 'Not a buy setup. Wait for score to rise above +3 with stable or strengthening trend.',  color: '#8b949e', icon: '🚫' }
  )

  const tabLabel = t =>
    t === 'png'        ? 'Full Chart'
    : t === 'research' ? '🔬 Research'
    : t === 'confluence' ? '⚡ Bull/Bear'
    : t === 'options'  ? '📈 Options'
    : t.charAt(0).toUpperCase() + t.slice(1)

  return (
    <div className="flex flex-col gap-4">
      {/* Header */}
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-2xl font-bold font-mono text-white">{ticker}</h2>
        <span className="text-2xl font-mono text-blue">${data.price.toFixed(2)}</span>
        <SignalBadge action={data.action} score={data.score} />
        {/* Confluence mini badge */}
        <span className={`text-xs font-mono font-bold px-2.5 py-1 rounded-full border
          ${conf.bull_pct >= 60 ? 'bg-green/10 border-green/30 text-green'
          : conf.bull_pct <= 40 ? 'bg-red/10 border-red/30 text-red'
          : 'bg-yellow/10 border-yellow/30 text-yellow'}`}>
          {conf.bull_pct}% Bull · {conf.bull_count}↑{conf.bear_count}↓
        </span>
        <span className="text-muted text-sm ml-auto">{period}</span>
      </div>

      {/* Signal reasons */}
      <div className="flex flex-wrap gap-1.5">
        {data.reasons.map(r => (
          <span key={r} className="text-xs bg-border/40 text-muted px-2 py-0.5 rounded-full">{r}</span>
        ))}
      </div>

      {/* Level cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2">
        <StatCard label="Entry"    value={`$${data.price.toFixed(2)}`}                         color="text-blue" />
        <StatCard label="Stop"     value={`$${lvls.stop}`}   sub={`-$${lvls.risk}`}            color="text-red" />
        <StatCard label="Target 1" value={`$${lvls.t1}`}     sub={`+$${(lvls.t1-data.price).toFixed(2)}`} color="text-green" />
        <StatCard label="Target 2" value={`$${lvls.t2}`}                                       color="text-cyan" />
        <StatCard label="Target 3" value={`$${lvls.t3}`}                                       color="text-purple" />
        <StatCard label="R:R"      value={`1:${lvls.rr}`}    sub={`Risk $${lvls.risk}`}        color="text-yellow" />
      </div>

      {/* Position Guide */}
      <div className="rounded-lg border p-3 flex flex-col gap-2" style={{ borderColor: positionGuide.color + '44', background: positionGuide.color + '0d' }}>
        {/* Toggle: watching vs in position */}
        <div className="flex items-center gap-3">
          <span className="text-xs text-muted uppercase tracking-wider">I am:</span>
          <div className="flex rounded-md overflow-hidden border border-border text-xs">
            <button onClick={() => setInPosition(false)}
              className={`px-3 py-1 transition-colors ${!inPosition ? 'bg-blue/20 text-blue font-bold' : 'text-muted hover:text-white'}`}>
              Watching (not in trade)
            </button>
            <button onClick={() => setInPosition(true)}
              className={`px-3 py-1 transition-colors ${inPosition ? 'bg-green/20 text-green font-bold' : 'text-muted hover:text-white'}`}>
              In position (already bought)
            </button>
          </div>
          {/* Score history mini-trail */}
          {sigHistory.length > 0 && (
            <div className="ml-auto flex items-center gap-1">
              <span className="text-muted text-xs">History:</span>
              {sigHistory.slice(-5).map((h, i) => {
                const c = h.score >= 3 ? '#3fb950' : h.score <= -3 ? '#ff7b72' : '#f0c040'
                return (
                  <span key={i} className="text-xs font-mono font-bold" style={{ color: c }}
                        title={`${h.action}  (${new Date(h.ts).toLocaleString()})`}>
                    {h.score > 0 ? `+${h.score}` : h.score}
                  </span>
                )
              })}
              {scoreDelta != null && (
                <span className="text-xs font-mono ml-1"
                      style={{ color: scoreDelta > 0 ? '#3fb950' : scoreDelta < 0 ? '#ff7b72' : '#8b949e' }}>
                  ({scoreDelta > 0 ? '+' : ''}{scoreDelta})
                </span>
              )}
            </div>
          )}
        </div>
        {/* Guidance message */}
        <div className="flex items-start gap-2">
          <span className="text-base leading-none mt-0.5">{positionGuide.icon}</span>
          <p className="text-sm font-medium leading-snug" style={{ color: positionGuide.color }}>
            {positionGuide.msg}
          </p>
        </div>
        {/* Signal trend badge */}
        <div className="flex items-center gap-2 text-xs text-muted">
          <span>Signal trend:</span>
          <span className={`font-semibold
            ${scoreTrend === 'strengthening' ? 'text-green'
            : scoreTrend === 'weakening' ? 'text-red'
            : scoreTrend === 'stable' ? 'text-yellow'
            : 'text-muted'}`}>
            {scoreTrend === 'strengthening' ? '↑ Strengthening'
            : scoreTrend === 'weakening'   ? '↓ Weakening'
            : scoreTrend === 'stable'      ? '→ Stable'
            : '● New (no prior reading)'}
          </span>
          {prevReading && (
            <span className="text-muted">· previous: <span className="font-mono">{prevReading.action}</span> ({prevReading.score > 0 ? '+' : ''}{prevReading.score})</span>
          )}
        </div>
      </div>

      {/* Tabs */}
      <div className="flex gap-1 border-b border-border overflow-x-auto">
        {tabs.map(t => (
          <button key={t} onClick={() => setTab(t)}
            className={`px-4 py-2 text-sm font-medium whitespace-nowrap transition-colors
              ${tab === t ? 'text-blue border-b-2 border-blue' : 'text-muted hover:text-white'}`}>
            {tabLabel(t)}
          </button>
        ))}
      </div>

      {/* ── Chart tab ── */}
      {tab === 'chart' && (
        <div className="flex flex-col gap-4">
          <div className="bg-panel border border-border rounded-lg p-4">
            <p className="text-muted text-xs mb-2 uppercase tracking-wider">Price · BB · VWAP · SMA</p>
            <ResponsiveContainer width="100%" height={260}>
              <AreaChart data={pts}>
                <defs>
                  <linearGradient id="priceGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%"  stopColor="#58a6ff" stopOpacity={0.15}/>
                    <stop offset="95%" stopColor="#58a6ff" stopOpacity={0}/>
                  </linearGradient>
                </defs>
                <XAxis dataKey="date" tick={{fill:'#8b949e',fontSize:10}} tickLine={false}
                       tickFormatter={d => d.slice(5)} interval="preserveStartEnd" />
                <YAxis tick={{fill:'#8b949e',fontSize:10}} tickLine={false} domain={['auto','auto']}
                       tickFormatter={v => `$${v}`} width={60} />
                <Tooltip {...TT} formatter={(v,n) => [`$${v?.toFixed(2)}`, n]} />
                <ReferenceLine y={lvls.stop} stroke="#ff7b72" strokeDasharray="4 2" strokeWidth={1} />
                <ReferenceLine y={lvls.t1}   stroke="#3fb950" strokeDasharray="4 2" strokeWidth={1} />
                <Area type="monotone" dataKey="bb_up"  stroke="#58a6ff" fill="none"             dot={false} strokeWidth={0.5} strokeOpacity={0.4} />
                <Area type="monotone" dataKey="bb_lo"  stroke="#58a6ff" fill="none"             dot={false} strokeWidth={0.5} strokeOpacity={0.4} />
                <Area type="monotone" dataKey="close"  stroke="#58a6ff" fill="url(#priceGrad)"  dot={false} strokeWidth={2} />
                <Line type="monotone" dataKey="sma20"  stroke="#f0c040" dot={false} strokeWidth={1} strokeDasharray="3 2" />
                <Line type="monotone" dataKey="sma50"  stroke="#ff7b72" dot={false} strokeWidth={1} strokeDasharray="3 2" />
                <Line type="monotone" dataKey="vwap"   stroke="#ffa657" dot={false} strokeWidth={1} />
                <Legend wrapperStyle={{color:'#8b949e',fontSize:11}} />
              </AreaChart>
            </ResponsiveContainer>
          </div>

          <div className="bg-panel border border-border rounded-lg p-4">
            <p className="text-muted text-xs mb-2 uppercase tracking-wider">Volume</p>
            <ResponsiveContainer width="100%" height={80}>
              <BarChart data={pts}>
                <XAxis dataKey="date" hide />
                <YAxis hide />
                <Tooltip {...TT} formatter={v => [v?.toLocaleString(), 'Vol']} />
                <Bar dataKey="volume" fill="#58a6ff" opacity={0.5} />
              </BarChart>
            </ResponsiveContainer>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="bg-panel border border-border rounded-lg p-4">
              <p className="text-muted text-xs mb-2 uppercase tracking-wider">RSI (14) — {ind.rsi}</p>
              <ResponsiveContainer width="100%" height={120}>
                <LineChart data={pts}>
                  <XAxis dataKey="date" hide />
                  <YAxis domain={[0,100]} tick={{fill:'#8b949e',fontSize:9}} width={28} />
                  <Tooltip {...TT} />
                  <ReferenceLine y={70} stroke="#ff7b72" strokeDasharray="3 2" strokeWidth={0.8} />
                  <ReferenceLine y={50} stroke="#8b949e" strokeDasharray="2 4" strokeWidth={0.5} />
                  <ReferenceLine y={30} stroke="#3fb950" strokeDasharray="3 2" strokeWidth={0.8} />
                  <Line type="monotone" dataKey="rsi" stroke="#d2a8ff" dot={false} strokeWidth={1.5} />
                </LineChart>
              </ResponsiveContainer>
            </div>
            <div className="bg-panel border border-border rounded-lg p-4">
              <p className="text-muted text-xs mb-2 uppercase tracking-wider">Stochastic — %K {ind.stoch_k}  %D {ind.stoch_d}</p>
              <ResponsiveContainer width="100%" height={120}>
                <LineChart data={pts}>
                  <XAxis dataKey="date" hide />
                  <YAxis domain={[0,100]} tick={{fill:'#8b949e',fontSize:9}} width={28} />
                  <Tooltip {...TT} />
                  <ReferenceLine y={80} stroke="#ff7b72" strokeDasharray="3 2" strokeWidth={0.8} />
                  <ReferenceLine y={20} stroke="#3fb950" strokeDasharray="3 2" strokeWidth={0.8} />
                  <Line type="monotone" dataKey="stoch_k" stroke="#58a6ff" dot={false} strokeWidth={1.5} />
                  <Line type="monotone" dataKey="stoch_d" stroke="#f0c040" dot={false} strokeWidth={1} strokeDasharray="3 2" />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="bg-panel border border-border rounded-lg p-4">
            <p className="text-muted text-xs mb-2 uppercase tracking-wider">MACD</p>
            <ResponsiveContainer width="100%" height={120}>
              <BarChart data={pts}>
                <XAxis dataKey="date" hide />
                <YAxis tick={{fill:'#8b949e',fontSize:9}} width={40} />
                <Tooltip {...TT} />
                <ReferenceLine y={0} stroke="#8b949e" strokeWidth={0.5} />
                <Bar dataKey="hist" fill="#3fb950" label={false}
                     shape={props => {
                       const { x, y, width, height, value } = props
                       return <rect x={x} y={y} width={width} height={Math.abs(height)}
                                    fill={value >= 0 ? '#3fb950' : '#ff7b72'} opacity={0.6} />
                     }} />
                <Line data={pts} type="monotone" dataKey="macd"   stroke="#58a6ff" dot={false} strokeWidth={1.5} />
                <Line data={pts} type="monotone" dataKey="signal" stroke="#f0c040" dot={false} strokeWidth={1.5} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      {/* ── Confluence tab ── */}
      {tab === 'confluence' && (
        <div className="flex flex-col gap-4">
          <ConfluenceGauge conf={conf} action={data.action} color={data.action_color} />

          {/* Category headers */}
          {[
            { label: 'TREND', keys: ['Price > SMA50','Price < SMA50','Price > SMA200','Price < SMA200',
                                     'Golden Cross','Death Cross','Higher Highs','Lower Highs',
                                     'Price Structure','Above VWAP','Below VWAP','SAR Uptrend','SAR Downtrend'] },
            { label: 'MOMENTUM', keys: ['RSI','Stoch','MACD'] },
            { label: 'VOLUME',   keys: ['OBV','Volume'] },
            { label: 'VOLATILITY / PATTERN', keys: ['BB','ATR','Candle'] },
          ].map(({ label, keys }) => {
            const items = conf.checklist.filter(c =>
              keys.some(k => c.label.toLowerCase().includes(k.toLowerCase())))
            const rest  = conf.checklist.filter(c =>
              !keys.some(k => c.label.toLowerCase().includes(k.toLowerCase())))

            // Just show all items grouped by order (simpler approach below)
            return null
          })}

          {/* Full checklist — all items in order */}
          <div className="flex flex-col gap-2">
            <p className="text-muted text-xs uppercase tracking-widest px-1">
              {conf.checklist.length} Signal Checks · {conf.bull_count} Bullish · {conf.bear_count} Bearish
            </p>
            {conf.checklist.map((item, i) => (
              <ChecklistItem key={i} item={item} />
            ))}
          </div>

          {/* Score interpretation */}
          <div className="bg-panel border border-border rounded-lg p-4 text-xs text-muted leading-relaxed">
            <p className="text-white text-sm font-semibold mb-2">Score Interpretation</p>
            {[
              ['≥ +16', 'STRONG BUY',  '#00ff88', '90%+ confluence — maximum bullish alignment'],
              ['≥ +9',  'BUY',         '#3fb950', '70%+ confluence — strong bull setup'],
              ['≥ +3',  'MILD BUY',    '#7ee787', '60%+ confluence — moderate bull bias'],
              ['±2',    'HOLD / WAIT', '#f0c040', '~50% confluence — no clear edge, wait'],
              ['≤ −9',  'MILD SELL',   '#ffa657', '40%− confluence — moderate bear bias'],
              ['≤ −16', 'STRONG SELL', '#ff0000', '10%− confluence — maximum bearish alignment'],
            ].map(([range, label, color, desc]) => (
              <div key={label} className="flex items-center gap-2 py-0.5">
                <span className="font-mono w-14 text-right" style={{ color }}>{range}</span>
                <span className="font-bold w-24" style={{ color }}>{label}</span>
                <span>{desc}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* ── Indicators tab ── */}
      {tab === 'indicators' && (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3">
          {[
            ['RSI',        ind.rsi,      ind.rsi < 30 ? 'text-green' : ind.rsi > 70 ? 'text-red' : 'text-white'],
            ['Stoch %K',   ind.stoch_k,  ind.stoch_k < 20 ? 'text-green' : ind.stoch_k > 80 ? 'text-red' : 'text-white'],
            ['Stoch %D',   ind.stoch_d,  'text-white'],
            ['MACD',       ind.macd,     ind.macd > ind.signal ? 'text-green' : 'text-red'],
            ['Signal',     ind.signal,   'text-white'],
            ['ATR (14)',   `$${ind.atr}`, 'text-orange'],
            ['VWAP',       `$${ind.vwap}`, data.price > ind.vwap ? 'text-green' : 'text-red'],
            ['SMA 20',     `$${ind.sma20}`, 'text-yellow'],
            ['SMA 50',     `$${ind.sma50}`, data.price > ind.sma50 ? 'text-green' : 'text-red'],
            ['SMA 200',    `$${ind.sma200}`, data.price > ind.sma200 ? 'text-green' : 'text-red'],
            ['SAR',        `$${ind.sar}`, 'text-white'],
            ['SAR Trend',  ind.sar_trend, ind.sar_trend === 'uptrend' ? 'text-green' : 'text-red'],
            ['Support',    `$${lvls.support}`, 'text-green'],
            ['Resistance', `$${lvls.resistance}`, 'text-red'],
          ].map(([label, value, color]) => (
            <StatCard key={label} label={label} value={value} color={color} />
          ))}
        </div>
      )}

      {/* ── Fibonacci tab ── */}
      {tab === 'fibonacci' && (
        <div className="bg-panel border border-border rounded-lg p-4 flex flex-col gap-3">
          <p className="text-muted text-xs uppercase tracking-wider">Fibonacci Retracement Levels (last 60 bars)</p>
          {Object.entries(data.fibonacci).map(([label, price]) => {
            const dist = ((data.price - price) / price * 100).toFixed(1)
            const pct  = label.replace(/\s.*/, '')
            return (
              <div key={label} className="flex items-center gap-3">
                <span className="text-muted text-xs w-20 font-mono">{label}</span>
                <div className="flex-1 bg-border/30 rounded-full h-1.5 overflow-hidden">
                  <div className="h-full rounded-full bg-blue/60" style={{ width: `${parseFloat(pct) || 0}%` }} />
                </div>
                <span className="font-mono text-sm text-white w-20 text-right">${price.toFixed(2)}</span>
                <span className={`font-mono text-xs w-14 text-right
                  ${Math.abs(parseFloat(dist)) < 2 ? 'text-yellow' : parseFloat(dist) > 0 ? 'text-green' : 'text-red'}`}>
                  {dist > 0 ? `+${dist}%` : `${dist}%`}
                </span>
              </div>
            )
          })}
        </div>
      )}

      {/* ── Signals tab ── */}
      {tab === 'signals' && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {[['Buy Signals', data.buy_signals, 'text-green', 'border-green/30'],
            ['Sell Signals', data.sell_signals, 'text-red', 'border-red/30']].map(([title, sigs, tc, bc]) => (
            <div key={title} className={`bg-panel border ${bc} rounded-lg p-4`}>
              <p className={`text-xs uppercase tracking-wider mb-3 ${tc}`}>{title} (last {sigs.length})</p>
              <div className="flex flex-col gap-1.5 max-h-64 overflow-y-auto">
                {sigs.length === 0 && <span className="text-muted text-sm">None in this period</span>}
                {sigs.map((s, i) => (
                  <div key={i} className="flex justify-between text-sm font-mono">
                    <span className="text-muted">{s.date}</span>
                    <span className={tc}>${s.price}</span>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* ── Options tab ── */}
      {tab === 'options' && (
        <div className="flex flex-col gap-4">
          {optsLoading && (
            <div className="flex items-center justify-center h-32 text-muted text-sm animate-pulse">
              Loading live options data for {ticker}…
            </div>
          )}
          {options?.error && (
            <div className="bg-panel border border-red/30 rounded-lg p-4 text-red text-sm">{options.error}</div>
          )}
          {!optsLoading && options && !options.error && (() => {
            const o = options
            return (
              <>
                {/* Header row */}
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                  <StatCard label="IV Rank"       value={`${o.iv_rank}%`}
                    color={o.iv_rank >= 60 ? 'text-red' : o.iv_rank <= 25 ? 'text-green' : 'text-yellow'}
                    sub={o.iv_rank >= 60 ? 'HIGH — Sell' : o.iv_rank <= 25 ? 'LOW — Buy' : 'Moderate'} />
                  <StatCard label="ATM IV"         value={o.current_iv ? `${o.current_iv}%` : 'N/A'} color="text-blue" />
                  <StatCard label="Max Pain"       value={`$${o.max_pain}`} color="text-purple"
                    sub={`${o.price > o.max_pain ? '▼ Price above' : '▲ Price below'} max pain`} />
                  <StatCard label="P/C Vol Ratio"  value={o.put_call_vol} color={o.put_call_vol > 1 ? 'text-red' : 'text-green'}
                    sub={o.pc_signal} />
                </div>

                {/* Expected move */}
                {o.expected_move && (
                  <div className="bg-panel border border-border rounded-lg p-3 flex items-center gap-4 text-sm">
                    <span className="text-muted text-xs uppercase tracking-wider">Expected Move by Expiry</span>
                    <span className="font-mono font-bold text-white">±${o.expected_move}</span>
                    <span className="font-mono text-muted">({o.expected_move_pct}%)</span>
                    <span className="text-muted text-xs ml-auto">Range: ${(o.price - o.expected_move).toFixed(2)} — ${(o.price + o.expected_move).toFixed(2)}</span>
                  </div>
                )}

                {/* IV hint */}
                <div className="rounded-lg border p-3 text-sm font-medium flex items-center gap-2"
                     style={{ borderColor: o.iv_color + '55', background: o.iv_color + '15', color: o.iv_color }}>
                  <span className="text-base">💡</span>{o.iv_hint}
                </div>

                {/* Expiry selector */}
                <div className="flex items-center gap-2">
                  <span className="text-muted text-xs uppercase tracking-wider">Expiry:</span>
                  <div className="flex flex-wrap gap-1">
                    {o.expirations.map((exp, i) => (
                      <button key={exp} onClick={() => { setOptsExpIdx(i); loadOptions(i) }}
                        className={`text-xs px-2.5 py-1 rounded-md border font-mono transition-colors
                          ${optsExpIdx === i ? 'bg-blue/20 border-blue text-blue' : 'border-border text-muted hover:text-white'}`}>
                        {exp}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Recommended plays */}
                {o.recommended.length > 0 && (
                  <div className="flex flex-col gap-2">
                    <p className="text-muted text-xs uppercase tracking-wider">Recommended Plays (based on current signal)</p>
                    {o.recommended.map((play, i) => (
                      <div key={i} className="rounded-lg border p-4 flex flex-col gap-2"
                           style={{ borderColor: play.color + '44', background: play.color + '0d' }}>
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="font-bold text-sm" style={{ color: play.color }}>{play.strategy}</span>
                          <span className="text-xs font-mono bg-border/50 px-2 py-0.5 rounded">{play.type}</span>
                          <span className="text-xs font-mono text-muted">Strike: {play.strike}</span>
                          <span className="text-xs font-mono text-muted">Exp: {play.expiry}</span>
                        </div>
                        <div className="flex gap-4 text-xs font-mono flex-wrap">
                          {play.cost    != null && <span className="text-muted">Cost: <span className="text-white">${play.cost}/share (${(play.cost * 100).toFixed(0)}/contract)</span></span>}
                          {play.max_loss != null && <span className="text-red">Max Loss: <span className="text-white">${play.max_loss} × 100</span></span>}
                          {play.max_profit != null && <span className="text-green">Max Profit: <span className="text-white">{typeof play.max_profit === 'number' ? `$${play.max_profit} × 100` : play.max_profit}</span></span>}
                          {play.breakeven != null && <span className="text-muted">Break-even: <span className="text-white">${play.breakeven}</span></span>}
                          {play.bid != null && <span className="text-muted">Bid/Ask: <span className="text-white">${play.bid}/${play.ask}</span></span>}
                        </div>
                        <p className="text-xs text-muted leading-relaxed">{play.rationale}</p>
                      </div>
                    ))}
                  </div>
                )}

                {/* Unusual activity */}
                {o.unusual.length > 0 && (
                  <div className="bg-panel border border-border rounded-lg p-4">
                    <p className="text-muted text-xs uppercase tracking-wider mb-3">Unusual Options Activity</p>
                    <div className="flex flex-col gap-2">
                      {o.unusual.map((u, i) => (
                        <div key={i} className={`flex items-center gap-3 text-xs font-mono p-2 rounded-md
                          ${u.type === 'CALL' ? 'bg-green/5 border border-green/20' : 'bg-red/5 border border-red/20'}`}>
                          <span className={`font-bold w-10 ${u.type === 'CALL' ? 'text-green' : 'text-red'}`}>{u.type}</span>
                          <span className="text-white">Strike ${u.strike}</span>
                          <span className="text-muted">IV {u.iv}%</span>
                          <span className="text-white font-bold">Vol {u.volume.toLocaleString()}</span>
                          <span className="text-muted">OI {u.oi.toLocaleString()}</span>
                          <span className={`ml-auto font-bold ${u.vol_oi > 3 ? 'text-yellow' : 'text-muted'}`}>
                            {u.vol_oi}x V/OI
                          </span>
                          {u.vol_oi > 5 && <span className="text-yellow">⚡ Unusual</span>}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Options chain: Calls + Puts side by side */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {[['calls', o.calls, 'text-green', 'CALLS'], ['puts', o.puts, 'text-red', 'PUTS']].map(([key, rows, tc, label]) => (
                    <div key={key} className="bg-panel border border-border rounded-lg p-3">
                      <p className={`text-xs uppercase tracking-wider mb-2 font-bold ${tc}`}>{label} — Exp {o.expiry}</p>
                      <div className="overflow-x-auto">
                        <table className="w-full text-xs font-mono">
                          <thead>
                            <tr className="text-muted border-b border-border">
                              <th className="text-left py-1">Strike</th>
                              <th className="text-right py-1">Bid</th>
                              <th className="text-right py-1">Ask</th>
                              <th className="text-right py-1">IV%</th>
                              <th className="text-right py-1">Vol</th>
                              <th className="text-right py-1">OI</th>
                            </tr>
                          </thead>
                          <tbody>
                            {rows.map((r, i) => (
                              <tr key={i} className={`border-b border-border/30
                                ${r.itm ? 'bg-blue/5' : ''}
                                ${Math.abs(r.strike - o.atm_strike) < 0.01 ? 'bg-yellow/10 font-bold' : ''}`}>
                                <td className={`py-1 ${r.itm ? 'text-blue' : 'text-white'}`}>
                                  ${r.strike} {Math.abs(r.strike - o.atm_strike) < 0.01 ? '← ATM' : ''}
                                </td>
                                <td className="text-right text-muted">{r.bid}</td>
                                <td className="text-right text-white">{r.ask}</td>
                                <td className={`text-right ${r.iv > 60 ? 'text-red' : r.iv < 25 ? 'text-green' : 'text-muted'}`}>{r.iv}</td>
                                <td className={`text-right ${r.volume > 100 ? 'text-white' : 'text-muted'}`}>{r.volume.toLocaleString()}</td>
                                <td className="text-right text-muted">{r.oi.toLocaleString()}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  ))}
                </div>

                {/* OI summary */}
                <div className="bg-panel border border-border rounded-lg p-3 flex gap-6 text-xs text-muted flex-wrap">
                  <span>Call OI: <span className="text-green font-mono">{o.call_oi.toLocaleString()}</span></span>
                  <span>Put OI: <span className="text-red font-mono">{o.put_oi.toLocaleString()}</span></span>
                  <span>Call Vol: <span className="text-green font-mono">{o.call_volume.toLocaleString()}</span></span>
                  <span>Put Vol: <span className="text-red font-mono">{o.put_volume.toLocaleString()}</span></span>
                  <span>P/C OI Ratio: <span className="text-white font-mono">{o.put_call_oi}</span></span>
                </div>
              </>
            )
          })()}
        </div>
      )}

      {/* ── Research tab ── */}
      {tab === 'research' && (
        <div className="flex flex-col gap-4">
          <div className="flex items-center gap-3 px-1">
            <div className="w-2 h-2 rounded-full bg-blue animate-pulse" />
            <span className="text-muted text-xs uppercase tracking-wider">
              Live research from NotebookLM · Stock Strategies & Patterns Notebook
            </span>
            <button
              onClick={() => { setResearch(null); loadResearch() }}
              className="ml-auto text-xs text-blue hover:underline"
            >
              Refresh
            </button>
          </div>

          {resLoading && (
            <div className="flex flex-col gap-3">
              {[1, 2, 3, 4].map(i => (
                <div key={i} className="bg-panel border border-border rounded-lg p-4 animate-pulse">
                  <div className="h-3 w-3/4 bg-border rounded mb-3" />
                  <div className="h-2 w-full bg-border/60 rounded mb-2" />
                  <div className="h-2 w-5/6 bg-border/60 rounded mb-2" />
                  <div className="h-2 w-4/6 bg-border/60 rounded" />
                </div>
              ))}
              <p className="text-muted text-xs text-center">Querying NotebookLM… this may take 10–30s</p>
            </div>
          )}

          {!resLoading && research && research.map((item, i) => (
            <div key={i} className="bg-panel border border-border rounded-lg p-4 flex flex-col gap-3">
              <div className="flex gap-2 items-start">
                <span className="mt-0.5 shrink-0 w-5 h-5 rounded-full bg-blue/20 border border-blue/40
                                 text-blue text-xs flex items-center justify-center font-bold">Q</span>
                <p className="text-blue text-sm font-medium leading-snug">{item.question}</p>
              </div>
              <div className="flex gap-2 items-start">
                <span className="mt-0.5 shrink-0 w-5 h-5 rounded-full bg-green/20 border border-green/40
                                 text-green text-xs flex items-center justify-center font-bold">A</span>
                <div className="text-sm text-white/85 leading-relaxed whitespace-pre-wrap">{item.answer}</div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* ── Full PNG chart tab ── */}
      {tab === 'png' && (
        <div className="bg-panel border border-border rounded-lg p-2">
          {chart ? (
            <>
              <p className="text-muted text-xs px-2 py-1 mb-1">Click image to view fullscreen</p>
              <img
                src={`data:image/png;base64,${chart}`}
                alt={`${ticker} chart`}
                onClick={() => setLightbox(true)}
                className="w-full rounded cursor-zoom-in hover:opacity-90 transition-opacity"
              />
            </>
          ) : (
            <div className="flex items-center justify-center h-32 text-muted text-sm animate-pulse">
              Generating chart…
            </div>
          )}
        </div>
      )}

      {/* Lightbox */}
      {lightbox && chart && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/90 backdrop-blur-sm"
          onClick={() => setLightbox(false)}
        >
          <button
            onClick={() => setLightbox(false)}
            className="absolute top-4 right-4 text-white/70 hover:text-white bg-panel border border-border
                       rounded-full w-9 h-9 flex items-center justify-center text-lg z-10 transition-colors"
          >✕</button>
          <div className="absolute top-4 left-4 font-mono font-bold text-blue text-lg z-10">
            {ticker} — Full Analysis Chart
          </div>
          <a
            href={`data:image/png;base64,${chart}`}
            download={`${ticker}_analysis.png`}
            onClick={e => e.stopPropagation()}
            className="absolute bottom-4 right-4 text-xs bg-panel border border-border text-muted
                       hover:text-white px-3 py-1.5 rounded-lg transition-colors z-10"
          >⬇ Download PNG</a>
          <img
            src={`data:image/png;base64,${chart}`}
            alt={`${ticker} fullscreen chart`}
            onClick={e => e.stopPropagation()}
            className="max-w-[95vw] max-h-[92vh] rounded-lg shadow-2xl object-contain cursor-default"
          />
        </div>
      )}
    </div>
  )
}
