import { useEffect, useRef, useState } from 'react'
import { Check, Download, Expand, RotateCcw, X, ZoomIn, ZoomOut } from 'lucide-react'
import { date, type Complaint, type Detail, type Evidence } from './api'
import { ErrorText, Loading, useText } from './ui'

export function DownloadReport({row,final=false,small=false}:{row:Complaint;final?:boolean;small?:boolean}){
  const t=useText()
  const [busy,setBusy]=useState(false),[error,setError]=useState('')
  const kind=final?'resolution':'acknowledgement'
  const label=t(final?'Download resolution report':'Download acknowledgement')
  async function download(){
    if(busy)return
    setError('');setBusy(true)
    try{
      const res=await fetch('/api/complaints/'+row.id+'/reports/'+kind,{headers:{Authorization:'Bearer '+sessionStorage.getItem('ct-token')}})
      if(!res.ok||!res.headers.get('content-type')?.includes('application/pdf'))throw Error()
      const link=document.createElement('a')
      link.href=URL.createObjectURL(await res.blob())
      link.download=row.reference+'-'+kind+'.pdf'
      link.click()
      setTimeout(()=>URL.revokeObjectURL(link.href),30000)
    }catch{setError('Download unavailable. Sign in and try again.')}finally{setBusy(false)}
  }
  return <div><button className={small?'pdf-small':'button compact secondary'} title={label} aria-label={label} disabled={busy} onClick={download}>
    <Download size={15}/>{busy?t('Working…'):small?'PDF':label}</button><ErrorText message={t(error)}/></div>
}

export function Tracker({row}:{row:Detail}){
  const t=useText(),[selected,choose]=useState<number|null>(null)
  const events=row.timeline
  const last=(action:string)=>events.filter(e=>e.action===action).at(-1)
  const restart=events.filter(e=>['transfer','reopen','reject'].includes(e.action)).at(-1)
  const work=last('start'), proposal=last('resolution'), accepted=last('accept')
  const assigned=events.filter(e=>['assigned','transfer','reassign','officer_role_changed'].includes(e.action)).at(-1)
  const activeWork=work && work.id>(restart?.id||0)
  const verified=row.state==='Citizen Verified' && !!accepted
  const pending=row.state==='Awaiting Citizen Verification'
  const closed=row.state==='Supervisor Closed'
  const step=verified?4:pending||(closed&&proposal)?3:!row.officer_id?0:row.state==='In Progress'||activeWork?2:1
  const stages=['Complaint registered','Officer assigned','Work in progress','Awaiting Citizen Verification','Citizen Verified']
  const stamps=[row.created_at,row.officer_id?(assigned?.details.officer_id?assigned.timestamp:work?.timestamp||proposal?.timestamp):undefined,
    activeWork||verified||pending||closed?work?.timestamp:undefined, pending||verified||closed?proposal?.timestamp:undefined,verified?accepted.timestamp:undefined]
  const remark=last('progress')
  const current=selected??step
  if(row.state==='Withdrawn')return <section className="panel block"><h2>{t('Withdrawn')}</h2><p>{last('withdraw')?.reason}</p></section>
  return <section className="panel block tracker">
    <div className="panel-title"><h2>{t('Workflow milestones')}</h2><strong>{closed?t('Supervisor Closed'):t(row.state)}</strong></div>
    <p>{t('Percentages show workflow stages, not physical repair progress.')}</p>
    <ol>{stages.map((label,i)=>{
      const reached=!!stamps[i]&&i<=step
      return <li key={label} className={reached?'reached':''}>
        <button aria-pressed={current===i} aria-current={step===i&&!closed?'step':undefined} onClick={()=>choose(i)}>
          <span>{reached&&<Check size={14}/>}{(i+1)*20}%</span>{t(label)}
        </button>
      </li>})}</ol>
    <p aria-live="polite">{t(stages[current])} · {stamps[current] ? date(stamps[current]!) : t('No milestone recorded')}</p>
    <p>{t('Expected resolution')} · {date(row.deadline)}</p>
    {row.escalated_at&&<p className="warning-text">{t('Escalated')} · {date(row.escalated_at)}</p>}
    {last('transfer')&&<p>{t('Department transferred')} · {date(last('transfer')!.timestamp)}</p>}
    {!row.officer_id&&!closed&&!verified&&<p>{t('Awaiting assignment')}</p>}
    {closed&&<p>{t('Closed by a supervisor without citizen verification.')}</p>}
    {row.verification_end && <p>{t(row.verification_end<=Date.now()/1000?'Verification window expired':'Verify by')} · {date(row.verification_end)}</p>}
    {remark&&<p className="notice"><b>{t('Latest progress update')} · {date(remark.timestamp)}</b><br/>{remark.reason}</p>}
  </section>
}

