from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.errors import install_error_handlers
from app.core.middleware import RequestContextMiddleware
from app.modules.ai.routes import router as ai_router
from app.modules.auth.routes import router as auth_router
from app.modules.campaigns.routes import router as campaigns_router
from app.modules.feed.routes import router as feed_router
from app.modules.geography.routes import router as geo_router
from app.modules.health.routes import router as health_router
from app.modules.issues.routes import router as issues_router
from app.modules.me.routes import router as me_router
from app.modules.media.routes import router as media_router
from app.modules.moderation.routes import admin as admin_router
from app.modules.moderation.routes import public as moderation_router
from app.modules.posts.routes import router as posts_router
from app.modules.realtime.routes import router as realtime_router
from app.modules.representatives.admin import router as directory_admin_router
from app.modules.representatives.routes import router as reps_router
from app.modules.sharing.routes import router as sharing_router
from app.modules.social import routes as social
from app.modules.trending.routes import router as trending_router
from app.modules.users.routes import router as users_router


def create_app() -> FastAPI:
    settings = get_settings()
    settings.validate_for_runtime()
    app = FastAPI(title="India Civic Platform API", version="0.1.0", docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Requested-With", "X-Request-ID"],
    )
    install_error_handlers(app)
    for r in (
        health_router,
        auth_router,
        geo_router,
        me_router,
        media_router,
        posts_router,
        issues_router,
        reps_router,
        realtime_router,
        directory_admin_router,
        social.engage,
        social.comments,
        social.follows,
        social.mine,
        social.notes,
        campaigns_router,
        sharing_router,
        ai_router,
        moderation_router,
        admin_router,
        trending_router,
        feed_router,
        users_router,
    ):
        app.include_router(r, prefix="/api/v1")
    return app


app = create_app()
