from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.core.logging_setup import setup_logging
from app.db.session import check_database


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Logs whether the database is reachable at startup. A failure is logged, not fatal,
    # so /api/health still answers while the database is being fixed.
    check_database()
    yield


def create_app() -> FastAPI:
    setup_logging()
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version="2.0.0",
                  docs_url="/api/docs", openapi_url="/api/openapi.json", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
    register_error_handlers(app)
    app.include_router(api_router)

    @app.get("/api/health", tags=["system"])
    def health():
        return {"status": "ok", "app": settings.app_name}

    return app


app = create_app()
