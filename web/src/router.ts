import { useEffect, useState } from 'react'

/** Tiny history router: real URLs (/, /login, /signup, /app) that the back button understands. */
export function navigate(to: string, replace = false) {
  if (to === location.pathname + location.search) return
  history[replace ? 'replaceState' : 'pushState'](null, '', to)
  window.dispatchEvent(new Event('locationchange'))
}

export function useLocation() {
  const [loc, setLoc] = useState(() => ({ path: location.pathname, search: location.search }))
  useEffect(() => {
    const on = () => {
      setLoc({ path: location.pathname, search: location.search })
      window.scrollTo(0, 0)
    }
    window.addEventListener('popstate', on)
    window.addEventListener('locationchange', on)
    return () => { window.removeEventListener('popstate', on); window.removeEventListener('locationchange', on) }
  }, [])
  return loc
}

/** A same-app link: ordinary <a href> (so ⌘-click and copying work), routed without a reload. */
export function linkProps(to: string) {
  return {
    href: to,
    onClick: (e: React.MouseEvent) => {
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return
      e.preventDefault(); navigate(to)
    },
  }
}
