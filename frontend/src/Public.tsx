import { useState } from 'react'
import { Activity, ArrowDown, ArrowRight, BarChart3, Check, ChevronRight, CircleCheck, Clock3, Fingerprint, GitBranch, LayoutDashboard, MapPin, Menu, ShieldCheck, X } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { type Catalog, type Group, type Summary, percent } from './api'
import { Brand, Empty, ErrorText, Loading, Metrics, Theme, useData } from './ui'

export function PublicNav() {
  const [open, setOpen] = useState(false)
  return <header className="public-header"><div className="shell public-nav"><Brand/><button className="icon-button menu-button" type="button" aria-label={open ? 'Close menu' : 'Open menu'} aria-expanded={open} onClick={() => setOpen(!open)}>{open ? <X/> : <Menu/>}</button><nav className={open ? 'nav-links open' : 'nav-links'} aria-label="Main navigation">
    <Link to="/" onClick={() => setOpen(false)}>Home</Link><a href="/#how" onClick={() => setOpen(false)}>How It Works</a><Link to="/transparency" onClick={() => setOpen(false)}>Public Dashboard</Link><a href="/#about" onClick={() => setOpen(false)}>About</a>
  </nav><div className="public-actions"><Theme/><Link className="login-link" to="/login">Log in</Link><Link className="button primary compact" to="/workspace/report">Report an Issue <ArrowRight size={16}/></Link></div></div></header>
}
function Preview({ summary }: { summary: Summary | null }) {
  const stats = [{ label: 'Grievances', count: summary?.total }, { label: 'Citizen verified', count: summary?.verified }, { label: 'Escalated', count: summary?.escalated }]
  const largest = Math.max(1, ...(summary?.categories.map(item => item.count) || []))
  return <div className="preview" aria-label="Live transparency dashboard preview">
    <div className="preview-top"><div className="preview-mark"><Activity size={15}/></div><strong>Accountability Overview</strong><span>{summary?.includes_synthetic ? 'DEMO DATA' : 'PUBLIC DATA'}</span></div>
    <div className="preview-body"><div className="preview-label"><LayoutDashboard size={16}/> Transparency dashboard</div>
    <div className="preview-metrics">{stats.map(item => <div key={item.label}><small>{item.label}</small><strong>{item.count ?? '—'}</strong></div>)}</div>
    <div className="preview-chart"><div><strong>Issue distribution</strong><small>Reported grievances by category</small></div>
    {summary?.categories.length ? summary.categories.slice(0, 5).map(item => <div className="preview-bar" key={item.name}><span>{item.name}</span><i><b style={{ width: `${item.count / largest * 100}%` }}/></i><strong>{item.count}</strong></div>) : <p className="muted">Category totals appear when a group reaches three reports.</p>}
    </div><Link className="preview-link" to="/transparency">View public dashboard <ChevronRight size={14}/></Link></div>
  </div>
}
const modules = [
  { name: 'TraceClock', icon: Clock3, title: 'A deadline with an owner', text: 'See who owns an issue, when the response is due, and where it goes if the deadline is missed.' },
  { name: 'ProofGate', icon: ShieldCheck, title: 'Evidence with every resolution', text: 'Compare before and after evidence, review image warnings, and accept or dispute the proposed fix.' },
  { name: 'CivicLens', icon: BarChart3, title: 'Patterns worth investigating', text: 'Find recurring delays, repeated evidence, and hotspots with thresholds that supervisors can inspect.' },
]
export function Footer() {
  return <footer className="footer"><div className="shell footer-inner"><div><Brand/><p>Built by Team TechForge for INCURSION 2027.</p></div><p>Independent hackathon prototype<br/>Glass Wall · GovTech & Transparent Governance</p><Link to="/demo">Guided demo <ArrowRight size={16}/></Link></div></footer>
}
export function Landing() {
  const { data } = useData<Summary>('/public')
  return <><PublicNav/><main id="main">
    <section className="hero"><div className="shell hero-grid"><div className="hero-copy"><div className="eyebrow"><span/> GRIEVANCE ACCOUNTABILITY</div><h1>CivicTrace</h1><h2>Track Every Action.<br/><em>Trust Every Resolution.</em></h2><p>An intelligent grievance accountability platform that makes every complaint traceable, every action accountable and every resolution verifiable.</p>
    <div className="hero-actions"><Link to="/workspace/report" className="button primary">Report an Issue <ArrowRight size={18}/></Link><Link to="/transparency" className="button secondary">Explore Public Dashboard</Link></div><Link className="hero-demo" to="/demo"><CircleCheck size={17}/> Explore the guided hackathon demo <ArrowRight size={15}/></Link></div><Preview summary={data}/></div></section>
    <section className="shell principle"><div className="principle-icon"><Fingerprint size={29}/></div><div><h2>Closing a complaint is easy. Proving the fix takes more.</h2><p>Residents need to see what changed. Authorities need a clear record of each handoff, deadline, and decision. CivicTrace puts both on the same timeline.</p></div><a href="#how" className="icon-button" aria-label="See how CivicTrace works"><ArrowDown size={19}/></a></section>
    <section className="shell section" aria-labelledby="modules"><div className="section-heading"><p className="eyebrow">BUILT FOR ACCOUNTABILITY</p><h2 id="modules">Every step leaves a trace.</h2></div><div className="module-grid">{modules.map(({ name, icon: Icon, title, text }) => <article className="panel module" key={name}><div className="module-icon"><Icon size={24}/></div><p className="eyebrow">{name}</p><h3>{title}</h3><p>{text}</p></article>)}</div></section>
    <section className="workflow-section" id="how"><div className="shell section"><div className="section-heading"><p className="eyebrow">HOW IT WORKS</p><h2>From first report to verified resolution.</h2></div><div className="steps-grid">{[
      ['Report the issue', 'Describe the problem, provide a location, and add photographs.'],
      ['Follow the handoff', 'See the assigned department, officer, and original deadline.'],
      ['Review the evidence', 'The officer proposes a resolution and attaches photographs.'],
      ['Confirm or dispute', 'The citizen reviews the fix. A dispute keeps the case open for review.'],
    ].map(([title, text]) => <article key={title}><Check size={20}/><h3>{title}</h3><p>{text}</p></article>)}</div></div></section>
    <section className="shell section faq-section" id="about"><div><p className="eyebrow">ABOUT CIVICTRACE</p><h2>Public accountability.<br/>Private complaints.</h2><p>Public reporting uses grouped statistics. Complaint details and photographs are available only to authorized participants.</p><p>CivicTrace is an independent hackathon prototype by Team TechForge.</p></div><div>
      {[['Who confirms a resolution?', 'The citizen who filed the grievance can accept or dispute the proposed resolution. Supervisors can record a separate closure with a reason.'],
        ['What happens when a deadline is missed?', 'TraceClock records the breach, keeps the workflow state visible, and notifies the configured review role.'],
        ['What do the image checks show?', 'ProofGate flags possible image reuse or inconsistent capture times for human review. A person still needs to verify the work.'],
        ['Can I try the full workflow?', 'Yes. The guided demonstration shows how to report an issue, simulate a breach, dispute a resolution, and verify a later repair.']].map(([question, text]) => <details key={question}><summary>{question}</summary><p>{text}</p></details>)}
    </div></section></main><Footer/></>
}
function Chart({ title, data }: { title: string; data: Group[] }) {
  return <section className="panel chart-panel"><h2>{title}</h2>{data.length ? <><div aria-hidden="true" className="chart"><ResponsiveContainer width="100%" height="100%"><BarChart data={data} margin={{ left: -22, right: 4, top: 9 }}><CartesianGrid vertical={false} stroke="var(--line)" strokeDasharray="4 4"/><XAxis dataKey="name" tick={false}/><YAxis allowDecimals={false} tick={{ fill: 'var(--muted)' }}/><Tooltip/><Bar dataKey="count" fill="#0d9488" radius={[5,5,0,0]}/></BarChart></ResponsiveContainer></div><ul className="chart-key">{data.map(item => <li key={item.name}><span>{item.name}</span><strong>{item.count}</strong></li>)}</ul></> : <Empty>No groups meet the publication threshold.</Empty>}</section>
}
export function Transparency() {
  const { data: catalog } = useData<Catalog>('/catalog')
  const [department, setDepartment] = useState('')
  const [category, setCategory] = useState('')
  const [ward, setWard] = useState('')
  const [after, setAfter] = useState('')
  const [before, setBefore] = useState('')
  const { data: baseline } = useData<Summary>('/public')
  const params = new URLSearchParams()
  if (department) params.set('department_id', department)
  if (category) params.set('category_id', category)
  if (ward) params.set('ward', ward)
  if (after) params.set('after', String(Date.parse(after) / 1000))
  if (before) params.set('before', String(Date.parse(before) / 1000 + 86400))
  const { data, error } = useData<Summary>('/public?' + params)
  return <><PublicNav/><main id="main" className="shell section transparency"><div className="section-heading"><p className="eyebrow"><Activity size={16}/> PUBLIC TRANSPARENCY</p><h1>Accountability in numbers.</h1><p>Explore grievance volumes, deadline performance, and what citizens have verified.</p></div>
  <div className="panel filters"><label>Department<select value={department} onChange={event => setDepartment(event.target.value)}><option value="">All departments</option>{catalog?.departments.map(row => <option key={row.id} value={row.id}>{row.name}</option>)}</select></label><label>Category<select value={category} onChange={event => setCategory(event.target.value)}><option value="">All categories</option>{catalog?.categories.map(row => <option key={row.id} value={row.id}>{row.name}</option>)}</select></label><label>Ward<select value={ward} onChange={event => setWard(event.target.value)}><option value="">All published wards</option>{baseline?.wards.map(row => <option key={row.name}>{row.name}</option>)}</select></label><label>From<input type="date" value={after} onChange={event => setAfter(event.target.value)}/></label><label>Through<input type="date" value={before} onChange={event => setBefore(event.target.value)}/></label></div>
  <ErrorText message={error}/>{!data && !error && <Loading/>}{data && <>
    {data.includes_synthetic && <p className="notice"><CircleCheck size={18}/> Figures include clearly labelled synthetic demonstration complaints.</p>}
    <Metrics items={[{ label: 'Total grievances', value: data.total }, { label: 'Open grievances', value: data.open }, { label: 'Citizen verified', value: data.verified, icon: <ShieldCheck size={18}/> }, { label: 'Supervisor closed', value: data.supervisor_closed }, { label: 'Overdue', value: data.overdue, icon: <Clock3 size={18}/> }, { label: 'Escalated', value: data.escalated, icon: <GitBranch size={18}/> }, { label: 'Average closed resolution time', value: data.average_resolution_hours == null ? '—' : `${data.average_resolution_hours}h` }]}/>
    <div className="chart-grid"><Chart title="Complaint categories" data={data.categories}/><Chart title="Ward hotspots" data={data.wards}/><Chart title="Monthly reports" data={data.months}/></div>
    <section className="panel block"><h2>Departmental performance</h2><p>Verification rate uses all published grievances in the department. SLA compliance uses closed complaints and open complaints whose due date has passed. Average resolution time uses {data.closed_sample} closed complaints. Groups below {data.minimum_group_size} are suppressed.</p><div className="table-scroll"><table><thead><tr><th>Department</th><th>Grievances</th><th>Verified rate</th><th>SLA compliance</th><th>SLA sample</th></tr></thead><tbody>{data.departments.map(row => <tr key={row.department}><td>{row.department}</td><td>{row.count}</td><td>{percent(row.verification_rate)}</td><td>{percent(row.sla_compliance)}</td><td>{row.sla_sample}</td></tr>)}</tbody></table></div>{!data.departments.length && <Empty>No departments meet the publication threshold.</Empty>}</section>
  </>}</main><Footer/></>
}
export function Demo() {
  const { data } = useData<{ demo: boolean }>('/health')
  return <><PublicNav/><main id="main" className="shell section walkthrough"><p className="eyebrow"><MapPin size={16}/> GUIDED DEMONSTRATION</p><h1>Follow one pothole report.</h1><p>Use a synthetic complaint to see how CivicTrace records missed deadlines and gives a citizen the final verification decision.</p>
  {data && !data.demo && <p className="notice">This instance is running without synthetic demonstration accounts.</p>}
  {data?.demo && <div className="action-buttons section-link"><a className="button secondary" href="/api/demo/illustrations/before" download>Download original illustration</a><a className="button secondary" href="/api/demo/illustrations/after" download>Download repair illustration</a></div>}
  <ol className="panel guide">{[
    'Sign in as the demo citizen. Report a deep pothole on Market Road, select Potholes and roads, and attach a photo. Review the Road Maintenance suggestion and any duplicate matches. Continue as a distinct complaint.',
    'Open the new complaint and note its reference and original deadline. Sign in as the Road Maintenance officer and transfer the complaint to Sanitation for inspection. The Sanitation officer can transfer it back with a reason.',
    'Sign in as the demo administrator. Open the complaint and select Simulate SLA breach. See the escalation event on the timeline.',
    'As the Road Maintenance officer, propose a resolution and reuse the original image. ProofGate flags exact reuse. Review the attempt as the citizen and reject it with a reason.',
    'As a supervisor, inspect the photographs and reopen the complaint with a reason. Return as the officer and propose a new resolution with a different image.',
    'Accept the new attempt as the citizen. Open the public dashboard to see the updated verification count, then review recurring delays in the supervisor workspace.',
  ].map(step => <li key={step}>{step}</li>)}</ol><Link className="button primary" to="/login">Open sign in <ArrowRight size={18}/></Link></main><Footer/></>
}
