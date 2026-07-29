import json

import aiosqlite
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from app.db import get_db

router = APIRouter()

# Display config for each region — order controls UI sort order
REGION_META: dict[str, str] = {
    "world":         "World",
    "europe":        "Europe",
    "asia":          "Asia",
    "north_america": "North America",
}


# ── Response models ───────────────────────────────────────────────────────────

class RegionOut(BaseModel):
    id: str
    name: str
    territory_count: int


class TerritoryOut(BaseModel):
    territory_id: int
    territory_name: str
    alternate_names: list[str]
    svg_path_id: str


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/regions", response_model=list[RegionOut])
async def list_regions(db: aiosqlite.Connection = Depends(get_db)):
    async with db.execute(
        "SELECT region, COUNT(*) AS n FROM territory_dm GROUP BY region"
    ) as cur:
        rows = {r["region"]: r["n"] async for r in cur}

    return [
        RegionOut(id=rid, name=display, territory_count=rows.get(rid, 0))
        for rid, display in REGION_META.items()
        if rid in rows
    ]


@router.get("/territories", response_model=list[TerritoryOut])
async def list_territories(
    region: str = Query(..., description="Region id, e.g. europe"),
    db: aiosqlite.Connection = Depends(get_db),
):
    if region not in REGION_META:
        raise HTTPException(status_code=404, detail=f"Unknown region: {region}")

    async with db.execute(
        """SELECT territory_id, territory_name, alternate_names, svg_path_id
           FROM territory_dm
           WHERE region = ?
           ORDER BY territory_name""",
        (region,),
    ) as cur:
        rows = await cur.fetchall()

    if not rows:
        raise HTTPException(status_code=404, detail=f"No territories found for region: {region}")

    return [
        TerritoryOut(
            territory_id=r["territory_id"],
            territory_name=r["territory_name"],
            alternate_names=json.loads(r["alternate_names"]),
            svg_path_id=r["svg_path_id"],
        )
        for r in rows
    ]
