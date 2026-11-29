"""The web app: creates it, loads settings, and plugs in each group of endpoints (routes/)."""

from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from . import llm
from .importers import TextImportError
from .routes import imports, lookup, texts, words

# Settings like ANTHROPIC_API_KEY live in .env at the repo root. Real environment variables win.
load_dotenv(Path(__file__).resolve().parents[2] / ".env")

app = FastAPI(title="Hangul")
for module in (texts, imports, lookup, words):
    app.include_router(module.router)


@app.exception_handler(TextImportError)
def _import_error(_: Request, exc: TextImportError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.exception_handler(llm.LLMError)
def _llm_error(_: Request, exc: llm.LLMError) -> JSONResponse:
    return JSONResponse(status_code=exc.status, content={"detail": str(exc)})


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
