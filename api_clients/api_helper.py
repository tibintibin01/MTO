import json
import requests
from api_clients.offline_manager import manager
import threading
from api_clients.client_logger import mto_logger

CONNECTION_STATUS = "ONLINE"  # ONLINE, DEGRADED, OFFLINE, SYNCING
_CONNECTION_STATUS_LOCK = threading.Lock()
DEFAULT_CONNECT_TIMEOUT = 4
CONNECTION_FAILURE_THRESHOLD = 3
TOKEN_REFRESH_LEEWAY_SECONDS = 300
_CONSECUTIVE_CONNECTION_FAILURES = 0


class ApiResponseError(Exception):
    """A failed API request with response metadata for structured UI feedback."""

    def __init__(self, message, *, status_code, detail=None, errors=None):
        super().__init__(message)
        self.status_code = status_code
        self.detail = detail
        self.errors = errors


def set_connection_status(status):
    """Updates the process-wide API connectivity state safely."""
    global CONNECTION_STATUS, _CONSECUTIVE_CONNECTION_FAILURES
    if status not in {"ONLINE", "DEGRADED", "OFFLINE", "SYNCING"}:
        raise ValueError(f"Unsupported connection status: {status}")
    with _CONNECTION_STATUS_LOCK:
        CONNECTION_STATUS = status
        if status == "ONLINE":
            _CONSECUTIVE_CONNECTION_FAILURES = 0


def get_connection_status():
    """Returns the latest API connectivity state."""
    with _CONNECTION_STATUS_LOCK:
        return CONNECTION_STATUS


def record_connection_success():
    """Records a successful API response and clears transient failures."""
    set_connection_status("ONLINE")


def record_connection_slow():
    """Record a reachable API whose response exceeded the read timeout.

    A read timeout is not an outage: the TCP connection was established. Keep
    the status degraded without accumulating failures that would falsely move
    the whole desktop client into offline mode.
    """
    global CONNECTION_STATUS, _CONSECUTIVE_CONNECTION_FAILURES
    with _CONNECTION_STATUS_LOCK:
        CONNECTION_STATUS = "DEGRADED"
        _CONSECUTIVE_CONNECTION_FAILURES = 0


def record_connection_failure():
    """Records one failed connection without declaring an outage too early."""
    global CONNECTION_STATUS, _CONSECUTIVE_CONNECTION_FAILURES
    with _CONNECTION_STATUS_LOCK:
        _CONSECUTIVE_CONNECTION_FAILURES += 1
        if _CONSECUTIVE_CONNECTION_FAILURES >= CONNECTION_FAILURE_THRESHOLD:
            CONNECTION_STATUS = "OFFLINE"
        else:
            CONNECTION_STATUS = "DEGRADED"
        return CONNECTION_STATUS


def get_connection_failure_count():
    """Returns the current number of consecutive connectivity failures."""
    with _CONNECTION_STATUS_LOCK:
        return _CONSECUTIVE_CONNECTION_FAILURES


def _requests_timeout(timeout):
    """Keep connection failures short while preserving long response timeouts."""
    if isinstance(timeout, tuple):
        return timeout
    return (DEFAULT_CONNECT_TIMEOUT, timeout)


import os
import json
import re
import tempfile
from pathlib import Path

# --- NETWORK CONFIGURATION ---
# This file contains endpoint metadata only. Server/database credentials and
# signing keys are intentionally unavailable to the desktop process.
from api_clients.client_config import load_client_config
from api_clients.network_transport import prefer_ipv4_for_url

CLIENT_CONFIG = load_client_config()
BASE_URL = CLIENT_CONFIG.server_url
API_BASE_URL = BASE_URL
CONFIG_PATH = CLIENT_CONFIG.source_path
CERT_PATH = CLIENT_CONFIG.ca_certificate
IPV4_FIRST_RESOLUTION_ENABLED = prefer_ipv4_for_url(BASE_URL)

if CONFIG_PATH:
    print(f"INFO: Connected to configured API server: {BASE_URL}")
else:
    print(f"INFO: No server_config.json found; using {BASE_URL}")
if IPV4_FIRST_RESOLUTION_ENABLED:
    mto_logger.info(
        "IPv4-first address ordering enabled for the configured API hostname",
        server_url=BASE_URL,
    )


