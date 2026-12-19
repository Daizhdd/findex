from __future__ import annotations

import importlib.util
import socket
import sys
from pathlib import Path

import desktop


def test_bind_loopback_socket_falls_back_when_preferred_port_is_busy():
    occupied = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    occupied.bind(("127.0.0.1", 0))
    occupied.listen(1)
    busy_port = int(occupied.getsockname()[1])
    try:
        sock, port = desktop._bind_loopback_socket(preferred_port=busy_port)
        try:
            assert port != busy_port
            assert 1 <= port <= 65535
        finally:
            sock.close()
    finally:
        occupied.close()


def test_desktop_smoke_mode_serves_frontend_and_api(tmp_path: Path, monkeypatch):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html><body>Findex Desktop</body></html>", encoding="utf-8")
    data_dir = tmp_path / "portable_data"
    report = tmp_path / "smoke.txt"

    monkeypatch.setattr(desktop, "FRONTEND_DIST_DIR", dist)
    monkeypatch.setattr(desktop, "DATA_DIR", data_dir)
    monkeypatch.setattr("app.main.FRONTEND_DIST_DIR", dist)
    monkeypatch.setattr("app.main.IS_FROZEN", True)
    monkeypatch.setattr("app.db.DB_PATH", data_dir / "findex.db")
    monkeypatch.setattr("app.main.THUMB_DIR", data_dir / "thumbs")
    monkeypatch.setenv("FINDEX_PORT", "0")
    monkeypatch.setenv("FINDEX_SMOKE_REPORT", str(report))
    monkeypatch.setattr(sys, "argv", ["desktop.py", "--smoke-test"])

    rc = desktop.main()
    assert rc == 0
    assert (data_dir / "findex.db").is_file()
    content = report.read_text(encoding="utf-8")
    assert "html=200" in content
    assert "api=200" in content


def test_make_icon_renders_valid_rgba_image():
    script = Path(__file__).resolve().parents[2] / "packaging" / "make_icon.py"
    spec = importlib.util.spec_from_file_location("make_icon", script)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    img = mod.render_icon(128)
    assert img.size == (128, 128)
    assert img.mode == "RGBA"
