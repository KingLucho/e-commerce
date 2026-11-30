from collections.abc import Callable, Generator

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.errors import is_duplicate_email
from app.models import Usuario
from app.schemas import (
    INT_MAX,
    ErrorResponse,
    LoginRequest,
    LoginResponse,
    UserCreate,
    UserCreatedResponse,
    UserPage,
    UserPagination,
    UserResponse,
    UserUpdate,
)
from app.security import create_access_token, hash_password, verify_password


def create_router(
    get_db: Callable[..., Generator[Session, None, None]], jwt_secret: str
) -> APIRouter:
    router = APIRouter(tags=["Usuarios"])

    def persist(db: Session, usuario: Usuario) -> None:
        db.add(usuario)
        try:
            db.commit()
            db.refresh(usuario)
        except IntegrityError as exc:
            db.rollback()
            if is_duplicate_email(exc):
                raise HTTPException(409, "El email ya está registrado.") from exc
            raise
        except SQLAlchemyError:
            db.rollback()
            raise

    @router.post(
        "/usuarios",
        response_model=UserCreatedResponse,
        status_code=status.HTTP_201_CREATED,
        responses={
            409: {"model": ErrorResponse, "description": "Email duplicado."},
        },
    )
    def create_user(payload: UserCreate, db: Session = Depends(get_db)) -> Usuario:
        usuario = Usuario(
            nombre=payload.nombre,
            email=str(payload.email),
            password_hash=hash_password(payload.password),
            pais=payload.pais,
        )
        persist(db, usuario)
        return usuario

    @router.post(
        "/usuarios/login",
        response_model=LoginResponse,
        responses={401: {"model": ErrorResponse}},
    )
    def login(payload: LoginRequest, db: Session = Depends(get_db)) -> LoginResponse:
        usuario = db.scalar(select(Usuario).where(Usuario.email == str(payload.email)))
        if usuario is None or not verify_password(payload.password, usuario.password_hash):
            raise HTTPException(
                401,
                "Credenciales incorrectas.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return LoginResponse(
            access_token=create_access_token(usuario.id, jwt_secret), usuario_id=usuario.id
        )

    @router.get(
        "/usuarios/{id}",
        response_model=UserResponse,
        responses={
            404: {"model": ErrorResponse, "description": "Usuario inexistente."},
        },
    )
    def get_user(id: int = Path(gt=0, le=INT_MAX), db: Session = Depends(get_db)) -> Usuario:
        usuario = db.get(Usuario, id)
        if usuario is None:
            raise HTTPException(404, "Usuario no encontrado.")
        return usuario

    @router.get(
        "/usuarios",
        response_model=UserPage,
    )
    def list_users(
        pagination: UserPagination = Query(),
        db: Session = Depends(get_db),
    ) -> UserPage:
        total = db.scalar(select(func.count()).select_from(Usuario)) or 0
        offset = (pagination.page - 1) * pagination.size
        items = []
        if offset < total:
            items = list(
                db.scalars(
                    select(Usuario)
                    .order_by(Usuario.id.asc())
                    .offset(offset)
                    .limit(pagination.size)
                ).all()
            )
        return UserPage(items=items, page=pagination.page, size=pagination.size, total=total)

    @router.put(
        "/usuarios/{id}",
        response_model=UserResponse,
        responses={
            201: {"model": UserResponse, "description": "Usuario creado con el ID generado."},
            404: {"model": ErrorResponse, "description": "Usuario inexistente."},
            409: {"model": ErrorResponse, "description": "Email duplicado."},
        },
    )
    def update_or_create_user(
        payload: UserUpdate,
        response: Response,
        id: int = Path(gt=0, le=INT_MAX),
        db: Session = Depends(get_db),
    ) -> Usuario:
        usuario = db.get(Usuario, id)
        fields = payload.model_fields_set
        if usuario is None:
            if not {"nombre", "email", "password"}.issubset(fields):
                raise HTTPException(
                    422,
                    "Para crear un usuario deben enviarse nombre, email y password.",
                )
            nuevo = Usuario(
                nombre=payload.nombre,
                email=str(payload.email),
                password_hash=hash_password(payload.password),
                pais=payload.pais,
            )
            persist(db, nuevo)
            response.status_code = status.HTTP_201_CREATED
            return nuevo

        if "nombre" in fields:
            usuario.nombre = payload.nombre
        if "email" in fields:
            usuario.email = str(payload.email)
        if "password" in fields:
            usuario.password_hash = hash_password(payload.password)
        if "pais" in fields and payload.pais is not None:
            usuario.pais = payload.pais
        persist(db, usuario)
        return usuario

    return router
