import { Notifications, EmailPreferences } from './Inbox'
import { useContext, useEffect, useState, type FormEvent } from 'react'
import { Activity, ArrowRight, Bell, ChartNoAxesCombined, ClipboardList, Clock3, FilePlus2, LayoutDashboard, LogOut, Menu, Search, Settings, ShieldCheck, Users, X } from 'lucide-react'
import { Link, Navigate, NavLink, Outlet, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { api, date, percent, states, type Alert, type Catalog, type Complaint, type Dashboard, type Department, type Event, type Notice, type User } from './api'
import { Satisfaction } from "./Feedback"
import { AppContext, Badge, Clock, Brand, ComplaintTable, Empty, ErrorText, Loading, Metrics, PmcHelpline, Theme, useData, useText } from './ui'

type Notices = { unread: number; items: Notice[] }
const roleName = { citizen: 'Citizen Workspace', officer: 'Department Operations', supervisor: 'Supervisor Review', admin: 'Administration' }
function Profile({ user }: { user: User }) {
  const t = useText()
  const roles = { citizen: 'Citizen', officer: 'Officer', supervisor: 'Supervisor', admin: 'Administrator' }
  const initials = user.name.trim().split(/\s+/).slice(0, 2).map(word => word[0]).join('')
  const { data } = useData<Catalog>(user.department_id == null ? null : '/catalog')
  const department = data?.departments.find(item => item.id === user.department_id)
  return <>
    <button type="button" className="avatar" popoverTarget="profile" aria-label={t('My profile')} title={t('My profile')}>{initials}</button>
    <section popover="auto" id="profile" className="profile-card" aria-labelledby="profile-title">
      <div className="profile-title">
        <h2 id="profile-title">{t('My profile')}</h2>
        <button type="button" className="icon-button" popoverTarget="profile" popoverTargetAction="hide" aria-label={t('Close')}><X size={17}/></button>
      </div>
      <dl>
        <dt>{t('Full name')}</dt><dd dir="auto">{user.name}</dd>
        <dt>{t('Registered email')}</dt><dd>{user.email}</dd>
        <dt>{t('Role')}</dt><dd>{t(roles[user.role])}</dd>
        {department && <><dt>{t('Department')}</dt><dd>{t(department.name)}</dd></>}
      </dl>
      <Link to="/workspace/settings"><Settings size={16}/>{t('Settings')}</Link>
      <PmcHelpline/>
    </section>
  </>
}

export function Workspace() {
  const { user, setUser } = useContext(AppContext)
  const location = useLocation()
  const navigate = useNavigate()
  const t = useText()
  const [open, setOpen] = useState(false)
  useEffect(()=>{
    const close=(e:KeyboardEvent)=>{if(e.key==='Escape')setOpen(false)}
    window.addEventListener('keydown',close)
    return ()=>window.removeEventListener('keydown',close)
  },[])
  useEffect(()=>setOpen(false),[location.key])
  if (!user) return <Navigate to="/login" state={{ from: location.pathname + location.search }} replace/>
  const menu = [
    { label: 'Overview', to: '/workspace', icon: LayoutDashboard },
    ...(user.role === 'citizen' ? [
      { label: 'Report an Issue', to: '/workspace/report', icon: FilePlus2 },
      { label: 'My Complaints', to: '/workspace/complaints', icon: ClipboardList },
      { label: 'Track Complaint', to: '/workspace/track', icon: Search },
      { label: 'Pending Verifications', to: '/workspace/complaints?state=Awaiting+Citizen+Verification', icon: ShieldCheck },
    ] : [{ label: 'Complaint queue', to: '/workspace/complaints', icon: ClipboardList }]),
    ...(user.role === 'supervisor' ? [
      { label: 'Escalations', to: '/workspace/complaints?queue=escalated', icon: Clock3 },
      { label: 'Disputed resolutions', to: '/workspace/complaints?state=Disputed', icon: ShieldCheck },
      { label: 'CivicLens', to: '/workspace/lens', icon: ChartNoAxesCombined },
    ] : []),
    ...(user.role === 'admin' ? [{ label:'CivicLens', to:'/workspace/lens', icon:ChartNoAxesCombined }, { label: 'Manage platform', to: '/workspace/admin', icon: Users }] : []),
    { label: 'Notifications', to: '/workspace/notifications', icon: Bell },
    { label: 'Public Dashboard', to: '/transparency', icon: Activity },
    { label: 'Settings', to: '/workspace/settings', icon: Settings },
  ]
  return <div className="app-layout"><aside className={open ? 'sidebar open' : 'sidebar'}><Brand/><p className="side-label">{roleName[user.role]}</p><nav aria-label="Workspace navigation">{menu.map(({ label, to, icon: Icon }) => {
    const [path, search] = to.split('?')
    const active = location.pathname === path && (location.search ? '?' + search === location.search : !search)
    return <NavLink key={label} to={to} end className={() => active ? 'selected' : ''} aria-current={active ? 'page' : false}><Icon size={18}/>{t(label)}</NavLink>
  })}</nav><button className="side-signout" type="button" onClick={() => { sessionStorage.removeItem('ct-token'); setUser(null); navigate('/login') }}><LogOut size={18}/>{t('Sign out')}</button></aside>
  {open && <button className="side-shade" aria-label="Close menu" onClick={()=>setOpen(false)}/>}<div className="workspace"><header className="workspace-header"><div><button type="button" className="icon-button menu-button" aria-label="Toggle workspace menu" aria-expanded={open} onClick={() => setOpen(!open)}><Menu size={20}/></button><span>{roleName[user.role]}</span></div><div><Theme/><Notifications preview/><Profile key={location.key} user={user}/></div></header><main id="main" className="work-content"><Outlet/></main></div></div>
}
function Alerts({ items }: { items: Alert[] }) {
  return items.length ? <div className="alert-grid">{items.map(item => <article className="panel block" key={item.title}><p className="eyebrow"><Activity size={16}/> FOR HUMAN REVIEW</p><h3>{item.title}</h3><p><strong>{item.unit === 'ratio' ? percent(item.value) : `${item.value} ${item.unit}`}</strong> observed · {item.unit === 'ratio' ? percent(item.threshold) : item.threshold} threshold · {item.sample} complaints considered</p><p>{item.action}</p></article>)}</div> : <Empty>No rules reached their sample and alert thresholds.</Empty>
}
export function Overview({ lens = false }: { lens?: boolean }) {
  const { user } = useContext(AppContext)
  const t = useText()
  const { data, error } = useData<Dashboard>('/dashboard')
  if (lens && user?.role !== 'supervisor' && user?.role !== 'admin') return <Navigate to="/workspace" replace/>
  return <><div className="work-heading"><div><p className="eyebrow">{lens ? 'CIVICLENS' : 'ACCOUNTABILITY WORKSPACE'}</p><h1>{lens ? 'Patterns for supervisory review' : `Welcome, ${user?.name.split(' ')[0] || 'there'}.`}</h1><p>{lens ? 'Review threshold-based indicators and inspect the underlying complaint queue.' : 'Follow complaints, upcoming deadlines and verification decisions.'}</p></div>{user?.role === 'citizen' && <Link to="/workspace/report" className="button primary"><FilePlus2 size={19}/>Report an Issue</Link>}</div>
    <ErrorText message={error}/>{!data && !error && <Loading/>}
    {data && (lens ? <><Satisfaction data={data.satisfaction}/><Alerts items={data.alerts}/><Link className="button secondary section-link" to="/transparency">Compare departmental performance<ArrowRight size={16}/></Link></> : <>
      <Metrics items={[{ label: 'Total complaints', value: data.total, icon: <ClipboardList size={19}/> }, { label: 'In progress', value: data.states['In Progress'] || 0, icon: <Activity size={19}/> }, { label: 'Awaiting verification', value: data.states['Awaiting Citizen Verification'] || 0, icon: <ShieldCheck size={19}/> }, { label: 'Citizen verified', value: data.states['Citizen Verified'] || 0, icon: <ShieldCheck size={19}/> }, { label: 'Overdue', value: data.overdue, icon: <Clock3 size={19}/> }, ...(user?.role !== 'citizen' ? [{ label: 'Escalated', value: data.escalated }, { label: 'Disputed', value: data.states['Disputed'] || 0 }, { label: 'Average resolution time', value: data.average_resolution_hours == null ? '—' : `${data.average_resolution_hours}h` }, { label: 'Verified share of closures', value: percent(data.verified_rate) }] : [])]}/>
      <div className="priority-header"><h2>{user?.role==='citizen' ? t('Active complaints') : user?.role==='officer' ? 'My assignments · '+data.workload : 'Priority decisions'}</h2>
        <Link to="/workspace/complaints">{t('Search and filter')} →</Link></div>
      {data.priority_cases.length ? <div className="case-grid">{data.priority_cases.map(r=><Link key={r.id} className="case-tile" to={'/workspace/complaints/'+r.id}>
        <small>{r.reference} · {r.ward}</small><h3>{r.title}</h3><Badge state={r.state}/><Clock row={r}/>
      </Link>)}</div> : <Empty>{t('No active complaints.')}</Empty>}
      {user?.role==='officer' && <div className="action-buttons">
        <Link className="button secondary" to="/workspace/complaints?queue=overdue">Overdue · {data.overdue}</Link>
        <Link className="button secondary" to="/workspace/complaints?state=Reopened">Reopened · {data.states.Reopened||0}</Link>
        <Link className="button secondary" to="/workspace/complaints?priority=Urgent">Urgent cases</Link></div>}
      {user?.role==='citizen' ? <div className="dashboard-grid">{[data.awaiting_feedback,data.reviewed].map((rows,i)=>
        <section className="panel block" key={i}><h2>{t(i?'Submitted reviews':'Feedback pending')}</h2>
          {rows.length ? <ul className="simple-list">{rows.map(r=><li key={r.id}><Link to={'/workspace/complaints/'+r.id}>{r.title}<small>{'rating' in r ? '★ '+r.rating+'/5' : t('Rate the service')}</small></Link></li>)}</ul>:<Empty>{t(i?'No reviews yet.':'No pending feedback.')}</Empty>}
        </section>)}</div> : <Satisfaction data={data.satisfaction}/>}
      <section className="panel block"><div className="panel-title"><h2>Recent complaints</h2><Link to="/workspace/complaints">View all <ArrowRight size={16}/></Link></div><ComplaintTable rows={data.recent}/></section>
      <div className="dashboard-grid"><section className="panel block"><h2>Status distribution</h2>{Object.keys(data.states).length > 0 ? <ul className="distribution">{Object.entries(data.states).map(([name, count]) => <li key={name}><div><span>{name}</span><b>{count}</b></div><i><b style={{ width: `${count / data.total * 100}%` }}/></i></li>)}</ul> : <Empty>Statuses appear after the first complaint.</Empty>}</section>
      <section className="panel block"><h2>Upcoming deadlines</h2>{data.upcoming.length ? <ul className="simple-list">{data.upcoming.map(row => <li key={row.id}><Link to={`/workspace/complaints/${row.id}`}>{row.title}<small>{date(row.deadline)}</small></Link></li>)}</ul> : <Empty>No deadlines are currently scheduled.</Empty>}</section></div>
      <section className="panel block"><h2>Pending verification requests</h2><ComplaintTable rows={data.pending}/></section>
      <div className="dashboard-grid"><section className="panel block"><h2>{t('Recent activity')}</h2>
      {data.activity.length ? <ol className="timeline">{data.activity.map((event,index)=><li key={index}><span className="timeline-dot"/>
        <Link to={'/workspace/complaints/'+event.complaint_id}>#{event.complaint_id} · {t(event.state)}</Link>
        <small>{date(event.timestamp)} · {t(event.action.replaceAll('_',' '))}</small></li>)}</ol> : <Empty>{t('No recent activity.')}</Empty>}
      </section><RecentNotices/></div>
      {user?.role === 'supervisor' && <><section className="stack"><div className="panel-title"><h2>CivicLens alerts</h2><Link to="/workspace/lens">View rules and results <ArrowRight size={16}/></Link></div><Alerts items={data.alerts.slice(0, 3)}/></section><SupervisorReview/></>}
    </>)}</>
}
function SupervisorReview() {
  const { data, error } = useData<{ flagged: Complaint[]; reopened: Complaint[]; workload: { name: string; department: string; active: number }[]; decisions: Event[] }>('/supervisor/review')
  if (error) return <ErrorText message={error}/>
  if (!data) return <Loading/>
  return <>
    <IntakeQueue/><section className="panel block"><h2>Resolution evidence for review</h2><ComplaintTable rows={data.flagged}/></section>
    <section className="panel block"><h2>Reopened complaints</h2><ComplaintTable rows={data.reopened}/></section>
    <div className="dashboard-grid"><section className="panel block"><h2>Officer workload</h2><div className="table-scroll"><table><thead><tr><th>Officer</th><th>Department</th><th>Open assignments</th></tr></thead><tbody>{data.workload.map(row => <tr key={row.name + row.department}><td>{row.name}</td><td>{row.department}</td><td>{row.active}</td></tr>)}</tbody></table></div></section><section className="panel block"><h2>Supervisory decisions</h2>{data.decisions.length ? <ul className="simple-list">{data.decisions.map(row => <li key={row.id}><Link to={`/workspace/complaints/${row.complaint_id}`}>Complaint #{row.complaint_id} · {row.action}</Link><p>{row.reason}</p><small>{date(row.timestamp)}</small></li>)}</ul> : <Empty>No supervisory decisions have been recorded.</Empty>}</section></div>
  </>
}
function RecentNotices() {
  const { data } = useData<Notices>('/notifications')
  return <section className="panel block"><div className="panel-title"><h2>Recent notifications</h2><Link to="/workspace/notifications">Open notification centre<ArrowRight size={16}/></Link></div>{data?.items.length ? <ul className="simple-list">{data.items.slice(0, 4).map(item => <li key={item.id}>{item.message}<small>{date(item.created_at)}</small></li>)}</ul> : <Empty>No recent notifications.</Empty>}</section>
}
export function Complaints({ tracking = false }: { tracking?: boolean }) {
  const { user } = useContext(AppContext)
  const { data: catalog } = useData<Catalog>('/catalog')
  const [params, setParams] = useSearchParams()
  const [search, setSearch] = useState(params.get('q') || '')
  const { data, error } = useData<{ items: Complaint[]; total: number; page: number; page_size: number }>('/complaints?' + params)
  function set(key: string, value: string) {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    if (key !== 'page') next.delete('page')
    setParams(next)
  }
  return <><div className="work-heading"><div><p className="eyebrow">COMPLAINT RECORDS</p><h1>{tracking ? 'Track Complaint' : user?.role === 'citizen' ? 'My Complaints' : 'Complaint queue'}</h1><p>{tracking ? 'Search your complaints by reference or issue.' : 'Review assignments, ownership and progress.'}</p></div></div>
    <section className="panel block"><form className="queue-search" onSubmit={event => { event.preventDefault(); set('q', search) }}><label>Search complaints<input type="search" value={search} onChange={event => setSearch(event.target.value)} placeholder="Reference or issue title"/></label><button className="button primary" type="submit"><Search size={17}/>Search</button></form>
    {!tracking && <div className="filters"><label>Status<select value={params.get('state') || ''} onChange={event => set('state', event.target.value)}><option value="">All statuses</option>{states.map(state => <option key={state}>{state}</option>)}</select></label>
    <label>Category<select value={params.get('category_id') || ''} onChange={event => set('category_id', event.target.value)}><option value="">All categories</option>{catalog?.categories.map(item => <option value={item.id} key={item.id}>{item.name}</option>)}</select></label>
    <label>Priority<select value={params.get('priority') || ''} onChange={event => set('priority', event.target.value)}><option value="">All priorities</option><option>Routine</option><option>Urgent</option></select></label>
    <label>Queue<select value={params.get('queue') || ''} onChange={event => set('queue', event.target.value)}><option value="">All complaints</option><option value="escalated">Escalated</option><option value="overdue">Overdue</option></select></label>
    <label>Sort by<select value={params.get('sort') || 'recent'} onChange={event => set('sort', event.target.value)}><option value="recent">Most recent</option><option value="deadline">Earliest deadline</option></select></label>
    <label>Ward<input key={params.get('ward') || 'all-wards'} defaultValue={params.get('ward') || ''} onBlur={event => { if (event.target.value !== (params.get('ward') || '')) set('ward', event.target.value) }}/></label>
    <label>Filed after<input type="date" value={params.get('after') ? new Date(Number(params.get('after')) * 1000).toISOString().slice(0, 10) : ''} onChange={event => set('after', event.target.value ? String(Date.parse(event.target.value) / 1000) : '')}/></label>
    <label>Filed through<input type="date" value={params.get('before') ? new Date((Number(params.get('before')) - 86400) * 1000).toISOString().slice(0, 10) : ''} onChange={event => set('before', event.target.value ? String(Date.parse(event.target.value) / 1000 + 86400) : '')}/></label></div>}
    <ErrorText message={error}/>{!data && !error && <Loading/>}{data && <><ComplaintTable rows={data.items}/><div className="pagination"><span>{data.total} complaints · page {data.page}</span><button className="button secondary compact" type="button" disabled={data.page === 1} onClick={() => set('page', String(data.page - 1))}>Previous</button><button className="button secondary compact" type="button" disabled={data.page * data.page_size >= data.total} onClick={() => set('page', String(data.page + 1))}>Next</button></div></>}</section></>
}
export function Preferences() {
  const { user, language, changeLanguage } = useContext(AppContext)
  const t=useText()
  return <><div className="work-heading"><div><p className="eyebrow">ACCOUNT PREFERENCES</p><h1>{t('Settings')}</h1></div></div><section className="panel block form-grid"><h2>{user?.name}</h2><p>{user?.email}</p><label>Interface language<select value={language} onChange={event => changeLanguage(event.target.value)}><option value="en">English</option><option value="hi">हिन्दी</option><option value="mr">मराठी</option></select></label><p>Language preferences apply to the interface. Complaint text stays in the language in which it was submitted.</p></section><EmailPreferences/></>
}
type AdminPayload = { users: User[]; history:(Event & {target_id:number})[]; audit: Event[]; demo: boolean }
const blankDepartment = { id: 0, name: '', sla_hours: 72, verification_hours: 72, escalation_role: 'supervisor' }
export function Admin() {
  const { user, toast } = useContext(AppContext)
  const [revision, setRevision] = useState(0)
  const { data, error } = useData<AdminPayload>(user?.role === 'admin' ? '/admin' : null, revision)
  const { data: catalog } = useData<Catalog>('/catalog', revision)
  const { data: health } = useData<{ status: string }>('/health', revision)
  const [failure, setFailure] = useState('')
  const [department, setDepartment] = useState(blankDepartment)
  const [category, setCategory] = useState({ id: 0, name: '', department_id: 0 })
  const [account, setAccount] = useState<{ id: number; role: string; department_id: number | null }>({ id: 0, role: 'citizen', department_id: null })

  if (user?.role !== 'admin') return <Navigate to="/workspace" replace/>
  async function save(url: string, body: object, method = 'PUT') {
    setFailure('')
    try { await api(url, { method, body: JSON.stringify(body) }); setRevision(value => value + 1); toast('Change recorded.') }
    catch (err) { setFailure((err as Error).message) }
  }
  function onSave(event: FormEvent, path: string, payload: object, method?: string) { event.preventDefault(); void save(path, payload, method) }
  return <><div className="work-heading"><div><p className="eyebrow">SYSTEM ADMINISTRATION</p><h1>Manage platform</h1><p>Database health · {health?.status || 'Checking'}</p></div></div><ErrorText message={error || failure}/>
  <div className="dashboard-grid"><form className="panel block form-grid" onSubmit={event => onSave(event, `/admin/departments/${department.id}`, department)}><h2>Departments and SLA policy</h2><label>Department<select value={department.id} onChange={event => setDepartment(catalog?.departments.find(item => item.id === +event.target.value) || blankDepartment)}><option value="0">New department</option>{catalog?.departments.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label><label>Department name<input required value={department.name} onChange={event => setDepartment({ ...department, name: event.target.value })}/></label>
  {(['sla_hours', 'verification_hours'] as const).map((key) => <label key={key}>{key === 'sla_hours' ? 'Resolution SLA hours' : 'Verification window hours'}<input type="number" required min={key === 'sla_hours' ? 1 : 24} max={8760} value={department[key]} onChange={event => setDepartment({ ...department, [key]: +event.target.value } as Department)}/></label>)}
  <label>Escalation recipient<select value={department.escalation_role} onChange={event => setDepartment({ ...department, escalation_role: event.target.value })}><option value="supervisor">Supervisors</option><option value="admin">Administrators</option></select></label><button className="button primary" type="submit">Save department</button></form>
  <form className="panel block form-grid" onSubmit={event => onSave(event, `/admin/categories/${category.id}`, category)}><h2>Complaint categories</h2><label>Category<select value={category.id} onChange={event => setCategory(catalog?.categories.find(item => item.id === +event.target.value) || { id: 0, name: '', department_id: 0 })}><option value="0">New category</option>{catalog?.categories.map(item => <option value={item.id} key={item.id}>{item.name}</option>)}</select></label><label>Category name<input value={category.name} required onChange={event => setCategory({ ...category, name: event.target.value })}/></label><label>Default department<select value={category.department_id || ''} required onChange={event => setCategory({ ...category, department_id: +event.target.value })}><option value="">Choose department</option>{catalog?.departments.map(item => <option value={item.id} key={item.id}>{item.name}</option>)}</select></label><button className="button primary" type="submit">Save category</button></form>
  <form className="panel block form-grid" onSubmit={event => onSave(event, `/admin/users/${account.id}`, account, 'PATCH')}><h2>Users and roles</h2><label>User<select value={account.id || ''} required onChange={event => { const target = data?.users.find(item => item.id === +event.target.value); if (target) setAccount(target) }}><option value="">Choose account</option>{data?.users.filter(item => item.id !== user.id).map(item => <option value={item.id} key={item.id}>{item.email}</option>)}</select></label><label>Role<select value={account.role} onChange={event => setAccount({ ...account, role: event.target.value })}>{['citizen','officer','supervisor','admin'].map(role => <option key={role}>{role}</option>)}</select></label>{account.role === 'officer' && <label>Department<select value={account.department_id || ''} required onChange={event => setAccount({ ...account, department_id: +event.target.value })}><option value="">Choose department</option>{catalog?.departments.map(item => <option value={item.id} key={item.id}>{item.name}</option>)}</select></label>}<button className="button primary" type="submit">Save role</button></form>
  {data?.demo && <section className="panel block"><h2>Isolated demonstration</h2><p>Open an active demo complaint to simulate a deadline breach. Dataset replacement requires the offline inventory, explicit complaint IDs and a verified backup.</p><Link to="/demo">Guided demo →</Link></section>}</div>
  <section className="panel block"><h2>Administrative activity</h2>{data?.history.length ? <ul className="simple-list">{data.history.map(item=><li key={item.id}>{item.action} · #{item.target_id} · Admin #{item.actor_id}<small>{date(item.timestamp)}</small></li>)}</ul> : <Empty>No configuration changes recorded yet.</Empty>}</section>
  <section className="panel block"><h2>Recent complaint audit events</h2><div className="table-scroll"><table><thead><tr><th>Complaint</th><th>Action</th><th>Actor role</th><th>Timestamp</th></tr></thead><tbody>{data?.audit.map(item => <tr key={item.id}><td><Link to={`/workspace/complaints/${item.complaint_id}`}>#{item.complaint_id}</Link></td><td>{item.action.replaceAll('_',' ')}</td><td>{item.actor_role}</td><td>{date(item.timestamp)}</td></tr>)}</tbody></table></div></section></>
}

type Intake = {id:number;edit_id:number|null;payload:{title:string;description:string;address:string;ward:string;review_reason:string};flags:string[];category:string;photo:boolean}
function IntakeQueue(){
  const t=useText()
  const [revision,refresh]=useState(0)
  const {data,error}=useData<Intake[]>('/proof-reviews',revision)
  if(error)return <ErrorText message={error}/>
  if(!data?.length)return null
  return <section className="panel block stack"><h2>{t('Manual review')}</h2>
    {data.map(item=><IntakeItem key={item.id} item={item} done={()=>refresh(x=>x+1)}/>)}</section>
}
function IntakeItem({item,done}:{item:Intake;done:()=>void}){
  const t=useText(), [note,write]=useState(''),[error,fail]=useState(''),[url,show]=useState(''),[busy,working]=useState(false)
  const base='/proof-reviews/'+item.id
  useEffect(()=>{
    if(!item.photo)return
    let active=true,src=''
    fetch('/api'+base+'/photo',{headers:{Authorization:'Bearer '+sessionStorage.getItem('ct-token')}})
      .then(r=>{if(!r.ok)throw Error();return r.blob()})
      .then(blob=>{if(active){src=URL.createObjectURL(blob);show(src)}})
      .catch(()=>{if(active)fail('Evidence could not be loaded.')})
    return ()=>{active=false;URL.revokeObjectURL(src)}
  },[base,item.photo])
  async function decide(approve:boolean){
    working(true)
    try{await api(base,{method:'POST',body:JSON.stringify({note,approve})}); done()}
    catch(e){fail((e as Error).message)}finally{working(false)}
  }
  const p=item.payload
  return <article className="form-grid"><strong>{p.title} · {t(item.category)}</strong>
    {item.edit_id&&<Link to={'/workspace/complaints/'+item.edit_id}>{t('Review Complaint Details')}</Link>}
    <p>{p.description}</p><p>{p.address} · {p.ward}</p>
    {url&&<img className="review-photo" src={url} alt={t('Review Complaint Details')}/>}
    <div className="proof-text review">{item.flags.map(x=><p key={x}>{t(x)}</p>)}<p>{p.review_reason}</p></div>
    <label>{t('Decision reason')}<textarea value={note} onChange={e=>write(e.target.value)} maxLength={500}/></label>
    <ErrorText message={t(error)}/>
    <div className="action-buttons">{[true,false].map(approve=><button key={String(approve)} className={'button '+(approve?'primary':'secondary')}
      onClick={()=>decide(approve)} disabled={busy||note.trim().length<4||(approve&&item.photo&&!url)}>{t(approve?'Approve request':'Decline request')}</button>)}</div>
  </article>
}
