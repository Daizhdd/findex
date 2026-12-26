"""Desktop standalone launcher for 拾序 · Findex (Windows native WebView2 window)."""

from __future__ import annotations

import ctypes
import os
import socket
import sys
import threading
import time
import urllib.request
from pathlib import Path

import uvicorn

from app.config import DATA_DIR, FRONTEND_DIST_DIR


def _enable_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # Per-monitor DPI aware
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _show_error(title: str, message: str) -> None:
    if sys.platform == "win32":
        try:
            ctypes.windll.user32.MessageBoxW(0, message, title, 0x10)
            return
        except Exception:
            pass
    if sys.stderr:
        print(f"[{title}] {message}", file=sys.stderr)


def _bind_loopback_socket(preferred_port: int = 8765) -> tuple[socket.socket, int]:
    """Bind a loopback socket (prefer 8765, fall back to an ephemeral port) with no race."""
    for port in (preferred_port, 0):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if sys.platform == "win32" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            elif sys.platform != "win32":
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("127.0.0.1", port))
            sock.listen(128)
            return sock, int(sock.getsockname()[1])
        except OSError:
            sock.close()
    raise RuntimeError("无法在 127.0.0.1 上绑定可用端口")


def _wait_ready(base_url: str, timeout: float = 15.0) -> bool:
    deadline = time.monotonic() + timeout
    url = f"{base_url}/api/overview"
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.1)
    return False


def main() -> int:
    # Fast-path: run as standard stdio MCP server (`Findex.exe --mcp`) with zero GUI/stdout noise.
    if "--mcp" in sys.argv[1:]:
        mcp_argv = [arg for arg in sys.argv[1:] if arg != "--mcp"]
        from app.mcp_server import main as mcp_main

        return mcp_main(mcp_argv)

    _enable_dpi_awareness()
    instance = None
    if sys.platform == "win32" and "--smoke-test" not in sys.argv:
        from app.desktop_shell import DesktopInstance
        instance = DesktopInstance(DATA_DIR)
    try:
        if instance and not instance.primary:
            return 0
        return _run_desktop(instance)
    finally:
        if instance:
            instance.close()


def _run_desktop(instance) -> int:
    from app.main import create_app

    if not (FRONTEND_DIST_DIR / "index.html").is_file():
        _show_error(
            "拾序 · Findex 启动失败",
            f"未找到前端静态资源：{FRONTEND_DIST_DIR / 'index.html'}\n请重新运行打包脚本或先构建前端。",
        )
        return 1

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    smoke_mode = "--smoke-test" in sys.argv
    preferred_port = int(os.environ.get("FINDEX_PORT", "8765"))
    sock, port = _bind_loopback_socket(preferred_port)
    base_url = f"http://127.0.0.1:{port}"

    app = create_app(enable_watcher=not smoke_mode, runtime_url=None if smoke_mode else base_url)
    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        log_config=None,
        access_log=False,
        proxy_headers=False,
    )
    server = uvicorn.Server(config)
    server.install_signal_handlers = lambda: None  # type: ignore[method-assign]

    server_error: list[BaseException] = []

    def _run_server() -> None:
        try:
            server.run(sockets=[sock])
        except BaseException as exc:  # pragma: no cover - defensive GUI error path
            server_error.append(exc)
        finally:
            try:
                sock.close()
            except OSError:
                pass

    thread = threading.Thread(target=_run_server, name="findex-uvicorn", daemon=True)
    thread.start()

    try:
        if not _wait_ready(base_url, timeout=15.0):
            detail = f"\n{server_error[0]}" if server_error else ""
            _show_error("拾序 · Findex 启动失败", f"本地索引服务未能在预期时间内就绪。{detail}")
            return 1

        if smoke_mode:
            report_path = os.environ.get("FINDEX_SMOKE_REPORT")
            with urllib.request.urlopen(f"{base_url}/", timeout=5.0) as html_resp:
                html_status = html_resp.status
            with urllib.request.urlopen(f"{base_url}/api/overview", timeout=5.0) as api_resp:
                api_status = api_resp.status
            summary = f"OK url={base_url} html={html_status} api={api_status} data={DATA_DIR}"
            if report_path:
                Path(report_path).write_text(summary, encoding="utf-8")
            elif sys.stdout:
                print(summary)
            return 0

        import webview

        webview.settings["ALLOW_DOWNLOADS"] = True
        webview_storage = DATA_DIR / "webview"
        webview_storage.mkdir(parents=True, exist_ok=True)

        window = webview.create_window(
            title="拾序 · Findex",
            url=base_url,
            width=1360,
            height=860,
            min_size=(960, 620),
            text_select=True,
            hidden=bool(instance and "--background" in sys.argv),
        )
        if instance:
            from app.desktop_shell import attach_tray

            def setup_tray():
                try:
                    window._findex_tray = attach_tray(window, instance, DATA_DIR)
                except Exception as exc:
                    window.hidden = False
                    _show_error("拾序 · 托盘不可用", f"本次关闭窗口将退出应用。\n{exc}")

            window.events.before_show += setup_tray
        webview.start(
            gui="edgechromium",
            private_mode=False,
            storage_path=str(webview_storage),
        )
        return 0
    except Exception as exc:
        _show_error("拾序 · Findex 运行异常", f"启动桌面窗口时发生错误：\n{exc}")
        return 1
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)


if __name__ == "__main__":
    raise SystemExit(main())
