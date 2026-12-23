"""Offline checks of the desktop idle boundary, credentials and live form state."""

import queue
import tkinter as tk
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import requests

from api_clients import api_helper as api, auth_service as auth
from ui import watchdog

OWNER = {"id": 5, "username": "TEST-ONLY", "role": "cashier"}
LOGIN = {**OWNER, "access_token": "new", "refresh_token": "replacement"}


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.setattr(api, "_SESSION_TOKEN", "old")
    monkeypatch.setattr(api, "_REFRESH_TOKEN", "previous")
    monkeypatch.setattr(api, "_SESSION_GENERATION", 0)
    monkeypatch.setattr(api, "_WORKSPACE_LOCKED", False)
    monkeypatch.setattr(api.requests, "request", Mock(side_effect=AssertionError))
    monkeypatch.setattr(api.requests, "post", Mock(side_effect=AssertionError))


def test_activity_only_resets_before_expiry(monkeypatch):
    clock = SimpleNamespace(monotonic=Mock(return_value=0))
    monkeypatch.setattr(watchdog, "time", clock)
    guard = watchdog.SessionWatchdog(Mock(), OWNER, Mock(), Mock())
    guard.lock = Mock()
    guard._warn = Mock()
    clock.monotonic.return_value = 3600
    guard._tick()
    guard.lock.assert_not_called()
    guard._warn.assert_not_called()
    guard._activity(Mock())
    clock.monotonic.return_value = 3600 + 10680
    guard._tick()
    guard._warn.assert_called_once()
    guard.lock.assert_not_called()
    clock.monotonic.return_value = 3600 + 10800
    assert guard._activity(Mock()) == "break"
    guard.lock.assert_called_once()
    assert guard.last_activity == 3600


def test_revoked_session_locks_without_waiting_for_idle():
    guard = watchdog.SessionWatchdog(Mock(), OWNER, Mock(), Mock())
    guard.lock = Mock()
    api.clear_tokens()
    guard._tick()
    guard.lock.assert_called_once()


def test_incomplete_credentials_cannot_release_lock():
    api.lock_workspace()
    for pair in [(None, None), ("new", " "), ("", "refresh")]:
        with pytest.raises(RuntimeError):
            api.finish_workspace_lock(access_token=pair[0], refresh_token=pair[1])
    with pytest.raises(RuntimeError):
        api.api_request("GET", "/me")


def test_minimizing_while_login_is_pending_discards_late_success(monkeypatch):
    guard = watchdog.SessionWatchdog(Mock(), OWNER, Mock(), Mock())
    guard._dialog = Mock()
    guard._password, guard._unlock, guard._message = Mock(), Mock(), Mock()
    guard.locked = True
    api.lock_workspace()
    revoke = Mock()
    monkeypatch.setattr(auth, "revoke_detached_session", revoke)
    result = queue.SimpleQueue()
    guard._abandon_unlock(SimpleNamespace(widget=guard._dialog))
    result.put(("unused", "cancelled"))
    guard._poll(result)
    assert guard.locked and api.get_token() is None
    guard.on_unlock.assert_not_called()


def test_fresh_login_does_not_copy_tokens_to_forms(monkeypatch):
    monkeypatch.setattr(auth, "api_request", Mock(return_value=LOGIN.copy()))
    assert auth.verify_user_login(OWNER["username"], "demo") == OWNER
    assert api.get_token() == "new" and api.get_refresh_token() == "replacement"


@pytest.mark.parametrize(
    "change",
    [
        {"id": 6},
        {"username": "OTHER"},
        {"role": "viewer"},
        {"refresh_token": ""},
    ],
)
def test_wrong_account_or_changed_access_stays_locked(monkeypatch, change):
    call = Mock(return_value={**LOGIN, **change})
    monkeypatch.setattr(auth, "api_request", call)
    api.lock_workspace()
    with pytest.raises(auth.WorkspaceAccountChanged):
        auth.verify_workspace_owner(OWNER, "demo")
    assert call.call_args_list[0].kwargs["data"]["username"] == OWNER["username"]
    assert call.call_args_list[0].kwargs["queue_offline"] is False
    assert api.get_token() is None and api.get_refresh_token() is None
    with pytest.raises(RuntimeError):
        api.api_request("POST", "/payments")
    with pytest.raises(RuntimeError):
        api.api_download_file("GET", "/report")


def test_lock_during_token_refresh_cannot_repopulate_session(monkeypatch):
    def late_refresh(*args, **kwargs):
        api.lock_workspace()
        return Mock(status_code=200, json=lambda: {"access_token": "late"})

    monkeypatch.setattr(api.requests, "post", late_refresh)
    assert not api._try_refresh(0, rejected_token="old")
    assert api.get_token() is None and api.get_refresh_token() is None


