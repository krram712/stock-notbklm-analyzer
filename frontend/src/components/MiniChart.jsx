import { LineChart, Line, ResponsiveContainer, Tooltip } from 'recharts'

export default function MiniChart({ data, color = '#58a6ff' }) {
  const points = data?.map((v, i) => ({ v })) ?? []
  return (
    <ResponsiveContainer width="100%" height={48}>
      <LineChart data={points}>
        <Line type="monotone" dataKey="v" stroke={color} dot={false} strokeWidth={1.5} />
        <Tooltip
          contentStyle={{ background: '#161b22', border: '1px solid #30363d', borderRadius: 6, fontSize: 11 }}
          itemStyle={{ color }}
          formatter={v => [v?.toFixed(2)]}
          labelFormatter={() => ''}
        />
      </LineChart>
    </ResponsiveContainer>
  )
}
