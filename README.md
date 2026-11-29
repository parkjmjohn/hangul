# 한글 (Hangul)

A local Korean reader with built-in flashcards. See [docs/PRODUCT.md](docs/PRODUCT.md) for what it does and [docs/PLAN.md](docs/PLAN.md) for the technical plan.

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
