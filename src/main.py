"""Main FastAPI application entry point."""

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.api.middleware.auth import RateLimiter
from src.api.middleware.logging import LoggingMiddleware
from src.api.routes import agents, approvals, health
from src.config import get_settings
from src.utils.logging import configure_logging, get_logger

settings = get_settings()
logger = get_logger(__name__)
rate_limiter = RateLimiter()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    # Startup
    configure_logging(
        level=settings.monitoring.log_level,
        json_format=settings.monitoring.log_format == "json",
    )
    
    logger.info(
        "application_startup",
        app_name=settings.app_name,
        env=settings.app_env.value,
        version="1.0.0",
    )
    
    # Warm up LLM router
    from src.llm.router import LLMRouter
    router = LLMRouter()
    await router.health_check_all()
    app.state.llm_router = router
    
    yield
    
    # Shutdown
    logger.info("application_shutdown")
    if hasattr(app.state, "llm_router"):
        await app.state.llm_router.close_all()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title=settings.app_name,
        description="Autonomous Agentic AI system for IT Operations and Administration",
        version="1.0.0",
        docs_url="/docs" if settings.is_development else None,
        redoc_url="/redoc" if settings.is_development else None,
        lifespan=lifespan,
    )
    
    # Middleware
    app.add_middleware(LoggingMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if settings.is_development else [],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # Exception handlers
    @app.exception_handler(Exception)
    async def global_exception_handler(request, exc):
        logger.error("unhandled_exception", error=str(exc), path=request.url.path)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error_code": "INTERNAL_ERROR",
                "message": "An unexpected error occurred",
                "detail": str(exc) if settings.is_development else None,
            },
        )
    
    # Include routers
    app.include_router(health.router)
    app.include_router(agents.router)
    app.include_router(approvals.router)
    
    @app.get("/")
    async def root():
        return {
            "name": settings.app_name,
            "version": "1.0.0",
            "status": "running",
            "docs": "/docs" if settings.is_development else None,
        }
    
    @app.get("/version")
    async def version():
        return {
            "version": "1.0.0",
            "build": "production",
            "features": {
                "autoremediate": settings.feature_autoremediate,
                "predictive_alerts": settings.feature_predictive_alerts,
                "cost_optimization": settings.feature_cost_optimization,
                "security_scanning": settings.feature_security_scanning,
            },
        }
    
    return app


app = create_app()


def main():
    """Entry point for running the application."""
    import uvicorn
    
    uvicorn.run(
        "src.main:app",
        host=settings.app_host,
        port=settings.app_port,
        workers=settings.app_workers,
        reload=settings.is_development,
        log_level=settings.monitoring.log_level.lower(),
    )


if __name__ == "__main__":
    main()
