import type { Segment, Status } from '../api'

/** The paragraph's text. Segments always rebuild their paragraph exactly. */
export const paragraphText = (segments: Segment[]) => segments.map((s) => s.text).join('')

/**
 * Where segment `index` starts in its paragraph, counted in Unicode characters (code points) like
 * Python, not JavaScript's UTF-16 units, so emoji or rare Hanja don't throw the position off.
 */
export const offsetOf = (segments: Segment[], index: number) =>
  segments.slice(0, index).reduce((n, s) => n + [...s.text].length, 0)

type Lemma = { lemma: string; pos: string }

// How well you know a status. A word shows its least-known dictionary form (same as the backend).
const RANK: Record<Status, number> = { new: 0, learning: 1, known: 2, ignored: 2 }

/**
 * A copy of the page where every word using one of `lemmas` (same dictionary form and part of
 * speech) has `status`, and each word's color is recomputed from its dictionary forms.
 * The input isn't changed: React redraws only when it gets new objects.
 */
export function applyStatus(paragraphs: Segment[][], lemmas: Lemma[], status: Status): Segment[][] {
  const matches = (l: Lemma) => lemmas.some((m) => m.lemma === l.lemma && m.pos === l.pos)
  return paragraphs.map((segments) =>
    segments.map((s) => {
      if (!s.lemmas?.some(matches)) return s
      const updated = s.lemmas.map((l) => (matches(l) ? { ...l, status } : l))
      const least = updated.reduce((a, b) => (RANK[b.status] < RANK[a.status] ? b : a))
      return { ...s, lemmas: updated, status: least.status }
    }),
  )
}

/** Every dictionary form on the page that's still new, once each (what "Finish page" marks known). */
export function newLemmas(paragraphs: Segment[][]): Lemma[] {
  const found = new Map<string, Lemma>() // keyed by form + part of speech, to drop repeats
  for (const segments of paragraphs) {
    for (const s of segments) {
      for (const l of s.lemmas ?? []) {
        if (l.status === 'new') found.set(`${l.lemma}/${l.pos}`, { lemma: l.lemma, pos: l.pos })
      }
    }
  }
  return [...found.values()]
}
