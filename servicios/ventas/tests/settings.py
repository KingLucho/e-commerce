from __future__ import annotations

import os
import re
import unicodedata
from collections import defaultdict
from dataclasses import InitVar, dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

from dotenv import dotenv_values
from dotenv.parser import parse_stream
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


EXPECTED_UNICODE_VERSION = "15.1.0"
VARIABLES = (
    "TEST_DB_HOST",
    "TEST_DB_PORT",
    "TEST_DB_NAME",
    "TEST_DB_USER",
    "TEST_DB_PASSWORD",
)

MISSING_ENV_FILE = "missing_env_file"
INVALID_ENV_FILE = "invalid_env_file"
UNREADABLE_ENV_FILE = "unreadable_env_file"
MISSING_REQUIRED_VARIABLES = "missing_required_variables"
INVALID_VALUES = "invalid_values"
CONFLICTING_SOURCES = "conflicting_sources"
DUPLICATE_KEYS = "duplicate_keys"
UNKNOWN_VARIABLES = "unknown_variables"

CATEGORY_ORDER = (
    MISSING_ENV_FILE,
    INVALID_ENV_FILE,
    UNREADABLE_ENV_FILE,
    MISSING_REQUIRED_VARIABLES,
    INVALID_VALUES,
    CONFLICTING_SOURCES,
    DUPLICATE_KEYS,
    UNKNOWN_VARIABLES,
)
VARIABLE_CATEGORIES = frozenset(CATEGORY_ORDER[3:])
CATEGORY_TITLES = {
    MISSING_ENV_FILE: "Falta el archivo .env.test",
    INVALID_ENV_FILE: "El archivo .env.test no tiene codificación UTF-8 válida",
    UNREADABLE_ENV_FILE: "No se pudo leer el archivo .env.test",
    MISSING_REQUIRED_VARIABLES: "Faltan variables obligatorias",
    INVALID_VALUES: "Hay valores de configuración inválidos",
    CONFLICTING_SOURCES: "Hay conflictos entre fuentes de configuración",
    DUPLICATE_KEYS: "Hay claves duplicadas en .env.test",
    UNKNOWN_VARIABLES: "Hay variables de configuración desconocidas",
}


