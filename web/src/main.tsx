import { StrictMode, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import 'leaflet/dist/leaflet.css'
import './index.css'
import App from './App.tsx'
import { auth, type User } from './api'
import { AuthPage } from './pages/AuthPage'
import { BrandMark } from './pages/Brand'
import { Landing } from './pages/Landing'
import { ResetPage } from './pages/ResetPage'
import { supabase } from './supa'
import { navigate, useLocation } from './router'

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
    if (!inApp && !['/login', '/signup', '/reset'].includes(path) && (user || path !== '/')) navigate(user ? '/app' : '/', true)
  }, [user, path, search, inApp])
  useEffect(() => { if (path === '/') document.title = 'Sponsor Jobs: UK jobs from licensed visa sponsors' }, [path])

  if (user === undefined || (inApp && !user)) {
    return <div className="grid h-dvh place-items-center" aria-busy="true"><span className="animate-pulse"><BrandMark size={40} /></span></div>
  }
  if (path === '/reset') return <ResetPage onAuthed={setUser} />
  if (path === '/login' || path === '/signup') return <AuthPage mode={path === '/login' ? 'login' : 'signup'} search={search} onAuthed={setUser} />
  if (inApp && user) return (
    <App key={user.id} user={user} onSignedOut={() => { setUser(null); navigate('/', true) }} />
  )
  if (path === '/' && !user) return <Landing />
  return <div className="grid h-dvh place-items-center" aria-busy="true"><span className="animate-pulse"><BrandMark size={40} /></span></div>
}

createRoot(document.getElementById('root')!).render(<StrictMode><Root /></StrictMode>)
