import psycopg


def _assert_check_rejects(settings, sql, params, expected_constraint):
    with psycopg.connect(**settings.connection_kwargs) as connection:
        try:
            with connection.transaction():
                connection.execute(sql, params)
        except psycopg.errors.CheckViolation as exc:
            assert exc.diag.constraint_name == expected_constraint
            connection.rollback()
        else:
            raise AssertionError(f"PostgreSQL no aplicó {expected_constraint}.")
        assert not connection.info.transaction_status


def test_postgresql_rejects_negative_price_with_named_check(test_client, test_settings):
    _assert_check_rejects(
        test_settings,
        "INSERT INTO productos (nombre, precio, stock) VALUES (%s, %s, %s)",
        ("Precio inválido", "-1.00", 0),
        "ck_productos_precio_no_negativo",
    )


def test_postgresql_rejects_negative_stock_with_named_check(test_client, test_settings):
    _assert_check_rejects(
        test_settings,
        "INSERT INTO productos (nombre, precio, stock) VALUES (%s, %s, %s)",
        ("Stock inválido", "1.00", -1),
        "ck_productos_stock_no_negativo",
    )
