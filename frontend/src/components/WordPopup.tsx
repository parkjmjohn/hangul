import { useEffect, useState } from 'react'
import { api, type Lookup, type Segment } from '../api'
import { useDismiss, usePopupPosition } from '../hooks/usePopup'
import Explanation from './Explanation'

interface Props {
  segment: Segment
  anchor: HTMLElement // the clicked word on the page
  paragraph: string // the paragraph the word is in
  offset: number // where the word starts in the paragraph
  onClose: () => void
}

type Result = { state: 'loading' } | { state: 'done'; lookup: Lookup } | { state: 'error'; message: string }

export default function WordPopup({ segment, anchor, paragraph, offset, onClose }: Props) {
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

  const ref = usePopupPosition<HTMLDivElement>(anchor, result) // re-placed when the answer makes it taller
  useDismiss(ref, anchor, onClose)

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
