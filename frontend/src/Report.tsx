import { lazy, Suspense, useMemo, useContext, useEffect, useRef, useState, type FormEvent } from 'react'
import { ArrowLeft, ArrowRight, Camera, Check, LocateFixed, Sparkles } from 'lucide-react'
import { Photos, usePhotos, ProofCard } from './Photos'
import { Challenge, useChallenge } from './Challenge'
import { useSearchParams, useNavigate } from 'react-router-dom'
import { api, date, multipart, type Catalog, type Complaint, type Detail } from './api'
import { AppContext, ErrorText, Loading, useData, useText } from './ui'

type MapProps = React.ComponentProps<typeof import('./LocationMap').default>
function OptionalMap(props: MapProps) {
  const t = useText()
  const [attempt, retry] = useState(0)
  const MapView = useMemo(() => lazy(() => import('./LocationMap').catch(() => ({
    default: () => <div className="map-fallback" role="status">
      <p>{t('Map temporarily unavailable. You can still enter your location manually or use your current location.')}</p>
      <button type="button" className="button secondary" onClick={() => retry(n => n+1)}>{t('Retry Map')}</button>
    </div>
  }))), [attempt])
  return <Suspense fallback={<Loading/>}><MapView {...props}/></Suspense>
}
const steps = ['Describe the issue', 'Provide location', 'Upload evidence', 'Review and submit']
type Suggestion = { category_id: number | null; confidence: number; category: string; department: string | null; deadline: number | null; needs_review: boolean; matches: { id: number; reference: string; similarity: number; reasons: string[] }[] }
const initial = { title: '', description: '', category_id: 0, priority: 'Routine', address: '', ward: '', latitude: null as number | null, longitude: null as number | null }

