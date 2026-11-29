import type { Segment } from '../api'

/** The paragraph's text. Segments always rebuild their paragraph exactly. */
export const paragraphText = (segments: Segment[]) => segments.map((s) => s.text).join('')

/**
 * Where segment `index` starts in its paragraph, counted in Unicode characters (code points) like
 * Python, not JavaScript's UTF-16 units, so emoji or rare Hanja don't throw the position off.
 */
export const offsetOf = (segments: Segment[], index: number) =>
  segments.slice(0, index).reduce((n, s) => n + [...s.text].length, 0)
