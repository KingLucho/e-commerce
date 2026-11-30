from datetime import datetime, timezone
from typing import Annotated, Any

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    EmailStr,
    Field,
    PlainSerializer,
    StringConstraints,
    WithJsonSchema,
    model_validator,
)

INT_MAX = 2_147_483_647


def _normalize_email(value: Any) -> Any:
    if isinstance(value, str):
        return value.strip().lower()
    return value


NormalizedEmail = Annotated[
    EmailStr,
    BeforeValidator(_normalize_email),
    WithJsonSchema({"type": "string", "format": "email", "maxLength": 150}),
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
            "description": "Instante ISO 8601 expresado en UTC.",
            "examples": ["2026-09-28T14:30:00Z", "2026-09-28T14:30:00.123456Z"],
        }
    ),
]


class InputSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UserCreate(InputSchema):
    nombre: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    email: Annotated[NormalizedEmail, Field(max_length=150)]
    password: Annotated[str, StringConstraints(min_length=8)]
    pais: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)] | None = None


class LoginRequest(InputSchema):
    email: Annotated[NormalizedEmail, Field(max_length=150)]
    password: Annotated[str, StringConstraints(min_length=1)]


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = 1800
    usuario_id: int


class UserUpdate(InputSchema):
    nombre: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)] = Field(
        default_factory=lambda: None
    )
    email: Annotated[NormalizedEmail, Field(max_length=150)] = Field(default_factory=lambda: None)
    password: Annotated[str, StringConstraints(min_length=8)] = Field(default_factory=lambda: None)
    pais: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)] | None = None

    @model_validator(mode="after")
    def require_modifiable_field(self) -> "UserUpdate":
        if not self.model_fields_set:
            raise ValueError("Debe incluir al menos un campo modificable.")
        return self


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nombre: str
    email: str
    fecha_registro: UtcDateTime
    pais: str | None


class UserCreatedResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nombre: str
    email: str
    fecha_registro: UtcDateTime


class UserPage(BaseModel):
    items: list[UserResponse]
    page: int
    size: int
    total: int


class UserPagination(InputSchema):
    page: int = Field(default=1, gt=0)
    size: int = Field(default=20, gt=0, le=50)


class ErrorResponse(BaseModel):
    detail: str
