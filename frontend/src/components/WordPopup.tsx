import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { api, type Lookup, type Segment } from '../api'

interface Props {
  segment: Segment
  anchor: HTMLElement // the clicked word on the page
  paragraph: string // the paragraph the word is in
  offset: number // where the word starts in the paragraph
  onClose: () => void
}

type Result = { state: 'loading' } | { state: 'done'; lookup: Lookup } | { state: 'error'; message: string }

const GAP = 6 // px between the word and the popup
const MARGIN = 8 // px the popup keeps from the window edges

export default function WordPopup({ segment, anchor, paragraph, offset, onClose }: Props) {
  const ref = useRef<HTMLDivElement>(null)
  const [result, setResult] = useState<Result>({ state: 'loading' })
  const [attempt, setAttempt] = useState(0) // bumped by Retry to run the lookup again

  // Ask Claude about the word. The popup is re-created for each new word, so this runs once per word
  // (plus once per Retry).
  useEffect(() => {
    let current = true // false once this popup closes or retries, so a late answer is ignored
    const hints = segment.lemmas?.map((l) => l.lemma) ?? []
    api
      .lookup(segment.text, paragraph, offset, hints)
      .then((lookup) => current && setResult({ state: 'done', lookup }))
      .catch((e: Error) => current && setResult({ state: 'error', message: e.message }))
    return () => {
      current = false
    }
  }, [segment, paragraph, offset, attempt])

  // Place the popup under the word, nudged to stay inside the window. Re-run when the content
  // changes, since the answer makes the popup taller.
  useLayoutEffect(() => {
    const place = () => {
      const popup = ref.current
      if (!popup) return
      const word = anchor.getBoundingClientRect()
      const box = popup.getBoundingClientRect()
      const left = Math.max(MARGIN, Math.min(word.left, window.innerWidth - box.width - MARGIN))
      let top = word.bottom + GAP
      if (top + box.height > window.innerHeight - MARGIN) {
        top = Math.max(MARGIN, word.top - box.height - GAP) // no room below: go above
      }
      popup.style.left = `${left + window.scrollX}px`
      popup.style.top = `${top + window.scrollY}px`
    }
    place()
    window.addEventListener('resize', place)
    return () => window.removeEventListener('resize', place)
  }, [anchor, result])

  // Close on Esc or a click anywhere outside the popup and the word.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    const onPointerDown = (e: PointerEvent) => {
      const target = e.target as Node
      if (!ref.current?.contains(target) && !anchor.contains(target)) onClose()
    }
    window.addEventListener('keydown', onKey)
    window.addEventListener('pointerdown', onPointerDown)
    return () => {
      window.removeEventListener('keydown', onKey)
      window.removeEventListener('pointerdown', onPointerDown)
    }
  }, [anchor, onClose])

  const retry = () => {
    setResult({ state: 'loading' })
    setAttempt((n) => n + 1)
  }

  return (
    <div className="popup" ref={ref} role="dialog" aria-label={segment.text}>
      <div className="popup-head">
        <span className="popup-word" lang="ko">{segment.text}</span>
        <button className="link" onClick={onClose} aria-label="Close">✕</button>
      </div>

      {result.state === 'done' ? (
        <Explanation lookup={result.lookup} segment={segment} />
      ) : (
        <>
          <ul className="popup-lemmas">
            {segment.lemmas?.map((l) => (
              <li key={`${l.lemma}-${l.pos}`}>
                <strong lang="ko">{l.lemma}</strong> <span className="muted">{l.pos}</span>{' '}
                <span className={`badge badge-${l.status}`}>{l.status}</span>
              </li>
            ))}
          </ul>
          {result.state === 'loading' && <p className="muted">Asking Claude…</p>}
          {result.state === 'error' && (
            <p className="error">
              {result.message} <button className="link" onClick={retry}>Retry</button>
            </p>
          )}
        </>
      )}
    </div>
  )
}

function Explanation({ lookup, segment }: { lookup: Lookup; segment: Segment }) {
  // Status comes from the reader's data; Claude's lemma may differ from Kiwi's (then it's new to us).
  const status = segment.lemmas?.find((l) => l.lemma === lookup.lemma && l.pos === lookup.pos)?.status ?? 'new'
  return (
    <div className="explanation">
      <p className="lemma-line">
        <strong lang="ko">{lookup.lemma}</strong>
        {lookup.hanja && <span lang="ko"> ({lookup.hanja})</span>}
        <span className="muted"> · {lookup.pos} · </span>
        <span className={`badge badge-${status}`}>{status}</span>
      </p>

      <Section title="In this sentence">
        <p>{lookup.meaning_in_context}</p>
      </Section>

      <Section title="Meaning">
        <p className="meaning">{lookup.meaning}</p>
        <p lang="ko">
          <span className="inline-label">한국어 뜻</span> {lookup.definition_ko}
        </p>
      </Section>

      {lookup.grammar.length > 0 && (
        <Section title="Grammar">
          <dl className="grammar">
            {lookup.grammar.map((g, i) => (
              <div key={i}>
                <dt lang="ko">
                  {g.part}
                  {g.pattern !== g.part && <span className="muted"> ({g.pattern})</span>}
                </dt>
                <dd>{g.explanation}</dd>
              </div>
            ))}
          </dl>
        </Section>
      )}

      <Section title="Example">
        <p lang="ko">{lookup.example.ko}</p>
        <p className="muted">{lookup.example.en}</p>
      </Section>

      {lookup.notes && (
        <Section title="Notes">
          <p>{lookup.notes}</p>
        </Section>
      )}
    </div>
  )
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="popup-section">
      <h3>{title}</h3>
      {children}
    </section>
  )
}
