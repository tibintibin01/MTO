# -*- coding: utf-8 -*-
# Client-side Auth Service (Thin Client)
from api_clients.api_helper import (
    api_request,
    clear_tokens,
    get_refresh_token,
    set_refresh_token,
    set_token,
)
import platform

ROLE_PERMISSIONS = {
    "admin": {
        "account_self_service",
        "property_view",
        "property_edit",
        "property_delete",
        "payment_post",
        "payment_delete",
        "receipt_view",
        "receipt_generate",
        "ledger_view",
        "report_view",
        "manage_users",
        "view_logs",
        "recycle_manage",
        "import_data",
        "backup_restore",
    },
    "cashier": {
        "account_self_service",
        "property_view",
        "payment_post",
        "receipt_view",
        "receipt_generate",
        "ledger_view",
        "report_view",
    },
    "encoder": {
        "account_self_service",
        "property_view",
        "property_edit",
        "payment_post",
        "receipt_view",
        "receipt_generate",
        "ledger_view",
        "report_view",
    },
    "viewer": {
        "account_self_service",
        "property_view",
        "receipt_view",
        "ledger_view",
        "report_view",
    },
}


def get_username(user):
    if isinstance(user, dict):
        return str(user.get("username") or "System")
    return str(user or "System")


def get_user_role(user):
    if isinstance(user, dict):
        return str(user.get("role") or "viewer").lower()
    return str(user or "viewer").lower()


def has_permission(user, permission):
    role = get_user_role(user)
    return permission in ROLE_PERMISSIONS.get(role, set())


def verify_user_login(username, password):
    user_info = _request_login(username, password)
    identity = {key: user_info[key] for key in ("id", "username", "role")}
    set_token(user_info["access_token"])
    set_refresh_token(user_info.get("refresh_token"))
    # Do not keep another copy of credentials attached to every open form.
    return identity


def revoke_detached_session(refresh_token):
    """Best effort only. This session may already have been replaced."""
    if not refresh_token:
        return
    try:
        api_request(
            "POST",
            "/api/auth/logout",
            data={"refresh_token": refresh_token},
            queue_offline=False,
            timeout=10,
        )
    except Exception:
        # The local workspace is already sealed, including if offline.
        pass


def verify_workspace_owner(owner, password):
    """Get fresh credentials, without installing or exposing another user's session."""
    result = _request_login(owner["username"], password, timeout=20)
    refresh = result.get("refresh_token")
    access = result.get("access_token")
    if (
        type(result.get("id")) is not int
        or result["id"] != owner["id"]
        or not result.get("username")
        or result["username"] != owner["username"]
        or not result.get("role")
        or result["role"] != owner["role"]
        or not isinstance(refresh, str)
        or not refresh.strip()
        or not isinstance(access, str)
        or not access.strip()
    ):
        revoke_detached_session(refresh)
        raise WorkspaceAccountChanged()
    return access, refresh


class WorkspaceAccountChanged(Exception):
    """The original identity and permissions are required to restore open work."""


def _request_login(username, password, *, timeout=120):
    try:
        payload = {
            "username": username,
            "password": password,
            "device_name": platform.node() or "Windows workstation",
        }
        user_info = api_request(
            "POST",
            "/api/auth/login",
            data=payload,
            queue_offline=False,
            timeout=timeout,
        )
        if isinstance(user_info, dict) and user_info.get("access_token"):
            return user_info
        else:
            raise Exception("Login response missing access token.")

    except Exception as e:
        raw = str(e)
        # Extract structured error code from the API response if present.
        # The server now returns {"code": "AUTH_ACCOUNT_LOCKED", "detail": "..."}
        # api_request raises Exception(error_msg) where error_msg may contain
        # the detail string. We also check for the code in the raw exception.
        code = None
        detail = raw

        # Try to parse the JSON body from the exception message
        try:
            import re, json

            # api_request wraps the response detail in "Error: <detail>"
            match = re.search(r"\{.*\}", raw, re.DOTALL)
            if match:
                body = json.loads(match.group())
                code = body.get("code")
                detail = body.get("detail", raw)
        except Exception:
            pass

        # Raise user-friendly exceptions the login UI can catch by type
        if code == "AUTH_ACCOUNT_LOCKED" or "locked" in detail.lower():
            raise AccountLockedError(detail)
        elif code == "AUTH_ACCOUNT_DISABLED" or "disabled" in detail.lower():
            raise AccountDisabledError(detail)
        elif (
            code in ("AUTH_INVALID_CREDENTIALS", "AUTH_TOKEN_INVALID")
            or "invalid" in detail.lower()
        ):
            raise InvalidCredentialsError(detail)
        else:
            raise Exception(detail)


class InvalidCredentialsError(Exception):
    """Raised when username or password is wrong."""


class AccountLockedError(Exception):
    """Raised when the account is temporarily locked after failed attempts."""


class AccountDisabledError(Exception):
    """Raised when an admin has disabled the account."""


def logout():
    """Revokes the server session and always clears local credentials."""
    refresh_token = get_refresh_token()
    clear_tokens()
    revoke_detached_session(refresh_token)


def get_all_users():
    result = api_request("GET", "/users")
    if isinstance(result, dict) and "items" in result:
        return result["items"]
    return result if isinstance(result, list) else []


def update_user(user_id, role=None, is_active=None):
    data = {}
    if role is not None:
        data["role"] = role
    if is_active is not None:
        data["is_active"] = is_active
    return api_request("PATCH", f"/users/{user_id}", data=data)


def reset_user_password(user_id, new_password):
    return api_request(
        "POST", f"/users/{user_id}/reset-password", data={"new_password": new_password}
    )


def create_user(full_name, username, password, role):
    data = {
        "full_name": full_name,
        "username": username,
        "password": password,
        "role": role,
    }
    return api_request("POST", "/users", data=data, queue_offline=False)


def delete_user(user_id):
    return api_request("DELETE", f"/users/{user_id}")


def get_active_sessions(user_id):
    result = api_request("GET", f"/users/{user_id}/active-sessions")
    return result.get("items", []) if isinstance(result, dict) else []


def revoke_active_session(session_id):
    return api_request("POST", f"/users/active-sessions/{session_id}/revoke")


def revoke_other_sessions(user_id):
    return api_request("POST", f"/users/{user_id}/active-sessions/revoke-others")


def get_audit_logs(user_id=None):
    params = {"user_id": user_id} if user_id else {}
    return api_request("GET", "/system/audit-logs", params=params)


def get_current_user():
    try:
        return api_request("GET", "/me")
    except:
        return None
