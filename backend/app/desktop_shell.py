"""Windows-only integrations. No GUI, registry or instance lock in MCP / smoke mode."""
from __future__ import annotations

import ctypes
import hashlib
import os
import subprocess
import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


class DesktopInstance:
    """A single auto-reset event both elects the owner and signals activation."""

    def __init__(self, directory: Path):
        from ctypes import wintypes
        self.api = ctypes.WinDLL("kernel32", use_last_error=True)
        self.api.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
        self.api.CreateEventW.restype = wintypes.HANDLE
        self.api.SetEvent.argtypes = self.api.CloseHandle.argtypes = [wintypes.HANDLE]
        self.api.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        self.api.WaitForSingleObject.restype = wintypes.DWORD
        key = hashlib.sha256(os.path.normcase(str(directory.resolve())).encode()).hexdigest()[:24]
        self.handle = self.api.CreateEventW(None, False, False, "Local\\Findex-" + key)
        error = ctypes.get_last_error()
        if not self.handle:
            raise ctypes.WinError(error)
        self.primary = error != 183  # ERROR_ALREADY_EXISTS
        if not self.primary and "--background" not in sys.argv:
            self.api.SetEvent(self.handle)

    def activated(self):
        return self.api.WaitForSingleObject(self.handle, 0) == 0

    def close(self):
        if self.handle:
            self.api.CloseHandle(self.handle)
            self.handle = None


def startup_command() -> str:
    return subprocess.list2cmdline([str(Path(sys.executable).resolve()), "--background"])


def startup_enabled() -> bool:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, "Findex")
            return value == startup_command()
    except OSError:
        return False


def set_startup(enabled: bool) -> None:
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, "Findex", 0, winreg.REG_SZ, startup_command())
        elif startup_enabled():
            winreg.DeleteValue(key, "Findex")


def attach_tray(window, instance: DesktopInstance, directory: Path):
    """Runs synchronously on the WebView2 WinForms thread before first show."""
    from System.Drawing import Icon, SystemIcons
    from System.Windows.Forms import (
        CloseReason, ContextMenuStrip, FormWindowState, MessageBox, NotifyIcon, Timer,
        ToolStripMenuItem, ToolStripSeparator,
    )

    form = window.native
    preference = directory / ".findex-close-to-tray"
    menu = ContextMenuStrip()
    tray = NotifyIcon()
    tray.Text = "拾序 · Findex"
    tray.Icon = Icon.ExtractAssociatedIcon(sys.executable) or SystemIcons.Application
    tray.ContextMenuStrip = menu
    exiting = False

    def show(*_):
        form.Show()
        if form.WindowState == FormWindowState.Minimized:
            form.WindowState = FormWindowState.Normal
        form.Activate()
        form.BringToFront()

    def quit_app(*_):
        nonlocal exiting
        exiting = True
        form.Close()

    def toggle_close(sender, _):
        try:
            if sender.Checked:
                preference.unlink(missing_ok=True)
            else:
                preference.touch()
            sender.Checked = preference.exists()
        except OSError as exc:
            MessageBox.Show(str(exc), "无法保存关闭偏好")

    def toggle_startup(sender, _):
        try:
            set_startup(not sender.Checked)
            sender.Checked = startup_enabled()
        except OSError as exc:
            MessageBox.Show(str(exc), "无法修改登录启动项")

    def add(label, action):
        item = ToolStripMenuItem(label)
        item.Click += action
        menu.Items.Add(item)
        return item

    add("打开拾序", show)
    add("隐藏到托盘", lambda *_: form.Hide())
    menu.Items.Add(ToolStripSeparator())
    keep = add("关闭窗口时留在托盘", toggle_close)
    keep.Checked = preference.is_file()
    if getattr(sys, "frozen", False) and not os.environ.get("FINDEX_DATA_DIR"):
        add("登录 Windows 时启动", toggle_startup).Checked = startup_enabled()
    menu.Items.Add(ToolStripSeparator())
    add("退出拾序", quit_app)

    def closing(sender, args):
        if keep.Checked and not exiting and args.CloseReason == CloseReason.UserClosing:
            args.Cancel = True
            form.Hide()

    def dispose(*_):
        timer.Stop()
        timer.Dispose()
        tray.Visible = False
        tray.Dispose()
        menu.Dispose()

    timer = Timer()
    timer.Interval = 300
    timer.Tick += lambda *_: show() if instance.activated() else None
    form.FormClosing += closing
    form.FormClosed += dispose
    tray.DoubleClick += show
    tray.Visible = True
    timer.Start()
    return tray, timer
