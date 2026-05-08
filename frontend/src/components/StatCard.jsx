export default function StatCard({ label, value, sub, color }) {
  return (
    <div className="bg-panel border border-border rounded-lg px-4 py-3 flex flex-col gap-0.5">
      <span className="text-muted text-xs uppercase tracking-wider">{label}</span>
      <span className={`text-lg font-bold font-mono ${color ?? 'text-white'}`}>{value}</span>
      {sub && <span className="text-muted text-xs">{sub}</span>}
    </div>
  )
}