def get_tls_verification():
    """Require certificate validation through the configured CA or OS trust store."""
    if CERT_PATH is not None:
        return str(CERT_PATH)
    return True


def _tls_error_message() -> str:
    return (
        "Secure connection verification failed. The API certificate is untrusted, "
        "expired, or does not match the configured server address. Confirm the "
        "HTTPS server_url and public ca_certificate in server_config.json."
    )


_TOKEN_REFRESH_LOCK = threading.Lock()
_SESSION_LOCK = threading.RLock()
_SESSION_GENERATION = 0
_WORKSPACE_LOCKED = False


def is_token_expired(token, leeway_seconds=0):
    """
    Decodes the JWT payload (no signature verification) to check the 'exp' field.
    This allows the client to know if the session is over without a roundtrip.
    """
    try:
        import base64
        import json
        import time

        # JWT is header.payload.signature
        parts = token.split(".")
        if len(parts) != 3:
            return True

        payload_b64 = parts[1]
        # Add padding
        missing_padding = len(payload_b64) % 4
        if missing_padding:
            payload_b64 += "=" * (4 - missing_padding)

        payload_json = base64.urlsafe_b64decode(payload_b64).decode("utf-8")
        payload = json.loads(payload_json)

        exp = payload.get("exp")
        if not exp:
            return False

        refresh_at = float(exp) - max(0, float(leeway_seconds))
        return time.time() >= refresh_at
    except Exception:
        return True  # Default to expired if malformed


_SESSION_TOKEN = None
_REFRESH_TOKEN = None


def set_token(token):
    """Sets the global bearer token for all subsequent API requests."""
    global _SESSION_TOKEN, _SESSION_GENERATION
    with _SESSION_LOCK:
        if _WORKSPACE_LOCKED:
            raise RuntimeError("Workspace locked.")
        _SESSION_GENERATION += 1
        _SESSION_TOKEN = token


def set_refresh_token(token):
    """Stores the refresh token for silent re-authentication."""
    global _REFRESH_TOKEN
    with _SESSION_LOCK:
        if _WORKSPACE_LOCKED:
            raise RuntimeError("Workspace locked.")
        _REFRESH_TOKEN = token


def get_token():
    """Returns the current session token."""
    with _SESSION_LOCK:
        return _SESSION_TOKEN


def get_refresh_token():
    """Returns the refresh token for logout/session management."""
    with _SESSION_LOCK:
        return _REFRESH_TOKEN


def clear_tokens(*, generation=None):
    """Clears all local credentials after logout or server-side revocation."""
    global _SESSION_TOKEN, _REFRESH_TOKEN, _SESSION_GENERATION
    with _SESSION_LOCK:
        if generation is not None and generation != _SESSION_GENERATION:
            return
        _SESSION_GENERATION += 1
        _SESSION_TOKEN = _REFRESH_TOKEN = None


def lock_workspace():
    """Detach both credentials immediately. Never wait for network I/O here."""
    global _WORKSPACE_LOCKED
    with _SESSION_LOCK:
        _WORKSPACE_LOCKED = True
        previous = _REFRESH_TOKEN
        clear_tokens()
        return previous


def finish_workspace_lock(*, access_token, refresh_token):
    """Called by the UI only after same-account verification."""
    global _WORKSPACE_LOCKED, _SESSION_TOKEN, _REFRESH_TOKEN
    with _SESSION_LOCK:
        if not _WORKSPACE_LOCKED or not all(
            isinstance(token, str) and token.strip()
            for token in (access_token, refresh_token)
        ):
            raise RuntimeError("Invalid lock transition.")
        clear_tokens()
        _SESSION_TOKEN, _REFRESH_TOKEN = access_token, refresh_token
        _WORKSPACE_LOCKED = False


def _request_token(generation):
    # Login and best-effort revocation never borrow the current session.
    if generation is None:
        return None
    with _SESSION_LOCK:
        if _WORKSPACE_LOCKED or generation != _SESSION_GENERATION:
            raise RuntimeError("Workspace locked or session changed.")
        return _SESSION_TOKEN


