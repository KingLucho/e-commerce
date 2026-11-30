from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, PlainSerializer, WithJsonSchema, field_validator, model_validator

INT_MAX = 2_147_483_647
MONEY_PATTERN = r"^[0-9]{1,8}(?:\.[0-9]{1,2})?$"


def _money(value: Any) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        raise ValueError("El importe debe ser una cadena decimal.")
    try:
        result = Decimal(value.strip() if isinstance(value, str) else value)
    except Exception as exc:
        raise ValueError("El importe no es válido.") from exc
    if not result.is_finite() or result < 0 or result >= Decimal("100000000") or result != result.quantize(Decimal("0.01")):
        raise ValueError("El importe debe ser representable con NUMERIC(10,2).")
    return result


def _money_out(value: Decimal) -> str:
    return format(value.quantize(Decimal("0.01")), ".2f")


Money = Annotated[Decimal, AfterValidator(_money), PlainSerializer(_money_out, return_type=str, when_used="json"), WithJsonSchema({"type": "string", "pattern": MONEY_PATTERN})]


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


UtcDateTime = Annotated[datetime, AfterValidator(_utc), PlainSerializer(lambda value: _utc(value).isoformat().replace("+00:00", "Z"), return_type=str, when_used="json"), WithJsonSchema({"type": "string", "format": "date-time"})]


class InputSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SaleItemCreate(InputSchema):
    producto_id: int = Field(strict=True, ge=1, le=INT_MAX)
    cantidad: int = Field(strict=True, ge=1, le=INT_MAX)


class SaleCreate(InputSchema):
    usuario_id: int = Field(strict=True, ge=1, le=INT_MAX)
    items: list[SaleItemCreate] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_products(self) -> "SaleCreate":
        ids = [item.producto_id for item in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("Cada producto debe aparecer una sola vez.")
        return self


class SaleItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    producto_id: int
    cantidad: int
    precio_unitario: Money


class SaleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    usuario_id: int
    fecha: UtcDateTime
    total: Money
    estado: str
    items: list[SaleItemResponse]


class ErrorResponse(BaseModel):
    detail: str
