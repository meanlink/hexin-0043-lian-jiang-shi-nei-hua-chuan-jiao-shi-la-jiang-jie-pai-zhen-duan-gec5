from fastapi import APIRouter

from domain import group_routes, segment_routes

router = APIRouter()
router.include_router(group_routes.router)
router.include_router(segment_routes.router)
