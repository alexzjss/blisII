import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app import routes_voz
from backend.app.db import Base, get_db
from backend.app.main import create_app
from backend.app.models import AuditEvent, Company, User
from backend.app.routes_recursos import _map_audit_tipo
from backend.app.security import create_mcp_token, create_token, hash_password


@pytest.fixture
def voz_env(monkeypatch):
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    monkeypatch.delenv("ELEVENLABS_VOICE_ID", raising=False)
    monkeypatch.delenv("ELEVENLABS_TTS_MODEL", raising=False)
    monkeypatch.delenv("ELEVENLABS_STT_MODEL", raising=False)
    with routes_voz._request_times_lock:
        routes_voz._request_times.clear()

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    db = factory()
    company = Company(name="Empresa de teste", cnpj="TESTE-VOZ")
    db.add(company)
    db.flush()
    user = User(
        email="voz@example.test",
        name="Cliente de teste",
        role="cliente",
        company_id=company.id,
        password_hash=hash_password("senha"),
    )
    db.add(user)
    db.commit()
    token = create_token(user)
    mcp_token = create_mcp_token(user)
    user_id = user.id
    db.close()

    app = create_app(start_worker=False, initialize_db=False)

    def override_db():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as client:
        yield {
            "client": client,
            "factory": factory,
            "headers": {"Authorization": f"Bearer {token}"},
            "mcp_headers": {"Authorization": f"Bearer {mcp_token}"},
            "user_id": user_id,
        }

    app.dependency_overrides.clear()
    with routes_voz._request_times_lock:
        routes_voz._request_times.clear()
    engine.dispose()


class FakeResponse:
    def __init__(self, content=b"", payload=None, status_code=200):
        self.content = content
        self.payload = payload
        self.status_code = status_code
        self.is_success = 200 <= status_code < 300
        self.closed = False

    def iter_bytes(self):
        yield self.content[:2]
        yield self.content[2:]

    def close(self):
        self.closed = True

    def json(self):
        return self.payload


def _events(env):
    with env["factory"]() as db:
        return db.query(AuditEvent).filter_by(actor_id=env["user_id"]).all()


def test_status_and_tts_without_key_return_safe_unavailable(voz_env):
    client = voz_env["client"]
    headers = voz_env["headers"]

    status = client.get("/api/voz/status", headers=headers)
    assert status.status_code == 200
    assert status.json() == {
        "elevenlabs": False,
        "voz": routes_voz.DEFAULT_VOICE_ID,
    }

    response = client.post("/api/voz/tts", headers=headers, json={"texto": "Olá"})
    assert response.status_code == 503
    assert response.json() == {"detail": "Voz ElevenLabs indisponível"}
    event = _events(voz_env)[0]
    assert event.action == "voz_tts"
    assert event.data_json == {"caracteres": 3}


