import uuid
from datetime import datetime, timezone

import aiosqlite
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from app.db import get_db
from app.routers.regions import REGION_META

router = APIRouter()


# ── Request / response models ─────────────────────────────────────────────────

class SessionCreate(BaseModel):
    session_type: str   # "practice" | "challenge"
    map_region: str     # e.g. "europe"
    device_type: str | None = None  # "mobile" | "tablet" | "desktop"


class SessionOut(BaseModel):
    session_id: str


class GuessOut(BaseModel):
    guess_id: str
    player: str
    is_correct: bool
    guessed_at: str
    quiz_territory_id: int
    quiz_territory_name: str
    quiz_svg_path_id: str
    guessed_territory_id: int | None
    guessed_territory_name: str | None


class SessionSummaryOut(BaseModel):
    session_id: str
    session_type: str
    map_region: str
    created_at: str
    guesses: list[GuessOut]


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post("/sessions", response_model=SessionOut, status_code=201)
async def create_session(
    body: SessionCreate,
    request: Request,
    db: aiosqlite.Connection = Depends(get_db),
):
    if body.map_region not in REGION_META:
        raise HTTPException(status_code=422, detail=f"Unknown map_region: {body.map_region}")

    session_id = str(uuid.uuid4())
    ip = request.headers.get("X-Real-IP") or (request.client.host if request.client else None)
    created_at = datetime.now(timezone.utc).isoformat()

    await db.execute(
        """INSERT INTO session_ft
               (session_id, ip, device_type, session_type, map_region, created_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (session_id, ip, body.device_type, body.session_type, body.map_region, created_at),
    )
    await db.commit()
    return SessionOut(session_id=session_id)


@router.get("/sessions/{session_id}/summary", response_model=SessionSummaryOut)
async def session_summary(
    session_id: str,
    db: aiosqlite.Connection = Depends(get_db),
):
    async with db.execute(
        "SELECT * FROM session_ft WHERE session_id = ?", (session_id,)
    ) as cur:
        session = await cur.fetchone()

    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    async with db.execute(
        """SELECT
               g.guess_id,
               g.player,
               g.is_correct,
               g.guessed_at,
               g.quiz_territory_id,
               qt.territory_name  AS quiz_territory_name,
               qt.svg_path_id     AS quiz_svg_path_id,
               g.guessed_territory_id,
               gt.territory_name  AS guessed_territory_name
           FROM game_dm g
           JOIN  territory_dm qt ON g.quiz_territory_id    = qt.territory_id
           LEFT JOIN territory_dm gt ON g.guessed_territory_id = gt.territory_id
           WHERE g.session_id = ?
           ORDER BY g.guessed_at""",
        (session_id,),
    ) as cur:
        guess_rows = await cur.fetchall()

    guesses = [
        GuessOut(
            guess_id=r["guess_id"],
            player=r["player"],
            is_correct=bool(r["is_correct"]),
            guessed_at=r["guessed_at"],
            quiz_territory_id=r["quiz_territory_id"],
            quiz_territory_name=r["quiz_territory_name"],
            quiz_svg_path_id=r["quiz_svg_path_id"],
            guessed_territory_id=r["guessed_territory_id"],
            guessed_territory_name=r["guessed_territory_name"],
        )
        for r in guess_rows
    ]

    return SessionSummaryOut(
        session_id=session["session_id"],
        session_type=session["session_type"],
        map_region=session["map_region"],
        created_at=session["created_at"],
        guesses=guesses,
    )
