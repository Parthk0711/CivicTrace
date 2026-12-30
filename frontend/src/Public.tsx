import { useState } from 'react'
import { Activity, ArrowDown, ArrowRight, BarChart3, Check, ChevronRight, CircleCheck, Clock3, Fingerprint, GitBranch, LayoutDashboard, MapPin, Menu, ShieldCheck, X } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Suspense, lazy } from 'react'
import { type Catalog, type Group, type Summary, percent } from './api'
import { Brand, Empty, ErrorText, Loading, Metrics, Theme, useData } from './ui'

import { useContext, useEffect } from 'react'
import { AppContext, PmcHelpline, useText } from './ui'
import { Pune } from './Pune'
import { Satisfaction } from './Feedback'
import { CalendarDays, CheckCheck, ClipboardList, Accessibility, CircleHelp, Route, Trash2, Droplets, Lightbulb, Waves, Building2, Ellipsis, Globe2, LogIn, Search, FilePlus2, Star, Timer } from 'lucide-react'

const services = [
  ['Potholes and roads', Route], ['Garbage and sanitation', Trash2], ['Water supply', Droplets],
  ['Streetlights', Lightbulb], ['Drainage', Waves], ['Public infrastructure', Building2], ['Other civic issues', Ellipsis]
] as const

export function PublicNav() {
  const [open, setOpen] = useState(false)
  const [size, resize] = useState(Number(localStorage.getItem('ct-scale'))||100)
  const {language,changeLanguage,user} = useContext(AppContext)
  const t = useText()
  useEffect(()=>{
    document.documentElement.style.fontSize=size+'%'
    localStorage.setItem('ct-scale',String(size))
  },[size])
  return <header className="public-header" onKeyDown={e=>{if(e.key==='Escape')setOpen(false)}}>
    <div className="utility"><div className="shell">
      <span><ShieldCheck size={15}/>{t('Independent prototype')}<i/>Team TechForge</span>
      <PmcHelpline/>
      <div className="utility-tools">
        <a href="/#about"><Accessibility size={16}/>{t('Help & accessibility')}</a>
        <div className="scale">{[90,100,115].map((value,i)=><button key={i} type="button" aria-pressed={size===value} aria-label={t(['Smaller text','Default text','Larger text'][i])} onClick={()=>resize(value)}>{['A−','A','A+'][i]}</button>)}</div>
        <Theme/><label><Globe2 size={15}/><select aria-label="Language" value={language} onChange={e=>changeLanguage(e.target.value)}><option value="en">English</option><option value="mr">मराठी</option><option value="hi">हिन्दी</option></select></label>
      </div>
    </div></div>
    <div className="shell public-nav"><Brand/><button className="icon-button menu-button" type="button" aria-label={open ? 'Close menu' : 'Open menu'} aria-expanded={open} onClick={() => setOpen(!open)}>{open ? <X/> : <Menu/>}</button>
      <nav className={open ? 'nav-links open' : 'nav-links'} aria-label="Main navigation" onClick={()=>setOpen(false)}>
        <Link to="/">{t('Home')}</Link><Link to="/workspace/report">{t('Report an Issue')}</Link>
        <Link to="/workspace/track">{t('Track Complaint')}</Link><Link to="/transparency">{t('Public Dashboard')}</Link>
        <a href="/#how">{t('How It Works')}</a><a href="/#about">{t('Help')}</a>
      </nav>
      <div className="public-actions"><Link className="button primary compact" to={user?'/workspace':'/login'}><LogIn size={16}/>{t(user?'Workspace':'Sign In')}</Link></div>
    </div></header>
}
const modules = [
  { name: 'TraceClock', icon: Clock3, title: 'A deadline with an owner', text: 'See who owns an issue, when the response is due, and where it goes if the deadline is missed.' },
  { name: 'ProofGate', icon: ShieldCheck, title: 'Evidence with every resolution', text: 'Compare before and after evidence, review image warnings, and accept or dispute the proposed fix.' },
  { name: 'CivicLens', icon: BarChart3, title: 'Patterns worth investigating', text: 'Find recurring delays, repeated evidence, and hotspots with thresholds that supervisors can inspect.' },
]
export function Footer() {
  return <footer className="footer"><div className="shell footer-inner"><div><Brand/><p>Track Every Action. Trust Every Resolution.<br/>Team TechForge · INCURSION 2027 · GW-3</p></div><div><p>Independent hackathon prototype<br/>Glass Wall · GovTech & Transparent Governance</p><PmcHelpline/></div><Link to="/demo">Guided demo <ArrowRight size={16}/></Link></div></footer>
}
export function Landing() {
  const { data } = useData<Summary>('/public')
  const { data: catalog } = useData<Catalog>('/catalog')
  const t = useText()
  return <><PublicNav/><main id="main">
    <section className="city-hero">
      <Pune/>
      <div className="shell"><div className="hero-copy">
        <div className="eyebrow"><MapPin size={16}/>{t('PUNE')} <i/> {t('CIVIC SERVICES')}</div>
        <h1>{t('Every complaint deserves a')} <em>{t('verified resolution.')}</em></h1>
        <p>{t('Report civic issues, track responsible authorities and verify the action taken through one transparent platform.')}</p>
        <div className="hero-actions"><Link to="/workspace/report" className="button primary"><FilePlus2 size={18}/>{t('Report an Issue')} <ArrowRight size={18}/></Link>
        <Link to="/workspace/track" className="button secondary"><Search size={18}/>{t('Track My Complaint')}</Link></div>
      </div></div>
    </section>
    <section className="live"><div className="shell">
      <div><h2>{t('Live accountability')}</h2><Link to="/transparency"><span className="live-dot"/>{t(data?.includes_synthetic?'Demo Data':'Public Dashboard')} <ArrowRight size={15}/></Link></div>
      {([
        ['Registered',data?.total,ClipboardList],['Citizen verified',data?.verified,ShieldCheck],['Active',data?.open,Activity],
        ['Overdue',data?.overdue,Timer],['Satisfaction',data?.satisfaction ? data.satisfaction.average.toFixed(1)+'/5':'—',Star]
      ] as const).map(([label,count,Icon])=><Link key={label} to="/transparency"><Icon size={21}/><b>{count??'—'}</b><small>{t(label)}</small></Link>)}
    </div></section>
    <section className="shell shortcuts">
      <div className="panel-title"><h2>{t('Report by service')}</h2><Link to="/demo">{t('Guided demo')} <ArrowRight size={17}/></Link></div>
      <div>{services.map(([name,Icon])=>{
        const category=catalog?.categories.find(c=>c.name===name)
        return <Link key={name} to={'/workspace/report'+(category?'?category='+category.id:'')}><span><Icon size={27}/></span>{t(name)}</Link>
      })}</div>
    </section>
    <section className="shell section" aria-labelledby="modules"><div className="section-heading"><p className="eyebrow">BUILT FOR ACCOUNTABILITY</p><h2 id="modules">Every step leaves a trace.</h2></div><div className="module-grid">{modules.map(({ name, icon: Icon, title, text }) => <article className="panel module" key={name}><div className="module-icon"><Icon size={24}/></div><p className="eyebrow">{name}</p><h3>{title}</h3><p>{text}</p></article>)}</div></section>
    <section className="workflow-section" id="how"><div className="shell section"><div className="section-heading"><p className="eyebrow">HOW IT WORKS</p><h2>From first report to verified resolution.</h2></div><div className="steps-grid">{[
      ['Report the issue', 'Describe the problem, provide a location, and add photographs.'],
      ['Follow the handoff', 'See the assigned department, officer, and original deadline.'],
      ['Review the evidence', 'The officer proposes a resolution and attaches photographs.'],
      ['Confirm or dispute', 'The citizen reviews the fix. A dispute keeps the case open for review.'],
    ].map(([title, text]) => <article key={title}><Check size={20}/><h3>{title}</h3><p>{text}</p></article>)}</div></div></section>
    <section className="shell section faq-section" id="about"><div><p className="eyebrow">ABOUT CIVICTRACE</p><h2>Public accountability.<br/>Private complaints.</h2><p>Public reporting uses grouped statistics. Complaint details and photographs are available only to authorized participants.</p><p>CivicTrace is an independent hackathon prototype by Team TechForge.</p></div><div>
      {[['How can I adjust accessibility?', 'Use the top bar for English, मराठी or हिन्दी, larger type and dark mode. Use Tab to reach controls and Enter to follow links.'],
        ['Who confirms a resolution?', 'The citizen who filed the grievance can accept or dispute the proposed resolution. Supervisors can record a separate closure with a reason.'],
        ['What happens when a deadline is missed?', 'TraceClock records the breach, keeps the workflow state visible, and notifies the configured review role.'],
        ['What do the image checks show?', 'ProofGate flags possible image reuse or inconsistent capture times for human review. A person still needs to verify the work.'],
        ['Can I try the full workflow?', 'Yes. The guided demonstration shows how to report an issue, simulate a breach, dispute a resolution, and verify a later repair.']].map(([question, text]) => <details key={question}><summary>{question}</summary><p>{text}</p></details>)}
    </div></section></main><Footer/></>
}
const Chart = lazy(()=>import('./Chart'))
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
  <div className="panel filters"><label>Department<select value={department} onChange={event => setDepartment(event.target.value)}><option value="">All departments</option>{catalog?.departments.map(row => <option key={row.id} value={row.id}>{row.name}</option>)}</select></label><label>Category<select value={category} onChange={event => setCategory(event.target.value)}><option value="">All categories</option>{catalog?.categories.map(row => <option key={row.id} value={row.id}>{row.name}</option>)}</select></label><label>Locality<select value={ward} onChange={event => setWard(event.target.value)}><option value="">All published localities</option>{baseline?.wards.map(row => <option key={row.name}>{row.name}</option>)}</select></label><label>From<input type="date" value={after} onChange={event => setAfter(event.target.value)}/></label><label>Through<input type="date" value={before} onChange={event => setBefore(event.target.value)}/></label></div>
  <ErrorText message={error}/>{!data && !error && <Loading/>}{data && <>
    {data.includes_synthetic && <p className="notice"><CircleCheck size={18}/> Figures include clearly labelled synthetic demonstration complaints.</p>}
    <Metrics items={[{ label: 'Total grievances', value: data.total, icon:<ClipboardList size={18}/> }, { label: 'Open grievances', value: data.open, icon:<Activity size={18}/> }, { label: 'Citizen verified', value: data.verified, icon: <ShieldCheck size={18}/> }, {label:'Verified share of closures',icon:<CheckCheck size={18}/>,value:percent(data.closed_sample ? data.verified/data.closed_sample : null)}, { label: 'Supervisor closed', icon:<CircleCheck size={18}/>,value: data.supervisor_closed }, { label: 'Overdue', value: data.overdue, icon: <Clock3 size={18}/> }, { label: 'Escalated', value: data.escalated, icon: <GitBranch size={18}/> }, { label: 'Average closed resolution time', icon:<CalendarDays size={18}/>,value: data.average_resolution_hours == null ? '—' : `${data.average_resolution_hours}h` }]}/>
    <Satisfaction data={data.satisfaction} publicView/>
    <Suspense fallback={<Loading/>}><div className="chart-grid"><Chart title="Complaint categories" data={data.categories}/><Chart title="Locality volumes" data={data.wards}/><Chart title="Monthly reports" data={data.months}/></div></Suspense>
    <section className="panel block"><h2>Departmental performance</h2><p>Verification rate uses all published grievances in the department. SLA compliance uses closed complaints and open complaints whose due date has passed. Average resolution time uses {data.closed_sample} closed complaints. Groups below {data.minimum_group_size} are suppressed.</p><div className="table-scroll"><table><thead><tr><th>Department</th><th>Grievances</th><th>Verified rate</th><th>SLA compliance</th><th>SLA sample</th></tr></thead><tbody>{data.departments.map(row => <tr key={row.department}><td>{row.department}</td><td>{row.count}</td><td>{percent(row.verification_rate)}</td><td>{percent(row.sla_compliance)}</td><td>{row.sla_sample}</td></tr>)}</tbody></table></div>{!data.departments.length && <Empty>No departments meet the publication threshold.</Empty>}</section>
  </>}</main><Footer/></>
}
export function Demo() {
  const { data } = useData<{ demo: boolean }>('/health')
  return <><PublicNav/><main id="main" className="shell section walkthrough"><p className="eyebrow"><MapPin size={16}/> GUIDED DEMONSTRATION</p><h1>Follow one pothole report.</h1><p>Use a synthetic complaint to see how CivicTrace records missed deadlines and gives a citizen the final verification decision.</p>
  {data && !data.demo && <p className="notice">This instance is running without synthetic demonstration accounts.</p>}
  {data?.demo && <div className="action-buttons section-link"><a className="button secondary" href="/api/demo/illustrations/before" download>Download original illustration</a><a className="button secondary" href="/api/demo/illustrations/after" download>Download repair illustration</a></div>}
  <ol className="panel guide">{[
    'Sign in as the demo citizen. Report a deep pothole on Market Road, select Potholes and roads, and attach the unmodified original illustration downloaded above. Only the reserved demo citizen can use that exact road fixture. Review the Road Maintenance suggestion and any duplicate matches. Continue as a distinct complaint.',
    'Open the new complaint and note its reference and original deadline. Sign in as the Road Maintenance officer and transfer the complaint to Sanitation for inspection. The Sanitation officer can transfer it back with a reason.',
    'Sign in as the demo administrator. Open the complaint and select Simulate SLA breach. See the escalation event on the timeline.',
    'As the Road Maintenance officer, propose a resolution and reuse the original image. ProofGate flags exact reuse. Review the attempt as the citizen and reject it with a reason.',
    'As a supervisor, inspect the photographs and reopen the complaint with a reason. Return as the officer and propose a new resolution with a different image.',
    'Accept the new attempt as the citizen, then rate the service or skip feedback. Open the public dashboard to see the updated verification count, then review recurring delays in the supervisor workspace.',
  ].map(step => <li key={step}>{step}</li>)}</ol><Link className="button primary" to="/login">Open sign in <ArrowRight size={18}/></Link></main><Footer/></>
}
