from .models import User


def build_access_filter(user: User) -> dict:
    """PostgreSQL predicate is always derived from the verified JWT user."""
    return {"authority_level": {"$gte": user.authority_level}}


def can_user_read(user: User, metadata: dict) -> bool:
    try:
        document_level = int(metadata["authority_level"])
    except (KeyError, TypeError, ValueError):
        return False
    return user.authority_level <= document_level <= 3
