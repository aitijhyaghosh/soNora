from fastapi import APIRouter
from backend.app.api import analyses, listening_history, health

router = APIRouter()

router.include_router(health.router, prefix="/health", tags=["health"])
router.include_router(listening_history.router, prefix="/listening-history", tags=["listening-history"])
router.include_router(analyses.router, prefix="/analyses", tags=["analyses"])
