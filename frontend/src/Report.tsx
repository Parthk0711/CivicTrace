import { lazy, Suspense, useContext, useEffect, useState, type FormEvent } from 'react'
import { ArrowLeft, ArrowRight, Camera, Check, LocateFixed, Sparkles } from 'lucide-react'
import { Photos, usePhotos } from './Photos'
import { Challenge, useChallenge } from './Challenge'
import { useSearchParams, useNavigate } from 'react-router-dom'
import { api, date, multipart, type Catalog, type Complaint } from './api'
import { AppContext, ErrorText, Loading, useData, useText } from './ui'

const LocationMap = lazy(() => import('./LocationMap'))
const steps = ['Describe the issue', 'Provide location', 'Upload evidence', 'Review and submit']
type Suggestion = { category_id: number | null; confidence: number; category: string; department: string | null; deadline: number | null; needs_review: boolean; matches: { id: number; reference: string; similarity: number; reasons: string[] }[] }
const initial = { title: '', description: '', category_id: 0, priority: 'Routine', address: '', ward: '', latitude: null as number | null, longitude: null as number | null }

export function Report() {
  const t = useText()
  const { toast } = useContext(AppContext)
  const navigate = useNavigate()
  const { data: catalog, error: catalogError } = useData<Catalog>('/catalog')
  const [params] = useSearchParams()
  const [form, setForm] = useState({...initial, category_id: Number(params.get('category')) || 0})
  const challenge = useChallenge()
  const [step, setStep] = useState(0)
  const checks = usePhotos(JSON.stringify({category_id:form.category_id,text:form.title + ' ' + form.description}), step >= 2)
  const {files} = checks
  const [suggestion, setSuggestion] = useState<Suggestion | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [supported, setSupported] = useState<number[]>([])
  const payload = { text: `${form.title} ${form.description}`, category_id: form.category_id || null, ward: form.ward, latitude: form.latitude, longitude: form.longitude }
  const set = <K extends keyof typeof initial>(key: K, value: (typeof initial)[K]) => {
    if (['category_id','title','description'].includes(key)) setSuggestion(null)
    setForm(previous => ({ ...previous, [key]: value }))
  }
  function pick(latitude: number, longitude: number) { setForm(previous => ({ ...previous, latitude, longitude })) }
  async function suggest() {
    if (form.title.trim().length < 4 || form.description.trim().length < 10) {
      setError('Enter all required fields.')
      return
    }
    setBusy(true)
    setError('')
    try {
      const result = await api<Suggestion>('/suggest', { method: 'POST', body: JSON.stringify(payload) })
      if (!form.category_id && !result.needs_review && result.category_id) set('category_id', result.category_id)
      setSuggestion(result)
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }
  async function advance(event: FormEvent) {
    event.preventDefault()
    setError('')
    if (step === 0 && (!form.category_id || form.title.trim().length < 4 || form.description.trim().length < 10) ||
        step === 1 && (form.address.trim().length < 3 || form.ward.trim().length < 2)) {
      setError(t('Enter all required fields.'))
      return
    }
    if (busy || (step >= 2 && checks.blocked) || (step === 3 && !challenge.ready)) return
    if (step < 3) {
      setStep(step + 1)
      if (step === 2) await suggest()
      return
    }
    setBusy(true)
    try {
      const row = await api<Complaint>('/complaints', { method: 'POST', body: multipart({...form,turnstile_token:challenge.token}, files) })
      toast(row.reference + ' · ' + t('Submitted'))
      navigate(`/workspace/complaints/${row.id}`)
    } catch (err) {
      challenge.reset()
      const message = (err as Error).message
      setError(message)
      if (/^(REJECTED_|REQUIRES_REVIEW|VALIDATION_)/.test(message)) { setStep(2); checks.retry() }
    } finally { setBusy(false) }
  }
  async function support(id: number) {
    try {
      await api(`/complaints/${id}/support`, { method: 'POST', body: JSON.stringify(payload) })
      setSupported(items => [...items, id])
      toast('Support recorded. You can still submit a distinct complaint.')
    } catch (err) { setError((err as Error).message) }
  }
  const category = catalog?.categories.find(item => item.id === form.category_id)
  const department = catalog?.departments.find(item => item.id === category?.department_id)
  return <div className="narrow-work"><div className="work-heading"><div><p className="eyebrow">CITIZEN WORKSPACE</p><h1>{t('Report an Issue')}</h1></div></div><ol className="wizard-steps">{steps.map((label, index) => <li key={label} aria-current={step === index ? 'step' : undefined}><span>{index < step ? <Check size={15}/> : index + 1}</span>{t(label)}</li>)}</ol>
    <form className="panel block form-grid" onSubmit={advance}><h2>{t(steps[step])}</h2><ErrorText message={t(error || catalogError)}/>
    {step === 0 && <><label>{t('Title')}<input value={form.title} onChange={event => set('title', event.target.value)} required minLength={4} maxLength={160} placeholder="Deep pothole on Market Road"/></label>
      <label>{t('Description')}<textarea value={form.description} onChange={event => set('description', event.target.value)} required minLength={10} maxLength={5000} rows={5} placeholder="Describe the issue and who it affects."/></label>
      <button className="button secondary" type="button" disabled={busy} onClick={suggest}><Sparkles size={17}/> Suggest a category</button>
      {suggestion && <p className="notice">{suggestion.needs_review ? 'Confidence is below the routing threshold. Choose the category that best fits.' : `Suggested: ${suggestion.category} · ${Math.round(suggestion.confidence * 100)}% model confidence`}</p>}
      <div className="split-form"><label>{t('Category')}<select value={form.category_id || ''} onChange={event => set('category_id', +event.target.value)} required><option value="">{t('Choose a category')}</option>{catalog?.categories.map(item => <option value={item.id} key={item.id}>{t(item.name)}</option>)}</select></label><label>{t('Priority')}<select value={form.priority} onChange={event => set('priority', event.target.value)}><option>Routine</option><option>Urgent</option></select></label></div></>}
    {step === 1 && <><label>{t('Address')}<input value={form.address} onChange={event => set('address', event.target.value)} required minLength={3} maxLength={300}/></label><label>{t('Ward or locality')}<input value={form.ward} onChange={event => set('ward', event.target.value)} required minLength={2} maxLength={100}/></label>
      <label>Optional map location<span className="muted">Click the map or enter coordinates manually.</span></label>
      <Suspense fallback={<Loading/>}><LocationMap latitude={form.latitude} longitude={form.longitude} onPick={pick}/></Suspense>
      <div className="split-form"><label>Latitude<input type="number" step="any" min="-90" max="90" value={form.latitude ?? ''} onChange={event => set('latitude', event.target.value === '' ? null : +event.target.value)}/></label><label>Longitude<input type="number" step="any" min="-180" max="180" value={form.longitude ?? ''} onChange={event => set('longitude', event.target.value === '' ? null : +event.target.value)}/></label></div>
      <button className="button secondary" type="button" onClick={() => navigator.geolocation ? navigator.geolocation.getCurrentPosition(position => pick(position.coords.latitude, position.coords.longitude), () => setError('Location permission was unavailable. Enter the address manually.')) : setError('This browser does not provide geolocation.')}><LocateFixed size={17}/> Use my location</button></>}
    {step === 2 && <><p>{t('Photos are optional. Keep the issue in focus and include its surroundings. Avoid faces and personal documents.')}</p>
      <Photos files={files} onChange={checks.change} checks={checks}/></>}
    {step === 3 && <><dl className="review-list"><dt>{t('Title')}</dt><dd>{form.title}</dd><dt>{t('Description')}</dt><dd>{form.description}</dd><dt>{t('Address')}</dt><dd>{form.address} · {form.ward}</dd><dt>{t('Category')}</dt><dd>{category?.name}</dd><dt>Department</dt><dd>{department?.name}</dd><dt>Estimated deadline</dt><dd>{suggestion?.deadline ? date(suggestion.deadline) : department ? `${department.sla_hours} hours from submission` : '—'}</dd><dt>{t('Photographs')}</dt><dd>{files.length}</dd></dl>
     {suggestion && suggestion.matches.length > 0 && <div className="notice duplicate-list"><strong>Potential duplicate complaints</strong>{suggestion.matches.map(match => <div key={match.id}><div><b>{match.reference}</b><small>{match.reasons.join(' · ')}</small></div><button type="button" className="button secondary compact" disabled={supported.includes(match.id)} onClick={() => support(match.id)}>{supported.includes(match.id) ? 'Supported' : 'Support existing report'}</button></div>)}</div>}</>}
    {step === 3 && <Challenge action="complaint" challenge={challenge}/>}
    <div className="form-footer">{step > 0 && <button className="button secondary" type="button" disabled={busy} onClick={() => { setError(''); challenge.reset(); setStep(step - 1) }}><ArrowLeft size={17}/>{t('Back')}</button>}<button className="button primary" type="submit" disabled={busy || !catalog || (step >= 2 && checks.blocked) || (step === 3 && !challenge.ready)}>{busy ? t('Working…') : step === 3 ? t('Submit complaint') : t('Next')}<ArrowRight size={17}/></button></div>
    </form></div>
}
