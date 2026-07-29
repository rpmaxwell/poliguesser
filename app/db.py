import os
from collections.abc import AsyncGenerator
from pathlib import Path

import aiosqlite

_DEFAULT_DB = Path(__file__).parent.parent / "db" / "poliguesser.db"
DB_PATH = Path(os.environ.get("DB_PATH", str(_DEFAULT_DB)))
SCHEMA_PATH = Path(__file__).parent.parent / "db" / "schema.sql"


async def get_db() -> AsyncGenerator[aiosqlite.Connection, None]:
    db = await aiosqlite.connect(DB_PATH)
    db.row_factory = aiosqlite.Row
    await db.execute("PRAGMA foreign_keys = ON")
    try:
        yield db
    finally:
        await db.close()


async def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not SCHEMA_PATH.exists():
        raise FileNotFoundError(f"Schema file not found: {SCHEMA_PATH}")
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA foreign_keys = ON")
        schema = SCHEMA_PATH.read_text()
        await db.executescript(schema)
        await db.commit()
