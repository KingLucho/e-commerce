from collections.abc import Callable, Generator

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy import BigInteger, String, cast, func, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.errors import ProductConstraint, known_product_constraint
from app.models import Producto
from app.schemas import (
    INT_MAX,
    ErrorResponse,
    ProductCreate,
    ProductFilters,
    ProductResponse,
    StockAdjustment,
)


def create_router(get_db: Callable[..., Generator[Session, None, None]]) -> APIRouter:
    router = APIRouter(tags=["Productos"])

    @router.post(
        "/productos",
        response_model=ProductResponse,
        status_code=status.HTTP_201_CREATED,
        responses={
            422: {"model": ErrorResponse, "description": "Datos de entrada inválidos."},
            500: {"model": ErrorResponse, "description": "Error interno."},
        },
    )
    def create_product(payload: ProductCreate, db: Session = Depends(get_db)) -> Producto:
        producto = Producto(**payload.model_dump())
        db.add(producto)
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            constraint = known_product_constraint(exc)
            if constraint is ProductConstraint.PRECIO_NEGATIVO:
                raise HTTPException(422, "El precio debe ser mayor o igual que cero.") from exc
            if constraint is ProductConstraint.STOCK_NEGATIVO:
                raise HTTPException(422, "El stock debe ser mayor o igual que cero.") from exc
            raise
        except SQLAlchemyError:
            db.rollback()
            raise
        return producto

    @router.get(
        "/productos",
        response_model=list[ProductResponse],
        responses={422: {"model": ErrorResponse, "description": "Filtros inválidos."}},
    )
    def list_products(
        filters: ProductFilters = Query(),
        db: Session = Depends(get_db),
    ) -> list[Producto]:
        statement = select(Producto)
        if filters.categoria is not None:
            statement = statement.where(func.lower(cast(Producto.categoria, String)) == filters.categoria)
        if filters.precio_min is not None:
            statement = statement.where(Producto.precio >= filters.precio_min)
        if filters.precio_max is not None:
            statement = statement.where(Producto.precio <= filters.precio_max)
        statement = statement.order_by(Producto.id.asc())
        return list(db.scalars(statement).all())

    @router.get(
        "/productos/{id}",
        response_model=ProductResponse,
        responses={
            404: {"model": ErrorResponse, "description": "Producto inexistente."},
            422: {"model": ErrorResponse, "description": "ID inválido."},
        },
    )
    def get_product(
        id: int = Path(gt=0, le=INT_MAX),
        db: Session = Depends(get_db),
    ) -> Producto:
        producto = db.get(Producto, id)
        if producto is None:
            raise HTTPException(404, "Producto no encontrado.")
        return producto

    @router.put(
        "/productos/{id}/stock",
        response_model=ProductResponse,
        responses={
            404: {"model": ErrorResponse, "description": "Producto inexistente."},
            409: {"model": ErrorResponse, "description": "El ajuste dejaría stock negativo."},
            422: {"model": ErrorResponse, "description": "Ajuste inválido o desbordamiento."},
        },
    )
    def adjust_stock(
        payload: StockAdjustment,
        id: int = Path(gt=0, le=INT_MAX),
        db: Session = Depends(get_db),
    ) -> Producto:
        ajuste = payload.ajuste
        nuevo_stock = cast(Producto.stock, BigInteger) + ajuste
        statement = (
            update(Producto)
            .where(
                Producto.id == id,
                nuevo_stock >= 0,
                nuevo_stock <= INT_MAX,
            )
            .values(stock=nuevo_stock)
            .returning(Producto)
        )

        try:
            producto = db.scalars(statement).one_or_none()
        except IntegrityError as exc:
            db.rollback()
            constraint = known_product_constraint(exc)
            if constraint is ProductConstraint.STOCK_NEGATIVO:
                raise HTTPException(409, "El ajuste dejaría el stock negativo.") from exc
            raise
        except SQLAlchemyError:
            db.rollback()
            raise

        if producto is not None:
            try:
                db.commit()
            except SQLAlchemyError:
                db.rollback()
                raise
            return producto

        # Diagnostic query only runs after the atomic UPDATE rejected the change.
        producto_actual = db.get(Producto, id)
        db.rollback()
        if producto_actual is None:
            raise HTTPException(404, "Producto no encontrado.")

        resultado_aparente = producto_actual.stock + ajuste
        if resultado_aparente < 0:
            raise HTTPException(409, "El ajuste dejaría el stock negativo.")
        if resultado_aparente > INT_MAX:
            raise HTTPException(422, "El ajuste supera el máximo de stock permitido.")
        raise HTTPException(409, "El stock cambió durante la operación; vuelve a consultar e inténtalo otra vez.")

    return router
