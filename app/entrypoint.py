"""Serve the local browser build and APIs from one origin."""

from pathlib import Path

from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.server.main import app

DIST = Path(__file__).parent / "dist"
app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(DIST / "index.html", headers={"Cache-Control": "no-cache"})
