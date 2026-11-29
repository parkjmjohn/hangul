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
| Runs | Locally only, for now. Code is on GitHub. | |
| Claude cost | Not a concern | Favor convenience: lookups fire on click, answers are cached for speed. |

## Architecture
```
hangul/
  backend/                FastAPI app (uv-managed)
    app/main.py           creates the app, loads .env, error handlers, plugs in routers
    app/deps.py           shared dependencies (Db, Claude)
    app/routes/           one router per feature: texts, imports, lookup, words
    app/db.py             sqlite3 + migrations
    app/importers.py      .txt/.pdf → normalized text
    app/paging.py         chunks, pages, sentence spans
    app/nlp.py            Kiwi tokenization + lemmatization (kiwipiepy)
    app/llm.py            Claude calls, cached
    app/srs.py            FSRS scheduling (milestone 5)
    tests/                pytest, one file per module/router; Claude is faked
  frontend/src/
    api.ts                every backend call and its types
    pages/                Library, Reader (later Words, Review)
    components/           WordPopup, Explanation
    hooks/                popup positioning and dismissal
    lib/                  pure helpers, unit-tested with Vitest
  data/hangul.db          (gitignored)
  .env                    ANTHROPIC_API_KEY, HANGUL_MODEL (gitignored)
```

Pydantic models live next to the endpoints that use them; only shared ones move to a shared module.

**Kiwi vs Claude:**
- **Kiwi** (free, offline, instant) splits every word and finds its dictionary form. That lets the reader color every word and bulk-mark words known with no API calls.
- **Claude** is called only on click or when grading an answer.

### Claude usage
`anthropic` Python SDK, `client.beta.messages.parse` with Pydantic output models, and the server-side refusal fallback (`fallbacks: "default"`).

- `lookup(surface, sentence, hints)` returns `{lemma, pos, meaning, definition_ko, meaning_in_context, grammar[{part, pattern, explanation}], hanja?, notes?, example{ko, en}}`.
  - `hints` are Kiwi's lemmas; Claude may correct them.
  - `pattern` is the textbook form (-(으)ㄴ/는, -더니); grammar points are saved under it (milestone 6).
  - Only the word's sentence is sent, capped at 600 characters around the word.
  - Cached in `llm_cache` by (model, `PROMPT_VERSION`, surface, sentence); bump `PROMPT_VERSION` when the prompt or shape changes.
- `judge(prompt, expected, user_answer)` returns `{verdict: correct|close|wrong, feedback, suggested_rating}` (milestone 5).
- **Model:** `claude-opus-5-5` at `effort: "low"`, overridable with `HANGUL_MODEL`.
- **Failures** (no key, network, rate limit, refusal, cut-off answer) become a friendly message with a Retry button. Failures are never cached.

## Data model (SQLite)
- `texts(id, title, source, body, position, created_at)`. `position` is the index of the first chunk on your current page, not a page number, because page size is adjustable.
- `words(id, kind[word|phrase], lemma, pos, status[new|learning|known|ignored], meaning, notes, details, created_at, updated_at)`. Unique on (kind, lemma, pos). `details` is Claude's full lookup (JSON). A `phrase` is a saved multi-word highlight; its lemma is the normalized text.
- `contexts(id, word_id, text_id, surface, sentence)`: sentences a word was saved from; unique per (word, sentence). These feed the cloze cards. Deleting a text keeps its sentences (`text_id` becomes NULL).
- `grammar_points(id, pattern, explanation, example)`, keyed by the lookup's `pattern`, e.g. `-거든요`.
- `cards(id, word_id | grammar_id, kind[recognition|production|cloze], due, stability, difficulty, state, reps, lapses, last_review)`
- `reviews(id, card_id, rating, user_answer, llm_verdict, reviewed_at)`
- `llm_cache(key, response, created_at)`

Schema changes are numbered migrations in `db.py`, tracked with `PRAGMA user_version`.

