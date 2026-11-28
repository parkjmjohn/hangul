import { useEffect, useState } from 'react'

type Status = 'checking' | 'ok' | 'down'

export default function App() {
  const [backend, setBackend] = useState<Status>('checking')

  useEffect(() => {
    fetch('/api/health')
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then(() => setBackend('ok'))
      .catch(() => setBackend('down'))
  }, [])

  return (
    <main>
      <h1>한글</h1>
      <p>Reading &amp; review</p>
      <p className={`status status-${backend}`}>
        Backend: {backend === 'checking' ? 'checking…' : backend === 'ok' ? 'connected' : 'not reachable'}
      </p>
    </main>
  )
}