class TestSettingsError(ValueError):
    __test__ = False
    def __init__(
        self,
        variables_by_category: Mapping[str, tuple[str, ...] | list[str]] | None = None,
        file_errors: Mapping[str, "EnvFileError"] | None = None,
        *,
        invalid_details: Mapping[str, tuple[tuple[str, str], ...]] | None = None,
        unknown_sources: Mapping[str, tuple[str, ...]] | None = None,
        relative_path_validator: "RelativePathValidator",
    ) -> None:
        variables_by_category = variables_by_category or {}
        file_errors = file_errors or {}
        invalid_details = invalid_details or {}
        unknown_sources = unknown_sources or {}

        if not isinstance(variables_by_category, Mapping):
            raise TypeError("variables_by_category debe ser un mapping.")
        if not isinstance(file_errors, Mapping):
            raise TypeError("file_errors debe ser un mapping.")
        if not isinstance(relative_path_validator, RelativePathValidator):
            raise TypeError("relative_path_validator debe ser RelativePathValidator.")

        copied_variables: dict[str, tuple[str, ...]] = {}
        for category, names in variables_by_category.items():
            if not isinstance(category, str):
                raise TypeError("El identificador de categoría debe ser texto.")
            if category not in VARIABLE_CATEGORIES:
                raise ValueError("Identificador de categoría desconocido.")
            if isinstance(names, (str, bytes)) or not isinstance(names, (tuple, list, set, frozenset)):
                raise TypeError("Los nombres de variables deben ser una colección de texto.")
            validated_names = []
            for name in names:
                _validate_variable_name(name)
                validated_names.append(name)
            unique_names = tuple(sorted(set(validated_names)))
            if not unique_names:
                raise ValueError("Una categoría debe contener nombres de variables.")
            copied_variables[category] = unique_names

        copied_files: dict[str, EnvFileError] = {}
        for category, info in file_errors.items():
            if not isinstance(category, str):
                raise TypeError("El identificador de error de archivo debe ser texto.")
            if category not in {MISSING_ENV_FILE, INVALID_ENV_FILE, UNREADABLE_ENV_FILE}:
                raise ValueError("Identificador de error de archivo desconocido.")
            if not isinstance(info, EnvFileError):
                raise TypeError("El valor del error de archivo debe ser EnvFileError.")
            if (category == UNREADABLE_ENV_FILE) != (info.exception_class is not None):
                raise ValueError("El tipo de error de archivo y su clase de excepción no concuerdan.")
            copied_files[category] = EnvFileError(
                relative_path=info.relative_path,
                exception_class=info.exception_class,
                validator=relative_path_validator,
            )

        if MISSING_ENV_FILE in copied_files and INVALID_ENV_FILE in copied_files:
            raise ValueError("missing_env_file e invalid_env_file son incompatibles.")

        self._variables_by_category = MappingProxyType(
            {key: copied_variables[key] for key in CATEGORY_ORDER if key in copied_variables}
        )
        self._file_errors = MappingProxyType(
            {key: copied_files[key] for key in CATEGORY_ORDER if key in copied_files}
        )
        self._invalid_details = {
            key: tuple(value) for key, value in dict(invalid_details).items()
        }
        self._unknown_sources = dict(unknown_sources)
        self._categories = tuple(
            key for key in CATEGORY_ORDER if key in self._variables_by_category or key in self._file_errors
        )
        super().__init__(self._format_message())

    @property
    def variables_by_category(self) -> Mapping[str, tuple[str, ...]]:
        return self._variables_by_category

    @property
    def file_errors(self) -> Mapping[str, "EnvFileError"]:
        return self._file_errors

    @property
    def categories(self) -> tuple[str, ...]:
        return self._categories

    def _format_message(self) -> str:
        lines = ["Error de configuración del entorno de pruebas:"]
        for category in self._categories:
            lines.append(f"- {CATEGORY_TITLES[category]}")
            if category in self._file_errors:
                info = self._file_errors[category]
                lines.append(f"  - Ruta esperada: {info.relative_path}")
                if info.exception_class:
                    lines.append(f"  - Clase de error: {info.exception_class}")
                if category == MISSING_ENV_FILE:
                    lines.append("  - Crea o restaura el archivo en esa ubicación.")
            for name in self._variables_by_category.get(category, ()):
                suffix = ""
                if category == INVALID_VALUES:
                    details = self._invalid_details.get(name, ())
                    if details:
                        suffix = " (" + "; ".join(
                            f"fuente: {source}; esperado: {expected}" for source, expected in details
                        ) + ")"
                elif category == UNKNOWN_VARIABLES:
                    sources = self._unknown_sources.get(name, ())
                    if sources:
                        suffix = f" (fuente: {', '.join(sources)})"
                elif category == MISSING_REQUIRED_VARIABLES:
                    suffix = " (debe definirse en .env.test)"
                lines.append(f"  - {name}{suffix}")
        return "\n".join(lines)


def _validate_variable_name(name: str) -> None:
    if not isinstance(name, str):
        raise TypeError("Los nombres de variables deben ser texto.")
    if not name or name.isspace() or any(char.isspace() for char in name):
        raise ValueError("El nombre de variable no puede contener espacios.")


class UnicodeVersionMismatchError(RuntimeError):
    def __init__(self, expected_version: str, actual_version: str) -> None:
        self._expected_version = expected_version
        self._actual_version = actual_version
        super().__init__(
            f"Versión Unicode incompatible: se esperaba {expected_version} y se encontró {actual_version}."
        )

    @property
    def expected_version(self) -> str:
        return self._expected_version

    @property
    def actual_version(self) -> str:
        return self._actual_version


class RelativePathValidationError(ValueError):
    def __init__(self, reason_id: str) -> None:
        if not isinstance(reason_id, str):
            raise TypeError("reason_id debe ser una cadena.")
        if reason_id not in RELATIVE_PATH_MESSAGES:
            raise ValueError("Identificador de motivo de ruta desconocido.")
        self._reason_id = reason_id
        super().__init__(RELATIVE_PATH_MESSAGES[reason_id])

    @property
    def reason_id(self) -> str:
        return self._reason_id


