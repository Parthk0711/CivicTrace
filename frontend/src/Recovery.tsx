import { useContext, useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { KeyRound, MailCheck, ShieldCheck } from 'lucide-react'
import { api, type User } from './api'
import { AppContext, ErrorText, useText } from './ui'
import { PublicNav } from './Public'
import { Password } from './Challenge'

export type Pending = {ticket: string; retry_after: number; verification_required: true}
export function remember(data: Pending, email: string) {
  const [name, domain] = email.split('@')
  sessionStorage.setItem('ct-pending', JSON.stringify({ ticket: data.ticket, masked: name[0]+'•••@'+domain,
    retry: Date.now()+data.retry_after*1000 }))
}

export function Recovery({ reset=false }: { reset?:boolean }) {
  const t=useText(), navigate=useNavigate()
  const {setUser}=useContext(AppContext)
  const [token]=useState(()=>new URLSearchParams(window.location.hash.slice(1)).get('token'))
  useEffect(()=>{if(reset) window.history.replaceState(null,'','/reset-password')},[reset])
  const [email,emailChange]=useState('')
  const [password,change]=useState('')
  const [confirmation,confirm]=useState('')
  const [busy,working]=useState(false)
  const [error,fail]=useState('')
  const [message,done]=useState('')
  const invalid=reset && (!token || error.includes('expired'))
  const score=Number(password.length>=8)+Number(password.length>=12)+Number(/\d/.test(password))+Number(/[^\p{L}\d]/u.test(password))
  async function submit(e: FormEvent){
    e.preventDefault()
    if(busy)return
    working(true);fail('')
    try {
      if(reset) {
        await api('/reset-password',{method:'POST',body:JSON.stringify({token,password,confirmation})})
        sessionStorage.removeItem('ct-token'); setUser(null)
        navigate('/login',{replace:true,state:{changed:true}})
      } else {
        const result=await api<{message:string}>('/forgot-password',{method:'POST',body:JSON.stringify({email})})
        done(result.message)
      }
    }catch(err){fail((err as Error).message)}finally{working(false)}
  }
  return <><PublicNav/><main id="main" className="auth-page"><div className="auth-card panel">
    <div className="module-icon"><KeyRound/></div><h1>{t(reset?'Reset password':'Forgot password?')}</h1>
    {invalid ? <p role="alert">{t('This link has expired or is invalid. Request another link.')}</p> :
      message ? <p className="notice" role="status">{t(message)}</p> :
      <form className="form-grid" onSubmit={submit}>
        <ErrorText message={t(error)}/>
        {reset ? <>
          <Password label="Password" fresh value={password} change={change}/>
          <label>{t('Password strength')} · {t(score<2?'Weak':score<4?'Fair':'Strong')}
            <meter min={0} max={4} value={score}/></label>
          <Password label="Confirm password" fresh value={confirmation} change={confirm}/>
          <div aria-live="polite"><p>{password.length>=8?'✓':'○'} {t('Use 8–128 characters.')}</p>
            <p>{password && password===confirmation?'✓ '+t('Passwords match'):'○ '+t('Passwords do not match.')}</p></div>
        </> : <><p>{t('Enter the email you registered with.')}</p><label>{t('Registered email')}<input required type="email" autoComplete="email" value={email} onChange={e=>emailChange(e.target.value)}/></label></>}
        <button className="button primary" disabled={busy || (reset && (password!==confirmation || password.length<8))}>{t(busy?'Working…':reset?'Update password':'Request reset link')}</button>
      </form>}
    {reset && <p><Link to="/forgot-password">{t('Request another link')}</Link></p>}
    <p><Link to="/login">{t('Back to sign in')}</Link></p>
  </div></main></>
}

export function VerifyEmail(){
  const t=useText(), navigate=useNavigate()
  const {setUser}=useContext(AppContext)
  const [pending,setPending]=useState(()=>JSON.parse(sessionStorage.getItem('ct-pending')||'null'))
  const [digits,update]=useState<string[]>(Array(6).fill(''))
  const [busy,working]=useState(false), [success,finish]=useState(false)
  const [error,fail]=useState('')
  const [clock,tick]=useState(Date.now())
  const inputs=useRef<(HTMLInputElement|null)[]>([])
  const left=Math.max(0,Math.ceil(((pending?.retry||0)-clock)/1000))
  useEffect(()=>{
    if(success){const timer=setTimeout(()=>navigate('/workspace',{replace:true}),1300);return ()=>clearTimeout(timer)}
    const id=setInterval(()=>tick(Date.now()),1000);return ()=>clearInterval(id)
  },[success,navigate])
  function fill(i:number,value:string) {
    const code=value.replace(/\D/g,'').slice(0,6)
    if(code.length===6)i=0
    const next=[...digits]
    if(!code)next[i]=''
    else Array.from(code).slice(0,6-i).forEach((d,n)=>next[i+n]=d)
    update(next); inputs.current[Math.min(5,i+code.length)]?.focus()
  }
  async function submit(resend=false){
    if(busy)return
    working(true);fail('')
    try{
      const body=JSON.stringify({ticket:pending.ticket,code:resend?undefined:digits.join('')})
      if(resend){
        const result=await api<Pending>('/resend-code',{method:'POST',body})
        const next={...pending,ticket:result.ticket,retry:Date.now()+60000}
        sessionStorage.setItem('ct-pending',JSON.stringify(next));setPending(next)
        update(Array(6).fill(''));inputs.current[0]?.focus()
      } else {
        const session=await api<{access_token:string;user:User}>('/verify-email',{method:'POST',body})
        sessionStorage.setItem('ct-token',session.access_token);sessionStorage.removeItem('ct-pending')
        setUser(session.user);finish(true)
      }
    }catch(err){fail((err as Error).message)}finally{working(false)}
  }
  return <><PublicNav/><main id="main" className="auth-page"><div className="auth-card panel">
    <div className="module-icon">{success?<ShieldCheck/>:<MailCheck/>}</div>
    <h1 aria-live="polite">{t(success?'Email verified':'Verify your email')}</h1>
    {!success && (pending ? <form className="form-grid" onSubmit={e=>{e.preventDefault();submit()}}>
      <p>{t('Enter the six-digit code for')} <bdi>{pending.masked}</bdi>. {t('Valid for 10 minutes.')}</p>
      <ErrorText message={t(error)}/>
      <div className="otp-row" onPaste={e=>{e.preventDefault();fill(0,e.clipboardData.getData('text'))}}>
        {digits.map((d,i)=><input key={i} aria-label={t('Digit')+' '+(i+1)} autoComplete={i===0?'one-time-code':'off'}
          inputMode="numeric" value={d} ref={el=>{inputs.current[i]=el}} onFocus={e=>e.target.select()}
          onChange={e=>fill(i,e.target.value)} onKeyDown={e=>{
            if((e.key==='Backspace'&&!d)||e.key==='ArrowLeft')inputs.current[i-1]?.focus()
            if(e.key==='ArrowRight')inputs.current[i+1]?.focus()
          }}/>)}
      </div>
      <button className="button primary" disabled={busy||digits.join('').length!==6}>{t(busy?'Working…':'Verify email')}</button>
      <button type="button" disabled={busy||left>0} onClick={()=>submit(true)}>{t('Resend code')} {left>0 && '('+left+'s)'}</button>
      <Link to="/register">{t('Edit email address')}</Link>
    </form> : <><p>{t('Return to your registration tab or start again.')}</p><Link to="/register">{t('Create an account')}</Link></>)}
  </div></main></>
}
