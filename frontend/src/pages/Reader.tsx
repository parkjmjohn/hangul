import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, type Page, type Segment } from '../api'
import WordPopup from '../components/WordPopup'

const SIZES = [100, 200, 300, 500, 800]
const SIZE_KEY = 'hangul.wordsPerPage'

function loadSize(): number {
  try {
    const saved = Number(localStorage.getItem(SIZE_KEY))
    return SIZES.includes(saved) ? saved : 300
  } catch {
    return 300
  }
}

export default function Reader() {
  const id = Number(useParams().id)
  const [size, setSize] = useState(loadSize)
  const [page, setPage] = useState<Page | null>(null)
  const [error, setError] = useState<string | null>(null)
  // The clicked word: which segment, its place on the page (key), and its element (to position the popup).
  const [selected, setSelected] = useState<{ key: string; segment: Segment; anchor: HTMLElement } | null>(null)
  const closePopup = useCallback(() => setSelected(null), [])

  const load = useCallback(
    async (where: { page?: number; at?: number }, pageSize: number) => {
      try {
        const next = await api.getPage(id, pageSize, where)
        setPage(next)
        setSelected(null)
        setError(null)
        window.scrollTo(0, 0)
        api.savePosition(id, next.start).catch(() => {}) // losing the bookmark isn't worth an error
      } catch (e) {
        setError((e as Error).message)
      }
    },
    [id],
  )

  // First load: the page containing the saved position.
  useEffect(() => {
    load({}, loadSize())
  }, [load])

  const changeSize = (next: number) => {
    setSize(next)
    try {
      localStorage.setItem(SIZE_KEY, String(next))
    } catch {
      // Storage can be unavailable (private window); the setting just won't persist.
    }
    if (page) load({ at: page.start }, next)
  }

  const go = useCallback(
    (delta: number) => {
      if (!page) return
      const target = page.page + delta
      if (target >= 0 && target < page.page_count) load({ page: target }, size)
    },
    [page, size, load],
  )

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return
      if (e.key === 'ArrowRight') go(1)
      if (e.key === 'ArrowLeft') go(-1)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [go])

  if (error) return <main><p className="error">{error}</p><Link to="/">Back to library</Link></main>
  if (!page) return <main><p className="muted">Loading…</p></main>

  return (
    <main className="reader">
      <div className="reader-bar">
        <h1>{page.title}</h1>
        <label className="muted">
          Words per page{' '}
          <select value={size} onChange={(e) => changeSize(Number(e.target.value))}>
            {SIZES.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </label>
      </div>

      <article lang="ko">
        {page.paragraphs.map((segments, i) => (
          <p key={`${page.start}-${i}`}>
            {segments.map((s, j) => {
              const key = `${i}-${j}`
              return (
                <SegmentView
                  key={j}
                  segment={s}
                  selected={selected?.key === key}
                  onSelect={(anchor) => setSelected({ key, segment: s, anchor })}
                />
              )
            })}
          </p>
        ))}
      </article>

      <nav className="pager">
        <button onClick={() => go(-1)} disabled={page.page === 0}>← Previous</button>
        <span className="muted">Page {page.page + 1} of {page.page_count}</span>
        <button onClick={() => go(1)} disabled={page.page === page.page_count - 1}>Next →</button>
      </nav>

      {selected && <WordPopup segment={selected.segment} anchor={selected.anchor} onClose={closePopup} />}
    </main>
  )
}

interface SegmentProps {
  segment: Segment
  selected: boolean
  onSelect: (anchor: HTMLElement) => void
}

function SegmentView({ segment, selected, onSelect }: SegmentProps) {
  if (segment.kind !== 'word') return <>{segment.text}</>
  return (
    <span
      className={`w w-${segment.status}${selected ? ' w-selected' : ''}`}
      onClick={(e) => onSelect(e.currentTarget)}
    >
      {segment.text}
    </span>
  )
}
