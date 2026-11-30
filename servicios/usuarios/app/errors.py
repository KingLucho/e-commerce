from sqlalchemy.exc import IntegrityError


def is_duplicate_email(error: IntegrityError) -> bool:
    original = error.orig
    diagnostic = getattr(original, "diag", None)
    return getattr(diagnostic, "constraint_name", None) == "uq_usuarios_email"
