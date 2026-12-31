import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { ArrowDownRight, CheckCircle2, CircleAlert, Inbox, Moon, Phone, Sun } from 'lucide-react'
import { Link } from 'react-router-dom'
import { api, date, remaining, type Complaint, type User } from './api'
import { DownloadReport } from './CaseTools'
import { translations } from './locales'

export const AppContext = createContext<{ user: User | null; setUser: (user: User | null) => void; language: string; changeLanguage: (lang: string) => void; toast: (message: string) => void }>({ user: null, setUser: () => {}, language: 'en', changeLanguage: () => {}, toast: () => {} })
export function useText() {
  const { language } = useContext(AppContext)
  return (value: string) => translations[language]?.[value] || value
}
export function useData<T>(path: string | null, revision = 0) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    if (!path) return
    const request = new AbortController()
    setError('')
    setData(null)
    api<T>(path, { signal: request.signal }).then(value => {
      if (!request.signal.aborted) setData(value)
    }).catch(err => { if (!request.signal.aborted) setError(err.message) })
    return () => request.abort()
  }, [path, revision])
  return { data, error }
}
export function PmcHelpline() {
  const t = useText()
  const number = '1800 1030 222'
  return <a className="pmc-helpline" href={'tel:' + number.replaceAll(' ', '')}>
    <Phone size={15} aria-hidden="true"/>{t('PMC CARE toll-free')} <bdi>{number}</bdi>
  </a>
}
export function Brand() {
  return <Link className="brand" to="/"><img src="/logo.svg" width="36" height="36" alt="" /><span>Civic<span>Trace</span></span></Link>
}
export function Theme() {
  const [dark, setDark] = useState(localStorage.getItem('ct-theme') === 'dark')
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    localStorage.setItem('ct-theme', dark ? 'dark' : 'light')
  }, [dark])
  return <button type="button" className="icon-button" aria-label={dark ? 'Use light mode' : 'Use dark mode'} onClick={() => setDark(!dark)}>{dark ? <Sun size={19} /> : <Moon size={19} />}</button>
}
export function ErrorText({ message }: { message: string }) {
  return message ? <p className="error" role="alert"><CircleAlert size={17} />{message}</p> : null
}
export function Loading() {
  return <div className="skeleton" role="status" aria-label="Loading"><i/><i/><i/></div>
}
export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty"><Inbox size={26} />{children}</div>
}
export function Badge({ state }: { state: string }) {
  const t = useText()
  const kind = state === 'Citizen Verified' ? 'green' : state === 'Disputed' ? 'red' : state.includes('Awaiting') || state === 'Reopened' ? 'amber' : 'blue'
  return <span className={`badge ${kind}`}><span />{t(state)}</span>
}
export function Clock({ row }: { row: Complaint }) {
  const [elapsed, setElapsed] = useState(0)
  useEffect(() => {
    const stamp = Date.now()
    setElapsed(0)
    const timer = setInterval(() => setElapsed(Math.floor((Date.now() - stamp) / 1000)), 1000)
    return () => clearInterval(timer)
  }, [row.server_time])
  const closed = ['Citizen Verified','Supervisor Closed','Withdrawn'].includes(row.state)
  return <span className={row.overdue ? 'danger-text' : 'muted'}>{closed ? date(row.deadline) : remaining(row.deadline, row.server_time + elapsed)}</span>
}
export function Metrics({ items }: { items: { label: string; value: ReactNode; icon?: ReactNode }[] }) {
  return <div className="metric-grid">{items.map(item => <article className="metric panel" key={item.label}><div>{item.icon || <ArrowDownRight size={18} />}</div><strong>{item.value}</strong><span>{item.label}</span></article>)}</div>
}
export function ComplaintTable({ rows }: { rows: Complaint[] }) {
  if (!rows.length) return <Empty>No complaints match this view.</Empty>
  return <div className="table-scroll"><table><thead><tr><th>Complaint</th><th>Status</th><th>Department</th><th>TraceClock</th></tr></thead><tbody>
    {rows.map(row => <tr key={row.id}><td><Link className="table-link" to={`/workspace/complaints/${row.id}`}>{row.title}</Link><small>{row.reference} · {row.ward}</small><DownloadReport row={row} small/></td><td><Badge state={row.state}/></td><td>{row.department}</td><td><Clock row={row}/></td></tr>)}
  </tbody></table></div>
}
export function Toast({ value }: { value: string }) {
  return value ? <div className="toast" role="status"><CheckCircle2 size={20}/>{value}</div> : null
}