## Korean-specific rules and edge cases
- **Display vs tracking:** the reader displays space-separated words (eojeol, e.g. 먹었습니다). Status is tracked per content-word dictionary form (nouns, verbs and adjectives + 다, adverbs). Particles and endings count as grammar, not vocab.
- **Noun + 하다:** merged into one lemma (공부 + 하 → 공부하다).
- **Auto-ignored:** proper nouns, numbers, punctuation and Latin text are `ignored` automatically and never quizzed.
- **Older texts:** old spelling, dialect and Hanja in 1920s–40s texts may be mis-split by Kiwi. Claude's lookup returns the corrected lemma and flags archaic or dialect forms.
- **Status buttons:**
  - Clicking a word only looks it up; status changes only through the buttons.
  - *Save* (→ learning) uses Claude's lemma and stores its meaning, details and the sentence.
  - *I know this* / *Ignore* work before Claude answers and apply to Kiwi's lemmas, which are what color the page.
  - Clicking the active button resets the word to new.
  - Known gap: if Claude's lemma isn't among Kiwi's, saving it doesn't recolor the word on the page.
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
3. **Lookup + save**, in small steps:
   1. ✓ Click a word to open a popup.
   2. ✓ `POST /api/lookup`: Claude explains the word in its sentence, cached.
   3. ✓ The popup shows the explanation in titled sections.
   4. ✓ Status buttons: `PUT /api/words`, popup buttons with live recoloring.
   5. ✓ **Finish page** marks untouched words *known* (Next only turns the page).
   6. Highlighting with the cursor for phrases and parts of words.
3b. **English → Korean:** translate an English text into a new Korean text, which then works like any other.
   - **Level:** TOPIK 1–6, or *Literary* (as a Korean novelist would write it). The picker describes each level in one line. Personalizing by your known words is left for later: early on the app has seen too few of your words to measure.
   - **Whole text up front**, as a background job: the library shows progress, and you can read the finished part while it works ahead.
   - **One conversation per text, with the whole book first:** the first turn gives Claude the whole English text and asks for a **guide**: Korean name spellings, who uses which speech level with whom, places and recurring terms, tone. Then batches of ~1,500 words follow in order as turns of the same conversation, so each sees the whole book, the guide, and the earlier translations. Prompt caching makes resending all that cheap. Translation starts right after the guide; you can view the guide anytime, and edits to it apply to batches not yet translated (sent as a new message, since earlier turns must stay unchanged).
   - **Up to ~150,000 English words** (about 3× *The Great Gatsby*), so the whole conversation fits in Claude's context window. Longer texts show a clear message; supporting them (a fresh conversation seeded with the guide) is for later.
   - **Checks:** one Korean paragraph per English paragraph, or the batch is retried. The English is marked as text to translate, never instructions. A refused passage keeps its English with a retry button.
   - **Resumable:** progress is saved per batch, so a restart or network error picks up where it stopped.
   - Each Korean paragraph keeps its English original, revealed on click.
   - Steps:
     1. ✓ `translation.translate`: one batch, in the conversation so far.
     2. The guide: the first turn, with the whole book.
     3. The background job: `POST /api/texts/{id}/translate {level}`, progress, resume, cache hits recorded per batch.
     4. Library: Translate button, level picker, progress, the guide.
     5. Reader: show the English for a paragraph; a "who's who" from the guide.
4. **Words page:** filter by status, edit meanings and notes, change status.
5. **Review:** an FSRS queue of due cards.
   - **Korean → meaning:** reveal the answer, then grade yourself Again/Hard/Good/Easy.
   - **Meaning → Korean:** type the answer, and Claude judges it. Its verdict suggests a grade you can override.
   - **Cloze:** the original sentence with the word blanked. Type the answer, and Claude judges it.
6. **Grammar cards:** "Save grammar point" from the popup's breakdown creates its own cloze-style cards.

**Later:** a UI design pass, progress dashboard, text-to-speech, sentence-writing feedback, translation drills, EPUB and Wikisource import, clickable Korean inside the popup (to look up words in a definition).

## Testing
- **Backend (pytest, `uv run pytest`):** one test file per module and router. Claude is replaced by a fake client through dependency overrides, so tests are free and offline. Each test gets a temporary database.
- **Frontend (Vitest, `npm test`):** pure helpers in `src/lib/` (e.g. paragraph offsets). UI is checked by hand.
- Plan tests before writing them, and check that a new test fails without the fix it covers.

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