def _try_refresh(generation, rejected_token=None) -> bool:
    """
    Attempts to get a new access token using the stored refresh token.
    Returns True if successful, False if the refresh token is also expired/missing.
    Called automatically when the access token expires.
    """
    global _SESSION_TOKEN, _REFRESH_TOKEN
    with _TOKEN_REFRESH_LOCK:
        with _SESSION_LOCK:
            if (
                _WORKSPACE_LOCKED
                or generation != _SESSION_GENERATION
                or not _REFRESH_TOKEN
            ):
                return False
            refresh_token = _REFRESH_TOKEN
            access_token = _SESSION_TOKEN

        # A concurrent request may already have refreshed the token while this
        # request was waiting for the lock. Reuse it instead of refreshing twice.
        if rejected_token is not None and access_token != rejected_token:
            return bool(access_token)
        if (
            rejected_token is None
            and access_token
            and not is_token_expired(
                access_token, leeway_seconds=TOKEN_REFRESH_LEEWAY_SECONDS
            )
        ):
            return True

        try:
            resp = requests.post(
                f"{BASE_URL}/api/auth/refresh",
                json={"refresh_token": refresh_token},
                headers={"X-Requested-With": "XMLHttpRequest"},
                timeout=10,
                verify=get_tls_verification(),
            )
            if resp.status_code == 200:
                new_token = resp.json().get("access_token")
                if new_token:
                    with _SESSION_LOCK:
                        if generation != _SESSION_GENERATION or _WORKSPACE_LOCKED:
                            return False
                        _SESSION_TOKEN = new_token
                        return True
            elif resp.status_code in (400, 401):
                clear_tokens(generation=generation)
        except requests.exceptions.RequestException:
            # A temporary refresh failure should not erase a still-valid refresh
            # token. The original request will surface the connection/auth error.
            return False
        return False


def _begin_request(method, endpoint):
    if method == "POST" and endpoint in ("/api/auth/login", "/api/auth/logout"):
        return None
    generation = _SESSION_GENERATION
    token = _request_token(generation)
    if token and is_token_expired(token, leeway_seconds=TOKEN_REFRESH_LEEWAY_SECONDS):
        if not _try_refresh(generation):
            raise Exception("Your session has expired. Please log in again.")
    return generation


def _capture_file_positions(files):
    """Capture seekable upload positions so an authenticated retry is safe."""
    if not files:
        return []

    positions = []
    values = files.values() if hasattr(files, "values") else files
    for value in values:
        stream = value[1] if isinstance(value, tuple) and len(value) > 1 else value
        if not hasattr(stream, "read"):
            continue
        if not hasattr(stream, "tell") or not hasattr(stream, "seek"):
            return None
        try:
            positions.append((stream, stream.tell()))
        except (OSError, ValueError):
            return None
    return positions


def _rewind_file_uploads(positions):
    """Restore captured upload positions before retrying a request."""
    if positions is None:
        return False
    try:
        for stream, position in positions:
            stream.seek(position)
    except (OSError, ValueError):
        return False
    return True


