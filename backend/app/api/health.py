from fastapi import APIRouter

router = APIRouter(tags=["System"])


@router.get("/health", summary="Application health check")
async def health_check() -> dict:
    return {
        "status": "healthy",
        "service": "DealMind AI",
        "version": "0.1.0",
    }