_RELATIVE_PATH_REASONS = (
    "empty_path",
    "absolute_path",
    "windows_drive_prefix",
    "current_directory_segment",
    "parent_directory_segment",
    "empty_segment",
    "backslash_separator",
    "non_nfc_path",
    "control_character",
    "format_character",
    "line_separator_character",
    "paragraph_separator_character",
    "surrogate_character",
    "unassigned_character",
)
_MESSAGE_TEXT = {
    "empty_path": "La ruta relativa no puede estar vacía.",
    "absolute_path": "La ruta debe ser relativa.",
    "windows_drive_prefix": "La ruta no puede incluir un prefijo de unidad de Windows.",
    "current_directory_segment": "La ruta no puede incluir el componente `.`.",
    "parent_directory_segment": "La ruta no puede incluir el componente `..`.",
    "empty_segment": "La ruta no puede contener segmentos vacíos ni separadores repetidos.",
    "backslash_separator": "La ruta debe utilizar `/` como único separador.",
    "non_nfc_path": "La ruta debe estar normalizada en Unicode NFC.",
    "control_character": "La ruta contiene un carácter Unicode de control (`Cc`) no permitido.",
    "format_character": "La ruta contiene un carácter Unicode de formato (`Cf`) no permitido.",
    "line_separator_character": "La ruta contiene un separador Unicode de línea (`Zl`) no permitido.",
    "paragraph_separator_character": "La ruta contiene un separador Unicode de párrafo (`Zp`) no permitido.",
    "surrogate_character": "La ruta contiene un punto de código Unicode de categoría Cs no permitido.",
    "unassigned_character": "La ruta contiene un carácter Unicode no asignado (`Cn`) no permitido.",
}


def _make_message_map(messages: Mapping[str, str]) -> Mapping[str, str]:
    if set(messages) != set(_RELATIVE_PATH_REASONS):
        raise ValueError("El mapa debe contener exactamente los motivos permitidos.")
    return MappingProxyType(dict(messages))


RELATIVE_PATH_MESSAGES = _make_message_map(_MESSAGE_TEXT)


class RelativePathValidator:
    def __init__(self) -> None:
        actual = unicodedata.unidata_version
        if actual != EXPECTED_UNICODE_VERSION:
            raise UnicodeVersionMismatchError(EXPECTED_UNICODE_VERSION, actual)

    def validate(self, relative_path: str) -> str:
        if not isinstance(relative_path, str):
            raise TypeError("relative_path debe ser texto.")
        if relative_path == "":
            raise RelativePathValidationError("empty_path")
        if re.match(r"^[A-Za-z]:", relative_path):
            raise RelativePathValidationError("windows_drive_prefix")
        if relative_path.startswith("/"):
            raise RelativePathValidationError("absolute_path")
        if "\\" in relative_path:
            raise RelativePathValidationError("backslash_separator")
        segments = relative_path.split("/")
        if "." in segments:
            raise RelativePathValidationError("current_directory_segment")
        if ".." in segments:
            raise RelativePathValidationError("parent_directory_segment")
        if "" in segments:
            raise RelativePathValidationError("empty_segment")

        rejected_categories = {
            "Cc": "control_character",
            "Cf": "format_character",
            "Zl": "line_separator_character",
            "Zp": "paragraph_separator_character",
            "Cs": "surrogate_character",
            "Cn": "unassigned_character",
        }
        for category, reason in rejected_categories.items():
            if any(unicodedata.category(char) == category for char in relative_path):
                raise RelativePathValidationError(reason)
        if unicodedata.normalize("NFC", relative_path) != relative_path:
            raise RelativePathValidationError("non_nfc_path")
        return relative_path


