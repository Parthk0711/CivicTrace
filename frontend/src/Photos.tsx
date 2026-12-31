import { useEffect, useState } from 'react'
import { Camera, ShieldCheck, ShieldAlert, CheckCircle2, LoaderCircle, RefreshCw, Trash2, UploadCloud } from 'lucide-react'
import { api } from './api'
import { ErrorText, useText } from './ui'

type Result = { flags?:string[]; file: File; context: string; code: string }
const types = ['image/png','image/jpeg','image/webp']
export function usePhotos(context: string, enabled: boolean, dispute = false, resolutionId?:number) {
  const [files, setFiles] = useState<File[]>([])
  const [results, setResults] = useState<Result[]>([])
  const [attempt, setAttempt] = useState(0)
  const [error, setError] = useState('')
  useEffect(() => {
    if (!enabled) return
    const abort = new AbortController()
    setResults([])
    async function check() {
      const accepted:File[] = []
      for (const file of files) {
        if (abort.signal.aborted) return
        let flags:string[]=[]
        let code = 'VALIDATION_UNAVAILABLE'
        if (!file.size || file.size > 4194304 || (file.type && !types.includes(file.type))) code = 'REJECTED_INVALID_FILE'
        else {
          const body = new FormData()
          body.append('payload', context)
          if(resolutionId)body.append('resolution_id',String(resolutionId))
          body.append('photo', file)
          body.append('dispute', String(dispute))
          for (const item of accepted) body.append('previous',item)
          try {
            const reply = await api<{status:string;flags?:string[]}>('/validate-photo', {method:'POST',headers:{'X-ProofGate':'2'}, body, signal:abort.signal})
            if(reply.status==='REQUIRES_REVIEW'){flags=reply.flags||[];code=reply.status;accepted.push(file)}
            if (reply.status === 'ACCEPTED') { code = 'ACCEPTED'; accepted.push(file) }
          } catch (e) {
            const reason = (e as Error).message
            if (/^REJECTED_|^REQUIRES_REVIEW/.test(reason)) code = reason
            if(reason.startsWith('Too many requests'))code='RATE_LIMITED'
          }
        }
        if (!abort.signal.aborted) setResults(previous => [...previous,{file,context,code,flags}])
      }
    }
    void check()
    return () => abort.abort()
  }, [files, attempt, context, enabled, dispute, resolutionId])
  const status = (index:number) => results[index]?.file === files[index] && results[index]?.context === context ? results[index].code : undefined
  return { files, resolutionId, flags:(i:number)=>results[i]?.flags||[], review:files.some((_,i)=>status(i)==='REQUIRES_REVIEW'),
    hardBlocked:!!error || files.some((_,i)=>!['ACCEPTED','REQUIRES_REVIEW'].includes(status(i)||'')), change: (next: File[]) => { setResults([]); setFiles(next); setError('') }, status,
    blocked: !!error || files.some((file,i) => status(i) !== 'ACCEPTED'), error, setError,
    retry: () => { setResults([]); setAttempt(n=>n+1) } }
}

