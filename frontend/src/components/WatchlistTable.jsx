import SignalBadge from './SignalBadge'

function BullBar({ pct }) {
  const color = pct >= 65 ? '#3fb950' : pct <= 35 ? '#ff7b72' : '#f0c040'
  return (
    <div className="flex items-center gap-1.5">
      <div className="w-16 h-2 rounded-full bg-border/50 overflow-hidden">
        <div className="h-full rounded-full" style={{ width: `${pct}%`, background: color }} />
      </div>
      <span className="font-mono text-xs" style={{ color }}>{pct}%</span>
    </div>
  )
}

// Show score change vs previous reading with trend arrow
function ScoreDelta({ current, histArr }) {
  if (!histArr || histArr.length < 2) {
    // Only one reading — just show score, no delta yet
    const color = current >= 3 ? '#3fb950' : current <= -3 ? '#ff7b72' : '#f0c040'
    return <span className="font-bold font-mono" style={{ color }}>{current > 0 ? `+${current}` : current}</span>
  }
  const prev  = histArr[histArr.length - 2].score
  const delta = current - prev
  const scoreColor = current >= 3 ? '#3fb950' : current <= -3 ? '#ff7b72' : '#f0c040'

  let arrow = '', arrowColor = '#8b949e'
  if (delta > 0)      { arrow = '↑'; arrowColor = '#3fb950' }
  else if (delta < 0) { arrow = '↓'; arrowColor = '#ff7b72' }
  else                { arrow = '→'; arrowColor = '#8b949e' }

  return (
    <span className="flex items-center gap-0.5 font-mono">
      <span className="font-bold" style={{ color: scoreColor }}>{current > 0 ? `+${current}` : current}</span>
      <span className="text-xs" style={{ color: arrowColor }} title={`Was ${prev > 0 ? '+' : ''}${prev}`}>
        {arrow}{Math.abs(delta) > 0 ? Math.abs(delta) : ''}
      </span>
    </span>
  )
}

export default function WatchlistTable({ rows, onSelect, selected, history = {}, period = '6mo' }) {
  if (!rows?.length) return null
  return (
    <div className="overflow-x-auto rounded-lg border border-border">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-border text-muted text-xs uppercase tracking-wider">
            {['Ticker','Price','Signal','Score','Bull%','RSI','Stoch','MACD','SAR','Stop','T1','R:R'].map(h => (
              <th key={h} className="px-3 py-2 text-left font-medium">{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map(r => (
            <tr
              key={r.ticker}
              onClick={() => onSelect(r.ticker)}
              className={`border-b border-border/50 cursor-pointer transition-colors
                ${selected === r.ticker ? 'bg-blue/10' : 'hover:bg-panel'}`}
            >
              <td className="px-3 py-2.5 font-bold text-blue font-mono">{r.ticker}</td>
              <td className="px-3 py-2.5 font-mono">${r.price?.toFixed(2)}</td>
              <td className="px-3 py-2.5"><SignalBadge action={r.action} /></td>
              <td className="px-3 py-2.5">
                <ScoreDelta current={r.score} histArr={history[`${r.ticker}_${period}`]} />
              </td>
              <td className="px-3 py-2.5">
                <BullBar pct={r.bull_pct ?? 50} />
              </td>
              <td className={`px-3 py-2.5 font-mono ${r.rsi < 30 ? 'text-green' : r.rsi > 70 ? 'text-red' : 'text-muted'}`}>{r.rsi}</td>
              <td className={`px-3 py-2.5 font-mono ${r.stoch_k < 20 ? 'text-green' : r.stoch_k > 80 ? 'text-red' : 'text-muted'}`}>{r.stoch_k}</td>
              <td className={`px-3 py-2.5 font-mono ${r.macd_bull ? 'text-green' : 'text-red'}`}>{r.macd_bull ? '▲ Bull' : '▼ Bear'}</td>
              <td className={`px-3 py-2.5 font-mono ${r.sar_trend === 'uptrend' ? 'text-green' : 'text-red'}`}>
                {r.sar_trend === 'uptrend' ? '↑ Up' : '↓ Down'}
              </td>
              <td className="px-3 py-2.5 font-mono text-red">${r.stop}</td>
              <td className="px-3 py-2.5 font-mono text-green">${r.t1}</td>
              <td className="px-3 py-2.5 font-mono text-muted">1:{r.rr}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
