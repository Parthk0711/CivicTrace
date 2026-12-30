import { useEffect, useRef, useState } from 'react'
import { Eye, EyeOff, RotateCcw } from 'lucide-react'
import { api } from './api'
import { ErrorText, useText } from './ui'

type Settings = { enabled: boolean; site_key: string | null }
type Turnstile = { render: (node: HTMLElement, options: object) => string; remove: (id: string) => void }
declare global { interface Window { turnstile?: Turnstile } }
let loading: Promise<Turnstile> | undefined
function loadWidget() {
  if (window.turnstile) return Promise.resolve(window.turnstile)
  if (!loading) loading = new Promise<Turnstile>((resolve, reject) => {
    const script = document.createElement('script')
    const timeout = window.setTimeout(() => reject(new Error()), 15000)
    script.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit'
    script.async = true
    script.onload = () => { clearTimeout(timeout); window.turnstile ? resolve(window.turnstile) : reject(new Error()) }
    script.onerror = () => { clearTimeout(timeout); reject(new Error()) }
    document.head.appendChild(script)
  }).catch(error => { loading = undefined; throw error })
  return loading
}
export function useChallenge() {
  const [token, setToken] = useState<string | null>(null)
  const [revision, setRevision] = useState(0)
  return { token, ready: token !== null, setToken, revision,
    reset: () => { setToken(null); setRevision(n => n + 1) } }
}
export function Challenge({ challenge, action }: { challenge: ReturnType<typeof useChallenge>; action: 'register'|'login'|'complaint' }) {
  const ref = useRef<HTMLDivElement>(null)
  const [error, setError] = useState('')
  const t = useText()
  const { revision, setToken } = challenge
  useEffect(() => {
    let stopped = false, widget: string | undefined
    setError('')
    setToken(null)
    function fail(message: string) {
      if (!stopped) { setToken(null); setError(message) }
    }
    api<Settings>('/config').then(async config => {
      if (stopped) return
      if (config.enabled === false) { setToken(''); return }
      if (!config.site_key) throw new Error()
      const provider = await loadWidget()
      if (stopped || !ref.current) return
      widget = provider.render(ref.current, {
        sitekey: config.site_key, action, size: ref.current.clientWidth < 310 ? 'compact' : 'flexible',
        theme: document.documentElement.dataset.theme || 'auto', 'response-field': false,
        callback: (value: string) => { if (!stopped && value) { setToken(value); setError('') } },
        'expired-callback': () => fail('CHALLENGE_EXPIRED'),
        'timeout-callback': () => fail('CHALLENGE_EXPIRED'),
        'error-callback': () => { fail('CHALLENGE_FAILED'); return true },
      })
    }).catch(() => fail('CHALLENGE_UNAVAILABLE'))
    return () => { stopped = true; if (widget !== undefined) window.turnstile?.remove(widget) }
  }, [action, revision, setToken])
  return <div className="challenge"><div ref={ref}/>{error && <><ErrorText message={t(error)}/><button type="button" className="button secondary compact" onClick={challenge.reset}><RotateCcw size={16}/>{t('Retry')}</button></>}</div>
}

export function Password({ label, value, change, fresh }: { label: string; value: string; change: (next: string) => void; fresh: boolean }) {
  const [visible, setVisible] = useState(false)
  const t = useText()
  const id = label === 'Password' ? 'password' : 'confirmation'
  return <div className="password-field"><label htmlFor={id}>{t(label)}</label><div>
    <input id={id} name={id} type={visible ? 'text' : 'password'} required minLength={8} maxLength={128}
      autoComplete={fresh ? 'new-password' : 'current-password'} value={value} onChange={e => change(e.target.value)}/>
    <button type="button" aria-controls={id} aria-label={t(visible ? 'Hide password' : 'Show password') + ' · ' + t(label)} onClick={() => setVisible(!visible)}>
      {visible ? <EyeOff size={19}/> : <Eye size={19}/>}
    </button></div></div>
}
