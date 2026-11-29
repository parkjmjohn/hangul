import { describe, expect, it } from 'vitest'
import type { Segment, Status } from '../api'
import { applyStatus, newLemmas, offsetOf, paragraphText } from './segments'

const seg = (text: string, kind: Segment['kind'] = 'word'): Segment => ({ text, kind })

// A word segment with the given dictionary forms, colored by the least-known one.
const word = (text: string, ...lemmas: [string, string, Status][]): Segment => ({
  text,
  kind: 'word',
  status: lemmas[0][2],
  lemmas: lemmas.map(([lemma, pos, status]) => ({ lemma, pos, status })),
})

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

describe('applyStatus', () => {
  const statuses = (paragraphs: Segment[][]) => paragraphs.map((p) => p.map((s) => s.status))

  it('changes every occurrence on the page, across paragraphs', () => {
    const page = [
      [word('먹었다', ['먹다', 'verb', 'new']), seg(' ', 'plain'), word('밥을', ['밥', 'noun', 'new'])],
      [word('먹는', ['먹다', 'verb', 'new'])],
    ]
    expect(statuses(applyStatus(page, [{ lemma: '먹다', pos: 'verb' }], 'known'))).toEqual([
      ['known', undefined, 'new'],
      ['known'],
    ])
  })

  it('matches part of speech too', () => {
    const page = [[word('감았다', ['감다', 'verb', 'new']), word('감다', ['감다', 'adjective', 'new'])]]
    expect(statuses(applyStatus(page, [{ lemma: '감다', pos: 'verb' }], 'known'))).toEqual([['known', 'new']])
  })

  it('shows the least-known dictionary form of a word', () => {
    const page = [[word('공부했다', ['공부', 'noun', 'new'], ['하다', 'verb', 'new'])]]
    const once = applyStatus(page, [{ lemma: '공부', pos: 'noun' }], 'known')
    expect(once[0][0].status).toBe('new')
    expect(once[0][0].lemmas?.map((l) => l.status)).toEqual(['known', 'new'])
    expect(applyStatus(once, [{ lemma: '하다', pos: 'verb' }], 'known')[0][0].status).toBe('known')
  })

  it('ranks learning below known, and ignored the same as known', () => {
    const page = [[word('공부했다', ['공부', 'noun', 'known'], ['하다', 'verb', 'new'])]]
    expect(applyStatus(page, [{ lemma: '하다', pos: 'verb' }], 'learning')[0][0].status).toBe('learning')
    expect(applyStatus(page, [{ lemma: '하다', pos: 'verb' }], 'ignored')[0][0].status).toBe('known')
  })

  it('leaves punctuation and names alone', () => {
    const page = [[seg('철수', 'name'), seg('.', 'plain')]]
    expect(applyStatus(page, [{ lemma: '철수', pos: 'noun' }], 'known')).toEqual(page)
  })

  it('returns a new page without changing the old one', () => {
    const page = [[word('먹었다', ['먹다', 'verb', 'new'])], [word('밥을', ['밥', 'noun', 'new'])]]
    const before = structuredClone(page)
    const after = applyStatus(page, [{ lemma: '먹다', pos: 'verb' }], 'known')
    expect(page).toEqual(before)
    expect(after[0]).not.toBe(page[0])
    expect(after[1][0]).toBe(page[1][0]) // untouched words are reused as-is
  })
})

describe('newLemmas', () => {
  it('lists only forms that are still new', () => {
    const page = [[
      word('밥을', ['밥', 'noun', 'new']),
      word('먹었다', ['먹다', 'verb', 'learning']),
      word('그냥', ['그냥', 'adverb', 'known']),
      word('음', ['음', 'interjection', 'ignored']),
    ]]
    expect(newLemmas(page)).toEqual([{ lemma: '밥', pos: 'noun' }])
  })

  it('lists each form once, across paragraphs', () => {
    const page = [[word('밥을', ['밥', 'noun', 'new']), word('밥이', ['밥', 'noun', 'new'])], [word('밥', ['밥', 'noun', 'new'])]]
    expect(newLemmas(page)).toEqual([{ lemma: '밥', pos: 'noun' }])
  })

  it('keeps the same form with another part of speech separate', () => {
    const page = [[word('감았다', ['감다', 'verb', 'new']), word('감다', ['감다', 'adjective', 'new'])]]
    expect(newLemmas(page)).toHaveLength(2)
  })

  it('includes the new forms of a partly known word', () => {
    const page = [[word('공부했다', ['공부', 'noun', 'known'], ['하다', 'verb', 'new'])]]
    expect(newLemmas(page)).toEqual([{ lemma: '하다', pos: 'verb' }])
  })

  it('skips names and punctuation', () => {
    expect(newLemmas([[seg('철수', 'name'), seg('.', 'plain')]])).toEqual([])
  })
})
