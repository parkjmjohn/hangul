import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, type Page, type Segment, type Status } from '../api'
import WordPopup from '../components/WordPopup'
import { applyStatus, newLemmas, offsetOf, paragraphText } from '../lib/segments'

const SIZES = [100, 200, 300, 500, 800]
const SIZE_KEY = 'hangul.wordsPerPage'
const loadSize = () => Number(loadSetting(SIZE_KEY, (v) => SIZES.includes(Number(v)), '300'))

// Size of the reading text only (in rem: times the browser's base size); the popup and buttons stay the same.
const FONT = { min: 0.9, max: 2.4, step: 0.05, default: 1.2 }
const FONT_KEY = 'hangul.fontSize'
const loadFont = () =>
  Number(loadSetting(FONT_KEY, (v) => Number(v) >= FONT.min && Number(v) <= FONT.max, String(FONT.default)))

// Settings are remembered in the browser. Storage can be unavailable (private window), or hold
// something old or edited by hand, so fall back to the default.
function loadSetting(key: string, valid: (saved: string) => boolean, fallback: string): string {
  try {
    const saved = localStorage.getItem(key)
    return saved !== null && valid(saved) ? saved : fallback
  } catch {
    return fallback
  }
}

function saveSetting(key: string, value: string) {
  try {
    localStorage.setItem(key, value)
  } catch {
    // The setting just won't persist.
  }
}

export default function Reader() {
  const id = Number(useParams().id)
  const [size, setSize] = useState(loadSize)
  const [font, setFont] = useState(loadFont)
  const [page, setPage] = useState<Page | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [finishing, setFinishing] = useState(false)
  const [finishError, setFinishError] = useState<string | null>(null) // shown under the button, keeps the page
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
        setFinishError(null)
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
    saveSetting(SIZE_KEY, String(next))
    if (page) load({ at: page.start }, next)
  }

  const changeFont = (next: number) => {
    setFont(next)
    saveSetting(FONT_KEY, String(next))
  }

  const go = useCallback(
    (delta: number) => {
      if (!page) return
      const target = page.page + delta
      if (target >= 0 && target < page.page_count) load({ page: target }, size)
    },
    [page, size, load],
  )

  // Finish page: every word you didn't mark is one you know. Then go on to the next page.
  const finish = async () => {
    if (!page) return
    const words = newLemmas(page.paragraphs)
    setFinishing(true)
    setFinishError(null)
    try {
      if (words.length > 0) await api.markKnown(words)
      if (page.page < page.page_count - 1) await load({ page: page.page + 1 }, size)
      else recolor(words, 'known') // last page: stay, and show the words as known
    } catch (e) {
      setFinishError((e as Error).message)
    } finally {
      setFinishing(false)
    }
  }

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
        <div className="reader-settings">
          <label className="muted">
            Words per page{' '}
            <select value={size} onChange={(e) => changeSize(Number(e.target.value))}>
              {SIZES.map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
          </label>
          <label className="muted font-slider">
            Text size
            <span className="font-small" aria-hidden>가</span>
            <input
              type="range"
              min={FONT.min}
              max={FONT.max}
              step={FONT.step}
              value={font}
              onChange={(e) => changeFont(Number(e.target.value))}
            />
            <span className="font-large" aria-hidden>가</span>
          </label>
        </div>
      </div>

      <article lang="ko" style={{ fontSize: `${font}rem` }}>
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

      <div className="finish">
        <button onClick={finish} disabled={finishing}>
          {page.page < page.page_count - 1 ? '✓ Finish page →' : '✓ Finish page'}
        </button>
        <p className="muted">Marks the words you didn't click as known.</p>
        {finishError && <p className="error">Couldn't finish the page: {finishError}</p>}
      </div>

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