export function Photos({ files, onChange, checks, onDetails }: { onDetails?:()=>void; files: File[]; onChange: (files:File[])=>void; checks?: ReturnType<typeof usePhotos> }) {
  const [previews, setPreviews] = useState<string[]>([])
  const [localError, setLocal] = useState('')
  const t = useText()
  const fail = checks?.setError || setLocal
  useEffect(() => {
    const urls = files.map(f => types.includes(f.type) && f.size <= 4194304 ? URL.createObjectURL(f) : '')
    setPreviews(urls)
    return () => urls.forEach(url => URL.revokeObjectURL(url))
  }, [files])
  function add(list: FileList | null, replace?: number) {
    const next = Array.from(list || [])
    if (!next.length) return
    if (replace == null && files.length + next.length > 4) { fail('TOO_MANY_IMAGES'); return }
    if (!checks && next.some(f => !types.includes(f.type) || !f.size || f.size > 4194304)) { fail('REJECTED_INVALID_FILE'); return }
    fail('')
    onChange(replace == null ? [...files, ...next] : files.map((f,i)=>i===replace ? next[0] : f))
  }
  return <div className="photo-input">
    <div className="drop-area" onDragOver={e=>e.preventDefault()} onDrop={e=>{e.preventDefault(); add(e.dataTransfer.files)}}>
      <UploadCloud size={30}/><strong>{t('Drop photos here or choose files')}</strong>
      <small>{t('JPEG, PNG or WebP · 4 photos max · 4 MiB each')}</small>
      <div className="action-buttons"><label className="button secondary compact picker">{t(checks?.resolutionId?'Upload Resolution Photo':'Upload Photo')}
        <input type="file" multiple accept={types.join(',')} onChange={e=>{add(e.target.files);e.target.value=''}}/></label>
        <label className="button secondary compact picker"><Camera size={16}/>{t('Take a photo')}
          <input type="file" capture="environment" accept={types.join(',')} onChange={e=>{add(e.target.files);e.target.value=''}}/></label></div>
    </div>
    <ErrorText message={t(checks?.error || localError)}/>
    {checks?.error && <button type="button" className="button secondary compact" onClick={()=>fail('')}>{t('Retry')}</button>}
    {files.map((file,i)=>{
      const code = checks?.status(i)
      return <article key={i} className="upload-result">
        {previews[i] && <img alt={file.name} src={previews[i]}/>}
        <div className="proof-body"><b>{file.name}</b>
        {checks && <ProofCard code={code} officer={!!checks.resolutionId} flags={checks.flags(i)}/>}
        <div className="action-buttons">
        <label className="picker button secondary compact"><RefreshCw size={15}/>{t('Replace Image')}<input type="file" accept={types.join(',')} onChange={e=>{add(e.target.files,i);e.target.value=''}}/></label>
        <button className="button secondary compact" type="button" onClick={()=>{fail('');onChange(files.filter((_,j)=>j!==i))}}><Trash2 size={15}/>{t('Remove Image')}</button>
        {onDetails && code && code!=='ACCEPTED' && <button type="button" className="button secondary compact" onClick={onDetails}>{t('Review Complaint Details')}</button>}
        {checks && code === 'VALIDATION_UNAVAILABLE' && <button type="button" className="button primary compact" onClick={checks.retry}>{t('Retry')}</button>}
        </div></div></article>
    })}
  </div>
}

const groups:Record<string,string>={ROADS:'Potholes and roads',GARBAGE:'Garbage and sanitation',WATER:'Water supply',LIGHTS:'Streetlights',DRAINS:'Drainage',WORKS:'Public infrastructure',ELECTRIC:'Electricity',SAFETY:'Public safety'}
export function ProofCard({code,officer,flags}:{code?:string;officer:boolean;flags:string[]}){
  const t=useText()
  const ok=code==='ACCEPTED', review=code==='REQUIRES_REVIEW', mismatch=code?.startsWith('REJECTED_CATEGORY_')
  const color=!code?'checking':ok?'pass':review?'review':'fail'
  const Icon=!code?LoaderCircle:ok?ShieldCheck:ShieldAlert
  const heading=!code?(officer?'Comparing original and resolution evidence...':'Analysing photographic evidence...')
    :ok?(officer?'Resolution Evidence Accepted':'Image Verified Successfully')
    :review?(officer?'Additional Review Required':'Additional Verification Required')
    :code==='REJECTED_DUPLICATE'?'Duplicate Evidence Detected'
    :mismatch?'Evidence Does Not Match Complaint'
    :code==='VALIDATION_UNAVAILABLE'?'Verification temporarily unavailable'
    :code==='REJECTED_TOO_DARK'?'Unable to Verify Image'
    :['REJECTED_LOW_QUALITY','REJECTED_LOW_RESOLUTION','REJECTED_BLURRY','REJECTED_OVEREXPOSED'].includes(code)?'Image Quality Insufficient'
    :officer?'Resolution Evidence Rejected':'Image Verification Failed'
  return <section role={code&&!ok?'alert':'status'} className={'proof-card '+color}>
    <Icon size={23} aria-hidden="true"/>
    <div><small>{t(officer?'ProofGate — Resolution Evidence Verification':'CivicTrace AI — Powered by ProofGate')}</small>
      <h3>{t(heading)}</h3>
      {!code?<p>{t('Checking quality, visible context and evidence history.')}</p>
      :ok?<><ul>{['Image quality acceptable.',officer?'Evidence relevant to complaint.':'Evidence matches the reported issue.',...officer?['No exact duplicate detected.','Ready for citizen verification.']:['Category consistent with photograph.']].map(s=><li key={s}><CheckCircle2 size={15}/>{t(s)}</li>)}</ul>
      <p>{t('Visual screening cannot confirm location, authenticity or completed work.')}</p></>
      :mismatch?<p>{t('PHOTO_MISMATCH')} <b>{t(groups[code.slice('REJECTED_CATEGORY_'.length)])}</b></p>
      :<p>{t(review?(officer?'REVIEW_AFTER':'REVIEW_PHOTO'):officer&&code==='REJECTED_IRRELEVANT'?'UNRELATED_AFTER':code)}</p>}
      {review&&flags.map(flag=><p key={flag}>{t(flag)}</p>)}
    </div>
  </section>
}
