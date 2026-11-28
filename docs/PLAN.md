# Hangul — Technical Plan

See [PRODUCT.md](PRODUCT.md) for what the app does and how it's used.

## Decisions
| Area | Choice | Why |
|---|---|---|
| Stack | React (Vite + TS) frontend, Python FastAPI backend, SQLite | Kiwi, the best Korean tokenizer, is Python-only. React suits the interactive reader. |
| Word lookup | Claude API | Explains meaning in context plus grammar, not just a dictionary entry. |
| Answer grading | Claude API | Accepts synonyms and conjugation variants on typed answers. |
| Known words | LingQ-style: finishing a page marks untouched words known | Heritage speaker knows many words, so explicit marking would be tedious. |
| Scheduling | FSRS (`fsrs` PyPI package) | Current state of the art, used by Anki. |
| PDF text extraction | PyMuPDF | Best extraction quality for Korean PDFs. |
| License | AGPL-3.0 | Required by PyMuPDF once the code is published. No effect on personal use. |
| Runs | Locally only, for now. Code to be published on GitHub. | |

## Architecture
```
hangul/
  backend/          FastAPI app (uv-managed)
    app/main.py     routes
    app/db.py       sqlite3 + schema/migrations
    app/nlp.py      Kiwi tokenization + lemmatization (kiwipiepy)
    app/llm.py      Claude calls (lookup, judge), cached
    app/srs.py      FSRS scheduling
  frontend/         Vite + React + TS: Library, Reader, Words, Review
  data/hangul.db    (gitignored)
  .env              ANTHROPIC_API_KEY, HANGUL_MODEL (gitignored)
```

**Kiwi vs Claude:**
- **Kiwi** (free, offline, instant) splits every word and finds its dictionary form. That lets the reader color every word and bulk-mark words known with no API calls.
- **Claude** is called only on click or when grading an answer.

### Claude usage
`anthropic` Python SDK, `client.messages.parse` with Pydantic output models.

- `lookup(eojeol, sentence)` returns `{lemma, pos, meaning_en, meaning_in_context, grammar_breakdown[], hanja?, notes?, example}`. Results are cached in SQLite by (surface, sentence), so re-clicks are free.
- `judge(prompt, expected, user_answer)` returns `{verdict: correct|close|wrong, feedback, suggested_rating}`.
- **Model:** default `claude-opus-5-5` at `effort: "low"`. It can be overridden with `HANGUL_MODEL` if cost matters.
- **Failure handling:**
  - Check `stop_reason == "refusal"`.
  - With no key or no network, fall back to manual entry of the meaning instead of failing.

## Data model (SQLite)
- `texts(id, title, source, body, position, created_at)`. `position` is the index of the first chunk on your current page, not a page number, because page size is adjustable.
- `words(id, kind[word|phrase], lemma, pos, status[new|learning|known|ignored], meaning, notes, created_at, updated_at)`. Unique on (kind, lemma, pos). A `phrase` is a saved multi-word highlight; its lemma is the normalized text.
- `contexts(id, word_id, text_id, surface, sentence)`: sentences where a word was met. These feed the cloze cards.
- `grammar_points(id, pattern, explanation, example)`, e.g. `-거든요`.
- `cards(id, word_id | grammar_id, kind[recognition|production|cloze], due, stability, difficulty, state, reps, lapses, last_review)`
- `reviews(id, card_id, rating, user_answer, llm_verdict, reviewed_at)`
- `llm_cache(key, response_json, created_at)`

## Korean-specific rules and edge cases
- **Display vs tracking:** the reader displays space-separated words (eojeol, e.g. 먹었습니다). Status is tracked per content-word dictionary form (nouns, verbs and adjectives + 다, adverbs). Particles and endings count as grammar, not vocab.
- **Noun + 하다:** merged into one lemma (공부 + 하 → 공부하다).
- **Auto-ignored:** proper nouns, numbers, punctuation and Latin text are `ignored` automatically and never quizzed.
- **Older texts:** old spelling, dialect and Hanja in 1920s–40s texts may be mis-split by Kiwi. The popup lets you edit the lemma before saving, and Claude flags archaic or dialect forms.
- **Finish page:** only promotes `new` words to `known`. It never demotes `learning` words.
- **Highlighting (proposed):**
  - A highlight inside a single eojeol is looked up as-is. This is how you ask about just an ending like -거든요.
  - A highlight across several eojeol snaps outward to whole eojeol and is saved as a `phrase`.
  - A highlight is capped at one sentence, and anything longer is rejected with a hint. This keeps lookups cheap and the context meaningful.
