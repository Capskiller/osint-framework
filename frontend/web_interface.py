#!/usr/bin/env python3
"""
Interface Web complète pour le Framework OSINT
"""

import asyncio
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from pathlib import Path

from fastapi import FastAPI, Request, HTTPException, Depends, Form, status
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
import aiohttp
import asyncpg
import redis.asyncio as aioredis
from pydantic import BaseModel

# Configuration des logs
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Modèles Pydantic
class InvestigationRequest(BaseModel):
    target: str
    investigation_type: str
    modules: List[str]

class UserLogin(BaseModel):
    username: str
    password: str

class SystemStatus(BaseModel):
    status: str
    services: Dict[str, str]
    timestamp: datetime

# Configuration
class WebConfig:
    """Configuration de l'interface web"""
    API_GATEWAY_URL = "http://localhost:8080"
    MCP_SERVER_URL = "http://localhost:8081"
    REDIS_URL = "redis://:test-redis-password@localhost:6379/0"
    SECRET_KEY = "test-secret-key-for-development-only-32chars"

    # Utilisateurs de test (en production, utiliser une vraie DB)
    USERS = {
        "admin": "osint2024",
        "analyst": "analyst123",
        "demo": "demo"
    }

# Application FastAPI
app = FastAPI(
    title="OSINT Framework - Interface Web",
    description="Interface utilisateur complète pour le Framework OSINT",
    version="1.0.0"
)

# Middleware de sécurité
@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    """Ajouter des headers de sécurité à toutes les réponses"""
    response = await call_next(request)

    # Content Security Policy
    csp = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://cdn.tailwindcss.com https://cdnjs.cloudflare.com; "
        "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://cdnjs.cloudflare.com; "
        "font-src 'self' https://cdnjs.cloudflare.com; "
        "img-src 'self' data: https:; "
        "connect-src 'self' http://localhost:8080 http://localhost:8081; "
        "frame-ancestors 'none';"
    )

    response.headers["Content-Security-Policy"] = csp
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"

    return response

# Middleware CORS (Configuration plus restrictive pour la production)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8090", "http://127.0.0.1:8090"],  # Restrictif pour production
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)

# Configuration des templates
templates_dir = Path(__file__).parent / "templates"
templates_dir.mkdir(exist_ok=True)
templates = Jinja2Templates(directory=str(templates_dir))

# Configuration des fichiers statiques
static_dir = Path(__file__).parent / "static"
static_dir.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# Variables globales pour les connexions
redis_client = None
security = HTTPBearer(auto_error=False)

# Stockage temporaire en mémoire (fallback quand Redis n'est pas disponible)
memory_store = {}

async def startup_event():
    """Initialisation de l'application"""
    global redis_client
    try:
        redis_client = aioredis.from_url(WebConfig.REDIS_URL, decode_responses=True)
        await redis_client.ping()
        logger.info("✅ Redis connecté pour l'interface web")
    except Exception as e:
        logger.warning(f"⚠️ Redis non disponible, mode dégradé activé: {e}")
        redis_client = None

app.add_event_handler("startup", startup_event)

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Obtenir l'utilisateur actuel (authentification simple)"""
    if not credentials:
        return None

    # Ici on devrait valider le JWT, pour la démo on accepte tout
    return {"username": "demo", "role": "analyst"}

# Routes principales

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request, user = Depends(get_current_user)):
    """Dashboard principal"""
    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "user": user,
        "title": "OSINT Framework - Dashboard"
    })

@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    """Page de connexion"""
    return templates.TemplateResponse("login.html", {
        "request": request,
        "title": "OSINT Framework - Connexion"
    })

@app.post("/api/auth/login")
async def login(request: Request, username: str = Form(...), password: str = Form(...)):
    """Authentification utilisateur"""
    if username in WebConfig.USERS and WebConfig.USERS[username] == password:
        # En production, générer un vrai JWT
        token = f"fake-jwt-{username}-{datetime.now().timestamp()}"

        # Sauvegarder la session
        if redis_client:
            await redis_client.setex(f"session:{token}", 3600, json.dumps({
                "username": username,
                "login_time": datetime.now().isoformat()
            }))

        return {"success": True, "token": token, "username": username}
    else:
        raise HTTPException(status_code=401, detail="Identifiants invalides")

