from __future__ import annotations

from functools import wraps

from flask import abort
from flask_login import current_user


def roles_required(*role_names: str):
    allowed = set(role_names)

    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated:
                abort(403)
            if current_user.is_superadmin:
                return view(*args, **kwargs)
            user_roles = {role.name for role in current_user.roles}
            if not user_roles.intersection(allowed):
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorator


def superadmin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_superadmin:
            abort(403)
        return view(*args, **kwargs)

    return wrapped
