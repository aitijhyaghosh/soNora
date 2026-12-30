from fastapi import APIRouter
from backend.app.schemas import HealthCheck

router = APIRouter()


@router.get("", response_model=HealthCheck)
async def health_check():
    """Health check endpoint."""
    return HealthCheck()
