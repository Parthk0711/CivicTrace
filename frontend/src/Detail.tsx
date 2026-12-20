import { useContext, useEffect, useState, type FormEvent } from 'react'
import { ArrowLeft, Camera, CircleAlert, Clock3, GitBranch, ShieldCheck } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { api, date, multipart, type Catalog, type Detail as ComplaintDetail, type Evidence, type Event, type User } from './api'
import { Photos } from './Report'
import { AppContext, Badge, Clock, Empty, ErrorText, Loading, useData, useText } from './ui'

const labels: Record<string, string> = { start: 'Accept assignment', note: 'Add action note', clarification: 'Request clarification', transfer: 'Transfer department', resolution: 'Propose a resolution', recategorize: 'Correct category', accept: 'Accept Resolution', reject: 'Reject Resolution', supplement: 'Add supporting evidence', reopen: 'Reopen complaint', close: 'Record supervisory closure', reassign: 'Reassign officer', deadline: 'Adjust SLA deadline' }
const timelineLabels: Record<string, string> = { submitted: 'Complaint submitted', assigned: 'Department assigned', escalated: 'SLA breach escalated', transfer: 'Department transferred', resolution: 'Resolution proposed', reject: 'Citizen rejected resolution', accept: 'Citizen verified resolution', reopen: 'Supervisor reopened complaint', demo_time_advanced: 'Synthetic time advanced' }
function PhotoCard({ item }: { item: Evidence }) {
  const [url, setUrl] = useState('')
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    let source = ''
    fetch(`/api/evidence/${item.id}`, { headers: { Authorization: `Bearer ${sessionStorage.getItem('ct-token')}` }, signal: controller.signal })
      .then(response => {
        if (!response.ok) throw new Error('Evidence could not be loaded.')
        return response.blob()
      }).then(blob => {
        if (!controller.signal.aborted) { source = URL.createObjectURL(blob); setUrl(source) }
      }).catch(err => { if (!controller.signal.aborted) setError(err.message) })
    return () => { controller.abort(); if (source) URL.revokeObjectURL(source) }
  }, [item.id])
  return <figure className="photo-card">{url ? <a href={url} target="_blank" rel="noreferrer"><img src={url} alt={item.kind === 'after' ? 'Proposed resolution evidence' : 'Grievance evidence'}/></a> : error ? <ErrorText message={error}/> : <Loading/>}
    <figcaption>{item.kind === 'after' ? 'Resolution photograph' : item.kind === 'dispute' ? 'Dispute photograph' : 'Before photograph'}</figcaption>
    <details><summary>ProofGate screening {item.checks.warnings.length ? `· ${item.checks.warnings.length} warnings` : ''}</summary><ul>{item.checks.passed.map(check => <li key={check}>{check}</li>)}</ul>{item.checks.warnings.length > 0 && <ul className="warning-text">{item.checks.warnings.map(warning => <li key={warning}>{warning}</li>)}</ul>}<p>{item.checks.timestamp_available ? 'Capture timestamp present.' : 'No reliable capture timestamp was available.'} {item.checks.recommendation}</p></details></figure>
}
function ActionPanel({ row, user, catalog, refresh }: { row: ComplaintDetail; user: User; catalog: Catalog | null; refresh: () => void }) {
  const t = useText()
  const { toast } = useContext(AppContext)
  const [action, setAction] = useState('')
  const [reason, setReason] = useState('')
  const [work, setWork] = useState('')
  const [target, setTarget] = useState('')
  const [files, setFiles] = useState<File[]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const closed = ['Citizen Verified', 'Supervisor Closed'].includes(row.state)
  const pending = row.state === 'Awaiting Citizen Verification'
  const disputed = row.state === 'Disputed'
  let actions: string[] = []
  if (!closed && user.role === 'citizen') actions = pending ? ['accept', 'reject', 'supplement'] : ['supplement']
  if (user.role === 'officer' && ['Assigned', 'In Progress', 'Reopened'].includes(row.state) && (row.officer_id === null || row.officer_id === user.id)) {
    actions = [...(row.state !== 'In Progress' ? ['start'] : []), 'note', 'clarification', 'transfer', 'recategorize', 'resolution']
  }
  if (!closed && user.role === 'supervisor') actions = [...(pending || disputed ? ['reopen', 'close'] : []), 'reassign', 'deadline']
  const selected = actions.includes(action) ? action : ''
  function choose(value: string) { setAction(value); setReason(''); setWork(''); setFiles([]); setTarget(''); setError('') }
  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    const payload = { action: selected, reason, work, department_id: selected === 'transfer' ? Number(target) : null,
      officer_id: selected === 'reassign' ? Number(target) : null, category_id: selected === 'recategorize' ? Number(target) : null,
      deadline: selected === 'deadline' ? Math.floor(new Date(target).getTime() / 1000) : null }
    try {
      await api(`/complaints/${row.id}/actions`, { method: 'POST', body: multipart(payload, files) })
      toast(`${t(labels[selected])} recorded.`)
      if (selected === 'transfer') window.location.assign('/workspace/complaints')
      else { choose(''); refresh() }
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }
  if (!actions.length) return null
  return <section className="panel block action-panel"><h2>{pending && user.role === 'citizen' ? 'Review the proposed resolution' : 'Complaint actions'}</h2>
    {pending && user.role === 'citizen' ? <div className="action-buttons">{actions.map(key => <button type="button" key={key} className={`button ${key === 'accept' ? 'primary' : key === 'reject' ? 'danger' : 'secondary'}`} aria-pressed={selected === key} onClick={() => choose(key)}>{t(labels[key])}</button>)}</div> : <label>Action<select value={selected} onChange={event => choose(event.target.value)}><option value="">Choose an action</option>{actions.map(key => <option key={key} value={key}>{t(labels[key])}</option>)}</select></label>}
    {selected && <form className="form-grid" onSubmit={submit}><ErrorText message={error}/>
      {selected === 'accept' && <p>Confirm that the original issue has been addressed. This records your verification on the timeline.</p>}
      {selected === 'resolution' && <label>Action taken<input required maxLength={200} value={work} onChange={event => setWork(event.target.value)}/></label>}
      {!['start', 'accept'].includes(selected) && <label>{selected === 'resolution' ? 'Resolution remarks' : 'Reason or details'}<textarea rows={3} required={selected !== 'supplement'} maxLength={3000} value={reason} onChange={event => setReason(event.target.value)}/></label>}
      {selected === 'transfer' && <label>Receiving department<select required value={target} onChange={event => setTarget(event.target.value)}><option value="">Choose department</option>{catalog?.departments.filter(item => item.id !== row.department_id).map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>}
      {selected === 'recategorize' && <label>Corrected category<select required value={target} onChange={event => setTarget(event.target.value)}><option value="">Choose category</option>{catalog?.categories.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>}
      {selected === 'reassign' && <label>Receiving officer<select required value={target} onChange={event => setTarget(event.target.value)}><option value="">Choose officer</option>{row.eligible_officers.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>}
      {selected === 'deadline' && <label>New deadline<input required type="datetime-local" value={target} onChange={event => setTarget(event.target.value)}/></label>}
      {['resolution', 'reject', 'supplement'].includes(selected) && <Photos files={files} onChange={setFiles}/>}
      <button className="button primary" type="submit" disabled={busy || (selected === 'resolution' && !files.length)}>{busy ? 'Saving…' : selected === 'accept' ? 'Confirm acceptance' : selected === 'reject' ? 'Confirm rejection' : 'Save action'}</button>
    </form>}</section>
}
function History({ events, catalog }: { events: Event[]; catalog: Catalog | null }) {
  return <ol className="timeline">{events.map(event => {
    const from = catalog?.departments.find(item => item.id === event.details.previous_department_id)
    const to = catalog?.departments.find(item => item.id === event.details.department_id)
    return <li key={event.id}><span className="timeline-dot"/><div><strong>{timelineLabels[event.action] || labels[event.action] || event.action.replaceAll('_', ' ')}</strong><small>{date(event.timestamp)} · {event.actor_role}{event.actor_id ? ` #${event.actor_id}` : ''}</small><p>{event.previous !== event.state && <>{event.previous} → {event.state}<br/></>}{from && to ? `${from.name} → ${to.name}` : to?.name}{typeof event.details.officer_id === 'number' && <> · Officer #{event.details.officer_id}</>}{event.reason && <><br/>{event.reason}</>}</p></div></li>
  })}</ol>
}
export function Detail() {
  const { id } = useParams()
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
    <div className="detail-grid"><div className="stack">
      <section className="panel block"><h2>Original complaint</h2><p className="preserve">{row.description}</p><dl className="review-list"><dt>Address</dt><dd>{row.address}</dd><dt>Priority</dt><dd>{row.priority}</dd><dt>Filed</dt><dd>{date(row.created_at)}</dd></dl></section>
      <section className="panel block"><h2><Camera size={19}/> Original and supplemental evidence</h2>{row.evidence.filter(item => !item.resolution_id).length ? <div className="photos">{row.evidence.filter(item => !item.resolution_id).map(item => <PhotoCard item={item} key={item.id}/>)}</div> : <Empty>No original photographs were attached.</Empty>}</section>
      {row.resolutions.map(attempt => <section className="panel block" key={attempt.id}><h2><ShieldCheck size={20}/> {attempt.action}</h2><p className="muted">Proposed {date(attempt.submitted_at)}</p><p className="preserve">{attempt.remarks}</p>
        {attempt.decision && <p className={attempt.decision === 'reject' ? 'error' : 'notice'}>{attempt.decision === 'reject' ? 'Rejected by citizen' : 'Accepted by citizen'}{attempt.reason ? ` · ${attempt.reason}` : ''}</p>}
        {row.evidence.some(item => item.resolution_id === attempt.id && item.checks.warnings.length) && <p className="notice"><CircleAlert size={18}/> ProofGate found image patterns for human review.</p>}
        <div className="photos">{row.evidence.filter(item => item.resolution_id === attempt.id).map(item => <PhotoCard item={item} key={item.id}/>)}</div></section>)}
      <ActionPanel row={row} user={user} catalog={catalog} refresh={refresh}/>
    </div><aside className="stack"><section className="panel block"><h2><Clock3 size={20}/> TraceClock</h2><strong><Clock row={row}/></strong><dl className="review-list"><dt>Department</dt><dd>{row.department}</dd><dt>Officer</dt><dd>{row.officer || 'Unassigned'}</dd><dt>Current SLA</dt><dd>{date(row.deadline)}</dd><dt>Original SLA</dt><dd>{date(row.original_deadline)}</dd></dl>{row.escalated_at && <p className="notice">Escalated {date(row.escalated_at)}</p>}
      {user.role === 'admin' && health?.demo && row.synthetic && !row.escalated_at && !['Citizen Verified','Supervisor Closed'].includes(row.state) && <button className="button secondary" type="button" disabled={busy} onClick={breach}>Simulate SLA breach</button>}</section><section className="panel block"><h2><GitBranch size={20}/> Action timeline</h2><History events={row.timeline} catalog={catalog}/></section></aside></div>
  </>}</>
}
