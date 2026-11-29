# 한글 (Hangul)

A reading platform for heritage Korean learners who want to strengthen their Korean through reading.

- Add Korean or English texts by pasting them or uploading a PDF or `.txt` file.
- Click any word for a Claude explanation in context: meaning, dictionary form, grammar.
- Track your words as you go: new, learning, known.

It runs locally on your computer and uses Claude for explanations and translations, so you need your own [Anthropic API key](https://console.anthropic.com/).

## Why it helps
Heritage speakers often understand most of what they read but have gaps: a word they half-know, a grammar ending they've heard but never learned, Hanja-based vocabulary.
- **Words are explained in context.** Claude explains a word as it's used in *this* sentence, splits it into stem and endings, and gives a Korean definition. A dictionary only lists every meaning.
- **You only mark what you don't know.** Finishing a page marks every word you didn't click as known, so your vocabulary is mapped as you read, not word by word.
- **Gaps stay visible.** Unknown words are highlighted on every page, so you can see at a glance how much of a text you already know.
- **Read what you want.** Any Korean text works: news, novels, webtoon scripts, your family's group chat.

See [docs/PRODUCT.md](docs/PRODUCT.md) for what it does and [docs/PLAN.md](docs/PLAN.md) for the technical plan.

## Requirements
- [uv](https://docs.astral.sh/uv/) (installs Python 3.12 for you)
- Node.js 20+

## Setup
```sh
cp .env.example .env           # then add your ANTHROPIC_API_KEY
(cd backend && uv sync)
(cd frontend && npm install)
```

## Run
In two terminals:
```sh
cd backend && uv run fastapi dev app/main.py    # API on http://127.0.0.1:8000
cd frontend && npm run dev                      # app on http://localhost:5173
```
The frontend proxies `/api` to the backend.

## Test
```sh
cd backend && uv run pytest
cd frontend && npm test
```

## License
[AGPL-3.0](LICENSE). PDF import uses PyMuPDF, which is AGPL-licensed.
