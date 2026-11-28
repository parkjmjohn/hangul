import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, type TextSummary } from '../api'

export default function Library() {
  const [texts, setTexts] = useState<TextSummary[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  const refresh = () =>
    api.listTexts().then(setTexts).catch((e: Error) => setError(e.message))

  useEffect(() => {
    refresh()
  }, [])

  const remove = async (text: TextSummary) => {
    if (!window.confirm(`Delete “${text.title}”? This can't be undone.`)) return
    try {
      await api.deleteText(text.id)
      refresh()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  return (
    <main>
      <h1>Library</h1>
      {error && <p className="error">{error}</p>}

      {texts === null && !error && <p className="muted">Loading…</p>}
      {texts?.length === 0 && <p className="muted">No texts yet. Add one below.</p>}
      {texts && texts.length > 0 && (
        <ul className="text-list">
          {texts.map((t) => (
            <li key={t.id}>
              <Link to={`/read/${t.id}`} className="text-title">{t.title}</Link>
              <span className="muted">
                {t.word_count.toLocaleString()} words · {progress(t)}% read
              </span>
              <button className="link danger" onClick={() => remove(t)}>Delete</button>
            </li>
          ))}
        </ul>
      )}

      <AddText onAdded={refresh} />
    </main>
  )
}

function progress(t: TextSummary): number {
  return t.chunk_count ? Math.round((t.position / t.chunk_count) * 100) : 0
}

function AddText({ onAdded }: { onAdded: () => void }) {
  const [mode, setMode] = useState<'paste' | 'upload'>('paste')
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // For uploads, the extracted text is shown for review before saving.
  const [previewing, setPreviewing] = useState(false)

  const reset = () => {
    setTitle('')
    setBody('')
    setPreviewing(false)
    setError(null)
  }

  const upload = async (file: File | undefined) => {
    if (!file) return
    setBusy(true)
    setError(null)
    try {
      const preview = await api.previewUpload(file)
      setTitle(preview.title)
      setBody(preview.body)
      setPreviewing(true)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const save = async () => {
    setBusy(true)
    setError(null)
    try {
      await api.createText(title, body)
      reset()
      onAdded()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const showEditor = mode === 'paste' || previewing

  return (
    <section className="add-text">
      <h2>Add a text</h2>
      <div className="tabs">
        {(['paste', 'upload'] as const).map((m) => (
          <button key={m} className={mode === m ? 'tab active' : 'tab'} onClick={() => { setMode(m); reset() }}>
            {m === 'paste' ? 'Paste' : 'Upload .txt / .pdf'}
          </button>
        ))}
      </div>

      {mode === 'upload' && !previewing && (
        <input type="file" accept=".txt,.pdf" disabled={busy} onChange={(e) => upload(e.target.files?.[0])} />
      )}

      {showEditor && (
        <>
          {previewing && <p className="muted">Check the extracted text below. You can fix it before saving.</p>}
          <input placeholder="Title" value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} />
          <textarea
            placeholder="Paste Korean text here…"
            value={body}
            rows={12}
            onChange={(e) => setBody(e.target.value)}
          />
          <div className="actions">
            <button onClick={save} disabled={busy || !title.trim() || !body.trim()}>
              {busy ? 'Saving…' : 'Save'}
            </button>
            {previewing && <button className="link" onClick={reset}>Choose another file</button>}
          </div>
        </>
      )}

      {busy && mode === 'upload' && !previewing && <p className="muted">Reading file…</p>}
      {error && <p className="error">{error}</p>}
    </section>
  )
}