@app.get("/api/system/status")
async def get_system_status():
    """Obtenir le statut du système"""
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(f"{WebConfig.API_GATEWAY_URL}/health") as response:
                if response.status == 200:
                    data = await response.json()
                    return SystemStatus(
                        status=data.get("status", "unknown"),
                        services=data.get("services", {}),
                        timestamp=datetime.now()
                    )
                else:
                    return SystemStatus(
                        status="error",
                        services={},
                        timestamp=datetime.now()
                    )
    except Exception as e:
        logger.error(f"Erreur statut système: {e}")
        return SystemStatus(
            status="offline",
            services={},
            timestamp=datetime.now()
        )

@app.get("/api/modules/list")
async def get_modules_list():
    """Obtenir la liste des modules OSINT"""
    modules = [
        {
            "id": "dns",
            "name": "DNS Resolution",
            "description": "Résolution DNS et reverse lookup",
            "status": "active",
            "capabilities": ["A records", "MX records", "Reverse DNS"]
        },
        {
            "id": "network",
            "name": "Network Scanner",
            "description": "Scan de ports et détection de services",
            "status": "active",
            "capabilities": ["Port scanning", "Service detection"]
        },
        {
            "id": "whois",
            "name": "WHOIS Lookup",
            "description": "Informations de domaine et IP",
            "status": "inactive",
            "capabilities": ["Domain info", "IP ownership"]
        },
        {
            "id": "github",
            "name": "GitHub OSINT",
            "description": "Recherche d'informations sur GitHub",
            "status": "inactive",
            "capabilities": ["User search", "Repository analysis"]
        }
    ]
    return {"modules": modules}

@app.post("/api/investigation/start")
async def start_investigation(request: InvestigationRequest, user = Depends(get_current_user)):
    """Démarrer une nouvelle investigation"""
    try:
        # Validation
        if not request.target:
            raise HTTPException(status_code=400, detail="Target requis")

        if not request.modules:
            raise HTTPException(status_code=400, detail="Au moins un module requis")

        # Créer l'investigation
        investigation_id = f"inv_{int(datetime.now().timestamp())}"

        investigation_data = {
            "id": investigation_id,
            "target": request.target,
            "type": request.investigation_type,
            "modules": request.modules,
            "status": "started",
            "created_at": datetime.now().isoformat(),
            "created_by": user.get("username", "anonymous") if user else "anonymous",
            "results": {}
        }

        # Sauvegarder dans Redis ou mémoire
        if redis_client:
            await redis_client.setex(
                f"investigation:{investigation_id}",
                86400,  # 24h
                json.dumps(investigation_data)
            )
        else:
            # Fallback en mémoire
            memory_store[f"investigation:{investigation_id}"] = investigation_data

        # Simuler le lancement des modules
        await asyncio.sleep(0.1)  # Délai simulation

        # Exécuter les modules sélectionnés
        results = {}

        if "dns" in request.modules:
            # Appeler le module DNS via l'API Gateway
            try:
                async with aiohttp.ClientSession() as session:
                    data = {"domain": request.target}
                    async with session.post(f"{WebConfig.API_GATEWAY_URL}/test/dns", json=data) as response:
                        if response.status == 200:
                            results["dns"] = await response.json()
                        else:
                            results["dns"] = {"error": "Module DNS indisponible"}
            except:
                results["dns"] = {"error": "Impossible de contacter le module DNS"}

        if "network" in request.modules:
            results["network"] = {
                "scan_type": "basic",
                "target": request.target,
                "status": "simulated",
                "note": "Module en développement"
            }

        # Mettre à jour l'investigation
        investigation_data["results"] = results
        investigation_data["status"] = "completed"
        investigation_data["completed_at"] = datetime.now().isoformat()

        if redis_client:
            await redis_client.setex(
                f"investigation:{investigation_id}",
                86400,
                json.dumps(investigation_data)
            )
        else:
            # Fallback en mémoire
            memory_store[f"investigation:{investigation_id}"] = investigation_data

        return {
            "success": True,
            "investigation_id": investigation_id,
            "status": "completed",
            "results": results
        }

    except Exception as e:
        logger.error(f"Erreur investigation: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/investigation/{investigation_id}")
