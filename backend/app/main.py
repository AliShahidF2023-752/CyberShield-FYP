"""FastAPI application factory."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.errors import register_error_handlers
from app.health import router as health_router


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    configure_logging(debug=settings.debug)

    app = FastAPI(
        title=settings.app_name,
        docs_url="/docs" if settings.debug else None,
        redoc_url="/redoc" if settings.debug else None,
    )

    # CORS (allowlist in production)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"] if settings.debug else [],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Error handlers
    register_error_handlers(app)

    # Health routes
    app.include_router(health_router, prefix=settings.api_v1_prefix)

    @app.on_event("startup")
    async def on_startup() -> None:
        import structlog

        logger = structlog.get_logger()
        logger.info("application_startup", app_name=settings.app_name, debug=settings.debug)

    @app.on_event("shutdown")
    async def on_shutdown() -> None:
        import structlog

        logger = structlog.get_logger()
        logger.info("application_shutdown")

    return app


app = create_app()
