from dataclasses import FrozenInstanceError
from pathlib import Path
from types import MappingProxyType

import pytest

from tests.settings import (
    CATEGORY_ORDER,
    CONFLICTING_SOURCES,
    DUPLICATE_KEYS,
    INVALID_ENV_FILE,
    INVALID_VALUES,
    MISSING_ENV_FILE,
    MISSING_REQUIRED_VARIABLES,
    UNKNOWN_VARIABLES,
    EnvFileError,
    RelativePathValidationError,
    RelativePathValidator,
    TestSettings as TestConfig,
    TestSettingsError,
    UnicodeVersionMismatchError,
    _make_message_map,
    _RELATIVE_PATH_REASONS,
)

SECRET = "not-a-real-password-secret"


def _settings_file(tmp_path: Path, content: str | bytes = "") -> Path:
    path = tmp_path / ".env.test"
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")
    return path


def _valid_text(password: str = SECRET, port: str = "15434") -> str:
    return (
        "TEST_DB_HOST=127.0.0.1\n"
        f"TEST_DB_PORT={port}\n"
        "TEST_DB_NAME=productos_test_db\n"
        "TEST_DB_USER=productos_test_app\n"
        f"TEST_DB_PASSWORD={password}\n"
    )


def _error(text: str, tmp_path: Path) -> TestSettingsError:
    with pytest.raises(TestSettingsError) as captured:
        TestConfig(_env_file=_settings_file(tmp_path, text))
    return captured.value


def test_valid_settings_build_url_and_direct_psycopg_parameters(tmp_path, clear_test_db_environment):
    config = TestConfig(_env_file=_settings_file(tmp_path, _valid_text()))
    assert config.test_db_port == 15434
    assert config.database_url.drivername == "postgresql+psycopg"
    assert config.database_url.host == "127.0.0.1"
    assert config.database_url.port == 15434
    assert config.database_url.database == "productos_test_db"
    assert config.connection_kwargs["dbname"] == "productos_test_db"


def test_default_file_is_resolved_from_service_settings_module(test_settings):
    assert test_settings.test_db_name == "productos_test_db"


def test_missing_file_has_specific_relative_error_and_no_absolute_path(tmp_path, clear_test_db_environment):
    missing = tmp_path / "absent.env"
    with pytest.raises(TestSettingsError) as captured:
        TestConfig(_env_file=missing)
    error = captured.value
    assert error.categories == (MISSING_ENV_FILE,)
    assert error.file_errors[MISSING_ENV_FILE].relative_path == "servicios/productos/.env.test"
    assert str(tmp_path) not in str(error)


def test_missing_required_variables_are_all_reported(tmp_path, clear_test_db_environment):
    error = _error("TEST_DB_HOST=127.0.0.1\n", tmp_path)
    assert error.categories == (MISSING_REQUIRED_VARIABLES,)
    assert error.variables_by_category[MISSING_REQUIRED_VARIABLES] == (
        "TEST_DB_NAME", "TEST_DB_PASSWORD", "TEST_DB_PORT", "TEST_DB_USER"
    )


def test_unknown_env_variables_are_reported_without_values(tmp_path, clear_test_db_environment):
    error = _error(_valid_text() + f"TYPO={SECRET}\n", tmp_path)
    assert error.variables_by_category[UNKNOWN_VARIABLES] == ("TYPO",)
    assert SECRET not in str(error)


@pytest.mark.parametrize(
    "content, expected",
    [
        (_valid_text() + "TEST_DB_PORT=15434\n", ("TEST_DB_PORT",)),
        (_valid_text() + "test_db_port=15434\n", ("TEST_DB_PORT", "test_db_port")),
    ],
)
def test_duplicate_keys_are_unique_sorted_and_case_variants_are_unknown(
    content, expected, tmp_path, clear_test_db_environment
):
    error = _error(content, tmp_path)
    assert error.variables_by_category[DUPLICATE_KEYS] == expected
    if "test_db_port" in expected:
        assert "test_db_port" in error.variables_by_category[UNKNOWN_VARIABLES]


@pytest.mark.parametrize(
    "port",
    ["", "+15434", "-1", "15434.0", "1.5434e4", "١٥٤٣٤", "0", "65536"],
)
def test_invalid_port_format_and_range_do_not_expose_value(
    port, tmp_path, clear_test_db_environment
):
    error = _error(_valid_text(port=port), tmp_path)
    assert error.variables_by_category[INVALID_VALUES] == ("TEST_DB_PORT",)
    assert "fuente: .env.test" in str(error)
    if port:
        assert port not in str(error)


@pytest.mark.parametrize("password", ["", "   ", "CHANGE_ME"])
def test_invalid_passwords_are_reported_without_value(password, tmp_path, clear_test_db_environment):
    error = _error(_valid_text(password=password), tmp_path)
    assert "TEST_DB_PASSWORD" in error.variables_by_category[INVALID_VALUES]
    if password:
        assert password not in str(error)


