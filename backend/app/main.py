from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes_auth import router as auth_router
from app.api.routes_analysis import router as analysis_router
from app.api.routes_health import router as health_router
from app.api.routes_stac import router as stac_router
from app.api.routes_upload import router as upload_router
from app.config import get_settings
from app.db.session import init_db
from app.services.file_store import ensure_data_dirs
from app.services.mongo_store import init_mongo_indexes


def create_app() -> FastAPI:
    settings = get_settings()
    ensure_data_dirs()
    init_db(settings)
    init_mongo_indexes()

    app = FastAPI(title=settings.app_name, version=settings.app_version)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(auth_router, prefix=settings.api_prefix)
    app.include_router(health_router, prefix=settings.api_prefix)
    app.include_router(upload_router, prefix=settings.api_prefix)
    app.include_router(analysis_router, prefix=settings.api_prefix)
    app.include_router(stac_router, prefix=settings.api_prefix)
    return app


app = create_app()
