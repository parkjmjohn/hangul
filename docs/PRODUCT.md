# Hangul — Product

A local Korean reader with flashcards built in. Read real Korean text, click any word you don't know to get a contextual explanation from Claude, save it, and review it later with spaced repetition. Over time the app learns which words you know and which you're still learning.

**Who it's for:** a heritage speaker who knows a lot of Korean but has gaps. The app should make it fast to skip what you know and focus on what you don't.

## Screens
- **Library**: your texts.
- **Reader**: read one page at a time, words colored by status.
- **Words**: everything saved or marked, filterable by status.
- **Review**: the daily quiz of due cards.

## Workflow
1. **Add a text.** Paste a passage or upload a `.txt` or `.pdf` file. It's split into pages.
   - **English texts** can be translated into Korean, at a *simple* or *natural* level. Each paragraph keeps its English original, which you can reveal when you're stuck.
2. **Read.** Each word is colored by status:
   - **New**: not seen yet.
   - **Learning**: saved, being studied (highlighted).
   - **Known**: no color.
3. **Click an unknown word** (e.g. 먹었거든요). A popup shows:
   - its dictionary form (먹다) and meaning
   - its meaning in this sentence
   - the grammar inside it (-었- past tense, -거든요 "you see, because…")

   **Or highlight with the cursor** to look up more than one word (an expression like 눈치를 보다) or part of a word (just the ending -거든요). The popup explains the highlighted span in context.

   **Save** marks it *learning* and stores the sentence. Grammar patterns can be saved separately.
4. **Finish the page.** Every word you didn't click becomes *known*, so your known-word list builds without marking words one by one.
5. **Review daily.** Due cards come in three kinds:
   - **Korean → meaning:** recall, flip, grade yourself.
   - **Meaning → Korean:** type the Korean, and Claude grades it, accepting synonyms and other conjugations.
   - **Fill in the blank:** your original sentence with the word removed. Type it, and Claude grades it.

   Correct answers come back less often, misses sooner (FSRS spaced repetition).
6. **Repeat.** In new texts, known words stay plain and learning words stay highlighted. That's how you see progress.

## Later
- Progress dashboard: words known, % of a text already known, streaks.
- Pronunciation via the browser's built-in Korean text-to-speech.
- "Write a sentence using X" with Claude feedback.
- English → Korean translation drills.
- EPUB and Wikisource import.
- OCR for scanned PDFs.
