"""Desktop inactivity guard. Never serialize, save or rebuild an editor on lock."""

import queue
import threading
import time
import tkinter as tk

from api_clients import api_helper as api
from api_clients import auth_service as auth
from utils import tr


def _message(key):
    return tr("common.session_lock." + key)


class SessionWatchdog:
    IDLE_SECONDS = 3 * 60 * 60
    WARNING_SECONDS = 120

    def __init__(self, parent, user, on_lock, on_unlock):
        self.parent = parent
        self.owner = {key: user[key] for key in ("id", "username", "role")}
        self.on_lock = on_lock
        self.on_unlock = on_unlock
        self.locked = False
        self.last_activity = time.monotonic()
        self._warning = None
        self._dialog = None
        self._windows = {}
        self._timer = None
        self._tag = "MTOActivity"

    def start_monitoring(self):
        # Check *before* ordinary widget bindings, including shortcuts returning
        # "break" and the first click after a computer wakes from sleep.
        for event in ("<KeyPress>", "<ButtonPress>", "<MouseWheel>"):
            self.parent.bind_class(self._tag, event, self._activity)
        self.parent.bind_class(self._tag, "<FocusOut>", self._focus_out)
        self.parent.bind_all("<Map>", self._mapped, add="+")
        self.parent.bind("<Destroy>", self._on_destroy, add="+")
        self._watch_tree(self.parent)
        self._monitor()

    def _watch_tree(self, widget):
        self._watch(widget)
        for child in widget.winfo_children():
            self._watch_tree(child)

    def _watch(self, widget):
        tags = widget.bindtags()
        if self._tag not in tags:
            widget.bindtags((self._tag, *tags))

    def _focus_out(self, event):
        # Hiding a form must not trigger field completion or a new preview.
        if self.locked and event.widget.winfo_toplevel() is not self._dialog:
            return "break"

    def _mapped(self, event):
        widget = event.widget
        if not isinstance(widget, tk.Misc):
            return
        self._watch(widget)
        if (
            self.locked
            and widget is not self._dialog
            and isinstance(widget, (tk.Tk, tk.Toplevel))
        ):
            self._hide(widget)

    def _activity(self, event):
        if self.locked:
            if event.widget.winfo_toplevel() is not self._dialog:
                return "break"
            return
        if self._due():
            self.lock()
            return "break"
        self.last_activity = time.monotonic()
        if self._warning:
            self._dismiss_warning()
            if not event.widget.winfo_exists():
                return "break"

    def _due(self):
        return (
            not api.get_token()
            or time.monotonic() - self.last_activity >= self.IDLE_SECONDS
        )

    def _on_destroy(self, event):
        if event.widget is self.parent and self._timer is not None:
            self.parent.after_cancel(self._timer)
            self._timer = None

    def _monitor(self):
        self._timer = self.parent.after(1000, self._monitor)
        self._tick()

    def _tick(self):
        if self.locked:
            # A late modal may still call grab_set() after it was hidden.
            if self._dialog and self._current_grab() is not self._dialog:
                self._dialog.grab_set()
        else:
            if self._due():
                self.lock()
            elif (
                time.monotonic() - self.last_activity
                >= self.IDLE_SECONDS - self.WARNING_SECONDS
            ):
                if not self._warning:
                    self._warn()

    def _current_grab(self):
        try:
            return self.parent.grab_current()
        except (tk.TclError, KeyError):
            # Some native menus and combo popdowns have no Python widget.
            return None

    def _warn(self):
        # Do not open a new window: stealing focus can finish a payment field.
        target = self._current_grab() or self.parent
        self._warning = tk.Label(
            target.winfo_toplevel(),
            text=_message("warning"),
            font=("Segoe UI", 11),
            padx=18,
            pady=10,
            bg="#102338",
            fg="white",
        )
        self._watch(self._warning)
        self._warning.place(relx=0.5, y=8, anchor="n")

    def _dismiss_warning(self):
        if self._warning:
            self._warning.destroy()
            self._warning = None

    def _hide(self, window):
        state = window.state()
        if state != "withdrawn":
            self._windows.setdefault(window, state)
            window.withdraw()

    def _open_windows(self, widget):
        for child in widget.winfo_children():
            yield from self._open_windows(child)
        if isinstance(widget, (tk.Tk, tk.Toplevel)):
            yield widget

    def lock(self):
        if self.locked:
            return
        self.locked = True
        previous = api.lock_workspace()
        self._dismiss_warning()
        try:
            self._focus = self.parent.focus_get()
        except (tk.TclError, KeyError):
            self._focus = None
        self._grab = self._current_grab()
        if isinstance(self._grab, tk.Menu):
            self._grab.unpost()
            self._grab = None
        if self._grab:
            self._grab.grab_release()
        # Hide children first so a transient's original state is not lost
        # when Windows hides its owner. Keep the live widgets and all drafts.
        for window in list(self._open_windows(self.parent)):
            self._hide(window)
        self._show_unlock()
        self.on_lock()
        if previous:
            threading.Thread(
                target=auth.revoke_detached_session, args=(previous,), daemon=True
            ).start()

    def _restore(self, access, refresh):
        api.finish_workspace_lock(access_token=access, refresh_token=refresh)
        self.last_activity = time.monotonic()
        self.locked = False
        self._dialog.grab_release()
        self._dialog.destroy()
        self._dialog = None
        for window, state in reversed(self._windows.items()):
            if window.winfo_exists():
                window.state(state)
        self._windows.clear()
        if self._grab and self._grab.winfo_exists():
            self._grab.grab_set()
        if self._focus and self._focus.winfo_exists():
            self._focus.focus_set()
        self.on_unlock()

    def _show_unlock(self):
        # Not transient: the parent and all other workstation windows are hidden.
        win = self._dialog = tk.Toplevel(self.parent)
        win.title(_message("window"))
        win.protocol("WM_DELETE_WINDOW", win.iconify)
        win.resizable(False, False)
        bg = "#102338"
        win.configure(bg=bg, padx=30, pady=24)

        def label(text, size=11, color="#d4e3f1", weight="normal"):
            widget = tk.Label(
                win,
                text=text,
                bg=bg,
                fg=color,
                font=("Segoe UI", size, weight),
                anchor="w",
                justify="left",
                wraplength=380,
            )
            widget.pack(fill="x", pady=4)
            return widget

        label("MUNICIPAL TREASURY", 10, "#55ceea", "bold")
        label(_message("title"), 19, "#ffffff", "bold")
        label(_message("drafts"))
        label(
            _message("password").format(username=self.owner["username"]),
            11,
            "#ffffff",
            "bold",
        )
        self._password = tk.Entry(
            win, show="•", exportselection=False, font=("Segoe UI", 14), width=34
        )
        self._password.pack(fill="x", ipady=6)
        win.bind("<Unmap>", self._abandon_unlock)
        self._message = label("", 10, "#ffcf80")
        self._message.configure(height=3)
        self._unlock = tk.Button(
            win,
            text=_message("unlock"),
            font=("Segoe UI", 11, "bold"),
            bg="#0b736b",
            fg="white",
            relief="flat",
            pady=9,
            command=self._submit,
        )
        self._unlock.pack(fill="x")
        win.bind("<Return>", self._submit)
        win.update_idletasks()
        x = max(0, (win.winfo_screenwidth() - win.winfo_reqwidth()) // 2)
        y = max(0, (win.winfo_screenheight() - win.winfo_reqheight()) // 2)
        win.geometry(f"+{x}+{y}")
        win.grab_set()
        self._password.focus_set()

    def _abandon_unlock(self, event):
        if event.widget is self._dialog and self.locked:
            self._password.delete(0, "end")
            self._abandoned = True

    def _submit(self, event=None):
        if not self.locked or self._unlock["state"] == "disabled":
            return
        password = self._password.get()
        self._password.delete(0, "end")
        if not password:
            self._message.configure(text=_message("required"))
            return
        self._abandoned = False
        self._password.configure(state="disabled")
        self._unlock.configure(state="disabled")
        self._message.configure(text=_message("verifying"))
        result = queue.SimpleQueue()
        threading.Thread(
            target=self._authenticate, args=(password, result), daemon=True
        ).start()
        self._dialog.after(80, self._poll, result)

    def _authenticate(self, password, result):
        try:
            credentials = auth.verify_workspace_owner(self.owner, password)
        except auth.InvalidCredentialsError:
            message = _message("invalid")
        except auth.AccountLockedError:
            message = _message("locked")
        except (auth.AccountDisabledError, auth.WorkspaceAccountChanged):
            message = _message("changed")
        except Exception:
            message = _message("offline")
        else:
            result.put(credentials)
            return
        result.put(message)

    def _poll(self, result):
        try:
            outcome = result.get_nowait()
        except queue.Empty:
            self._dialog.after(80, self._poll, result)
            return
        if self._abandoned and not isinstance(outcome, str):
            # A minimized prompt must never expose an unattended desktop
            # when an earlier password check finally completes.
            threading.Thread(
                target=auth.revoke_detached_session, args=(outcome[1],), daemon=True
            ).start()
            outcome = _message("cancelled")
        if isinstance(outcome, str):
            self._message.configure(text=outcome)
            self._unlock.configure(state="normal")
            self._password.configure(state="normal")
            self._password.focus_set()
        else:
            self._restore(*outcome)