def test_tts_streams_audio_with_expected_upstream_request(voz_env, monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "test-server-key")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "voice-pt-br")
    monkeypatch.setenv("ELEVENLABS_TTS_MODEL", "eleven_flash_v2_5")
    captured = {}
    fake_response = FakeResponse(content=b"\x00\x01audio")

    class FakeClient:
        def __init__(self, timeout):
            captured["timeout"] = timeout

        def build_request(self, method, url, **kwargs):
            captured.update(method=method, url=url, **kwargs)
            return object()

        def send(self, request, stream):
            captured["stream"] = stream
            return fake_response

        def close(self):
            captured["client_closed"] = True

    monkeypatch.setattr(routes_voz.httpx, "Client", FakeClient)
    response = voz_env["client"].post(
        "/api/voz/tts", headers=voz_env["headers"], json={"texto": "Olá mundo"}
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/mpeg"
    assert response.content == b"\x00\x01audio"
    assert captured["timeout"] == 30.0
    assert captured["method"] == "POST"
    assert captured["url"] == (
        "https://api.elevenlabs.io/v1/text-to-speech/voice-pt-br"
    )
    assert captured["params"] == {"output_format": "mp3_44100_128"}
    assert captured["headers"]["xi-api-key"] == "test-server-key"
    assert captured["json"] == {"text": "Olá mundo", "model_id": "eleven_flash_v2_5"}
    assert captured["stream"] is True
    assert fake_response.closed and captured["client_closed"]
    event = _events(voz_env)[0]
    assert event.data_json == {"caracteres": len("Olá mundo")}
    assert "text" not in event.data_json and "texto" not in event.data_json


def test_stt_sends_portuguese_multipart_and_audits_only_size(voz_env, monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "test-server-key")
    captured = {}

    class FakeClient:
        def __init__(self, timeout):
            captured["timeout"] = timeout

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def post(self, url, **kwargs):
            captured.update(url=url, **kwargs)
            return FakeResponse(payload={"text": "Renovação por escrito."})

    monkeypatch.setattr(routes_voz.httpx, "Client", FakeClient)
    response = voz_env["client"].post(
        "/api/voz/stt",
        headers=voz_env["headers"],
        files={"audio": ("fala.webm", b"webm-bytes", "audio/webm;codecs=opus")},
    )

    assert response.status_code == 200
    assert response.json() == {"texto": "Renovação por escrito."}
    assert captured["timeout"] == 30.0
    assert captured["url"] == "https://api.elevenlabs.io/v1/speech-to-text"
    assert captured["headers"]["xi-api-key"] == "test-server-key"
    assert captured["data"] == {"model_id": "scribe_v1", "language_code": "pt"}
    upload = captured["files"]["file"]
    assert upload == ("audio.webm", b"webm-bytes", "audio/webm")
    event = _events(voz_env)[0]
    assert event.action == "voz_stt"
    assert event.data_json == {"bytes": len(b"webm-bytes")}
    assert "text" not in event.data_json and "audio" not in event.data_json
    assert _map_audit_tipo(event.entity, event.action) == "voz_stt"


def test_upstream_failure_hides_provider_response_and_audits_call(voz_env, monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "test-server-key")
    fake_response = FakeResponse(
        content=b"test-server-key",
        status_code=500,
    )

    class FakeClient:
        def __init__(self, timeout):
            pass

        def build_request(self, *_args, **_kwargs):
            return object()

        def send(self, *_args, **_kwargs):
            return fake_response

        def close(self):
            pass

    monkeypatch.setattr(routes_voz.httpx, "Client", FakeClient)
    response = voz_env["client"].post(
        "/api/voz/tts", headers=voz_env["headers"], json={"texto": "Olá"}
    )

    assert response.status_code == 503
    assert response.json() == {"detail": "Voz ElevenLabs indisponível"}
    assert "test-server-key" not in response.text
    assert fake_response.closed
    assert _events(voz_env)[0].data_json == {"caracteres": 3}


def test_audio_size_and_content_type_validation(voz_env):
    client = voz_env["client"]
    headers = voz_env["headers"]
    oversized = client.post(
        "/api/voz/stt",
        headers=headers,
        files={"audio": ("fala.wav", b"x" * (routes_voz.MAX_AUDIO_BYTES + 1), "audio/wav")},
    )
    assert oversized.status_code == 413

    unsupported = client.post(
        "/api/voz/stt",
        headers=headers,
        files={"audio": ("fala.txt", b"not audio", "text/plain")},
    )
    assert unsupported.status_code == 415


def test_text_limit_and_mcp_token_rejection(voz_env):
    client = voz_env["client"]
    too_long = client.post(
        "/api/voz/tts",
        headers=voz_env["headers"],
        json={"texto": "x" * (routes_voz.MAX_TEXT_CHARS + 1)},
    )
    assert too_long.status_code == 422

    mcp_response = client.get("/api/voz/status", headers=voz_env["mcp_headers"])
    assert mcp_response.status_code == 401


def test_rate_limit_is_per_user_and_endpoint(voz_env, monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "test-server-key")

    class FakeClient:
        def __init__(self, timeout):
            pass

        def build_request(self, *_args, **_kwargs):
            return object()

        def send(self, *_args, **_kwargs):
            return FakeResponse(content=b"audio")

        def close(self):
            pass

    monkeypatch.setattr(routes_voz.httpx, "Client", FakeClient)
    client = voz_env["client"]
    for _ in range(routes_voz.RATE_LIMIT):
        response = client.post(
            "/api/voz/tts", headers=voz_env["headers"], json={"texto": "Oi"}
        )
        assert response.status_code == 200
    limited = client.post(
        "/api/voz/tts", headers=voz_env["headers"], json={"texto": "Oi"}
    )
    assert limited.status_code == 429
