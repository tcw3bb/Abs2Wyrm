"""Audiobookshelf API client."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx


class ABSClient:
    """Async HTTP client for Audiobookshelf API."""

    def __init__(self, base_url: str, token: str) -> None:
        self.base_url = base_url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {token}"}

    async def _get(self, path: str, params: dict | None = None) -> Any:
        url = f"{self.base_url}{path}"
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(url, headers=self._headers, params=params)
            resp.raise_for_status()
            return resp.json()

    async def get_me(self) -> dict:
        """GET /api/me - user profile + mediaProgress."""
        return await self._get("/api/me")

    async def get_listening_stats(self) -> dict:
        """GET /api/me/listening-stats - aggregated listening data."""
        return await self._get("/api/me/listening-stats")

    async def get_listening_sessions(self, page: int = 0, per_page: int = 100) -> dict:
        """GET /api/me/listening-sessions - paginated session history."""
        return await self._get(
            "/api/me/listening-sessions",
            params={"page": page, "itemsPerPage": per_page},
        )

    async def get_all_listening_sessions(self) -> list[dict]:
        """Fetch all listening sessions across all pages."""
        all_sessions: list[dict] = []
        page = 0
        per_page = 100
        while True:
            data = await self.get_listening_sessions(page=page, per_page=per_page)
            sessions = data.get("sessions", [])
            all_sessions.extend(sessions)
            total = data.get("total", 0)
            if len(all_sessions) >= total or not sessions:
                break
            page += 1
        return all_sessions

    async def get_libraries(self) -> list[dict]:
        """GET /api/libraries - list of libraries."""
        data = await self._get("/api/libraries")
        return data.get("libraries", [])

    async def get_library_stats(self, library_id: str) -> dict:
        """GET /api/libraries/{id}/stats - library totals."""
        return await self._get(f"/api/libraries/{library_id}/stats")

    async def get_library_items(
        self, library_id: str, sort: str = "addedAt", desc: int = 1
    ) -> list[dict]:
        """GET /api/libraries/{id}/items - all items with metadata."""
        all_items: list[dict] = []
        page = 0
        limit = 100
        while True:
            data = await self._get(
                f"/api/libraries/{library_id}/items",
                params={"sort": sort, "desc": desc, "page": page, "limit": limit},
            )
            items = data.get("results", [])
            all_items.extend(items)
            total = data.get("total", 0)
            if len(all_items) >= total or not items:
                break
            page += 1
        return all_items

    async def get_item(self, item_id: str) -> dict:
        """GET /api/items/{id} - full item metadata."""
        return await self._get(f"/api/items/{item_id}")

    async def fetch_all_data(self, libraries: list[str] | None = None) -> dict:
        """Fetch all required data in parallel."""
        me_task = self.get_me()
        stats_task = self.get_listening_stats()
        sessions_task = self.get_all_listening_sessions()
        libs_task = self.get_libraries()

        me, listening_stats, sessions, all_libraries = await asyncio.gather(
            me_task, stats_task, sessions_task, libs_task
        )

        # Filter libraries if specified
        if libraries:
            all_libraries = [
                lib
                for lib in all_libraries
                if lib["id"] in libraries or lib["name"] in libraries
            ]

        # Fetch per-library data in parallel
        lib_stats_tasks = [self.get_library_stats(lib["id"]) for lib in all_libraries]
        lib_items_tasks = [self.get_library_items(lib["id"]) for lib in all_libraries]

        lib_stats_results, lib_items_results = await asyncio.gather(
            asyncio.gather(*lib_stats_tasks),
            asyncio.gather(*lib_items_tasks),
        )

        library_data = [
            {
                "library": lib,
                "stats": stats,
                "items": items,
            }
            for lib, stats, items in zip(
                all_libraries, lib_stats_results, lib_items_results, strict=True
            )
        ]

        return {
            "me": me,
            "listening_stats": listening_stats,
            "sessions": sessions,
            "libraries": library_data,
        }
