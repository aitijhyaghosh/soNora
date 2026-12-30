"""
SoNora Backend - Main Application Entry Point
"""

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.app.schemas import HealthCheck
from backend.app.api import router as api_router
from backend.app.services import db


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Open the database at startup. Defaults to ./sonora.db."""
    db.init_db(os.getenv("SONORA_DATABASE_URL"))
    yield
    db.engine.dispose()



app = FastAPI(
    title="SoNora API",
    description="Music listening history analysis and recommendation engine",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify allowed origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthCheck)
async def health_check():
    """Health check endpoint."""
    return HealthCheck()


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "message": "SoNora API",
        "version": "0.1.0",
        "docs": "/docs",
    }


# Include API routes
app.include_router(api_router, prefix="/api/v1")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
