from __future__ import annotations
import os
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Optional, Tuple, Dict, Any, List

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import create_async_engine, AsyncEngine
from sqlalchemy import text
from databases import Database


class MediaType(str, Enum):
    image = "image"
    video = "video"
    audio = "audio"


async def init_db(db_path: Path):
    db_url = f"sqlite+aiosqlite:///{db_path}"
    engine: AsyncEngine = create_async_engine(db_url, future=True)
    async with engine.begin() as conn:
        await conn.run_sync(lambda c: None)  # ensure file exists
        await conn.execute(text(
            """
            CREATE TABLE IF NOT EXISTS media (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                type TEXT NOT NULL,
                title TEXT,
                path TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS project_base_images (
                project_id INTEGER NOT NULL,
                media_id INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS slideshows (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                data TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        ))
    await engine.dispose()


@dataclass
class Gallery:
    db_path: Path
    media_root: Path

    @property
    def _db(self) -> Database:
        return Database(f"sqlite+aiosqlite:///{self.db_path}")

    async def list_media(self) -> List[Dict[str, Any]]:
        db = self._db
        await db.connect()
        rows = await db.fetch_all("SELECT id, type, title, path, created_at FROM media ORDER BY id DESC")
        await db.disconnect()
        return [dict(r) for r in rows]

    async def get_media(self, item_id: int) -> Optional[Dict[str, Any]]:
        db = self._db
        await db.connect()
        row = await db.fetch_one("SELECT id, type, title, path, created_at FROM media WHERE id = :id", {"id": item_id})
        await db.disconnect()
        return dict(row) if row else None

    async def save_upload(self, file, media_type: MediaType, title: Optional[str]) -> Tuple[Path, Dict[str, Any]]:
        suffix = {
            MediaType.image: ".jpg",
            MediaType.video: ".mp4",
            MediaType.audio: ".mp3",
        }[media_type]

        subdir = self.media_root / ("images" if media_type == MediaType.image else "videos" if media_type == MediaType.video else "audio")
        subdir.mkdir(parents=True, exist_ok=True)
        # naive unique name
        import time
        fname = f"{int(time.time()*1000)}{suffix}"
        fpath = subdir / fname

        # file is an UploadFile-like with .file or bytes
        if hasattr(file, "file"):
            data = file.file.read()
        else:
            data = file.read()
        with open(fpath, "wb") as f:
            f.write(data)

        db = self._db
        await db.connect()
        mid = await db.execute(
            "INSERT INTO media (type, title, path) VALUES (:t, :title, :p)",
            {"t": media_type.value, "title": title, "p": str(fpath.relative_to(self.media_root))}
        )
        row = await db.fetch_one("SELECT id, type, title, path, created_at FROM media WHERE id = :id", {"id": mid})
        await db.disconnect()
        return fpath, dict(row)

    async def create_project(self, name: str) -> int:
        db = self._db
        await db.connect()
        pid = await db.execute("INSERT INTO projects (name) VALUES (:n)", {"n": name})
        await db.disconnect()
        return pid

    async def get_project(self, project_id: int) -> Optional[Dict[str, Any]]:
        db = self._db
        await db.connect()
        row = await db.fetch_one("SELECT id, name FROM projects WHERE id = :id", {"id": project_id})
        await db.disconnect()
        return dict(row) if row else None

    async def add_base_image(self, project_id: int, media_id: int):
        db = self._db
        await db.connect()
        await db.execute(
            "INSERT INTO project_base_images (project_id, media_id) VALUES (:p, :m)",
            {"p": project_id, "m": media_id}
        )
        await db.disconnect()

    async def save_slideshow(self, data: str) -> int:
        db = self._db
        await db.connect()
        sid = await db.execute("INSERT INTO slideshows (data) VALUES (:d)", {"d": data})
        await db.disconnect()
        return sid

    async def get_slideshow(self, sid: int) -> Optional[str]:
        db = self._db
        await db.connect()
        row = await db.fetch_one("SELECT data FROM slideshows WHERE id = :id", {"id": sid})
        await db.disconnect()
        return row[0] if row else None