def test_old_payment_401_after_unlock_cannot_retry_or_clear_new_session(monkeypatch):
    monkeypatch.setattr(api, "is_token_expired", lambda *a, **k: False)

    def delayed(*args, **kwargs):
        assert kwargs["headers"]["Authorization"] == "Bearer old"
        api.lock_workspace()
        api.finish_workspace_lock(access_token="new", refresh_token="replacement")
        response = requests.Response()
        response.status_code = 401
        response._content = b"{}"
        return response

    request = Mock(side_effect=delayed)
    monkeypatch.setattr(api.requests, "request", request)
    with pytest.raises(api.ApiResponseError):
        api.api_request("POST", "/payments", queue_offline=False)
    request.assert_called_once()
    api.requests.post.assert_not_called()
    assert api.get_token() == "new" and api.get_refresh_token() == "replacement"


def test_unlock_never_uses_or_replays_old_tokens(monkeypatch):
    def login(method, url, **kwargs):
        assert method == "POST" and url.endswith("/api/auth/login")
        assert "Authorization" not in kwargs["headers"]
        assert kwargs["json"]["username"] == OWNER["username"]
        return Mock(status_code=200, content=b"{}", json=lambda: LOGIN.copy())

    monkeypatch.setattr(api.requests, "request", login)
    assert api.lock_workspace() == "previous"
    assert auth.verify_workspace_owner(OWNER, "demo") == ("new", "replacement")
    assert api.get_token() is None
    api.requests.post.assert_not_called()


@pytest.mark.parametrize(
    "error",
    [
        auth.AccountLockedError(),
        auth.AccountDisabledError(),
        auth.InvalidCredentialsError(),
        ConnectionError("private detail"),
    ],
)
def test_failed_unlock_never_releases_widgets_or_returns_private_errors(
    monkeypatch, error
):
    guard = watchdog.SessionWatchdog(Mock(), OWNER, Mock(), Mock())
    monkeypatch.setattr(auth, "verify_workspace_owner", Mock(side_effect=error))
    api.lock_workspace()
    guard.locked = True
    results = queue.SimpleQueue()
    guard._authenticate("synthetic", results)
    message = results.get_nowait()
    assert isinstance(message, str) and "private detail" not in message
    assert api.get_token() is None and guard.locked


def _close_test_window(root):
    # A test can close before CustomTkinter's delayed icon/DPI setup runs.
    # Do not leave those Tcl events in the next test's event loop.
    for job in root.tk.splitlist(root.tk.call("after", "info")):
        root.tk.call("after", "cancel", job)
    root.destroy()


def test_live_desktop_preserves_unsaved_modal_draft_and_selection(monkeypatch):
    import customtkinter as ctk

    try:
        root = ctk.CTk()
    except tk.TclError as error:
        if "display" in str(error):
            pytest.skip("Tk display unavailable")
        raise
    errors = []
    root.report_callback_exception = lambda *exc: errors.append(exc)
    try:
        api.set_refresh_token(None)
        paused, resumed = Mock(), Mock()
        guard = watchdog.SessionWatchdog(root, OWNER, paused, resumed)
        draft = tk.Text(root)
        draft.pack()
        draft.insert("1.0", "unsaved note")
        modal = ctk.CTkToplevel(root)
        modal.transient(root)
        field = ctk.CTkEntry(modal)
        field.pack()
        field.insert(0, "345.67")
        field.select_range(1, 4)
        root.update()
        modal.grab_set()
        field.focus_force()
        root.update()
        guard.start_monitoring()
        guard.last_activity -= 10800
        guard._tick()
        root.update()
        assert guard.locked
        assert root.state() == modal.state() == "withdrawn"
        assert guard._dialog.winfo_ismapped()
        assert root.grab_current() == guard._dialog
        paused.assert_called_once()
        guard._dialog.event_generate("<Escape>")
        root.update()
        assert guard.locked
        guard._password.insert(0, "not submitted")
        guard._dialog.tk.call(guard._dialog.protocol("WM_DELETE_WINDOW"))
        root.update()
        assert root.state() == "withdrawn"
        assert not guard._password.get()
        guard._dialog.deiconify()
        root.update()
        late = tk.Toplevel(root)
        root.update()
        assert not late.winfo_ismapped()
        late.grab_set()
        guard._tick()
        assert root.grab_current() == guard._dialog
        late.destroy()
        auth_call = Mock(
            side_effect=[auth.InvalidCredentialsError(), ("new", "replacement")]
        )
        monkeypatch.setattr(auth, "verify_workspace_owner", auth_call)
        for attempt in range(2):
            guard._password.insert(0, "demo")
            guard._submit()
            guard._submit()
            assert not guard._password.get()
            deadline = watchdog.time.monotonic() + 3
            while guard.locked and guard._unlock["state"] == "disabled":
                root.update()
                assert watchdog.time.monotonic() < deadline
            if not attempt:
                assert guard.locked and not modal.winfo_ismapped()
                resumed.assert_not_called()
        root.update()
        assert not guard.locked and auth_call.call_count == 2
        assert modal.winfo_ismapped() and root.grab_current() == modal
        assert field.get() == "345.67"
        assert field._entry.selection_present()
        assert draft.get("1.0", "end-1c") == "unsaved note"
        assert api.get_token() == "new"
        resumed.assert_called_once()
        assert not errors
    finally:
        _close_test_window(root)