@pytest.mark.parametrize("name,value", [("TEST_DB_HOST", " "), ("TEST_DB_NAME", ""), ("TEST_DB_USER", " \t")])
def test_empty_or_whitespace_database_settings_are_rejected(name, value, tmp_path, clear_test_db_environment):
    content = _valid_text().replace("TEST_DB_HOST=127.0.0.1", "TEST_DB_HOST=127.0.0.1")
    lines = [line for line in content.splitlines() if not line.startswith(name + "=")]
    lines.append(f"{name}={value}")
    error = _error("\n".join(lines) + "\n", tmp_path)
    assert name in error.variables_by_category[INVALID_VALUES]


def test_process_conflict_is_reported_without_values(tmp_path, clear_test_db_environment, monkeypatch):
    path = _settings_file(tmp_path, _valid_text())
    monkeypatch.setenv("TEST_DB_HOST", "localhost")
    with pytest.raises(TestSettingsError) as captured:
        TestConfig(_env_file=path)
    error = captured.value
    assert error.categories == (CONFLICTING_SOURCES,)
    assert error.variables_by_category[CONFLICTING_SOURCES] == ("TEST_DB_HOST",)
    assert "localhost" not in str(error)


def test_typed_equivalent_process_value_does_not_conflict(tmp_path, clear_test_db_environment, monkeypatch):
    path = _settings_file(tmp_path, _valid_text(port="015434"))
    monkeypatch.setenv("TEST_DB_PORT", "15434")
    config = TestConfig(_env_file=path)
    assert config.test_db_port == 15434


def test_invalid_process_value_is_invalid_not_conflicting(tmp_path, clear_test_db_environment, monkeypatch):
    path = _settings_file(tmp_path, _valid_text())
    monkeypatch.setenv("TEST_DB_PORT", "bad")
    with pytest.raises(TestSettingsError) as captured:
        TestConfig(_env_file=path)
    error = captured.value
    assert error.categories == (INVALID_VALUES,)
    assert "entorno del proceso" in str(error)
    assert "bad" not in str(error)


def test_process_only_required_variable_does_not_replace_missing_file_value(
    tmp_path, clear_test_db_environment, monkeypatch
):
    path = _settings_file(tmp_path, _valid_text().replace("TEST_DB_USER=productos_test_app\n", ""))
    monkeypatch.setenv("TEST_DB_USER", "productos_test_app")
    with pytest.raises(TestSettingsError) as captured:
        TestConfig(_env_file=path)
    assert MISSING_REQUIRED_VARIABLES in captured.value.categories


def test_unrelated_process_environment_is_ignored(tmp_path, clear_test_db_environment, monkeypatch):
    monkeypatch.setenv("PATH", "unrelated")
    assert TestConfig(_env_file=_settings_file(tmp_path, _valid_text())).test_db_port == 15434


def test_process_unknown_reserved_prefix_is_reported(tmp_path, clear_test_db_environment, monkeypatch):
    path = _settings_file(tmp_path, _valid_text())
    monkeypatch.setenv("TEST_DB_EXTRA", SECRET)
    with pytest.raises(TestSettingsError) as captured:
        TestConfig(_env_file=path)
    assert captured.value.variables_by_category[UNKNOWN_VARIABLES] == ("TEST_DB_EXTRA",)
    assert SECRET not in str(captured.value)


def test_bom_and_no_interpolation(tmp_path, clear_test_db_environment, monkeypatch):
    monkeypatch.setenv("EXTERNAL_TEST_HOST", "database.invalid")
    text = _valid_text().replace("TEST_DB_HOST=127.0.0.1", "TEST_DB_HOST=${EXTERNAL_TEST_HOST}")
    path = tmp_path / ".env.test"
    path.write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))
    config = TestConfig(_env_file=path)
    assert config.test_db_host == "${EXTERNAL_TEST_HOST}"


def test_invalid_utf8_is_a_file_error(tmp_path, clear_test_db_environment):
    path = _settings_file(tmp_path, b"TEST_DB_HOST=\xff")
    with pytest.raises(TestSettingsError) as captured:
        TestConfig(_env_file=path)
    assert captured.value.categories == (INVALID_ENV_FILE,)
    assert "\xff" not in str(captured.value)


def test_error_categories_and_names_are_deterministic_and_immutable():
    validator = RelativePathValidator()
    source = {"unknown_variables": ["ZED", "ALPHA"]}
    error = TestSettingsError(
        source,
        {"missing_env_file": EnvFileError("servicios/productos/.env.test", None, validator)},
        relative_path_validator=validator,
    )
    source["unknown_variables"].append("LATER")
    assert error.categories == (MISSING_ENV_FILE, UNKNOWN_VARIABLES)
    assert error.categories == tuple(error.file_errors.keys()) + (UNKNOWN_VARIABLES,)
    assert error.variables_by_category[UNKNOWN_VARIABLES] == ("ALPHA", "ZED")
    with pytest.raises(TypeError):
        error.variables_by_category["unknown_variables"] = ()
    with pytest.raises(TypeError):
        error.file_errors["missing_env_file"] = None


