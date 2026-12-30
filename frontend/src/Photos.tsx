import { useEffect, useState } from 'react'
import { Camera, CheckCircle2, LoaderCircle, RefreshCw, Trash2, UploadCloud } from 'lucide-react'
import { api } from './api'
import { ErrorText, useText } from './ui'

type Result = { file: File; context: string; code: string }
const types = ['image/png','image/jpeg','image/webp']
export function usePhotos(context: string, enabled: boolean, dispute = false) {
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
        let code = 'VALIDATION_UNAVAILABLE'
        if (!file.size || file.size > 4194304 || (file.type && !types.includes(file.type))) code = 'REJECTED_INVALID_FILE'
        else {
          const body = new FormData()
          body.append('payload', context)
          body.append('photo', file)
          body.append('dispute', String(dispute))
          for (const item of accepted) body.append('previous',item)
          try {
            const reply = await api<{status:string}>('/validate-photo', {method:'POST', body, signal:abort.signal})
            if (reply.status === 'ACCEPTED') { code = 'ACCEPTED'; accepted.push(file) }
          } catch (e) {
            const reason = (e as Error).message
            if (/^REJECTED_|^REQUIRES_REVIEW|^Too many requests/.test(reason)) code = reason
          }
        }
        if (!abort.signal.aborted) setResults(previous => [...previous,{file,context,code}])
      }
    }
    void check()
    return () => abort.abort()
  }, [files, attempt, context, enabled, dispute])
  const status = (index:number) => results[index]?.file === files[index] && results[index]?.context === context ? results[index].code : undefined
  return { files, change: (next: File[]) => { setResults([]); setFiles(next); setError('') }, status,
    blocked: !!error || files.some((file,i) => status(i) !== 'ACCEPTED'), error, setError,
    retry: () => { setResults([]); setAttempt(n=>n+1) } }
}

export function Photos({ files, onChange, checks }: { files: File[]; onChange: (files:File[])=>void; checks?: ReturnType<typeof usePhotos> }) {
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
      <div className="action-buttons"><label className="button secondary compact picker">{t('Choose photos')}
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
        <div><b>{file.name}</b>
        {checks && <div aria-live="polite">{!code ? <p className="checking"><LoaderCircle size={16}/>{t('Checking photo…')}</p>
          : code === 'ACCEPTED' ? <p className="accepted"><CheckCircle2 size={17}/>{t('Accepted')}</p> : <ErrorText message={t(code)}/>}</div>}
        <div className="action-buttons">
        <label className="picker button secondary compact"><RefreshCw size={15}/>{t('Replace')}<input type="file" accept={types.join(',')} onChange={e=>{add(e.target.files,i);e.target.value=''}}/></label>
        <button className="button secondary compact" type="button" onClick={()=>{fail('');onChange(files.filter((_,j)=>j!==i))}}><Trash2 size={15}/>{t('Remove')}</button>
        {checks && code === 'VALIDATION_UNAVAILABLE' && <button type="button" className="button primary compact" onClick={checks.retry}>{t('Retry')}</button>}
        </div></div></article>
    })}
  </div>
}
