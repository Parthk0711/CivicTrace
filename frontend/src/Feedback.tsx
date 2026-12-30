import { useContext, useEffect, useRef, useState, type FormEvent } from 'react'
import { MessageSquareText, Star, X } from 'lucide-react'
import { api, date, percent, type Detail, type Ratings } from './api'
import { AppContext, Empty, ErrorText, useText } from './ui'

const options = ['Very Dissatisfied','Dissatisfied','Neutral','Satisfied','Very Satisfied']
const categories = {quality:'Quality of work',timeliness:'Timeliness of resolution',communication:'Communication',experience:'Overall service experience'}
const tags = ['Quick response','Helpful officer','Good quality work','Clearly communicated updates','Delayed response','Poor communication','Incomplete work','Needs improvement']

export function Feedback({row, open, setOpen, refresh}: {row:Detail; open:boolean; setOpen:(v:boolean)=>void;refresh:()=>void}) {
  const existing = row.feedback
  const t = useText()
  const { toast } = useContext(AppContext)
  const dialog = useRef<HTMLDialogElement>(null)
  const [rating,setRating] = useState(existing?.rating||0)
  const [dimensions,setDimensions] = useState<Record<string,number>>(existing?.dimensions||{})
  const [chosen,choose] = useState(existing?.tags||[])
  const [comment,setComment] = useState(existing?.comment||'')
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  useEffect(()=>{
    if(open) dialog.current?.showModal()
    else dialog.current?.close()
  },[open])
  async function send(event:FormEvent) {
    event.preventDefault()
    if (!rating || busy) return
    setBusy(true)
    try {
      await api('/complaints/'+row.id+'/feedback',{ method:existing?'PATCH':'POST',
        body:JSON.stringify({rating,dimensions,tags:chosen,comment}) })
      toast(t('Thank you. Your feedback has been saved.'))
      setOpen(false)
      refresh()
    } catch (e) { setError((e as Error).message) }
    finally { setBusy(false) }
  }
  return <section className="panel block feedback-block">
    <h2><MessageSquareText size={19}/>{t('Your feedback')}</h2>
    {existing ? <><strong>★ {existing.rating}/5 · {t(options[existing.rating-1])}</strong>
      <small>{date(existing.updated_at)}</small>
      <p>{existing.tags.map(t).join(' · ')}</p>
      <p>{Object.entries(existing.dimensions).map(([k,v])=>t(categories[k as keyof typeof categories])+' '+v+'/5').join(' · ')}</p>
      <p className="preserve">{existing.comment}</p></> : <p>{t('Your repair is verified. Rating the service is optional.')}</p>}
    <button className="button primary" onClick={()=>setOpen(true)}>{t(existing?'Edit feedback':'Rate the service')}</button>
    <dialog ref={dialog} aria-labelledby="rating-title" onCancel={()=>setOpen(false)}>
      <form className="form-grid" onSubmit={send}>
        <div className="panel-title"><h2 id="rating-title">{t('How satisfied are you with the resolution?')}</h2>
        <button type="button" className="icon-button" aria-label={t('Close')} onClick={()=>setOpen(false)}><X size={18}/></button></div>
        <p>{t('Your rating will not change the verified status. Comments stay private.')}</p>
        <fieldset className="stars"><legend>{t('Overall rating')}</legend>
          {options.map((option,i)=><label key={option} className={rating>i?'lit':''}>
            <input type="radio" name="rating" value={i+1} aria-label={(i+1)+' · '+t(option)} checked={rating===i+1} onChange={()=>setRating(i+1)}/>
            <Star size={30} fill={rating>i?'currentColor':'none'}/></label>)}
          <strong aria-live="polite">{rating ? t(options[rating-1]):t('Choose a rating')}</strong>
        </fieldset>
        <details><summary>{t('Rate individual aspects (optional)')}</summary><div className="split-form">
          {Object.entries(categories).map(([key,name])=><label key={key}>{t(name)}
            <select value={dimensions[key]||''} onChange={e=>{
              const next={...dimensions}
              if(e.target.value) next[key]=+e.target.value
              else delete next[key]
              setDimensions(next)
            }}><option value="">—</option>{options.map((o,i)=><option value={i+1} key={o}>{i+1} · {t(o)}</option>)}</select>
          </label>)}</div></details>
        <fieldset><legend>{t('What stood out? (optional)')}</legend>
          <div className="tags">{tags.map(tag=><button type="button" key={tag} aria-pressed={chosen.includes(tag)} onClick={()=>choose(chosen.includes(tag)?chosen.filter(s=>s!==tag):[...chosen,tag])}>{t(tag)}</button>)}</div>
        </fieldset>
        <label>{t('Written review (optional)')}<textarea rows={3} maxLength={500} value={comment} onChange={e=>setComment(e.target.value)}/><small>{comment.length}/500</small></label>
        <ErrorText message={t(error)}/>
        <div className="form-footer"><button type="button" className="button secondary" onClick={()=>setOpen(false)}>{t('Skip for now')}</button>
        <button className="button primary" disabled={!rating||busy}>{t('Submit feedback')}</button></div>
      </form>
    </dialog>
  </section>
}

export function Satisfaction({data, publicView=false}: {data:Ratings|null;publicView?:boolean}) {
  const t = useText()
  return <section className="panel block satisfaction"><h2><Star size={19}/>{t('Citizen satisfaction')}</h2>
    {!data ? <Empty>{t(publicView?'At least three reviews are needed to publish ratings.':'No reviews yet.')}</Empty> : <>
    <div className="score-line"><div><b>{data.average} / 5</b>{data.count} {t('reviews')}</div>
      <div><b>{percent(data.satisfied)}</b>{t('Rated 4 or 5')}</div>
      <div><b>{percent(data.response)}</b>{t('Response rate')} · {data.count}/{data.eligible}</div></div>
    <div className="insight-grid">
      <div><h3>{t('Rating distribution')}</h3><ul className="distribution">{[5,4,3,2,1].map(n=>
        <li key={n}><div><span>{n} ★</span><b>{data.distribution[n-1]}</b></div><i><b style={{width:(100*data.distribution[n-1]/data.count)+'%'}}/></i></li>)}</ul></div>
      {([['By department',data.departments],['Monthly ratings',data.months]] as const).map(([title,rows])=>
        <div key={title}><h3>{t(title)}</h3>{!rows.length && <p>{t('No groups to show.')}</p>}
        {rows.map(r=><div key={r.name} className="rating-line"><span>{r.name} <small>({r.count})</small></span><b>{r.average} ★ · {percent(r.satisfied)}</b></div>)}</div>)}
    </div>
    <h3>{t('Common themes')}</h3><div className="tags">{data.themes.length ? data.themes.map(g=><span key={g.name}>{t(g.name)} · {g.count}</span>):t('No groups to show.')}</div>
    </>}
  </section>
}
