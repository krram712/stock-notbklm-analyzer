export default function SignalBadge({ action, score }) {
  const map = {
    'STRONG BUY':  'bg-cyan/20 text-cyan   border-cyan/40',
    'BUY':         'bg-green/20 text-green border-green/40',
    'HOLD / WAIT': 'bg-yellow/20 text-yellow border-yellow/40',
    'SELL':        'bg-red/20 text-red     border-red/40',
    'STRONG SELL': 'bg-red/30 text-red     border-red/60',
  }
  const cls = map[action] ?? 'bg-muted/20 text-muted border-muted/40'
  return (
    <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-xs font-bold tracking-wide ${cls}`}>
      {action}
      {score !== undefined && <span className="opacity-70">({score > 0 ? `+${score}` : score})</span>}
    </span>
  )
}
