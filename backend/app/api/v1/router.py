"""Version 1 API router aggregating all resource routers."""

from fastapi import APIRouter

from app.api.v1 import auth, health, media, outfits, scans, users, wardrobes

v1_router = APIRouter()
v1_router.include_router(health.router)
v1_router.include_router(auth.router)
v1_router.include_router(users.router)
v1_router.include_router(scans.router)
v1_router.include_router(scans.ws_router)
v1_router.include_router(wardrobes.router)
v1_router.include_router(outfits.router)
v1_router.include_router(media.router)