def api_request(
    method,
    endpoint,
    data=None,
    params=None,
    files=None,
    raw_response=False,
    queue_offline=True,
    idempotency_key=None,
    timeout=120,
):
    """
    Centralized helper for all UI-to-Backend communication.
    Includes automatic Bearer Token injection for secure routes.
    """
    url = f"{BASE_URL}{endpoint}"

    generation = _begin_request(method, endpoint)
    headers = {}

    # CSRF Protection: Include custom header for all state-changing requests
    headers["X-Requested-With"] = "XMLHttpRequest"

    # Attach the caller's stable key to every mutation, including DELETE.
    # Financial routes reject missing keys instead of guessing whether a
    # disconnected request was saved.
    if method in ("POST", "PUT", "PATCH", "DELETE") and idempotency_key:
        headers["X-Idempotency-Key"] = idempotency_key

    mto_logger.info(f"API Request: {method} {endpoint}", method=method, url=url)

    try:
        # If 'files' is provided, requests uses 'multipart/form-data'.
        # If 'data' is provided, it uses 'application/json'.
        import time
        from utils import set_request_id
        from utils.metrics import MetricsManager

        # 1. Telemetry: Generate Request ID and start timer
        set_request_id()

        verify_param = get_tls_verification()

        file_positions = _capture_file_positions(files)
        for attempt in range(2):
            request_token = _request_token(generation)
            if request_token:
                headers["Authorization"] = f"Bearer {request_token}"
            else:
                headers.pop("Authorization", None)

            attempt_started = time.perf_counter()
            response = requests.request(
                method,
                url,
                json=data if not files else None,
                data=data if files else None,
                params=params,
                headers=headers,
                files=files,
                timeout=_requests_timeout(timeout),
                verify=verify_param,
            )

            # Reaching the API is enough to recover the connectivity indicator,
            # even when the endpoint subsequently returns a validation error.
            record_connection_success()

            mto_logger.info(
                f"API Response: {response.status_code}", status=response.status_code
            )

            latency = time.perf_counter() - attempt_started
            MetricsManager.record_request(
                method=method,
                endpoint=endpoint,
                status=response.status_code,
                duration=latency,
            )
            mto_logger.info(
                f"API {method} {endpoint} completed",
                latency_ms=round(latency * 1000, 2),
                status=response.status_code,
            )

            if (
                response.status_code == 401
                and attempt == 0
                and request_token
                and _try_refresh(generation, rejected_token=request_token)
            ):
                if files is not None and not _rewind_file_uploads(file_positions):
                    raise Exception(
                        "Your session was renewed, but the selected file could not "
                        "be retried safely. Please reselect the file and try again."
                    )
                continue
            break

        if raw_response:
            return response

        response.raise_for_status()

        if response.content:
            return response.json()
        return True
    except requests.exceptions.SSLError as e:
        raise Exception(_tls_error_message()) from e
    except requests.exceptions.ReadTimeout as e:
        record_connection_slow()
        raise Exception(
            f"The API server at {BASE_URL} is reachable but did not finish "
            f"this request within {timeout} seconds. No offline action was "
            "queued. Please try again."
        ) from e
    except (
        requests.exceptions.ConnectionError,
        requests.exceptions.ConnectTimeout,
    ) as e:
        record_connection_failure()

        if method == "GET" and queue_offline:
            cached = manager.get_cached_data(f"{method}:{endpoint}:{params}")
            if cached is not None:
                return cached
            raise Exception("Offline: No cached data available for this request.")
        if method == "GET":
            raise Exception(
                f"Cannot reach API server at {BASE_URL}. "
                "Start the API server and verify server_config.json."
            ) from e

        action = "upload" if files is not None else "change"
        raise Exception(
            f"Connection lost before the server confirmed this {action}. "
            "Nothing was queued or reported as saved. Reconnect, verify the "
            "current record, and retry."
        ) from e

    except requests.exceptions.RequestException as e:
        # Provide a more descriptive error message
        status_code = getattr(e.response, "status_code", "N/A")
        error_msg = f"API Communication Error (Status {status_code}): {str(e)}"
        detail = None
        errors = None

        # A 401 means the credentials expired or were revoked by an
        # administrator. The API is reachable, so never treat this as an
        # offline event or retain credentials that can no longer be used.
        if status_code == 401 and generation is not None:
            clear_tokens(generation=generation)

        # If it's a 503 or 504, we might treat it as offline too
        if status_code in [502, 503, 504]:
            record_connection_failure()

        if e.response is not None and e.response.text:
            try:
                error_data = e.response.json()
                errors = error_data.get("errors")
                if "detail" in error_data:
                    detail = error_data["detail"]
                    if isinstance(detail, list):
                        messages = []
                        for item in detail[:5]:
                            loc = item.get("loc", []) if isinstance(item, dict) else []
                            field = " > ".join(
                                str(part) for part in loc if part != "body"
                            )
                            msg = (
                                item.get("msg", str(item))
                                if isinstance(item, dict)
                                else str(item)
                            )
                            messages.append(f"{field}: {msg}" if field else msg)
                        error_msg = "Error: Request validation failed.\n" + "\n".join(
                            messages
                        )
                    else:
                        error_msg = f"Error: {detail}"
            except:
                pass
        raise ApiResponseError(
            error_msg, status_code=status_code, detail=detail, errors=errors
        ) from e
    except Exception as e:
        raise Exception(f"Unexpected Error: {str(e)}")