- **PDF import:**
  - Only PDFs with a text layer are supported. A scanned PDF with no extractable text is rejected with a clear message, since OCR is later.
  - Line breaks in the middle of a sentence are rejoined, and page headers, footers and hyphenation are cleaned up as far as possible.
  - The extracted text is shown for review before it's saved, because some Korean PDF fonts extract garbled.
- **Several content words in one eojeol:** each lemma is tracked separately. The eojeol takes the color of its least-known lemma.

## Milestones
One commit each, asking before each commit.

1. **Scaffold:** `git init`, uv backend, Vite frontend, `.gitignore`, a README covering how to run it.
2. **Library + Reader:** paste text or upload `.txt` / `.pdf` (PyMuPDF), preview it, then save. The reader renders words colored by status: a subtle tint for new, yellow for learning, plain for known.
   - **Paging:** the text is cut into chunks: whole paragraphs, with paragraphs over 100 words split at sentence boundaries. Chunks are then packed into pages up to a **words-per-page setting** you can change in the reader (100–800, default 300).
   - **Position:** the chunk index is saved as your position, so changing the page size keeps your place.
   - **Tokenizing:** Kiwi runs when a page is opened, so colors always reflect your current word statuses.
3. **Lookup + save:**
   - Clicking a word or highlighting a span opens the Claude popup.
   - **Save** sets the word to *learning*, stores the sentence and creates its cards.
   - **Finish page** marks untouched words *known*.
3b. **English → Korean:**
   - When an imported text is mostly English, offer to translate it, at one of two levels:
     - *simple*: short sentences, common words
     - *natural*: the way a Korean author would write it
   - Claude translates each page the first time it's opened, so you only pay for what you read.
   - Each Korean paragraph keeps its English original, which you can reveal on click.
   - After translation the text behaves like any other Korean text.
4. **Words page:** filter by status, edit meanings and notes, change status.
5. **Review:** an FSRS queue of due cards.
   - **Korean → meaning:** reveal the answer, then grade yourself Again/Hard/Good/Easy.
   - **Meaning → Korean:** type the answer, and Claude judges it. Its verdict suggests a grade you can override.
   - **Cloze:** the original sentence with the word blanked. Type the answer, and Claude judges it.
6. **Grammar cards:** "Save grammar point" from the popup's breakdown creates its own cloze-style cards.

**Later:** progress dashboard, text-to-speech, sentence-writing feedback, translation drills, EPUB and Wikisource import.

## Testing (to finalize before writing tests)
- **Proposed pytest coverage:**
  - `nlp.py`: dictionary forms of conjugated words, noun + 하다 merging, proper-noun skipping.
  - `srs.py`: scheduling.
  - The "finish page" status rules.
- Claude calls are mocked in tests.
- The frontend is tested manually for v1.

## Verification (end-to-end)
1. Run `uv run fastapi dev` and `npm run dev`, then paste the opening of 「운수 좋은 날」.
2. Check:
   - the coloring is right
   - conjugated words resolve to the correct lemma
   - save 3 words and finish the page, and the Words page counts are right
3. Do one review card of each kind. Check Claude's verdicts and that the due dates update.
4. Re-click a word and confirm the lookup comes from the cache with no API call.

## Reading material
**Public domain in Korea** (author died before 1963). Sources: ko.wikisource.org and gongu.copyright.or.kr.
- **Start with folk tales:** 흥부와 놀부, 해님 달님, 심청전.
- **Then short stories:** 김유정 「봄봄」, 「동백꽃」; 현진건 「운수 좋은 날」; 이효석 「메밀꽃 필 무렵」; 이상 「날개」.
- **Poetry:** 김소월 「진달래꽃」, 윤동주 『하늘과 바람과 별과 시』.
- **English** (Project Gutenberg): *Korean Fairy Tales* (Griffis, 1922) and *Korean Tales* (Allen, 1889). Use them to compare with Korean versions of the same tales.
- **Caveat:** 1920s–40s texts use old spelling, dialect and some Hanja. Expect them to be harder than modern prose.