def test_error_rejects_unknown_empty_and_bad_variable_names():
    validator = RelativePathValidator()
    for mapping, exception in [
        ({"typo": ("TEST_DB_PORT",)}, ValueError),
        ({"unknown_variables": ()}, ValueError),
        ({"unknown_variables": ("",)}, ValueError),
        ({"unknown_variables": ("TEST_DB_PORT ",)}, ValueError),
        ({"unknown_variables": ("TEST DB PORT",)}, ValueError),
        ({"unknown_variables": (7,)}, TypeError),
    ]:
        with pytest.raises(exception):
            TestSettingsError(mapping, relative_path_validator=validator)


@pytest.mark.parametrize("path", ["C:/tmp/.env.test", "C:temp/.env.test", "../x", "a/./b", "a//b", "a\\b", "/abs", "a\nfile"])
def test_error_file_path_must_be_canonical_and_safe(path):
    validator = RelativePathValidator()
    with pytest.raises((ValueError, TypeError)):
        EnvFileError(path, None, validator)


def test_relative_path_rules_and_precedence():
    validator = RelativePathValidator()
    for path, reason in [
        ("", "empty_path"),
        ("C:/x", "windows_drive_prefix"),
        ("/x", "absolute_path"),
        ("a\\b", "backslash_separator"),
        ("a/./b", "current_directory_segment"),
        ("a/../b", "parent_directory_segment"),
        ("a//b", "empty_segment"),
        ("a\u0001b", "control_character"),
        ("a\u200eb", "format_character"),
        ("a\u2028b", "line_separator_character"),
        ("a\u2029b", "paragraph_separator_character"),
        ("a\ud800b", "surrogate_character"),
        ("a\u0378b", "unassigned_character"),
        ("e\u0301", "non_nfc_path"),
    ]:
        with pytest.raises(RelativePathValidationError) as captured:
            validator.validate(path)
        assert captured.value.reason_id == reason
    assert validator.validate("carpeta/ñandú 1") == "carpeta/ñandú 1"
    assert validator.validate("carpeta/\u00a0archivo")
    assert validator.validate("carpeta/\ue000")


def test_relative_path_reason_is_read_only_and_message_map_is_exact_and_immutable():
    error = RelativePathValidationError("empty_path")
    assert error.reason_id == "empty_path"
    with pytest.raises(AttributeError):
        error.reason_id = "absolute_path"
    with pytest.raises(ValueError):
        RelativePathValidationError("unknown")
    with pytest.raises(TypeError):
        RelativePathValidationError(None)
    with pytest.raises(ValueError):
        _make_message_map({name: "message" for name in _RELATIVE_PATH_REASONS[:-1]})
    with pytest.raises(ValueError):
        _make_message_map({**{name: "message" for name in _RELATIVE_PATH_REASONS}, "extra": "x"})
    with pytest.raises(TypeError):
        from tests.settings import RELATIVE_PATH_MESSAGES
        RELATIVE_PATH_MESSAGES["empty_path"] = "x"


def test_unicode_version_is_checked_at_validator_initialization(monkeypatch):
    import tests.settings as settings_module

    validator = RelativePathValidator()
    assert validator.validate("a/b") == "a/b"
    monkeypatch.setattr(settings_module.unicodedata, "unidata_version", "99.0.0")
    with pytest.raises(UnicodeVersionMismatchError) as captured:
        RelativePathValidator()
    assert captured.value.expected_version == "15.1.0"
    assert captured.value.actual_version == "99.0.0"
    with pytest.raises(AttributeError):
        captured.value.expected_version = "other"


def test_file_error_data_validates_exception_class_coherence():
    validator = RelativePathValidator()
    assert EnvFileError("servicios/productos/.env.test", None, validator)
    assert EnvFileError("servicios/productos/.env.test", "PermissionError", validator)
    with pytest.raises(ValueError):
        TestSettingsError(
            file_errors={"unreadable_env_file": EnvFileError("servicios/productos/.env.test", None, validator)},
            relative_path_validator=validator,
        )
    with pytest.raises(ValueError):
        TestSettingsError(
            file_errors={
                "missing_env_file": EnvFileError("servicios/productos/.env.test", None, validator),
                "invalid_env_file": EnvFileError("servicios/productos/.env.test", None, validator),
            },
            relative_path_validator=validator,
        )


def test_file_error_map_is_defensive_and_reports_oserror_class():
    validator = RelativePathValidator()
    source = {
        "unreadable_env_file": EnvFileError(
            "servicios/productos/.env.test", "PermissionError", validator
        )
    }
    error = TestSettingsError(file_errors=source, relative_path_validator=validator)
    source.clear()
    assert error.file_errors["unreadable_env_file"].exception_class == "PermissionError"
    assert "PermissionError" in str(error)
    assert "servicios/productos/.env.test" in str(error)


def test_relative_path_validator_raises_type_error_for_non_text():
    with pytest.raises(TypeError):
        RelativePathValidator().validate(None)
