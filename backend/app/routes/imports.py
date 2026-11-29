"""Turning an uploaded file into text, for review before it's saved."""

from pathlib import PurePath

from fastapi import APIRouter, HTTPException, UploadFile
from pydantic import BaseModel

from .. import importers

router = APIRouter(prefix="/api/import")


class Preview(BaseModel):
    title: str
    body: str


@router.post("/preview")
async def preview_upload(file: UploadFile) -> Preview:
    """Extract text from an uploaded .txt or .pdf without saving it."""
    data = await file.read(importers.MAX_UPLOAD_BYTES + 1)
    if len(data) > importers.MAX_UPLOAD_BYTES:
        raise HTTPException(413, "This file is too large (limit 20 MB).")
    name = PurePath(file.filename or "untitled")
    suffix = name.suffix.lower()
    if suffix == ".txt":
        body = importers.normalize(importers.decode_txt(data))
    elif suffix == ".pdf":
        body = importers.extract_pdf(data)
    else:
        raise HTTPException(415, "Only .txt and .pdf files are supported.")
    return Preview(title=name.stem[:200] or "Untitled", body=body)
