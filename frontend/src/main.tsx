import { useEffect, useState, type FormEvent } from 'react'
import { createRoot } from 'react-dom/client'
import { ArrowRight, ShieldCheck } from 'lucide-react'
import { BrowserRouter, Link, Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { api, type User } from './api'
import { Detail } from './Detail'
import { Demo, Landing, PublicNav, Transparency } from './Public'
import { Report } from './Report'
import { Admin, Complaints, Notifications, Overview, Preferences, Workspace } from './Workspace'
import { AppContext, ErrorText, Loading, Toast, useData } from './ui'
import '@fontsource-variable/inter'
import '@fontsource-variable/space-grotesk'
import './style.css'

function Auth({ register = false, setUser, user }: { register?: boolean; setUser: (user: User | null) => void; user: User | null }) {
  const location = useLocation()
  const navigate = useNavigate()
  const { data } = useData<{ demo: boolean }>('/health')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const destination = location.state?.from?.startsWith('/workspace') ? location.state.from : '/workspace'
  if (user) return <Navigate to={destination} replace/>
  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      if (register) await api('/register', { method: 'POST', body: JSON.stringify({ email, password, name }) })
      const result = await api<{ access_token: string; user: User }>('/login', { method: 'POST', body: JSON.stringify({ email, password }) })
      sessionStorage.setItem('ct-token', result.access_token)
      setUser(result.user)
      navigate(destination, { replace: true })
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }
  return <><PublicNav/><main id="main" className="auth-page"><div className="auth-card panel"><div className="module-icon"><ShieldCheck size={24}/></div><h1>{register ? 'Create an account' : 'Sign in to CivicTrace'}</h1><p>{register ? 'Create a citizen account to report and track civic issues.' : 'Open your grievance accountability workspace.'}</p>
  <form className="form-grid" onSubmit={submit}><ErrorText message={error}/>{register && <label>Full name<input value={name} onChange={event => setName(event.target.value)} required minLength={2} maxLength={100} autoComplete="name"/></label>}
  <label>Email<input type="email" required value={email} onChange={event => setEmail(event.target.value)} autoComplete="username"/></label><label>Password<input type="password" required minLength={8} maxLength={128} value={password} onChange={event => setPassword(event.target.value)} autoComplete={register ? 'new-password' : 'current-password'}/></label><button className="button primary" disabled={busy} type="submit">{busy ? 'Working…' : register ? 'Create account' : 'Sign in'}<ArrowRight size={18}/></button></form>
  <p>{register ? 'Already registered?' : 'New to CivicTrace?'} <Link to={register ? '/login' : '/register'} state={location.state}>{register ? 'Sign in' : 'Create an account'}</Link></p>
  {data?.demo && !register && <details><summary>Local demo accounts</summary><p>Choose a synthetic role to fill in its email. Enter the password configured by the demo operator.</p><div className="action-buttons">{['citizen','officer','sanitation','supervisor','admin'].map(role => <button key={role} className="button secondary compact" type="button" onClick={() => { setEmail(`${role}@civictrace.test`); setPassword('') }}>{role}</button>)}</div><Link to="/demo">Read the walkthrough</Link></details>}
  </div></main></>
}
function ReportRoute({ user }: { user: User | null }) {
  return user?.role === 'citizen' ? <Report/> : <Navigate to="/workspace" replace/>
}
function App() {
  const [user, setUser] = useState<User | null>(null)
  const [checking, setChecking] = useState(!!sessionStorage.getItem('ct-token'))
  const [language, setLanguage] = useState(localStorage.getItem('ct-language') || 'en')
  const [toast, setToast] = useState('')
  const location = useLocation()
  useEffect(() => {
    if (!sessionStorage.getItem('ct-token')) return
    api<User>('/me').then(setUser).catch(() => sessionStorage.removeItem('ct-token')).finally(() => setChecking(false))
  }, [])
  useEffect(() => {
    if (!toast) return
    const timer = setTimeout(() => setToast(''), 4400)
    return () => clearTimeout(timer)
  }, [toast])
  useEffect(() => { document.documentElement.lang = language; localStorage.setItem('ct-language', language) }, [language])
  useEffect(() => { if (!location.hash) window.scrollTo(0, 0) }, [location.pathname, location.hash])
  return <AppContext.Provider value={{ user, setUser, language, changeLanguage: setLanguage, toast: setToast }}>
  <a className="skip-link" href="#main">Skip to content</a>
  {checking && location.pathname.startsWith('/workspace') ? <main id="main" className="shell section"><Loading/></main> : <Routes>
    <Route path="/" element={<Landing/>}/><Route path="/transparency" element={<Transparency/>}/><Route path="/demo" element={<Demo/>}/>
    <Route path="/login" element={<Auth key="login" user={user} setUser={setUser}/>}/><Route path="/register" element={<Auth key="register" register user={user} setUser={setUser}/>}/>
    <Route path="/workspace" element={<Workspace/>}><Route index element={<Overview/>}/><Route path="report" element={<ReportRoute user={user}/>}/>
      <Route path="complaints" element={<Complaints/>}/><Route path="complaints/:id" element={<Detail/>}/><Route path="track" element={<Complaints tracking/>}/>
      <Route path="notifications" element={<Notifications/>}/><Route path="settings" element={<Preferences/>}/><Route path="lens" element={<Overview lens/>}/><Route path="admin" element={<Admin/>}/>
    </Route><Route path="*" element={<><PublicNav/><main className="shell section" id="main"><h1>Page not found</h1><Link className="button primary" to="/">Return home</Link></main></>}/>
  </Routes>}<Toast value={toast}/></AppContext.Provider>
}
createRoot(document.getElementById('root')!).render(<BrowserRouter><App/></BrowserRouter>)