def test_add_payment_draft_survives_lock_without_recompute_or_post(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "clients" / "desktop")
    )
    from ui import property as payment_ui

    try:
        root = payment_ui.ctk.CTk()
    except tk.TclError as error:
        if "display" in str(error):
            pytest.skip("Tk display unavailable")
        raise

    errors = []
    root.report_callback_exception = lambda *exc: errors.append(exc)
    api.set_refresh_token(None)
    load = Mock(
        return_value={
            "id": 10,
            "td_number": "TEST-TD",
            "owner_name": "Demo",
            "assessed_value": 100000,
        }
    )
    post, compute = Mock(), Mock()
    monkeypatch.setattr(payment_ui.prop_svc, "get_property_by_id", load)
    monkeypatch.setattr(payment_ui.prop_svc, "save_property", post)
    monkeypatch.setattr(payment_ui.system_svc, "compute_payment", compute)
    guard = watchdog.SessionWatchdog(root, OWNER, Mock(), Mock())
    try:
        guard.start_monitoring()
        root.update()
        form = payment_ui.PropertyEditModal(
            root, "Add Payment", 10, None, payment_mode=True
        )
        # Let the editor finish its delayed initial selection of the tax year.
        ready = tk.BooleanVar(root, False)
        root.after(250, ready.set, True)
        root.wait_variable(ready)
        for name, value in (
            ("tax_year", "2027"),
            ("or_number", "1234567"),
            ("or_date", "11-10-2026"),
            ("amount_paid", "345.67"),
            ("remarks", "Unfinished"),
        ):
            form.vars[name].set(value)
        entry = form._field_entries_by_key["or_date"]._entry
        entry.focus_force()
        root.update()
        assert root.focus_get() == entry
        before = {key: var.get() for key, var in form.vars.items()}
        guard.last_activity -= 10680
        guard._tick()
        root.update()
        assert guard._warning.winfo_ismapped()
        assert root.focus_get() == entry
        assert not form._payment_date_finished
        guard.last_activity -= 120
        entry.event_generate("<Control-s>")
        root.update()
        assert guard.locked
        assert not form.winfo_ismapped()
        assert not form._payment_date_finished
        guard._restore("new", "replacement")
        root.update()
        assert root.grab_current() == form
        assert form.winfo_ismapped()
        assert {key: var.get() for key, var in form.vars.items()} == before
        assert form._payment_preview_timer is None
        load.assert_called_once()
        post.assert_not_called()
        compute.assert_not_called()
        assert not errors
    finally:
        _close_test_window(root)


def test_dashboard_does_not_rebuild_page_or_restart_old_listener(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "clients" / "desktop")
    )
    import dashboard
    import utils

    listeners = []

    def listener(callbacks):
        listeners.append(Mock(callbacks=callbacks))
        return listeners[-1]

    monkeypatch.setattr(dashboard, "NotificationListener", listener)
    monkeypatch.setattr(dashboard, "sync_monitor", Mock())
    monkeypatch.setattr(dashboard, "DashboardHomePage", Mock())
    monkeypatch.setattr(dashboard, "NavigationSidebar", Mock())
    monkeypatch.setattr(dashboard, "ConnectivityStatusBar", Mock())
    monkeypatch.setattr(utils.ConfigManager, "load", Mock())
    monkeypatch.setattr(utils.ConfigManager, "get", lambda key, default=None: default)
    api.set_refresh_token(None)
    try:
        root = dashboard.DashboardApp(OWNER)
    except tk.TclError as error:
        if "display" in str(error):
            pytest.skip("Tk display unavailable")
        raise
    try:
        root.update()
        page = root.current_page
        guard = root.watchdog
        guard.last_activity -= 10800
        guard._tick()
        root.update()
        assert guard.locked and not root.logged_out and not root.winfo_ismapped()
        listeners[0].stop.assert_called_once()
        root.load_page(Mock())
        root.dispatch_hotkey("save")
        page.save.assert_not_called()
        guard._restore("new", "replacement")
        root.update()
        assert root.winfo_ismapped() and root.current_page is page
        dashboard.DashboardHomePage.assert_called_once()
        assert len(listeners) == 2
        for client in listeners:
            client.start.assert_called_once()
    finally:
        _close_test_window(root)
