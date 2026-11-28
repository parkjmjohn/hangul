from fastapi import FastAPI

app = FastAPI(title="Hangul")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
