"""FastAPI application factory."""

from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from app.api.public import router as public_router
from app.api.public_training import router as public_training_router
from app.api.v1.admin import router as admin_router
from app.api.v1.ai import router as ai_router
from app.api.v1.assessments import router as assessments_router
from app.api.v1.assistant import router as assistant_router
from app.api.v1.audit import router as audit_router
from app.api.v1.auth import limiter
from app.api.v1.auth import router as auth_router
from app.api.v1.browser import router as browser_router
from app.api.v1.campaigns import router as campaigns_router
from app.api.v1.cases import router as cases_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.gamification import router as gamification_router
from app.api.v1.identity import router as identity_router
from app.api.v1.incidents import router as incidents_router
from app.api.v1.learning import router as learning_router
from app.api.v1.me import router as me_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.org_culture import router as org_culture_router
from app.api.v1.platform import router as platform_router
from app.api.v1.platform_admin import router as platform_admin_router
from app.api.v1.reports import router as reports_router
from app.api.v1.risk import router as risk_router
from app.api.v1.scenarios import router as scenarios_router
from app.api.v1.settings import router as settings_router
from app.api.v1.study import router as study_router
from app.api.v1.toolkit import router as toolkit_router
from app.api.v1.twin import router as twin_router
from app.api.v1.url_scans import router as url_scans_router
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.errors import register_error_handlers
from app.health import router as health_router

# Import Celery tasks to ensure they're registered
from app.tasks import delivery  # noqa: F401
from app.tasks import risk as risk_tasks  # noqa: F401


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    configure_logging(debug=settings.debug)

    app = FastAPI(
        title=settings.app_name,
        docs_url="/docs" if settings.debug else None,
        redoc_url="/redoc" if settings.debug else None,
    )

    # Rate limiting (slowapi)
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)  # type: ignore[arg-type]
    app.add_middleware(SlowAPIMiddleware)

    # CORS (allowlist in production)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"] if settings.debug else [],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Security headers middleware (spec §6)
    @app.middleware("http")
    async def security_headers(request: Request, call_next: Any) -> Response:
        response: Response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; "
            "frame-ancestors 'none'; "
            "base-uri 'self'; "
            "form-action 'self'"
        )
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if not settings.debug:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    # Error handlers
    register_error_handlers(app)

    # Health routes
    app.include_router(health_router, prefix=settings.api_v1_prefix)

    # Auth routes
    app.include_router(auth_router, prefix=settings.api_v1_prefix)
    app.include_router(identity_router, prefix=settings.api_v1_prefix)

    # Admin routes (org management)
    app.include_router(admin_router, prefix=settings.api_v1_prefix)
    app.include_router(campaigns_router, prefix=settings.api_v1_prefix)
    app.include_router(ai_router, prefix=settings.api_v1_prefix)
    app.include_router(public_router)  # Public sim routes (no /api/v1 prefix)
    app.include_router(public_training_router)  # Token-link training routes
    app.include_router(url_scans_router, prefix=settings.api_v1_prefix)
    app.include_router(browser_router, prefix=settings.api_v1_prefix)
    app.include_router(reports_router, prefix=settings.api_v1_prefix)
    app.include_router(risk_router, prefix=settings.api_v1_prefix)
    app.include_router(dashboard_router, prefix=settings.api_v1_prefix)
    app.include_router(notifications_router, prefix=settings.api_v1_prefix)
    app.include_router(audit_router, prefix=settings.api_v1_prefix)
    app.include_router(settings_router, prefix=settings.api_v1_prefix)
    app.include_router(assistant_router, prefix=settings.api_v1_prefix)
    app.include_router(me_router, prefix=settings.api_v1_prefix)
    app.include_router(platform_router, prefix=settings.api_v1_prefix)
    app.include_router(learning_router, prefix=settings.api_v1_prefix)
    app.include_router(assessments_router, prefix=settings.api_v1_prefix)
    app.include_router(twin_router, prefix=settings.api_v1_prefix)
    app.include_router(scenarios_router, prefix=settings.api_v1_prefix)
    app.include_router(cases_router, prefix=settings.api_v1_prefix)
    app.include_router(incidents_router, prefix=settings.api_v1_prefix)
    app.include_router(toolkit_router, prefix=settings.api_v1_prefix)
    app.include_router(gamification_router, prefix=settings.api_v1_prefix)
    app.include_router(org_culture_router, prefix=settings.api_v1_prefix)
    app.include_router(platform_admin_router, prefix=settings.api_v1_prefix)
    app.include_router(study_router, prefix=settings.api_v1_prefix)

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
