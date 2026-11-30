from enum import Enum

from sqlalchemy.exc import IntegrityError


class ProductConstraint(Enum):
    PRECIO_NEGATIVO = "precio_negativo"
    STOCK_NEGATIVO = "stock_negativo"


_CONSTRAINTS = {
    "ck_productos_precio_no_negativo": ProductConstraint.PRECIO_NEGATIVO,
    "ck_productos_stock_no_negativo": ProductConstraint.STOCK_NEGATIVO,
}


def known_product_constraint(error: IntegrityError) -> ProductConstraint | None:
    """Return a semantic key only for a named PostgreSQL constraint violation."""
    original = error.orig
    diagnostic = getattr(original, "diag", None)
    constraint_name = getattr(diagnostic, "constraint_name", None)
    return _CONSTRAINTS.get(constraint_name)
