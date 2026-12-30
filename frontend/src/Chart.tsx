import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { type Group } from './api'
import { Empty } from './ui'
export default function Chart({ title, data }: { title: string; data: Group[] }) {
  return <section className="panel chart-panel"><h2>{title}</h2>{data.length ? <><div aria-hidden="true" className="chart"><ResponsiveContainer width="100%" height="100%"><BarChart data={data} margin={{ left: -22, right: 4, top: 9 }}><CartesianGrid vertical={false} stroke="var(--line)" strokeDasharray="4 4"/><XAxis dataKey="name" tick={false}/><YAxis allowDecimals={false} tick={{ fill: 'var(--muted)' }}/><Tooltip/><Bar dataKey="count" fill="#0d9488" radius={[5,5,0,0]}/></BarChart></ResponsiveContainer></div><ul className="chart-key">{data.map(item => <li key={item.name}><span>{item.name}</span><strong>{item.count}</strong></li>)}</ul></> : <Empty>No groups meet the publication threshold.</Empty>}</section>
}