def api_download_file(method, endpoint, params=None, timeout=120, *, json_body=None):
    """
    Download PDFs/spreadsheets, optionally posting report inputs as a JSON body.
    Saves the response content to a temporary file and returns the path.
    This path never queues an offline mutation or retries a timed-out POST.
    """
    url = f"{BASE_URL}{endpoint}"
    generation = _begin_request(method, endpoint)
    headers = {"X-Requested-With": "XMLHttpRequest"}

    try:
        verify_param = get_tls_verification()

        for attempt in range(2):
            request_token = _request_token(generation)
            if request_token:
                headers["Authorization"] = f"Bearer {request_token}"
            else:
                headers.pop("Authorization", None)

            response = requests.request(
                method,
                url,
                params=params,
                headers=headers,
                timeout=_requests_timeout(timeout),
                verify=verify_param,
                stream=True,
                **({"json": json_body} if json_body is not None else {}),
            )
            record_connection_success()

            if (
                response.status_code == 401
                and attempt == 0
                and request_token
                and _try_refresh(generation, rejected_token=request_token)
            ):
                continue
            break

        if response.status_code == 401 and generation is not None:
            clear_tokens(generation=generation)
        response.raise_for_status()

        return save_stream_response_to_temp_file(response, default_suffix=".pdf")

    except requests.exceptions.SSLError as e:
        raise Exception(_tls_error_message()) from e
    except requests.exceptions.ReadTimeout as e:
        record_connection_slow()
        raise Exception(
            f"The API server at {BASE_URL} is reachable but took longer than "
            f"{timeout} seconds to generate this file. Please try again; if "
            "this repeats, review the API log."
        ) from e
    except (
        requests.exceptions.ConnectionError,
        requests.exceptions.ConnectTimeout,
    ) as e:
        record_connection_failure()
        raise Exception(
            f"Cannot reach API server at {BASE_URL}. "
            "Start the API server and verify server_config.json."
        ) from e
    except requests.exceptions.RequestException as e:
        response = getattr(e, "response", None)
        status_code = getattr(response, "status_code", "N/A")
        detail = None
        if response is not None:
            try:
                payload = response.json()
                if isinstance(payload, dict):
                    detail = payload.get("detail") or payload.get("message")
            except (TypeError, ValueError):
                detail = None
        message = str(detail or e)
        raise Exception(f"File Download Error (Status {status_code}): {message}") from e
    except Exception as e:
        status_code = getattr(getattr(e, "response", None), "status_code", "N/A")
        raise Exception(f"File Download Error (Status {status_code}): {str(e)}")


def response_filename(response, default_name="download"):
    """Returns a safe filename from Content-Disposition, falling back to default_name."""
    cd = response.headers.get("content-disposition", "")
    match = re.search(
        r'filename\*?=(?:UTF-8\'\')?"?([^";]+)"?', cd, flags=re.IGNORECASE
    )
    raw_name = match.group(1).strip() if match else default_name
    safe_name = os.path.basename(raw_name).strip()
    safe_name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", safe_name)
    return safe_name or default_name


def save_stream_response_to_temp_file(response, default_suffix=".bin"):
    """Saves a streaming response to temp using the server-provided filename."""
    filename = response_filename(response, default_name=f"download{default_suffix}")
    if "." not in filename and default_suffix:
        filename += default_suffix

    stem, suffix = os.path.splitext(filename)
    temp_dir = tempfile.gettempdir()
    candidate = os.path.join(temp_dir, filename)
    counter = 1
    while os.path.exists(candidate):
        candidate = os.path.join(temp_dir, f"{stem}_{counter}{suffix}")
        counter += 1

    with open(candidate, "wb") as tmp:
        for chunk in response.iter_content(chunk_size=8192):
            if chunk:
                tmp.write(chunk)
    return candidate


# Auto-Cache for successful GET requests
def api_request_with_cache(*args, **kwargs):
    res = api_request(*args, **kwargs)
    if args[0] == "GET" and isinstance(res, (dict, list)):
        manager.cache_data(f"{args[0]}:{args[1]}:{kwargs.get('params')}", res)
    return res
