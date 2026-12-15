from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main

ORIGIN = "http://127.0.0.1:8765"


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    # A miniature SPA exercises the real static routes even before npm build.
    monkeypatch.setattr(main, "BASE_DIR", tmp_path / "backend")
    monkeypatch.setattr(main, "THUMB_DIR", tmp_path / "thumbs")
    dist = tmp_path / "frontend" / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("test index", encoding="utf-8")
    (dist / "assets" / "demo.css").write_text("body {}", encoding="utf-8")
    app = main.create_app(tmp_path / "test.db", enable_watcher=False)
    with TestClient(app, base_url=ORIGIN) as local:
        yield local


@pytest.mark.parametrize("path", ["/", "/assets/demo.css", "/api/health"])
def test_local_reads_without_origin(client: TestClient, path: str) -> None:
    response = client.get(path, headers={"Sec-Fetch-Site": "none"})
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers
    assert response.headers["cross-origin-resource-policy"] == "same-origin"
    assert response.headers["x-frame-options"] == "SAMEORIGIN"


@pytest.mark.parametrize(
    "headers",
    [
        {"Host": "external.invalid"},
        {"Host": "127.0.0.1:65536"},
        {"Origin": "null"},
        {"Origin": "https://external.invalid"},
        {"Origin": "http://127.0.0.1:5173"},
        {"Origin": "https://127.0.0.1:8765"},
        {"Sec-Fetch-Site": "same-site"},
        {"Sec-Fetch-Site": "cross-site", "Origin": ORIGIN},
        [("Origin", ORIGIN), ("Origin", ORIGIN)],
    ],
)
def test_reject_nonlocal_or_ambiguous_request(client: TestClient, headers) -> None:
    for method in ("GET", "OPTIONS"):
        response = client.request(method, "/api/health", headers=headers)
        assert response.status_code == 403
        assert "access-control-allow-origin" not in response.headers


def test_mutations_require_positive_same_origin_evidence(client: TestClient) -> None:
    for headers in ({}, {"Sec-Fetch-Site": "none"}, {"Origin": "http://localhost:8765"}):
        response = client.post("/api/tags", json={"name": "test"}, headers=headers)
        assert response.status_code == 403
    assert client.get("/api/tags").json() == []
    assert client.post(
        "/api/tags", json={"name": "test"}, headers={"Sec-Fetch-Site": "same-origin"}
    ).status_code == 200


@pytest.mark.parametrize("origin", [ORIGIN, "http://localhost:5173", "http://127.0.0.1:5173"])
def test_matching_browser_or_dev_proxy_origin(client: TestClient, origin: str) -> None:
    headers = {"Host": origin.removeprefix("http://"), "Origin": origin}
    response = client.post("/api/tags", json={"name": "local"}, headers=headers)
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_spa_fallback_is_only_the_fixed_index(client: TestClient, tmp_path: Path) -> None:
    dist = tmp_path / "frontend" / "dist"
    (dist / "demo.txt").write_text("not an asset", encoding="utf-8")
    assert client.get("/library/recent").text == "test index"
    assert client.get("/demo.txt").text == "test index"
    assert client.get("/assets/demo.css").text == "body {}"
    for path in ("/api", "/api/unknown", "/assets", "/assets/missing.css"):
        response = client.get(path)
        assert response.status_code == 404
        assert "text/html" not in response.headers["content-type"]
