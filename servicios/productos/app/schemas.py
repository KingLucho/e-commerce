import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Annotated, Any

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
    WithJsonSchema,
    field_validator,
    model_validator,
)

INT_MAX = 2_147_483_647
PRICE_LIMIT = Decimal("100000000")
MONEY_PATTERN = r"^[0-9]{1,8}(?:\.[0-9]{1,2})?$"
MONEY_EXAMPLES = ["19", "19.9", "19.99", "00000019.99"]


def _validate_money(value: Any) -> Decimal:
    if isinstance(value, Decimal):
        amount = value
    elif isinstance(value, str):
        value = value.strip()
        if re.fullmatch(MONEY_PATTERN, value, flags=re.ASCII) is None:
            raise ValueError("El importe debe usar formato decimal fijo válido.")
        try:
            amount = Decimal(value)
        except InvalidOperation as exc:
            raise ValueError("El importe no es válido.") from exc
    else:
        raise ValueError("El importe debe enviarse como una cadena decimal.")

    if not amount.is_finite() or amount < 0 or amount >= PRICE_LIMIT:
        raise ValueError("El importe debe estar entre 0 y 99999999.99.")
    if amount != amount.quantize(Decimal("0.01")):
        raise ValueError("El importe admite como máximo dos decimales.")
    return amount


def _serialize_money(value: Decimal) -> str:
    return format(value.quantize(Decimal("0.01")), ".2f")


Money = Annotated[
    Decimal,
    BeforeValidator(_validate_money),
    PlainSerializer(_serialize_money, return_type=str, when_used="json"),
    WithJsonSchema(
        {
            "type": "string",
            "pattern": MONEY_PATTERN,
            "description": (
                "Cadena decimal fija ASCII, hasta 8 dígitos enteros y 2 decimales. "
                "Se recortan espacios exteriores antes de validar. No admite signos ni notación científica."
            ),
            "examples": MONEY_EXAMPLES,
        }
    ),
]


def _utc_datetime(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("La fecha debe incluir zona horaria.")
    return value.astimezone(timezone.utc)


def _serialize_datetime(value: datetime) -> str:
    value = _utc_datetime(value)
    result = value.isoformat(timespec="microseconds")
    if value.microsecond:
        datetime_part, offset = result.rsplit("+", 1)
        result = f"{datetime_part.rstrip('0').rstrip('.')}+{offset}"
    else:
        result = result.replace(".000000", "")
    return result.replace("+00:00", "Z")


UtcDateTime = Annotated[
    datetime,
    AfterValidator(_utc_datetime),
    PlainSerializer(_serialize_datetime, return_type=str, when_used="json"),
    WithJsonSchema(
        {
            "type": "string",
            "format": "date-time",
            "description": "Instante ISO 8601 expresado en UTC; conserva fracciones cuando existen.",
            "examples": ["2026-09-28T14:30:00Z", "2026-09-28T14:30:00.123456Z"],
        }
    ),
]


class InputSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProductCreate(InputSchema):
    nombre: str = Field(min_length=1, max_length=150)
    descripcion: str | None = None
    categoria: str | None = Field(default=None, max_length=50)
    precio: Money
    stock: int = Field(default=0, strict=True, ge=0, le=INT_MAX)

    @field_validator("nombre", mode="before")
    @classmethod
    def normalize_name(cls, value: Any) -> Any:
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("El nombre no puede quedar vacío.")
        return value

    @field_validator("categoria", mode="before")
    @classmethod
    def normalize_category(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            value = value.strip().lower()
            if not value:
                raise ValueError("La categoría no puede quedar vacía.")
            if len(value) > 50:
                raise ValueError("La categoría no puede superar 50 caracteres.")
        return value


class ProductFilters(InputSchema):
    categoria: str | None = None
    precio_min: Money | None = None
    precio_max: Money | None = None

    @field_validator("categoria", mode="before")
    @classmethod
    def normalize_category_filter(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            value = value.strip().lower()
            if not value:
                raise ValueError("La categoría no puede quedar vacía.")
            if len(value) > 50:
                raise ValueError("La categoría no puede superar 50 caracteres.")
        return value

    @model_validator(mode="after")
    def validate_price_range(self) -> "ProductFilters":
        if (
            self.precio_min is not None
            and self.precio_max is not None
            and self.precio_min > self.precio_max
        ):
            raise ValueError("precio_min no puede superar precio_max.")
        return self


class StockAdjustment(InputSchema):
    ajuste: int = Field(strict=True, ge=-2_147_483_648, le=INT_MAX)

    @field_validator("ajuste")
    @classmethod
    def reject_zero_adjustment(cls, value: int) -> int:
        if value == 0:
            raise ValueError("El ajuste debe ser distinto de cero.")
        return value


class ProductResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nombre: str
    descripcion: str | None
    categoria: str | None
    precio: Money
    stock: int
    fecha_creacion: UtcDateTime


class ErrorResponse(BaseModel):
    detail: str