async def get_investigation(investigation_id: str, user = Depends(get_current_user)):
    """Obtenir les détails d'une investigation"""
    try:
        if redis_client:
            data = await redis_client.get(f"investigation:{investigation_id}")
            if data:
                return json.loads(data)
        else:
            # Fallback en mémoire
            data = memory_store.get(f"investigation:{investigation_id}")
            if data:
                return data

        raise HTTPException(status_code=404, detail="Investigation non trouvée")
    except Exception as e:
        logger.error(f"Erreur récupération investigation: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/investigations/list")
async def list_investigations(user = Depends(get_current_user)):
    """Lister toutes les investigations"""
    try:
        investigations = []

        if redis_client:
            keys = await redis_client.keys("investigation:*")
            for key in keys:
                data = await redis_client.get(key)
                if data:
                    inv_data = json.loads(data)
                    investigations.append({
                        "id": inv_data["id"],
                        "target": inv_data["target"],
                        "type": inv_data["type"],
                        "status": inv_data["status"],
                        "created_at": inv_data["created_at"],
                        "created_by": inv_data.get("created_by", "unknown")
                    })
        else:
            # Fallback en mémoire
            for key, inv_data in memory_store.items():
                if key.startswith("investigation:"):
                    investigations.append({
                        "id": inv_data["id"],
                        "target": inv_data["target"],
                        "type": inv_data["type"],
                        "status": inv_data["status"],
                        "created_at": inv_data["created_at"],
                        "created_by": inv_data.get("created_by", "unknown")
                    })

        # Trier par date de création (plus récent en premier)
        investigations.sort(key=lambda x: x["created_at"], reverse=True)

        return {"investigations": investigations}

    except Exception as e:
        logger.error(f"Erreur listage investigations: {e}")
        return {"investigations": []}

@app.get("/api/stats/overview")
async def get_stats_overview():
    """Obtenir les statistiques générales"""
    try:
        stats = {
            "total_investigations": 0,
            "active_modules": 2,
            "total_modules": 4,
            "system_uptime": "uptime_placeholder",
            "last_activity": datetime.now().isoformat()
        }

        # Compter les investigations
        if redis_client:
            keys = await redis_client.keys("investigation:*")
            stats["total_investigations"] = len(keys)
        else:
            # Fallback en mémoire
            investigation_keys = [k for k in memory_store.keys() if k.startswith("investigation:")]
            stats["total_investigations"] = len(investigation_keys)

        return stats

    except Exception as e:
        logger.error(f"Erreur statistiques: {e}")
        return {
            "total_investigations": 0,
            "active_modules": 0,
            "total_modules": 0,
            "system_uptime": "unknown",
            "last_activity": datetime.now().isoformat()
        }

# Routes pour les pages HTML

@app.get("/modules", response_class=HTMLResponse)
async def modules_page(request: Request, user = Depends(get_current_user)):
    """Page de gestion des modules"""
    return templates.TemplateResponse("modules.html", {
        "request": request,
        "user": user,
        "title": "OSINT Framework - Modules"
    })

@app.get("/investigations", response_class=HTMLResponse)
async def investigations_page(request: Request, user = Depends(get_current_user)):
    """Page des investigations"""
    return templates.TemplateResponse("investigations.html", {
        "request": request,
        "user": user,
        "title": "OSINT Framework - Investigations"
    })

@app.get("/investigate", response_class=HTMLResponse)
async def investigate_page(request: Request, user = Depends(get_current_user)):
    """Page de nouvelle investigation"""
    return templates.TemplateResponse("investigate.html", {
        "request": request,
        "user": user,
        "title": "OSINT Framework - Nouvelle Investigation"
    })

@app.get("/docs-ui", response_class=HTMLResponse)
async def documentation_page(request: Request, user = Depends(get_current_user)):
    """Page de documentation"""
    return templates.TemplateResponse("documentation.html", {
        "request": request,
        "user": user,
        "title": "OSINT Framework - Documentation"
    })

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "web_interface:app",
        host="0.0.0.0",
        port=8090,
        reload=True,
        log_level="info"
    )