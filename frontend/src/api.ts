export type Status = 'new' | 'learning' | 'known' | 'ignored'

export interface TextSummary {
  id: number
  title: string
  source: string | null
  word_count: number
  position: number
  chunk_count: number
  created_at: string
}

export interface Segment {
  text: string
  kind: 'word' | 'name' | 'plain'
  status?: Status
  lemmas?: { lemma: string; pos: string; status: Status }[]
}

export interface Page {
  text_id: number
  title: string
  size: number
  page: number
  page_count: number
  start: number
  end: number
  paragraphs: Segment[][]
}

export interface Lookup {
  lemma: string
  pos: string
  meaning: string
  definition_ko: string
  meaning_in_context: string
  grammar: { part: string; pattern: string; explanation: string }[]
  hanja: string | null
  notes: string | null
  example: { ko: string; en: string }
}

export interface WordIn {
  lemma: string
  pos: string
  status: Status
  meaning?: string | null
  details?: Lookup | null
  context?: { text_id: number; surface: string; paragraph: string; offset: number } | null
}

export interface Word {
  id: number
  lemma: string
  pos: string
  status: Status
  meaning: string | null
}

export class ApiError extends Error {}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(url, init)
  } catch {
    throw new ApiError("Can't reach the backend. Is it running?")
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const detail = body?.detail
    // FastAPI validation errors come back as a list of objects.
    const message = typeof detail === 'string' ? detail : `Request failed (${response.status}).`
    throw new ApiError(message)
  }
  return response.status === 204 ? (undefined as T) : response.json()
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export const api = {
  listTexts: () => request<TextSummary[]>('/api/texts'),
  createText: (title: string, body: string) =>
    request<TextSummary>('/api/texts', json('POST', { title, body })),
  deleteText: (id: number) => request<void>(`/api/texts/${id}`, { method: 'DELETE' }),
  previewUpload: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<{ title: string; body: string }>('/api/import/preview', { method: 'POST', body: form })
  },
  getPage: (id: number, size: number, where: { page?: number; at?: number } = {}) => {
    const params = new URLSearchParams({ size: String(size) })
    if (where.page !== undefined) params.set('page', String(where.page))
    if (where.at !== undefined) params.set('at', String(where.at))
    return request<Page>(`/api/texts/${id}/page?${params}`)
  },
  lookup: (surface: string, paragraph: string, offset: number, hints: string[]) =>
    request<Lookup>('/api/lookup', json('POST', { surface, paragraph, offset, hints })),
  putWord: (word: WordIn) => request<Word>('/api/words', json('PUT', word)),
  markKnown: (words: { lemma: string; pos: string }[]) =>
    request<{ marked: number }>('/api/words/known', json('POST', { words })),
  savePosition: (id: number, position: number) =>
    request<TextSummary>(`/api/texts/${id}/position`, json('PUT', { position })),
}