type Verdict={status:string;required:boolean;suggested:string|null}
export function Report(){
  const [params]=useSearchParams()
  const id=Number(params.get('edit'))
  const {data,error}=useData<Detail>(id?'/complaints/'+id:null)
  if(id&&!data)return error?<ErrorText message={error}/>:<Loading/>
  return <Wizard key={id} existing={id?data:null}/>
}
function Wizard({existing}:{existing:Detail|null}) {
  const t = useText()
  const { toast } = useContext(AppContext)
  const navigate = useNavigate()
  const { data: catalog, error: catalogError } = useData<Catalog>('/catalog')
  const [params] = useSearchParams()
  const [form, setForm] = useState<typeof initial>(existing?{
    title:existing.title,description:existing.description,category_id:existing.category_id,priority:existing.priority,
    address:existing.address,ward:existing.ward,latitude:existing.latitude,longitude:existing.longitude
  }:{...initial, category_id:Number(params.get('category'))||0})
  const [step,setStep]=useState(0)
  const [reason,setReason]=useState(''),[manual,toggle]=useState(false)
  const [decision,setDecision]=useState<{key:string;result:Verdict}|null>(null)
  const key=JSON.stringify({category_id:form.category_id||null,title:form.title,description:form.description})
  const version=useRef(key)
  version.current=key
  const verdict=decision?.key===key?decision.result:null
  const soft=(s:string)=>['REVIEW_TEXT','SAFETY_REVIEW'].includes(s)
  const reviewText=!!verdict&&soft(verdict.status)
  async function verify(signal?:AbortSignal){
    const result=await api<Verdict>('/validate-complaint',{method:'POST',body:key,signal})
    if(version.current!==key||signal?.aborted)return null
    setDecision({key,result})
    return result
  }
  useEffect(()=>{
    if(step!==0||!form.title.trim()||!form.description.trim())return
    const c=new AbortController()
    const timer=setTimeout(()=>void verify(c.signal).catch(()=>{if(!c.signal.aborted)setError('VALIDATION_UNAVAILABLE')}),450)
    return ()=>{clearTimeout(timer);c.abort()}
  },[key,step])
  const challenge = useChallenge()

  const checks = usePhotos(JSON.stringify({category_id:form.category_id,text:form.title + ' ' + form.description}), step >= 2)
  const {files} = checks
  const retained=existing?.evidence.find(e=>e.kind==='before'&&(!existing.prediction?.current_photos||existing.prediction.current_photos.includes(e.id)))
  const [prior,setPrior]=useState<{key:string;status:string;flags:string[]}|null>(null)
  const recheck=!!retained&&!files.length
  const priorStatus=recheck&&prior?.key===key?prior.status:undefined
  useEffect(()=>{
    if(!recheck||!existing||step!==2)return
    const controller=new AbortController()
    setPrior(null)
    api<{status:string;flags:string[]}>('/complaints/'+existing.id+'/validate-existing',{method:'POST',body:key,signal:controller.signal})
      .then(r=>{if(!controller.signal.aborted)setPrior({...r,key})})
      .catch(e=>{if(!controller.signal.aborted)setPrior({key,status:e.message,flags:[]})})
    return ()=>controller.abort()
  },[recheck,step,key,existing])
  const verifiedPhoto = recheck ? priorStatus === 'ACCEPTED' : files.length > 0 && !checks.blocked
  const review=(!verifiedPhoto && manual)||reviewText||checks.review||priorStatus==='REQUIRES_REVIEW'
  const blocked=checks.hardBlocked || (recheck&&priorStatus!=='REQUIRES_REVIEW'&&priorStatus!=='ACCEPTED') || (review && (reason.trim().length<12||files.length>1)) ||
    (!!verdict?.required&&!files.length&&!retained&&!review)
  const [suggestion, setSuggestion] = useState<Suggestion | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [supported, setSupported] = useState<number[]>([])
  const payload = { text: `${form.title} ${form.description}`, category_id: form.category_id || null, ward: form.ward, latitude: form.latitude, longitude: form.longitude }
  const set = <K extends keyof typeof initial>(key: K, value: (typeof initial)[K]) => {
    setError('')
    if (key === 'latitude' || key === 'longitude') cancelGeo()
    if (['category_id','title','description'].includes(key)) {setSuggestion(null);setDecision(null);toggle(false)}
    setForm(previous => ({ ...previous, [key]: value }))
  }
  const geoRequest = useRef(0)
  const [locating, setLocating] = useState(false)
  function cancelGeo() {
    geoRequest.current++
    setLocating(false)
  }
  useEffect(() => { if (step !== 1) cancelGeo() }, [step])
  function pick(latitude: number, longitude: number) {
    cancelGeo()
    setError('')
    setForm(previous => ({ ...previous, latitude, longitude }))
  }
  function locate() {
    const request = ++geoRequest.current
    setError('')
    setLocating(true)
    function unavailable() {
      if (request !== geoRequest.current) return
      setLocating(false)
      setError('Location unavailable. Enter your address manually or select a point on the map.')
    }
    try {
      if (!navigator.geolocation) return unavailable()
      navigator.geolocation.getCurrentPosition(({coords}) => {
        if (request === geoRequest.current) pick(+coords.latitude.toFixed(6), +coords.longitude.toFixed(6))
      }, unavailable, {timeout: 10000, maximumAge: 30000})
    } catch { unavailable() }
  }
  async function suggest() {
    if (form.title.trim().length < 4 || form.description.trim().length < 10) {
      setError('Enter all required fields.')
      return
    }
    setBusy(true)
    setError('')
    try {
      const result = await api<Suggestion>('/suggest', { method: 'POST', body: JSON.stringify(payload) })
      if (version.current!==key)return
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
    if (busy || (step >= 2 && blocked) || (step === 3 && !existing && !challenge.ready)) return
    if(step===0){
      setBusy(true)
      try{
        const result=await verify()
        if(!result||!(result.status==='VERIFIED'||soft(result.status)))return
        if(soft(result.status)&&(!manual||reason.trim().length<12)){setError('REVIEW_REASON');return}
      }catch(err){setError((err as Error).message);return}
      finally{setBusy(false)}
    }
    if (step < 3) {
      setStep(step + 1)
      if (step === 2) await suggest()
      return
    }
    setBusy(true)
    try {
      const row = await api<Complaint & {review?:boolean}>(existing?'/complaints/'+existing.id:'/complaints', {
        method:existing?'PATCH':'POST',body:multipart({...form,turnstile_token:challenge.token,revision:existing?.timeline.at(-1)?.id,
          review_reason:review?reason:''},files)})
      if(row.review){toast(t('REVIEW_SENT'));navigate('/workspace');return}
      toast((existing?.reference||row.reference) + ' · ' + t('Submitted'))
      navigate(`/workspace/complaints/${row.id}`)
    } catch (err) {
      challenge.reset()
      const message = (err as Error).message
      setError(message)
      if (/^(REJECTED_|REQUIRES_REVIEW|VALIDATION_|PHOTO_REQUIRED)/.test(message)) {
        setError(message.startsWith('REJECTED_CATEGORY_')?'PHOTO_MISMATCH':message)
        setStep(2); checks.retry()
      }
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
  const requestReview=<div className="review-request">
    {!checks.review&&<label className="proof-choice"><input type="checkbox" checked={manual} onChange={e=>toggle(e.target.checked)}/>{t('Request manual review')}</label>}
    {review&&<><label>{t('REVIEW_REASON')}<textarea rows={2} maxLength={500} value={reason} onChange={e=>setReason(e.target.value)}/></label>
    <small>{t('REVIEW_RULE')}</small>{files.length>1&&<ErrorText message={t('REVIEW_ONE')}/>}</>}
  </div>
  return <div className="narrow-work"><div className="work-heading"><div><p className="eyebrow">CITIZEN WORKSPACE</p><h1>{t(existing?'Edit complaint':'Report an Issue')}</h1></div></div><ol className="wizard-steps">{steps.map((label, index) => <li key={label} aria-current={step === index ? 'step' : undefined}><span>{index < step ? <Check size={15}/> : index + 1}</span>{t(label)}</li>)}</ol>
    <form className="panel block form-grid" onSubmit={advance}><h2>{t(steps[step])}</h2><ErrorText message={t(error || catalogError)}/>
    {step === 0 && <><label>{t('Title')}<input value={form.title} onChange={event => set('title', event.target.value)} required minLength={4} maxLength={160} placeholder="Deep pothole on Market Road"/></label>
      <label>{t('Description')}<textarea value={form.description} onChange={event => set('description', event.target.value)} required minLength={10} maxLength={5000} rows={5} placeholder="Describe the issue and who it affects."/></label>
      {verdict && <div className={'proof-text '+(verdict.status==='VERIFIED'?'pass':reviewText?'review':'fail')} role={verdict.status==='VERIFIED'?'status':'alert'}>
        <strong>{!category&&verdict.status==='VERIFIED'?t('Choose a category'):t(verdict.status)}</strong>
        {verdict.suggested&&verdict.suggested!==category?.name&&<button type="button" className="button secondary compact" onClick={()=>{
          const match=catalog?.categories.find(x=>x.name===verdict.suggested)
          if(match)set('category_id',match.id)
        }}>{t('Use category')} · {t(verdict.suggested)}</button>}
        {verdict.status==='INVALID_COMPLAINT'&&<p>{t('DETAILS_NEEDED')}</p>}
      </div>}
      {reviewText&&requestReview}
      <button className="button secondary" type="button" disabled={busy} onClick={suggest}><Sparkles size={17}/> Suggest a category</button>
      {suggestion && <p className="notice">{suggestion.needs_review ? 'Confidence is below the routing threshold. Choose the category that best fits.' : `Suggested: ${suggestion.category} · ${Math.round(suggestion.confidence * 100)}% model confidence`}{suggestion.category_id&&suggestion.category_id!==form.category_id&&<button type="button" className="button secondary compact" onClick={()=>set('category_id',suggestion.category_id!)}>{t('Use category')}</button>}</p>}
      <div className="split-form"><label>{t('Category')}<select value={form.category_id || ''} onChange={event => set('category_id', +event.target.value)} required><option value="">{t('Choose a category')}</option>{catalog?.categories.map(item => <option value={item.id} key={item.id}>{t(item.name)}</option>)}</select></label><label>{t('Priority')}<select value={form.priority} onChange={event => set('priority', event.target.value)}><option>Routine</option><option>Urgent</option></select></label></div>
      <p className="proof-hint"><Camera size={19}/>{t(verdict?.required?'PHOTO_REQUIRED':'PHOTO_POLICY')}</p></>}
    {step === 1 && <><label>{t('Address')}<input value={form.address} onChange={event => set('address', event.target.value)} required minLength={3} maxLength={300}/></label><label>{t('Ward or locality')}<input value={form.ward} onChange={event => set('ward', event.target.value)} required minLength={2} maxLength={100}/></label>
      <label> {t('Optional location map')}<span className="muted">{t('Click the map, drag the pin or enter coordinates manually.')}</span></label>
      <OptionalMap latitude={form.latitude} longitude={form.longitude} onPick={pick}/>
      <div className="split-form"><label>{t('Latitude')}<input type="number" step="any" min="-90" max="90" value={form.latitude ?? ''} onChange={event => set('latitude', event.target.value === '' ? null : +event.target.value)}/></label><label>{t('Longitude')}<input type="number" step="any" min="-180" max="180" value={form.longitude ?? ''} onChange={event => set('longitude', event.target.value === '' ? null : +event.target.value)}/></label></div>
      <button className="button secondary" type="button" disabled={locating} onClick={locate}><LocateFixed size={17}/> {t(locating?'Locating…':'Use My Location')}</button></>}
    {step === 2 && <><p>{t(retained?'EDIT_KEEP':verdict?.required?'PHOTO_REQUIRED':'PHOTO_POLICY')}</p>
      <small>{t('SOURCE_NOTICE')}</small>
      {recheck&&<ProofCard code={priorStatus} flags={prior?.flags||[]} officer={false}/>}
      <Photos files={files} onChange={checks.change} checks={checks} onDetails={()=>setStep(0)}/>
      {(!verifiedPhoto || reviewText) && requestReview}</>}
    {step === 3 && <><dl className="review-list"><dt>{t('Title')}</dt><dd>{form.title}</dd><dt>{t('Description')}</dt><dd>{form.description}</dd><dt>{t('Address')}</dt><dd>{form.address} · {form.ward}</dd><dt>{t('Category')}</dt><dd>{category?.name}</dd><dt>Department</dt><dd>{department?.name}</dd><dt>Estimated deadline</dt><dd>{review?'—':existing?date(existing.deadline):suggestion?.deadline ? date(suggestion.deadline) : department ? `${department.sla_hours} hours from submission` : '—'}</dd><dt>{t('Photographs')}</dt><dd>{files.length||(retained?t('EDIT_KEEP'):0)}</dd></dl>{review&&<p className="notice">{t('REVIEW_RULE')} · {reason}</p>}
     {suggestion && suggestion.matches.length > 0 && <div className="notice duplicate-list"><strong>Potential duplicate complaints</strong>{suggestion.matches.map(match => <div key={match.id}><div><b>{match.reference}</b><small>{match.reasons.join(' · ')}</small></div><button type="button" className="button secondary compact" disabled={supported.includes(match.id)} onClick={() => support(match.id)}>{supported.includes(match.id) ? 'Supported' : 'Support existing report'}</button></div>)}</div>}</>}
    {step === 3 && !existing && <Challenge action="complaint" challenge={challenge}/>}
    <div className="form-footer">{step > 0 && <button className="button secondary" type="button" disabled={busy} onClick={() => { setError(''); challenge.reset(); setStep(step - 1) }}><ArrowLeft size={17}/>{t('Back')}</button>}<button className="button primary" type="submit" disabled={busy || !catalog || (step >= 2 && blocked) || (step === 3 && !existing && !challenge.ready)}>{busy ? t('Working…') : step === 3 ? t(review?'Request manual review':existing?'Save changes':'Submit complaint') : t(step === 2 ? 'Continue' : 'Next')}<ArrowRight size={17}/></button></div>
    </form></div>
}
