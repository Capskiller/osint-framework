"""
Routes d'authentification pour l'API Gateway
"""
from datetime import datetime, timedelta
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer
from pydantic import BaseModel, EmailStr

from backend.api.middleware import jwt_manager, structured_logger

router = APIRouter()
security = HTTPBearer()


class LoginRequest(BaseModel):
    """Modèle de requête de connexion"""
    username: str
    password: str


class LoginResponse(BaseModel):
    """Modèle de réponse de connexion"""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: dict


class UserCreate(BaseModel):
    """Modèle de création d'utilisateur"""
    username: str
    email: EmailStr
    password: str
    full_name: Optional[str] = None


@router.post("/login", response_model=LoginResponse)
async def login(credentials: LoginRequest):
    """Connexion utilisateur"""
    # TODO: Implémenter la vérification des identifiants
    # Pour l'instant, simulation d'un utilisateur demo

    if credentials.username == "demo" and credentials.password == "demo123":
        # Création des tokens
        access_token = await jwt_manager.create_access_token(
            user_id="demo-user-id",
            username=credentials.username,
            email="demo@osint-framework.local",
            roles=["user"],
            permissions=["read:investigations", "write:investigations"]
        )

        refresh_token = await jwt_manager.create_refresh_token("demo-user-id")

        # Log de connexion
        await structured_logger.log_security_event(
            event_type="user_login",
            severity="low",
            details={
                "username": credentials.username,
                "success": True
            }
        )

        return LoginResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=3600,  # 1 heure
            user={
                "id": "demo-user-id",
                "username": credentials.username,
                "email": "demo@osint-framework.local",
                "roles": ["user"]
            }
        )
    else:
        # Log de tentative de connexion échouée
        await structured_logger.log_security_event(
            event_type="login_failed",
            severity="medium",
            details={
                "username": credentials.username,
                "reason": "invalid_credentials"
            }
        )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Identifiants invalides"
        )


@router.post("/register", response_model=dict)
async def register(user_data: UserCreate):
    """Inscription d'un nouvel utilisateur"""
    # TODO: Implémenter la création d'utilisateur
    # Pour l'instant, simulation

    await structured_logger.log_security_event(
        event_type="user_registration",
        severity="low",
        details={
            "username": user_data.username,
            "email": user_data.email
        }
    )

    return {
        "message": "Utilisateur créé avec succès",
        "username": user_data.username,
        "status": "pending_verification"
    }


@router.post("/logout")
async def logout(token: str = Depends(security)):
    """Déconnexion utilisateur"""
    # Blacklist du token
    await jwt_manager.blacklist_token(token.credentials)

    await structured_logger.log_security_event(
        event_type="user_logout",
        severity="low",
        details={"token_blacklisted": True}
    )

    return {"message": "Déconnexion réussie"}