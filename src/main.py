"""
FastAPI application entry point.

Initializes the sync service with middleware, routing, and lifecycle management.
"""

import logging
from typing import cast

from fastapi import Request, Response, status
from fastapi.responses import JSONResponse

from .app_factory import create_app

logger = logging.getLogger(__name__)

# Create FastAPI application
app = create_app()


# Root endpoint
@app.get("/")
async def root(request: Request) -> dict[str, str]:
    """
    Root endpoint.

    Returns:
        API information.
    """
    return {
        "name": "Audiobookshelf to BookWyrm Sync",
        "version": "0.1.0",
        "docs": "/docs",
        "health": "/health",
        "status": "/status",
    }


# Mapping UI endpoint
@app.get("/mappings")
async def mappings_ui(request: Request) -> Response:
    """
    Serve the mappings management UI.

    Returns:
        HTML page for managing book mappings.
    """
    templates = getattr(app.state, "templates", None)

    if templates is None:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"error": "Templates not available"},
        )

    try:
        return cast(
            Response, templates.TemplateResponse("mappings.html", {"request": request})
        )
    except Exception as e:
        logger.error(f"Error rendering template: {e}")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"error": "Failed to render template"},
        )
