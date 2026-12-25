import { useCallback, useEffect, useRef, useState } from 'react'

/** Server state, refreshed every 400 ms. All changes go through `send`. */
export function useDemo() {
  const [state, setState] = useState(null)
  const [offline, setOffline] = useState(false)
  const sent = useRef(0)
  const seen = useRef(0)

  const send = useCallback(async (path, body) => {
    const mine = ++sent.current
    try {
      const res = await fetch(path, body && {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      })
      if (!res.ok) return
      const data = await res.json()
      if (mine > seen.current) { // never paint an older answer over a newer one
        seen.current = mine
        setState(data)
        setOffline(false)
      }
    } catch {
      setOffline(true)
    }
  }, [])

  useEffect(() => {
    let timer
    let stopped = false
    const poll = async () => {
      await send('/api/state')
      if (!stopped) timer = setTimeout(poll, 400)
    }
    poll()
    return () => { stopped = true; clearTimeout(timer) }
  }, [send])

  return { state, offline, send }
}
