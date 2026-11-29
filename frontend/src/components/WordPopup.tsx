import { useEffect, useState } from 'react'
import { api, type Lookup, type Segment, type Status, type WordIn } from '../api'
import { useDismiss, usePopupPosition } from '../hooks/usePopup'
import Explanation from './Explanation'
import StatusButtons from './StatusButtons'

interface Props {
  textId: number
  segment: Segment
  anchor: HTMLElement // the clicked word on the page
  paragraph: string // the paragraph the word is in
  offset: number // where the word starts in the paragraph
  onStatus: (lemmas: { lemma: string; pos: string }[], status: Status) => void // after a save
  onClose: () => void
}

type Result = { state: 'loading' } | { state: 'done'; lookup: Lookup } | { state: 'error'; message: string }

export default function WordPopup({ textId, segment, anchor, paragraph, offset, onStatus, onClose }: Props) {
  const [result, setResult] = useState<Result>({ state: 'loading' })
  const [attempt, setAttempt] = useState(0) // bumped by Retry to run the lookup again
  // Kept here rather than read from `segment`, so saving doesn't change `segment` and re-run the lookup.
  const [status, setStatus] = useState<Status>(segment.status ?? 'new')
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState<string | null>(null)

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

  const lookup = result.state === 'done' ? result.lookup : null
  const kiwiLemmas = segment.lemmas?.map(({ lemma, pos }) => ({ lemma, pos })) ?? []

  const disabled = (choice: Status) =>
    saving || (choice === 'learning' ? !lookup : kiwiLemmas.length === 0)

  const choose = async (choice: Status) => {
    const next = status === choice ? 'new' : choice // clicking the active button undoes it
    // Save uses Claude's dictionary form and stores its explanation with the sentence.
    // Known and Ignore use the analyzer's forms, so they work before Claude answers.
    let words: WordIn[]
    if (choice === 'learning') {
      if (!lookup) return
      const word: WordIn = { lemma: lookup.lemma, pos: lookup.pos, status: next }
      if (next === 'learning') {
        word.meaning = lookup.meaning
        word.details = lookup
        word.context = { text_id: textId, surface: segment.text, paragraph, offset }
      }
      words = [word]
    } else {
      words = kiwiLemmas.map((l) => ({ ...l, status: next }))
    }

    setSaving(true)
    setSaveError(null)
    try {
      await Promise.all(words.map(api.putWord))
      setStatus(next)
      onStatus(words, next)
    } catch (e) {
      setSaveError((e as Error).message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="popup" ref={ref} role="dialog" aria-label={segment.text}>
      <div className="popup-head">
        <span>
          <span className="popup-word" lang="ko">{segment.text}</span>{' '}
          <span className={`badge badge-${status}`}>{status}</span>
        </span>
        <button className="link" onClick={onClose} aria-label="Close">✕</button>
      </div>

      <StatusButtons status={status} disabled={disabled} onChoose={choose} />
      {saveError && <p className="error">Couldn't save: {saveError}</p>}

      {lookup ? (
        <Explanation lookup={lookup} />
      ) : (
        <>
          <ul className="popup-lemmas">
            {segment.lemmas?.map((l) => (
              <li key={`${l.lemma}-${l.pos}`}>
                <strong lang="ko">{l.lemma}</strong> <span className="muted">{l.pos}</span>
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
