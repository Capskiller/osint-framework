"""
Routes pour l'API Gateway OSINT
"""
from .health import router as health_router
from .auth import router as auth_router

# Import des autres routes (à implémenter)
try:
    from .investigations import router as investigations_router
except ImportError:
    # Route de base temporaire
    from fastapi import APIRouter
    investigations_router = APIRouter()

    @investigations_router.get("/")
    async def list_investigations():
        return {"message": "Investigations endpoint - À implémenter"}

try:
    from .modules import router as modules_router
except ImportError:
    from fastapi import APIRouter
    modules_router = APIRouter()

    @modules_router.get("/")
    async def list_modules():
        return {"message": "Modules endpoint - À implémenter"}

try:
    from .targets import router as targets_router
except ImportError:
    from fastapi import APIRouter
    targets_router = APIRouter()

    @targets_router.get("/")
    async def list_targets():
        return {"message": "Targets endpoint - À implémenter"}

try:
    from .results import router as results_router
except ImportError:
    from fastapi import APIRouter
    results_router = APIRouter()

    @results_router.get("/")
    async def list_results():
        return {"message": "Results endpoint - À implémenter"}

try:
    from .admin import router as admin_router
except ImportError:
    from fastapi import APIRouter
    admin_router = APIRouter()

    @admin_router.get("/")
    async def admin_dashboard():
        return {"message": "Admin endpoint - À implémenter"}

__all__ = [
    "health_router",
    "auth_router",
    "investigations_router",
    "modules_router",
    "targets_router",
    "results_router",
    "admin_router",
]