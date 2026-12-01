from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import app.models
from app.api.routes.auth import router as auth_router
from app.api.routes.gamification import router as gamification_router
from app.api.routes.sofia import router as sofia_router
from app.api.routes.tracking import router as tracking_router
from app.core.config import settings
from app.db.seed import seed_gamification_data
from app.db.session import Base, SessionLocal, engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_gamification_data(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    debug=settings.DEBUG,
    lifespan=lifespan,
)

allowed_origins = (
    ["*"]
    if settings.DEBUG
    else [
        "http://localhost:8081",
        "http://localhost:19006",
    ]
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False if settings.DEBUG else True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(tracking_router)
app.include_router(gamification_router)
app.include_router(sofia_router)


@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "ok", "app": settings.APP_NAME}
