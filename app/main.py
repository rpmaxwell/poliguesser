from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from app.db import init_db
from app.routers import guesses, health, regions, sessions

STATIC_DIR = Path(__file__).parent.parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(title="PoliGuesser", lifespan=lifespan)

app.include_router(health.router,   prefix="/api")
app.include_router(regions.router,  prefix="/api")
app.include_router(sessions.router, prefix="/api")
app.include_router(guesses.router,  prefix="/api")

# Serve static assets (CSS, JS, maps, etc.)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")
