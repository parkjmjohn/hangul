import { useEffect, useLayoutEffect, useRef } from 'react'
import type { Segment } from '../api'

interface Props {
  segment: Segment
  anchor: HTMLElement // the clicked word on the page
  onClose: () => void
}

const GAP = 6 // px between the word and the popup
const MARGIN = 8 // px the popup keeps from the window edges

export default function WordPopup({ segment, anchor, onClose }: Props) {
  const ref = useRef<HTMLDivElement>(null)

  // Place the popup under the word, nudged to stay inside the window.
  useLayoutEffect(() => {
    const place = () => {
      const popup = ref.current
      if (!popup) return
      const word = anchor.getBoundingClientRect()
      const box = popup.getBoundingClientRect()
      const left = Math.max(MARGIN, Math.min(word.left, window.innerWidth - box.width - MARGIN))
      let top = word.bottom + GAP
      if (top + box.height > window.innerHeight - MARGIN) top = word.top - box.height - GAP // no room below: go above
      popup.style.left = `${left + window.scrollX}px`
      popup.style.top = `${top + window.scrollY}px`
    }
    place()
    window.addEventListener('resize', place)
    return () => window.removeEventListener('resize', place)
  }, [anchor, segment])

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

  return (
    <div className="popup" ref={ref} role="dialog" aria-label={segment.text}>
      <div className="popup-head">
        <span className="popup-word" lang="ko">{segment.text}</span>
        <button className="link" onClick={onClose} aria-label="Close">✕</button>
      </div>
      <ul className="popup-lemmas">
        {segment.lemmas?.map((l) => (
          <li key={`${l.lemma}-${l.pos}`}>
            <strong lang="ko">{l.lemma}</strong> <span className="muted">{l.pos}</span>{' '}
            <span className={`badge badge-${l.status}`}>{l.status}</span>
          </li>
        ))}
      </ul>
      <p className="muted">Meaning: coming in step 3</p>
    </div>
  )
}
