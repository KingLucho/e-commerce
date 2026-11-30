from collections.abc import Callable, Generator
from decimal import Decimal, InvalidOperation

import httpx
import jwt
from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.models import IncidenciaCompensacion, Venta, VentaItem
from app.schemas import INT_MAX, ErrorResponse, SaleCreate, SaleResponse

def create_router(
    get_db: Callable[..., Generator[Session, None, None]],
    get_products_client: Callable[[], httpx.Client],
    jwt_secret: str,
) -> APIRouter:
    router = APIRouter(tags=["Ventas"])
    bearer = HTTPBearer(auto_error=False)

    def authenticated_user(
        credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    ) -> int:
        if credentials is None or credentials.scheme.lower() != "bearer":
            raise HTTPException(
                401, "Se requiere autenticación.", headers={"WWW-Authenticate": "Bearer"}
            )
        try:
            claims = jwt.decode(
                credentials.credentials,
                jwt_secret,
                algorithms=["HS256"],
                options={"require": ["sub", "iat", "exp"]},
            )
            user_id = int(claims["sub"])
            if user_id < 1 or user_id > 2_147_483_647:
                raise ValueError("Invalid subject")
            return user_id
        except (jwt.InvalidTokenError, KeyError, TypeError, ValueError) as exc:
            raise HTTPException(
                401, "Token inválido o caducado.", headers={"WWW-Authenticate": "Bearer"}
            ) from exc

    def product_response(client: httpx.Client, product_id: int) -> dict:
        try:
            response = client.get(f"/productos/{product_id}")
        except httpx.HTTPError as exc:
            raise HTTPException(503, "El servicio Productos no está disponible.") from exc
        if response.status_code == 404:
            raise HTTPException(404, f"Producto {product_id} no encontrado.")
        if response.status_code >= 500 or response.status_code != 200:
            raise HTTPException(503, "El servicio Productos no está disponible.")
        try:
            return response.json()
        except ValueError as exc:
            raise HTTPException(503, "El servicio Productos devolvió una respuesta inválida.") from exc

    @router.post(
        "/ventas", response_model=SaleResponse, status_code=status.HTTP_201_CREATED,
        responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse},
                   404: {"model": ErrorResponse}, 409: {"model": ErrorResponse},
                   422: {"model": ErrorResponse}, 500: {"model": ErrorResponse},
                   503: {"model": ErrorResponse}},
    )
    def create_sale(payload: SaleCreate, db: Session = Depends(get_db),
                    client: httpx.Client = Depends(get_products_client),
                    user_id: int = Depends(authenticated_user)) -> Venta:
        if payload.usuario_id != user_id:
            raise HTTPException(403, "El token no corresponde al usuario de la compra.")
        # Resolve all current prices and stocks before writing anything.
        products: list[tuple[int, int, Decimal]] = []
        total = Decimal("0.00")
        for item in payload.items:
            data = product_response(client, item.producto_id)
            try:
                price = Decimal(str(data["precio"]))
                stock = int(data["stock"])
            except (KeyError, ValueError, TypeError, InvalidOperation) as exc:
                raise HTTPException(503, "El servicio Productos devolvió una respuesta inválida.") from exc
            if not price.is_finite() or price < 0 or price >= Decimal("100000000") or price != price.quantize(Decimal("0.01")):
                raise HTTPException(503, "El servicio Productos devolvió un precio inválido.")
            if stock < item.cantidad:
                raise HTTPException(409, f"Stock insuficiente para el producto {item.producto_id}.")
            products.append((item.producto_id, item.cantidad, price))
            total += price * item.cantidad

        if total >= Decimal("100000000"):
            raise HTTPException(422, "El total supera el máximo permitido para NUMERIC(10,2).")

        venta = Venta(
            usuario_id=payload.usuario_id,
            total=total,
            estado="pendiente",
            items=[VentaItem(producto_id=pid, cantidad=qty, precio_unitario=price)
                   for pid, qty, price in products],
        )
        db.add(venta)
        try:
            db.commit()
            db.refresh(venta)
        except SQLAlchemyError:
            db.rollback()
            raise

        adjusted: list[tuple[int, int]] = []
        failure_status = 409
        failure_message = "El stock cambió durante la operación; la venta no se confirmó."
        for product_id, quantity, _ in products:
            try:
                response = client.put(f"/productos/{product_id}/stock", json={"ajuste": -quantity})
                if response.status_code == 200:
                    adjusted.append((product_id, quantity))
                    continue
                if response.status_code >= 500 or response.status_code not in (404, 409, 422):
                    failure_status = 503
                    failure_message = "El servicio Productos no está disponible."
                else:
                    failure_status = 409
                    failure_message = f"El ajuste del producto {product_id} fue rechazado tras validar el stock."
                break
            except httpx.HTTPError:
                failure_status = 503
                failure_message = "El servicio Productos no está disponible."
                break

        if len(adjusted) != len(products):
            failed_compensations: list[tuple[int, int, str]] = []
            for product_id, quantity in reversed(adjusted):
                try:
                    response = client.put(f"/productos/{product_id}/stock", json={"ajuste": quantity})
                    if response.status_code != 200:
                        failed_compensations.append((product_id, quantity, f"HTTP {response.status_code}"))
                except httpx.HTTPError as exc:
                    failed_compensations.append((product_id, quantity, type(exc).__name__))
            try:
                venta.estado = "cancelada"
                for product_id, quantity, error in failed_compensations:
                    db.add(IncidenciaCompensacion(
                        venta_id=venta.id, producto_id=product_id,
                        cantidad_pendiente=quantity, error=error[:2000],
                    ))
                db.commit()
            except SQLAlchemyError:
                db.rollback()
                raise
            if failed_compensations:
                raise HTTPException(500, f"Falló la compensación de stock para la venta {venta.id}.")
            raise HTTPException(failure_status, f"{failure_message} Venta {venta.id} cancelada.")

        venta.estado = "completada"
        try:
            db.commit()
            db.refresh(venta)
        except SQLAlchemyError:
            db.rollback()
            # A database failure after stock deductions must also trigger compensation.
            failures = []
            for product_id, quantity in reversed(adjusted):
                try:
                    response = client.put(f"/productos/{product_id}/stock", json={"ajuste": quantity})
                    if response.status_code != 200:
                        failures.append((product_id, quantity, f"HTTP {response.status_code}"))
                except httpx.HTTPError as exc:
                    failures.append((product_id, quantity, type(exc).__name__))
            with db.begin():
                venta_db = db.get(Venta, venta.id)
                if venta_db is not None:
                    venta_db.estado = "cancelada"
                for product_id, quantity, error in failures:
                    db.add(IncidenciaCompensacion(venta_id=venta.id, producto_id=product_id,
                        cantidad_pendiente=quantity, error=error[:2000]))
            if failures:
                raise HTTPException(500, f"Falló la compensación de stock para la venta {venta.id}.")
            raise HTTPException(503, f"No se pudo confirmar la venta {venta.id}.")
        return venta

    @router.get("/ventas/{id}", response_model=SaleResponse,
                responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}})
    def get_sale(id: int = Path(gt=0, le=INT_MAX), db: Session = Depends(get_db)) -> Venta:
        venta = db.scalar(select(Venta).options(selectinload(Venta.items)).where(Venta.id == id))
        if venta is None:
            raise HTTPException(404, "Venta no encontrada.")
        return venta

    @router.get("/ventas", response_model=list[SaleResponse],
                responses={422: {"model": ErrorResponse}})
    def list_sales(usuario_id: int = Query(gt=0, le=INT_MAX),
                   db: Session = Depends(get_db)) -> list[Venta]:
        return list(db.scalars(select(Venta).options(selectinload(Venta.items))
                               .where(Venta.usuario_id == usuario_id)
                               .order_by(Venta.id.desc())).all())

    return router
