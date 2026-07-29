import uuid
from datetime import datetime, timezone

import aiosqlite
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.db import get_db

router = APIRouter()


# ── Request / response models ─────────────────────────────────────────────────

class GuessCreate(BaseModel):
    session_id: str
    player: str
    quiz_territory_id: int
    guessed_territory_id: int | None = None  # null for wrong guesses; equals quiz_territory_id for correct


class GuessCreated(BaseModel):
    guess_id: str


# ── Endpoint ──────────────────────────────────────────────────────────────────

@router.post("/guesses", response_model=GuessCreated, status_code=201)
async def record_guess(
    body: GuessCreate,
    db: aiosqlite.Connection = Depends(get_db),
):
    # Validate session exists
    async with db.execute(
        "SELECT 1 FROM session_ft WHERE session_id = ?", (body.session_id,)
    ) as cur:
        if await cur.fetchone() is None:
            raise HTTPException(status_code=404, detail="Session not found")

    # Validate quiz territory exists
    async with db.execute(
        "SELECT 1 FROM territory_dm WHERE territory_id = ?", (body.quiz_territory_id,)
    ) as cur:
        if await cur.fetchone() is None:
            raise HTTPException(status_code=404, detail="quiz_territory_id not found")

    # Validate guessed territory if provided
    if body.guessed_territory_id is not None:
        async with db.execute(
            "SELECT 1 FROM territory_dm WHERE territory_id = ?", (body.guessed_territory_id,)
        ) as cur:
            if await cur.fetchone() is None:
                raise HTTPException(status_code=404, detail="guessed_territory_id not found")

    guess_id = str(uuid.uuid4())
    guessed_at = datetime.now(timezone.utc).isoformat()

    await db.execute(
        """INSERT INTO game_dm
               (guess_id, session_id, player, quiz_territory_id,
                guessed_territory_id, is_correct, guessed_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (
            guess_id,
            body.session_id,
            body.player,
            body.quiz_territory_id,
            body.guessed_territory_id,
            int(body.guessed_territory_id is not None and body.guessed_territory_id == body.quiz_territory_id),
            guessed_at,
        ),
    )
    await db.commit()
    return GuessCreated(guess_id=guess_id)
