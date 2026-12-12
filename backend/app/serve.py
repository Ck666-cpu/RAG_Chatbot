"""
Optional single-process mode: one server for both the API and the website
(no nginx needed, e.g. for a small VM or a one-container deployment).

Serves the API under /api (the same prefix nginx uses in docker-compose) and
the built Angular app from STATIC_DIR at /, with index.html as the fallback for
client-side routes such as /chat or /admin/docs.

    STATIC_DIR=/app/static uvicorn app.serve:app --host 0.0.0.0 --port 7860
"""
import os

from fastapi import FastAPI
from fastapi.responses import FileResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.staticfiles import StaticFiles

from app.core.config import settings
from app.main import app as api, lifespan


class SPAStaticFiles(StaticFiles):
    """Static files with index.html fallback for Angular routes."""

    async def get_response(self, path, scope):
        try:
            response = await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code != 404:
                raise
            response = None
        if response is None or response.status_code == 404:
            return FileResponse(os.path.join(self.directory, "index.html"))
        return response


# Mounted sub-apps do not run their own lifespan, so the root app runs the API's.
app = FastAPI(title="CRAG Showcase", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/api", api)

if settings.STATIC_DIR and os.path.isdir(settings.STATIC_DIR):
    app.mount("/", SPAStaticFiles(directory=settings.STATIC_DIR, html=True), name="spa")
