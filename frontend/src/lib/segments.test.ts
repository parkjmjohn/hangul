import { describe, expect, it } from 'vitest'
import type { Segment } from '../api'
import { offsetOf, paragraphText } from './segments'

const seg = (text: string, kind: Segment['kind'] = 'word'): Segment => ({ text, kind })

describe('paragraphText', () => {
  it('joins the segments back into the paragraph', () => {
    expect(paragraphText([seg('비가'), seg(' ', 'plain'), seg('내리는'), seg('.', 'plain')])).toBe('비가 내리는.')
  })
})

describe('offsetOf', () => {
  it('is 0 for the first segment', () => {
    expect(offsetOf([seg('비가'), seg(' ', 'plain')], 0)).toBe(0)
  })

  it('counts Hangul one per syllable', () => {
    const segments = [seg('비가'), seg(' ', 'plain'), seg('추적추적'), seg(' ', 'plain'), seg('내리는')]
    expect(offsetOf(segments, 4)).toBe(8)
  })

  it('counts emoji and rare Hanja as one character each, like Python', () => {
    // '😀' and '𠀋' are 2 UTF-16 units each, so .length would give 6 here instead of 4.
    const segments = [seg('😀', 'plain'), seg(' ', 'plain'), seg('𠀋', 'plain'), seg(' ', 'plain'), seg('비가')]
    expect('😀 𠀋 '.length).toBe(6)
    expect(offsetOf(segments, 4)).toBe(4)
  })
})
