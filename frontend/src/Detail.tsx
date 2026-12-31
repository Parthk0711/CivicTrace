import { Comparison, Tracker, DownloadReport, usePicture } from './CaseTools'
import { useContext, useState, type FormEvent } from 'react'
import { ArrowLeft, Camera, CircleAlert, Clock3, GitBranch, ShieldCheck } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { api, date, multipart, type Catalog, type Detail as ComplaintDetail, type Evidence, type Event, type User } from './api'
import { Feedback } from './Feedback'
import { Photos, usePhotos } from './Photos'
import { AppContext, Badge, Clock, Empty, ErrorText, Loading, useData, useText } from './ui'

const labels: Record<string, string> = { withdraw:'Withdraw complaint', edit:'Edit complaint', approve_resolution:'Send for citizen verification', resolution_review:'Resolution review', intake_approved:'Review approved', start: 'Accept assignment', progress: 'Add Progress Update', note: 'Internal note', clarification: 'Request clarification', transfer: 'Transfer department', resolution: 'Propose a resolution', recategorize: 'Correct category', accept: 'Accept Resolution', reject: 'Reject Resolution', supplement: 'Add supporting evidence', reopen: 'Reopen complaint', close: 'Record supervisory closure', reassign: 'Reassign officer', deadline: 'Adjust SLA deadline' }
const timelineLabels: Record<string, string> = { feedback_submitted: 'Feedback submitted', feedback_edited: 'Feedback edited', progress:'Progress update', start:'Work started', submitted: 'Complaint submitted', assigned: 'Department assigned', escalated: 'SLA breach escalated', transfer: 'Department transferred', resolution: 'Resolution proposed', reject: 'Citizen rejected resolution', accept: 'Citizen verified resolution', reopen: 'Supervisor reopened complaint', demo_time_advanced: 'Synthetic time advanced' }
function PhotoCard({ item }: { item: Evidence }) {
  const t=useText()
  const {ref,url,error}=usePicture(item)
  return <figure ref={ref} className="photo-card">{url ? <a href={url} target="_blank" rel="noreferrer"><img src={url} alt={item.kind === 'after' ? 'Proposed resolution evidence' : 'Grievance evidence'}/></a> : error ? <ErrorText message={error}/> : <Loading/>}
    <figcaption>{item.kind === 'after' ? 'Resolution photograph' : item.kind === 'dispute' ? 'Dispute photograph' : 'Before photograph'}</figcaption>
    <details><summary>ProofGate screening {item.checks.warnings.length ? `· ${item.checks.warnings.length} warnings` : ''}</summary><ul>{item.checks.passed.map(check => <li key={check}>{t(check)}</li>)}</ul>{item.checks.warnings.length > 0 && <ul className="warning-text">{item.checks.warnings.map(warning => <li key={warning}>{t(warning)}</li>)}</ul>}<p>{item.checks.timestamp_available ? 'Capture timestamp present.' : 'No reliable capture timestamp was available.'} {item.checks.recommendation}</p></details></figure>
}
function ActionPanel({ row, user, catalog, refresh }: { row: ComplaintDetail; user: User; catalog: Catalog | null; refresh: (accepted:boolean) => void }) {
  const t = useText()
  const { toast } = useContext(AppContext)
  const [action, setAction] = useState('')
  const [reason, setReason] = useState('')
  const [work, setWork] = useState('')
  const [target, setTarget] = useState('')
  const checks = usePhotos(JSON.stringify({category_id:row.category_id,text:row.title+' '+row.description}),!!action,action==='reject',action==='resolution'?row.id:undefined)
  const [requestReview,ask]=useState(false)
  const original=row.evidence.find(e=>e.kind==='before'&&(!row.prediction?.current_photos||row.prediction.current_photos.includes(e.id)))
  const files=checks.files, setFiles=checks.change
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const closed = ['Citizen Verified', 'Supervisor Closed','Withdrawn'].includes(row.state)
  const pending = row.state === 'Awaiting Citizen Verification'
  const disputed = row.state === 'Disputed'
  let actions: string[] = []
  if (!closed && user.role === 'citizen') actions = pending ? ['accept', 'reject', 'supplement'] : ['supplement',...(['Assigned','In Progress','Reopened'].includes(row.state)?['withdraw']:[])]
  if (user.role === 'officer' && ['Assigned', 'In Progress', 'Reopened'].includes(row.state) && (row.officer_id === null || row.officer_id === user.id)) {
    actions = [...(row.officer_id===user.id?['progress']:[]), ...(row.state !== 'In Progress' ? ['start'] : []), 'note', 'clarification', 'transfer', 'recategorize', ...(row.officer_id===user.id?['resolution']:[])]
  }
  if (!closed && user.role === 'supervisor') actions = row.state==='Resolution review'?['approve_resolution','reopen']:[...(pending || disputed ? ['reopen', 'close'] : []), 'reassign', 'deadline']
  const selected = actions.includes(action) ? action : ''
  function choose(value: string) { ask(false); setAction(value); setReason(''); setWork(''); setFiles([]); setTarget(''); setError('') }
  async function submit(event: FormEvent) {
    event.preventDefault()
    if(busy)return
    setBusy(true)
    setError('')
    const payload = { action: selected, request_review:requestReview&&checks.review, reason, work, department_id: selected === 'transfer' ? Number(target) : null,
      officer_id: selected === 'reassign' ? Number(target) : null, category_id: selected === 'recategorize' ? Number(target) : null,
      deadline: selected === 'deadline' ? Math.floor(new Date(target).getTime() / 1000) : null }
    try {
      await api(`/complaints/${row.id}/actions`, { method: 'POST', body: multipart(payload, files) })
      window.dispatchEvent(new window.Event("civictrace-notifications"))
      toast(`${t(labels[selected])} recorded.`)
      if (selected === 'transfer') window.location.assign('/workspace/complaints')
      else { choose(''); refresh(selected==='accept') }
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }
  if (user.role === 'officer' && !closed && row.officer_id && row.officer_id !== user.id)
    return <div className="notice">You can view this department’s case. Only {row.officer} can update it. Ask a supervisor to reassign it to you if needed.</div>
  if (!actions.length) return null
  return <section className="panel block action-panel"><h2>{pending && user.role === 'citizen' ? 'Review the proposed resolution' : 'Complaint actions'}</h2>
    {actions.includes('withdraw')&&<Link to={'/workspace/report?edit='+row.id} className="button secondary compact">{t('Edit complaint')}</Link>}
    {actions.includes('progress')&&<button className="button secondary compact" onClick={()=>choose('progress')}>{t('Add Progress Update')}</button>}
    {pending && user.role === 'citizen' ? <div className="action-buttons">{actions.map(key => <button type="button" key={key} className={`button ${key === 'accept' ? 'primary' : key === 'reject' ? 'danger' : 'secondary'}`} aria-pressed={selected === key} onClick={() => choose(key)}>{t(labels[key])}</button>)}</div> : <label>Action<select value={selected} onChange={event => choose(event.target.value)}><option value="">Choose an action</option>{actions.map(key => <option key={key} value={key}>{t(labels[key])}</option>)}</select></label>}
    {selected && <form className="form-grid" onSubmit={submit}><ErrorText message={t(error)}/>
      {selected === 'accept' && <p>Confirm that the original issue has been addressed. This records your verification on the timeline.</p>}
      {selected === 'resolution' && <label>{t('Action taken')}<input required maxLength={200} value={work} onChange={event => setWork(event.target.value)}/></label>}
      {selected==='progress'&&<p>{t('This update is visible to the citizen.')}</p>}
      {selected==='note'&&<p>{t('Internal note')}</p>}
      {!['start', 'accept'].includes(selected) && <label>{t(selected === 'resolution' ? 'Resolution remarks' : 'Reason or details')}<textarea rows={3} required={selected !== 'supplement'} maxLength={3000} value={reason} onChange={event => setReason(event.target.value)}/></label>}
      {selected === 'transfer' && <label>Receiving department<select required value={target} onChange={event => setTarget(event.target.value)}><option value="">Choose department</option>{catalog?.departments.filter(item => item.id !== row.department_id).map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>}
      {selected === 'recategorize' && <label>Corrected category<select required value={target} onChange={event => setTarget(event.target.value)}><option value="">Choose category</option>{catalog?.categories.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>}
      {selected === 'reassign' && <label>Receiving officer<select required value={target} onChange={event => setTarget(event.target.value)}><option value="">Choose officer</option>{row.eligible_officers.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>}
      {selected === 'deadline' && <label>New deadline<input required type="datetime-local" value={target} onChange={event => setTarget(event.target.value)}/></label>}
      {['resolution','reject','supplement'].includes(selected)&&<div className={selected==='resolution'?'proof-comparison':''}>
        {selected==='resolution'&&<div><strong>{row.title}</strong><p>{row.description}</p><p>{row.address} · {row.ward}</p>
          {original?<PhotoCard item={original}/>:<p>{t('NO_ORIGINAL')}</p>}</div>}
        <div><Photos files={files} onChange={files=>{ask(false);setFiles(files)}} checks={checks}/>
        {selected==='resolution'&&checks.review&&<label className="proof-choice"><input type="checkbox" checked={requestReview} onChange={e=>ask(e.target.checked)}/>{t('Request supervisor review')}</label>}</div></div>}
      <button className="button primary" type="submit" disabled={busy || (selected==='resolution'?(checks.hardBlocked||(checks.review&&!requestReview)):checks.blocked) || (selected === 'resolution' && !files.length)}>{busy ? 'Saving…' : t(selected==='resolution'&&requestReview&&checks.review?'Request supervisor review':selected === 'accept' ? 'Confirm acceptance' : selected === 'reject' ? 'Confirm rejection' : 'Save action')}</button>
    </form>}</section>
}
function History({ events, catalog }: { events: Event[]; catalog: Catalog | null }) {
  const t = useText()
  return <ol className="timeline">{events.map(event => {
    const from = catalog?.departments.find(item => item.id === event.details.previous_department_id)
    const to = catalog?.departments.find(item => item.id === event.details.department_id)
    return <li key={event.id}><span className="timeline-dot"/><div><strong>{t(timelineLabels[event.action] || labels[event.action] || event.action.replaceAll('_', ' '))}</strong><small>{date(event.timestamp)} · {event.actor_role}{event.actor_id ? ` #${event.actor_id}` : ''}</small><p>{event.previous !== event.state && <>{event.previous} → {event.state}<br/></>}{from && to ? `${from.name} → ${to.name}` : to?.name}{typeof event.details.officer_id === 'number' && <> · Officer #{event.details.officer_id}</>}{event.reason && <><br/>{event.reason}</>}</p></div></li>
  })}</ol>
}
export function Detail() {
  const { id } = useParams()
  const [reviewing, setReviewing] = useState(false)
  const { user, toast } = useContext(AppContext)
  const [revision, setRevision] = useState(0)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const { data: row, error: loadError } = useData<ComplaintDetail>(`/complaints/${id}`, revision)
  const { data: catalog } = useData<Catalog>('/catalog')
  const { data: health } = useData<{ demo: boolean }>('/health')
  const refresh = () => setRevision(value => value + 1)
  async function breach() {
    if (busy) return
    setBusy(true)
    try { await api(`/demo/breach/${id}`, { method: 'POST' }); toast('Synthetic deadline simulation recorded.'); refresh() }
    catch (err) { setError((err as Error).message) } finally { setBusy(false) }
  }
  return <><Link className="back-link" to="/workspace/complaints"><ArrowLeft size={17}/> Complaints</Link><ErrorText message={error || loadError}/>{!row && !loadError && <Loading/>}{row && user && <>
    <div className="work-heading"><div><p className="eyebrow">{row.reference}{row.synthetic ? ' · SYNTHETIC DEMO' : ''}</p><h1>{row.title}</h1><p>{row.category} · {row.ward}</p></div><Badge state={row.state}/></div>
    <div className="action-buttons case-files"><DownloadReport row={row}/>{['Citizen Verified','Supervisor Closed'].includes(row.state)&&<DownloadReport row={row} final/>}</div>
    <Tracker row={row}/>
    <div className="case-strip">
      <div>Department<b>{row.department}</b></div><div>Assigned officer<b>{row.officer || 'Unassigned'}</b></div>
      <div>Submitted<b>{date(row.created_at)}</b></div>
      <div>{row.overdue ? 'Overdue since' : 'Original deadline'}<b>{date(row.overdue ? row.deadline : row.original_deadline)}</b></div>
    </div>
    <div className="detail-grid"><div className="stack">
      {row.state==='Citizen Verified' && user.role==='citizen' && <Feedback key={row.id} row={row} open={reviewing} setOpen={setReviewing} refresh={refresh}/>}
      <section className="panel block"><h2>Original complaint</h2><p className="preserve">{row.description}</p><dl className="review-list"><dt>Address</dt><dd>{row.address}</dd><dt>Priority</dt><dd>{row.priority}</dd><dt>Filed</dt><dd>{date(row.created_at)}</dd></dl></section>
      <section className="panel block"><h2><Camera size={19}/> Original and supplemental evidence</h2>{row.evidence.filter(item => !item.resolution_id).length ? <div className="photos">{row.evidence.filter(item => !item.resolution_id).map(item => <PhotoCard item={item} key={item.id}/>)}</div> : <Empty>No original photographs were attached.</Empty>}</section>
      <Comparison row={row}/>
      {row.resolutions.map(attempt => <section className="panel block" key={attempt.id}><h2><ShieldCheck size={20}/> {attempt.action}</h2><p className="muted">Proposed {date(attempt.submitted_at)}</p><p className="preserve">{attempt.remarks}</p>
        {attempt.decision && <p className={attempt.decision === 'reject' ? 'error' : 'notice'}>{attempt.decision==='returned'?'Returned by supervisor':attempt.decision === 'reject' ? 'Rejected by citizen' : 'Accepted by citizen'}{attempt.reason ? ` · ${attempt.reason}` : ''}</p>}
        {row.evidence.some(item => item.resolution_id === attempt.id && item.checks.warnings.length) && <p className="notice"><CircleAlert size={18}/> ProofGate found image patterns for human review.</p>}
        <div className="photos">{row.evidence.filter(item => item.resolution_id === attempt.id).map(item => <PhotoCard item={item} key={item.id}/>)}</div></section>)}
      <ActionPanel row={row} user={user} catalog={catalog} refresh={accepted=>{setReviewing(accepted); refresh()}}/>
    </div><aside className="stack"><section className="panel block"><h2><Clock3 size={20}/> TraceClock</h2><p>The service level agreement (SLA) sets the time allowed for a resolution.</p><strong><Clock row={row}/></strong><dl className="review-list"><dt>Department</dt><dd>{row.department}</dd><dt>Officer</dt><dd>{row.officer || 'Unassigned'}</dd><dt>Current SLA</dt><dd>{date(row.deadline)}</dd><dt>Original SLA</dt><dd>{date(row.original_deadline)}</dd></dl>{row.escalated_at && <p className="notice">Escalated {date(row.escalated_at)}</p>}
      {user.role === 'admin' && health?.demo && row.synthetic && !row.escalated_at && !['Citizen Verified','Supervisor Closed'].includes(row.state) && <button className="button secondary" type="button" disabled={busy} onClick={breach}>Simulate SLA breach</button>}</section><section className="panel block"><h2><GitBranch size={20}/> Action timeline</h2><History events={row.timeline} catalog={catalog}/></section></aside></div>
  </>}</>
}