export function usePicture(item:Evidence){
  const [image,set]=useState({id:0,url:'',error:''})
  const ref=useRef<HTMLElement>(null)
  useEffect(()=>{
    const controller=new AbortController()
    let url=''
    const io=new IntersectionObserver(([entry])=>{
      if(!entry.isIntersecting)return
      io.disconnect()
      fetch('/api/evidence/'+item.id,{headers:{Authorization:'Bearer '+sessionStorage.getItem('ct-token')},signal:controller.signal})
        .then(r=>{if(!r.ok)throw Error();return r.blob()})
        .then(blob=>{if(!controller.signal.aborted){url=URL.createObjectURL(blob);set({id:item.id,url,error:''})}})
        .catch(()=>{if(!controller.signal.aborted)set({id:item.id,url:'',error:'Evidence could not be loaded.'})})
    },{rootMargin:'160px'})
    if(ref.current)io.observe(ref.current)
    return ()=>{io.disconnect();controller.abort();if(url)URL.revokeObjectURL(url)}
  },[item.id])
  return {ref,url:image.id===item.id?image.url:'',error:image.id===item.id?image.error:''}
}

function Viewer({before,after}:{before:Evidence;after:Evidence}){
  const t=useText()
  const a=usePicture(before),b=usePicture(after)
  const [pos,move]=useState(50),[zoom,scale]=useState(1),[split,mode]=useState(false)
  const [full,expand]=useState(false),dialog=useRef<HTMLDialogElement>(null)
  const [ratios,setRatios]=useState<number[]>([])
  const different=ratios.length===2&&Math.abs(ratios[0]-ratios[1])>.12
  const [override,allow]=useState(false)
  const separate=split||(!override&&different)
  const controls=<>
    <div className="view-tools">
      <button className="button secondary compact" onClick={()=>{allow(true);mode(!separate)}}>{t(separate?'Show slider':'Side by side')}</button>
      <button className="icon-button" aria-label={t('Zoom out')} disabled={zoom<=1} onClick={()=>scale(zoom-.5)}><ZoomOut size={17}/></button>
      <button className="icon-button" aria-label={t('Zoom in')} disabled={zoom>=3} onClick={()=>scale(zoom+.5)}><ZoomIn size={17}/></button>
      <button className="icon-button" aria-label={t('Reset comparison')} onClick={()=>{move(50);scale(1);mode(false);allow(false)}}><RotateCcw size={17}/></button>
      <button className="icon-button" aria-label={t(full?'Close':'Fullscreen')} onClick={()=>{if(full)dialog.current?.close();else{expand(true);dialog.current?.showModal()}}}>{full?<X/>:<Expand size={17}/>}</button>
    </div>
    <div className="photo-scroll" key={zoom}>
      <div className={'photo-stage '+(separate?'pair':'')} style={{width:zoom*100+'%',height:full?zoom*70+'dvh':undefined}}>
        {[a,b].map(({url},i)=><img key={url} src={url} alt={t(i?'After':'Before')} style={i&&!separate?{clipPath:'inset(0 0 0 '+pos+'%)'}:{}}
          onLoad={e=>{const r=e.currentTarget.naturalWidth/e.currentTarget.naturalHeight;setRatios(old=>{const next=[...old];next[i]=r;return next})}}/>)}
        <b>{t('Before')}</b><b>{t('After')}</b>
        {!separate&&<><i style={{left:pos+'%'}}>↔</i><input aria-label={t('Compare evidence')} type="range" min="0" max="100" value={pos} onChange={e=>move(Number(e.target.value))}/></>}
      </div>
    </div>
    <small>{t('Before')} · {before.uploaded_at?date(before.uploaded_at):t('Upload time unavailable')}<br/>{t('After')} · {after.uploaded_at?date(after.uploaded_at):t('Upload time unavailable')}</small>
    <p>{t('Camera angles may differ. Compare side by side. Photos alone cannot confirm a repair.')}</p>
    {Array.from(new Set([...before.checks.warnings,...after.checks.warnings])).map(w=><p className="warning-text" key={w}>ProofGate · {t(w)}</p>)}
  </>
  return <section ref={a.ref}><section ref={b.ref}>{a.error||b.error?<ErrorText message={t(a.error||b.error)}/>:a.url&&b.url?<>
    {!full&&controls}<dialog ref={dialog} className="viewer-dialog" aria-label={t('Compare evidence')} onClose={()=>expand(false)}>{full&&controls}</dialog>
  </>:<Loading/>}</section></section>
}

export function Comparison({row}:{row:Detail}){
  const t=useText()
  const originals=row.evidence.filter(e=>e.kind==='before').sort((a,b)=>Number(row.prediction?.current_photos?.includes(b.id)||false)-Number(row.prediction?.current_photos?.includes(a.id)||false))
  const repairs=row.evidence.filter(e=>e.kind==='after').reverse()
  const [old,chooseOld]=useState(0),[next,chooseNew]=useState(0)
  if(!row.resolutions.length)return null
  return <section className="panel block"><h2>{t('Before and after')}</h2>
    {originals.length&&repairs.length ? <>
      {originals.length>1&&<label>{t('Before')}<select aria-label={t('Before')} value={old} onChange={e=>chooseOld(+e.target.value)}>{originals.map((x,i)=><option key={x.id} value={i}>#{x.id}</option>)}</select></label>}
      {repairs.length>1&&<label>{t('After')}<select aria-label={t('After')} value={next} onChange={e=>chooseNew(+e.target.value)}>{repairs.map((x,i)=><option key={x.id} value={i}>{t('Attempt')} {x.resolution_id} · #{x.id}</option>)}</select></label>}
      <Viewer key={old+'-'+next} before={originals[old]} after={repairs[next]}/>
    </> : <p>{t('Both photographs are required for comparison.')}</p>}
  </section>
}
