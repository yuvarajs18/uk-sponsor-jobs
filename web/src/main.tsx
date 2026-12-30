import { StrictMode, useEffect, useState } from 'react'
import { createRoot, hydrateRoot } from 'react-dom/client'
import 'leaflet/dist/leaflet.css'
import './index.css'
import App from './App.tsx'
import { auth, type User } from './api'
import { AuthPage } from './pages/AuthPage'
import { BrandMark } from './pages/Brand'
import { publicPage } from './pages/publicPage'
import { ResetPage } from './pages/ResetPage'
import { supabase } from './supa'
import { navigate, useLocation } from './router'
import { pageFor } from './site'

/** A saved Supabase session means "probably signed in": show the spinner at / rather than flashing the landing page. */
const mayBeSignedIn = () => { try { return Object.keys(localStorage).some(k => /^sb-.+-auth-token/.test(k)) } catch { return false } }

function Root() {
  const { path, search } = useLocation()
  const [user, setUser] = useState<User | null | undefined>(undefined)  // undefined = still checking

  useEffect(() => { auth.me().then(r => setUser(r.user)).catch(() => setUser(null)) }, [])
  // With Supabase, signing out in another tab (or the session ending) signs this tab out too.
  useEffect(() => {
    let off = () => {}
    supabase().then(sb => {
      if (!sb) return
      const { data } = sb.auth.onAuthStateChange(ev => {
        if (ev === 'SIGNED_OUT') setUser(null)
        if (ev === 'SIGNED_IN' && location.pathname !== '/reset') auth.me().then(r => r.user && setUser(u => u ?? r.user)).catch(() => {})
      })
      off = () => data.subscription.unsubscribe()
    })
    return () => off()
  }, [])
  useEffect(() => {
    const out = () => { setUser(null); navigate(`/login?next=${encodeURIComponent(location.pathname + location.search)}`, true) }
    window.addEventListener('signedout', out)
    return () => window.removeEventListener('signedout', out)
  }, [])

  const inApp = path === '/app' || path.startsWith('/app/')
  // Route guards: the dashboard needs an account; sign-in pages don't make sense when signed in.
  useEffect(() => {
    if (user === undefined) return
    if (inApp && !user) navigate(`/login?next=${encodeURIComponent(path + search)}`, true)
    if ((path === '/login' || path === '/signup') && user) navigate('/app', true)
    // Signed out, the site starts at the landing page; signed in, at your Home.
    if (!inApp && !['/login', '/signup', '/reset'].includes(path) && (path === '/' ? user : !pageFor(path))) navigate(user ? '/app' : '/', true)
  }, [user, path, search, inApp])
  useEffect(() => { const page = pageFor(path); if (page) document.title = page.title }, [path])

  // Public pages show straight away, before we know who's visiting.
  if (path === '/' ? !user && (user === null || !mayBeSignedIn()) : pageFor(path)) return publicPage(path)
  if (user === undefined || (inApp && !user)) {
    return <div className="grid h-dvh place-items-center" aria-busy="true"><span className="animate-pulse"><BrandMark size={40} /></span></div>
  }
  if (path === '/reset') return <ResetPage onAuthed={setUser} />
  if (path === '/login' || path === '/signup') return <AuthPage mode={path === '/login' ? 'login' : 'signup'} search={search} onAuthed={setUser} />
  if (inApp && user) return (
    <App key={user.id} user={user} onSignedOut={() => { setUser(null); navigate('/', true) }} />
  )
  return <div className="grid h-dvh place-items-center" aria-busy="true"><span className="animate-pulse"><BrandMark size={40} /></span></div>
}

const el = document.getElementById('root')!
const root = <StrictMode><Root /></StrictMode>
// Public pages arrive as finished HTML, so React picks up what's there instead of drawing it again.
if (el.hasChildNodes() && !(location.pathname === '/' && mayBeSignedIn())) hydrateRoot(el, root)
else createRoot(el).render(root)
