import { useEffect, useRef, useState } from 'react'
import { Bell, CheckCheck, Inbox, X } from 'lucide-react'
import { Link, useLocation } from 'react-router-dom'
import { api, date, type Notice } from './api'
import { Empty, ErrorText, Loading, useData, useText } from './ui'

const filters = {all:'All notifications',unread:'Unread',updates:'Complaint updates',assignments:'Assignments',
  alerts:'Alerts',resolutions:'Resolutions',account:'Account notifications'}
const preferences:Record<string,string> = {registration:'Registration confirmations',updates:'Complaint updates',
  progress:'Officer progress updates',assignments:'Assignments',deadlines:'Deadline reminders',
  resolutions:'Resolutions',feedback:'Feedback notifications',summaries:'Administrative summaries'}
type Feed = { items:Notice[]; unread:number; more:boolean }

export function Notifications({preview=false}:{preview?:boolean}) {
  const t=useText(), location=useLocation()
  const [page,setPage]=useState(1),[filter,setFilter]=useState('all')
  const [feed,setFeed]=useState<Feed>(), [error,fail]=useState(''), [busy,working]=useState(false)
  const panel=useRef<HTMLElement>(null)
  useEffect(()=>{
    panel.current?.hidePopover?.()
    let controller: AbortController | undefined
    function load(){
      if(document.hidden)return
      controller?.abort()
      const request=new AbortController()
      controller=request
      api<Feed>('/notifications?size='+(preview?5:15)+'&page='+page+'&category='+filter,{signal:request.signal})
        .then(data=>{if(!request.signal.aborted){setFeed(data);fail(''); if(!data.items.length&&page>1)setPage(page-1)}})
        .catch(err=>{if(!request.signal.aborted)fail(err.message)})
    }
    load()
    const timer=setInterval(load,60000)
    document.addEventListener('visibilitychange',load)
    window.addEventListener('civictrace-notifications',load)
    return ()=>{clearInterval(timer);controller?.abort();document.removeEventListener('visibilitychange',load)
      window.removeEventListener('civictrace-notifications',load)}
  },[location.key,preview,page,filter])
  async function mark(id?:number){
    if(busy)return
    working(true)
    try{
      await api('/notifications'+(id?'?notification_id='+id:''),{method:'PATCH'})
      window.dispatchEvent(new Event('civictrace-notifications'))
    }catch(err){fail((err as Error).message)}finally{working(false)}
  }
  const count=feed?.unread??0
  const list=<>
    <div className="inbox-tools"><small>{count} {t('unread')}</small>
      <button className="button secondary compact" disabled={!count||busy} onClick={()=>mark()}><CheckCheck size={16}/>{t('Mark all as read')}</button></div>
    {!preview && <div className="filter-chips">{Object.entries(filters).map(([key,label])=>
      <button key={key} aria-pressed={filter===key} onClick={()=>{setPage(1);setFilter(key)}}>{t(label)}</button>)}</div>}
    <ErrorText message={t(error)}/>
    {!feed&&!error&&<Loading/>}
    {feed&&(feed.items.length ? <ul className="notice-list">{feed.items.map(item=>
      <li key={item.id} data-tone={item.tone} className={item.read?'seen':''}>
        <span className="notice-dot"/><div>
          <Link to={item.complaint_id?'/workspace/complaints/'+item.complaint_id:item.category==='account'?'/workspace/settings':'/workspace/complaints'}
            onClick={()=>{if(!item.read)mark(item.id)}}>{item.reference&&!item.message.startsWith(item.reference)&&<>{item.reference} · </>}{item.message.split(' · ').map(text=>t(text)).join(' · ')}</Link>
          <small>{date(item.created_at)}</small>
        </div>
        {!item.read&&<button className="icon-button" title={t('Mark as read')} aria-label={t('Mark as read')}
          disabled={busy} onClick={()=>mark(item.id)}><CheckCheck size={16}/></button>}
      </li>)}</ul> : <Empty><Inbox size={20}/>{t('No notifications here yet.')}</Empty>)}
    {preview ? <Link to="/workspace/notifications">{t('View all notifications')} →</Link> :
      (page>1||feed?.more)&&<div className="inbox-tools">
        <button disabled={page===1} onClick={()=>setPage(page-1)}>{t('Back')}</button>
        <span>{page}</span><button disabled={!feed?.more} onClick={()=>setPage(page+1)}>{t('Next')}</button>
      </div>}
  </>
  if(!preview)return <><div className="work-heading"><h1>{t('Notifications')}</h1></div><section className="panel block">{list}</section></>
  return <>
    <Link className="icon-button notification-button" to="/workspace/notifications" aria-controls="inbox"
      onClick={e=>{if(panel.current?.togglePopover&&!e.ctrlKey&&!e.metaKey){e.preventDefault();panel.current.togglePopover()}}}
      aria-label={t('Notifications')+', '+count+' '+t('unread')}><Bell size={19}/>{count>0&&<b>{count>99?'99+':count}</b>}</Link>
    <section className="profile-card inbox-preview" id="inbox" popover="auto" ref={panel} aria-label={t('Recent notifications')}>
      <div className="profile-title"><h2>{t('Notifications')}</h2><button className="icon-button" popoverTarget="inbox" popoverTargetAction="hide" aria-label={t('Close')}><X size={17}/></button></div>
      {list}
    </section>
  </>
}

export function EmailPreferences(){
  const t=useText()
  const {data,error}=useData<{enabled:boolean;preferences:Record<string,boolean>}>('/email-preferences')
  const [values,change]=useState<Record<string,boolean>>({})
  const [busy,working]=useState(false),[message,done]=useState(''),[failure,fail]=useState('')
  useEffect(()=>{if(data)change(data.preferences)},[data])
  async function save(){
    working(true);fail('')
    try{await api('/email-preferences',{method:'PUT',body:JSON.stringify(values)});done('Preferences saved')}
    catch(err){fail((err as Error).message)}finally{working(false)}
  }
  return <section className="panel block mail-settings"><h2>{t('Email notifications')}</h2>
    <p>{t('Security emails and in-app updates are independent of these settings.')}</p>
    {data&&!data.enabled&&<p className="notice">{t('Email delivery is unavailable. You can still save preferences.')}</p>}
    <ErrorText message={t(error||failure)}/>
    {!data&&!error&&<Loading/>}
    {Object.entries(values).map(([key,value])=><label key={key}>{t(preferences[key])}
      <input type="checkbox" role="switch" checked={value} disabled={busy} onChange={()=>{change({...values,[key]:!value});done('')}}/></label>)}
    <div className="action-buttons"><button disabled={busy||!data} className="button primary compact" onClick={save}>{t(busy?'Working…':'Save preferences')}</button>
      <span role="status">{t(message)}</span></div>
  </section>
}
