import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, type Page, type Segment, type Status } from '../api'
import WordPopup from '../components/WordPopup'
import { applyStatus, offsetOf, paragraphText } from '../lib/segments'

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
  // The clicked word: its segment, place on the page (key), element (to position the popup),
  // and the paragraph it's in plus where it starts (so the backend can find its sentence).
  const [selected, setSelected] = useState<Selected | null>(null)
  const closePopup = useCallback(() => setSelected(null), [])
  // After a word's status is saved, recolor every word on the page that shares its dictionary form.
  const recolor = useCallback((lemmas: { lemma: string; pos: string }[], status: Status) => {
    setPage((p) => p && { ...p, paragraphs: applyStatus(p.paragraphs, lemmas, status) })
  }, [])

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
              const select = (anchor: HTMLElement) =>
                setSelected({ key, segment: s, anchor, paragraph: paragraphText(segments), offset: offsetOf(segments, j) })
              return (
                <SegmentView
                  key={j}
                  segment={s}
                  selected={selected?.key === key}
                  onSelect={select}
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

      {selected && (
        <WordPopup
          key={`${page.start}-${selected.key}`} // a new word gets a fresh popup (and a new lookup)
          textId={page.text_id}
          segment={selected.segment}
          anchor={selected.anchor}
          paragraph={selected.paragraph}
          offset={selected.offset}
          onStatus={recolor}
          onClose={closePopup}
        />
      )}
    </main>
  )
}

interface Selected {
  key: string
  segment: Segment
  anchor: HTMLElement
  paragraph: string
  offset: number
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
