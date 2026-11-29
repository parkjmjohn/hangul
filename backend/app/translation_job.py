"""Translating a whole English text into a new Korean text, batch by batch.

`create` sets up the Korean text and its paragraphs; `run` does the work and can be called
again after a crash or restart: it picks up at the first batch not yet saved.
"""

import json
import re
import sqlite3
import time
from collections.abc import Callable
from functools import partial

import anthropic

from . import llm, translation

BATCH_WORDS = 1500  # English words per batch: long enough for context, short enough to retry
MAX_TRIES = 3  # per call, for temporary failures and garbled answers
RETRY_WAIT = 10  # seconds before the first retry; doubled each time

_HANGUL = re.compile(r"[가-힣]")
_LATIN = re.compile(r"[A-Za-z]")


class NotEnglish(ValueError):
    """The text isn't mostly English."""


def is_mostly_english(body: str) -> bool:
    latin, hangul = len(_LATIN.findall(body)), len(_HANGUL.findall(body))
    return latin > 0 and hangul < 0.1 * (latin + hangul)


def paragraphs_of(body: str) -> list[str]:
    return [p for p in body.split("\n\n") if p.strip()]


def plan_batches(paragraphs: list[str]) -> list[int]:
    """The batch number of each paragraph. A paragraph is never split; a huge one is its own batch."""
    batches, batch, words = [], 0, 0
    for p in paragraphs:
        count = len(p.split())
        if words and words + count > BATCH_WORDS:
            batch, words = batch + 1, 0
        batches.append(batch)
        words += count
    return batches


def level_label(level: str) -> str:
    return f"TOPIK {level[-1]}" if level.startswith("topik") else "Literary"


def create(db: sqlite3.Connection, source: sqlite3.Row, level: translation.Level) -> int:
    """Set up a translation of the text `source`. Returns the new Korean text's id."""
    if level not in translation.LEVELS:
        raise ValueError(f"Unknown level: {level}")
    if not is_mostly_english(source["body"]):
        raise NotEnglish("This text isn't in English, so there's nothing to translate.")
    paragraphs = paragraphs_of(source["body"])
    words = sum(len(p.split()) for p in paragraphs)
    if words > translation.MAX_WORDS:
        raise translation.TooLong(
            f"This text has {words:,} words; translation supports up to {translation.MAX_WORDS:,} for now."
        )
    batches = plan_batches(paragraphs)

    title = f"{source['title'][:180]} ({level_label(level)})"
    text_id = db.execute(
        "INSERT INTO texts (title, source, body, word_count) VALUES (?, ?, '', 0)", (title, source["source"])
    ).lastrowid
    db.execute(
        "INSERT INTO translations (text_id, source_id, level, batch_count) VALUES (?, ?, ?, ?)",
        (text_id, source["id"], level, batches[-1] + 1),
    )
    db.executemany(
        "INSERT INTO translated_paragraphs (text_id, n, batch, en) VALUES (?, ?, ?, ?)",
        [(text_id, n, b, p) for n, (p, b) in enumerate(zip(paragraphs, batches))],
    )
    db.commit()
    return text_id


def run(
    db: sqlite3.Connection,
    client: anthropic.Anthropic,
    text_id: int,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    """Translate whatever is left. On failure the status becomes 'failed' and the error is saved."""
    job = _job(db, text_id)
    if job is None or job["status"] == "done":
        return
    _update(db, text_id, status="running", error=None)
    level = job["level"]
    try:
        if job["guide"] is None:
            english = [r["en"] for r in db.execute("SELECT en FROM translated_paragraphs WHERE text_id = ? ORDER BY n", (text_id,))]
            started = _with_retries(partial(translation.start, client, level, english), sleep)
            _update(
                db,
                text_id,
                guide=started.guide.model_dump_json(),
                conversation=_dumps(started.conversation),
                usage=_dumps([*json.loads(job["usage"]), started.usage]),
            )
            job = _job(db, text_id)

        conversation = json.loads(job["conversation"])
        usage = json.loads(job["usage"])
        for batch in range(job["batches_done"], job["batch_count"]):
            if _job(db, text_id) is None:
                return  # the Korean text was deleted
            rows = db.execute(
                "SELECT n, en FROM translated_paragraphs WHERE text_id = ? AND batch = ? ORDER BY n", (text_id, batch)
            ).fetchall()
            try:
                english = [r["en"] for r in rows]
                result = _with_retries(partial(translation.translate, client, level, conversation, english), sleep)
            except llm.Refused:
                # Keep the English for this passage and go on; it isn't added to the conversation.
                db.execute("UPDATE translated_paragraphs SET ko = en, refused = 1 WHERE text_id = ? AND batch = ?", (text_id, batch))
            else:
                conversation, usage = result.conversation, [*usage, result.usage]
                db.executemany(
                    "UPDATE translated_paragraphs SET ko = ? WHERE text_id = ? AND n = ?",
                    [(ko, text_id, r["n"]) for ko, r in zip(result.korean, rows)],
                )
            _rebuild_body(db, text_id)
            # One commit for the batch: its Korean, the text, and the progress are saved together.
            _update(db, text_id, batches_done=batch + 1, conversation=_dumps(conversation), usage=_dumps(usage))
        _update(db, text_id, status="done")
    except llm.LLMError as exc:
        if _job(db, text_id) is not None:
            _update(db, text_id, status="failed", error=str(exc))


def _with_retries(call, sleep):
    """Run `call`, trying again after temporary failures and garbled answers."""
    for attempt in range(MAX_TRIES):
        try:
            return call()
        except (llm.Unavailable, llm.Incomplete):
            if attempt == MAX_TRIES - 1:
                raise
            sleep(RETRY_WAIT * 2**attempt)


def _job(db: sqlite3.Connection, text_id: int) -> sqlite3.Row | None:
    return db.execute("SELECT * FROM translations WHERE text_id = ?", (text_id,)).fetchone()


def _update(db: sqlite3.Connection, text_id: int, **fields) -> None:
    sets = ", ".join(f"{name} = ?" for name in fields)
    db.execute(
        f"UPDATE translations SET {sets}, updated_at = datetime('now') WHERE text_id = ?", (*fields.values(), text_id)
    )
    db.commit()


def _rebuild_body(db: sqlite3.Connection, text_id: int) -> None:
    """The Korean text is every paragraph translated so far, in order."""
    korean = [r["ko"] for r in db.execute("SELECT ko FROM translated_paragraphs WHERE text_id = ? AND ko IS NOT NULL ORDER BY n", (text_id,))]
    body = "\n\n".join(korean)
    db.execute("UPDATE texts SET body = ?, word_count = ? WHERE id = ?", (body, len(body.split()), text_id))


def _dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False)
