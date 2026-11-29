import { useEffect, useLayoutEffect, useRef, type RefObject } from 'react'

const GAP = 6 // px between the word and the popup
const MARGIN = 8 // px the popup keeps from the window edges

/**
 * Keep a popup under `anchor`, nudged to stay inside the window (above it if there's no room
 * below). Returns the ref to put on the popup element. Pass whatever changes the popup's size
 * as `content`, so it's re-placed when that changes.
 */
export function usePopupPosition<T extends HTMLElement>(anchor: HTMLElement, content: unknown) {
  const popup = useRef<T>(null)
  useLayoutEffect(() => {
    const place = () => {
      const el = popup.current
      if (!el) return
      const word = anchor.getBoundingClientRect()
      const box = el.getBoundingClientRect()
      const left = Math.max(MARGIN, Math.min(word.left, window.innerWidth - box.width - MARGIN))
      let top = word.bottom + GAP
      if (top + box.height > window.innerHeight - MARGIN) {
        top = Math.max(MARGIN, word.top - box.height - GAP)
      }
      el.style.left = `${left + window.scrollX}px`
      el.style.top = `${top + window.scrollY}px`
    }
    place()
    window.addEventListener('resize', place)
    return () => window.removeEventListener('resize', place)
  }, [anchor, content])
  return popup
}

/** Call `onClose` on Esc, or on a click anywhere outside `popup` and `anchor`. */
export function useDismiss(popup: RefObject<HTMLElement | null>, anchor: HTMLElement, onClose: () => void) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    const onPointerDown = (e: PointerEvent) => {
      const target = e.target as Node
      if (!popup.current?.contains(target) && !anchor.contains(target)) onClose()
    }
    window.addEventListener('keydown', onKey)
    window.addEventListener('pointerdown', onPointerDown)
    return () => {
      window.removeEventListener('keydown', onKey)
      window.removeEventListener('pointerdown', onPointerDown)
    }
  }, [popup, anchor, onClose])
}
