"""Shared FastAPI dependencies: add `db: Db` or `client: Claude` to an endpoint's parameters."""

import sqlite3
from typing import Annotated

import anthropic
from fastapi import Depends

from . import llm
from .db import get_db

Db = Annotated[sqlite3.Connection, Depends(get_db)]
Claude = Annotated[anthropic.Anthropic, Depends(llm.get_client)]