@dataclass(frozen=True, slots=True)
class EnvFileError:
    relative_path: str
    exception_class: str | None
    validator: InitVar[RelativePathValidator]

    def __post_init__(self, validator: RelativePathValidator) -> None:
        if not isinstance(self.relative_path, str):
            raise TypeError("relative_path debe ser texto.")
        if not isinstance(self.exception_class, (str, type(None))):
            raise TypeError("exception_class debe ser texto o None.")
        if self.exception_class is not None and (
            not self.exception_class or not self.exception_class.isidentifier()
        ):
            raise ValueError("exception_class debe ser un identificador Python no vacío.")
        if not isinstance(validator, RelativePathValidator):
            raise TypeError("validator debe ser RelativePathValidator.")
        validator.validate(self.relative_path)


class TestSettings(BaseSettings):
    __test__ = False
    test_db_host: str = Field(validation_alias="TEST_DB_HOST")
    test_db_port: int = Field(validation_alias="TEST_DB_PORT")
    test_db_name: str = Field(validation_alias="TEST_DB_NAME")
    test_db_user: str = Field(validation_alias="TEST_DB_USER")
    test_db_password: str = Field(validation_alias="TEST_DB_PASSWORD")

    model_config = SettingsConfigDict(
        extra="forbid",
        case_sensitive=True,
        populate_by_name=True,
        env_file_encoding="utf-8-sig",
    )

    def __init__(self, _env_file: str | Path | None = None, **kwargs) -> None:
        if kwargs:
            raise TypeError("TestSettings solo acepta la opción _env_file.")
        default_env_file = Path(__file__).resolve().parents[1] / ".env.test"
        env_file = Path(_env_file) if _env_file is not None else default_env_file
        relative_env_path = "servicios/ventas/.env.test"
        file_errors: dict[str, EnvFileError] = {}
        invalid: dict[str, list[tuple[str, str]]] = defaultdict(list)
        invalid_details: dict[str, tuple[tuple[str, str], ...]] = {}
        conflicts: set[str] = set()
        duplicate_keys: set[str] = set()
        unknown_sources: dict[str, set[str]] = defaultdict(set)
        raw_file_values: dict[str, str | None] = {}
        bindings = []
        file_available = True
        file_parse_ok = True

        try:
            with env_file.open("r", encoding="utf-8-sig") as stream:
                bindings = list(parse_stream(stream))
            parsed_values = dotenv_values(
                dotenv_path=env_file,
                encoding="utf-8-sig",
                interpolate=False,
            )
            raw_file_values = dict(parsed_values)
        except FileNotFoundError:
            file_available = False
            file_parse_ok = False
            file_errors[MISSING_ENV_FILE] = EnvFileError(
                relative_env_path, None, RelativePathValidator()
            )
        except UnicodeDecodeError:
            file_available = False
            file_parse_ok = False
            file_errors[INVALID_ENV_FILE] = EnvFileError(
                relative_env_path, None, RelativePathValidator()
            )
        except OSError as exc:
            file_available = False
            file_parse_ok = False
            file_errors[UNREADABLE_ENV_FILE] = EnvFileError(
                relative_env_path, type(exc).__name__, RelativePathValidator()
            )

        names_by_folded_name: dict[str, list[str]] = defaultdict(list)
        if file_parse_ok:
            for binding in bindings:
                if binding.key is not None:
                    names_by_folded_name[binding.key.casefold()].append(binding.key)
            for names in names_by_folded_name.values():
                if len(names) > 1:
                    duplicate_keys.update(names)

        allowed = set(VARIABLES)
        if file_available:
            for name in raw_file_values:
                if name not in allowed:
                    unknown_sources[name].add(".env.test")
        process_values = os.environ
        for name in process_values:
            folded = name.casefold()
            if folded.startswith("test_db_") and name not in allowed:
                unknown_sources[name].add("entorno del proceso")

        typed_file: dict[str, object] = {}
        typed_process: dict[str, object] = {}
        required_missing = set()
        if file_available:
            required_missing = allowed - set(raw_file_values)
            for name in VARIABLES:
                if name not in raw_file_values:
                    continue
                typed = _convert_config_value(name, raw_file_values[name], ".env.test", invalid)
                if typed is not _INVALID:
                    typed_file[name] = typed

                # Process values participate only when the same canonical key exists in the file.
                if name not in process_values:
                    continue
                process_typed = _convert_config_value(
                    name, process_values[name], "entorno del proceso", invalid
                )
                if process_typed is not _INVALID:
                    typed_process[name] = process_typed
                    if typed is not _INVALID and process_typed != typed:
                        conflicts.add(name)

        variables_by_category: dict[str, tuple[str, ...]] = {}
        if required_missing:
            variables_by_category[MISSING_REQUIRED_VARIABLES] = tuple(sorted(required_missing))
        if invalid:
            variables_by_category[INVALID_VALUES] = tuple(sorted(invalid))
            invalid_details = {
                name: tuple(sorted(set(details))) for name, details in invalid.items()
            }
        if conflicts:
            variables_by_category[CONFLICTING_SOURCES] = tuple(sorted(conflicts))
        if duplicate_keys:
            variables_by_category[DUPLICATE_KEYS] = tuple(sorted(duplicate_keys))
        if unknown_sources:
            variables_by_category[UNKNOWN_VARIABLES] = tuple(sorted(unknown_sources))

        if file_errors or variables_by_category:
            self._raise_configuration_error(
                variables_by_category,
                file_errors,
                invalid_details,
                {name: tuple(sorted(sources)) for name, sources in unknown_sources.items()},
                relative_env_path,
            )

        super().__init__(
            test_db_host=typed_file["TEST_DB_HOST"],
            test_db_port=typed_file["TEST_DB_PORT"],
            test_db_name=typed_file["TEST_DB_NAME"],
            test_db_user=typed_file["TEST_DB_USER"],
            test_db_password=typed_file["TEST_DB_PASSWORD"],
            _env_file=None,
        )

    @staticmethod
    def _raise_configuration_error(
        variables_by_category,
        file_errors,
        invalid_details,
        unknown_sources,
        relative_env_path,
    ) -> None:
        validator = RelativePathValidator()
        # The stable path is part of the file error object and never exposes the local absolute path.
        if file_errors and any(info.relative_path != relative_env_path for info in file_errors.values()):
            raise ValueError("Ruta estructurada de .env.test incoherente.")
        raise TestSettingsError(
            variables_by_category,
            file_errors,
            invalid_details=invalid_details,
            unknown_sources=unknown_sources,
            relative_path_validator=validator,
        )

    @property
    def database_url(self) -> URL:
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.test_db_user,
            password=self.test_db_password,
            host=self.test_db_host,
            port=self.test_db_port,
            database=self.test_db_name,
        )

    @property
    def connection_kwargs(self) -> dict[str, object]:
        return {
            "host": self.test_db_host,
            "port": self.test_db_port,
            "dbname": self.test_db_name,
            "user": self.test_db_user,
            "password": self.test_db_password,
        }


class _InvalidValue:
    pass


_INVALID = _InvalidValue()


def _convert_config_value(name: str, value: str | None, source: str, invalid: dict) -> object:
    expected = {
        "TEST_DB_HOST": "texto no vacío",
        "TEST_DB_PORT": "entero ASCII entre 1 y 65535",
        "TEST_DB_NAME": "texto no vacío",
        "TEST_DB_USER": "texto no vacío",
        "TEST_DB_PASSWORD": "texto no vacío distinto de CHANGE_ME",
    }[name]
    if not isinstance(value, str):
        invalid[name].append((source, expected))
        return _INVALID

    if name == "TEST_DB_PORT":
        if re.fullmatch(r"[0-9]+", value, flags=re.ASCII) is None:
            invalid[name].append((source, expected))
            return _INVALID
        converted = int(value)
        if not 1 <= converted <= 65535:
            invalid[name].append((source, expected))
            return _INVALID
        return converted

    if value == "" or value.isspace():
        invalid[name].append((source, expected))
        return _INVALID
    if name == "TEST_DB_PASSWORD" and value == "CHANGE_ME":
        invalid[name].append((source, "texto no vacío distinto del marcador de plantilla"))
        return _INVALID
    return value
