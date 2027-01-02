"""Phase 7 local agent test suite: security, adapters, runner, config, and WS client."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any, Self

import httpx
import pytest
from websockets.exceptions import ConnectionClosedError
from websockets.frames import Close

from local_agent import main as agent_main
from local_agent.communication.ws_client import AgentWebSocketClient
from local_agent.config_management import (
    ClaudeDesktopConfigAdapter,
    ConfigManager,
    CredentialStore,
    CursorConfigAdapter,
    VSCodeConfigAdapter,
    build_server_entry,
)
from local_agent.config_management.client_adapters import _is_valid_http_url
from local_agent.core.config import Settings
from local_agent.core.redaction import REDACTED, redact_payload, redact_secrets
from local_agent.setup_execution import (
    CommandResult,
    DockerAdapter,
    InstallationValidationError,
    InstallResult,
    JobExecutor,
    NpmAdapter,
    PrerequisiteCheck,
    PypiAdapter,
    RemoteAdapter,
    get_adapter,
)

LOCAL_AGENT_SRC = Path(__file__).resolve().parents[1] / "src"


def _make_settings(**overrides: Any) -> Settings:
    defaults: dict[str, Any] = {
        "agent_token": "local-test-secret-token-123456",
        "backend_api_url": "http://127.0.0.1:8000/api/v1",
        "backend_ws_url": "",
        "agent_id": "test-agent-1",
        "agent_name": "Test Agent",
        "heartbeat_interval_seconds": 60.0,
        "reconnect_base_delay_seconds": 0.1,
        "reconnect_max_delay_seconds": 0.5,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def _approved_job_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "job_id": "job-101",
        "project_id": "proj-1",
        "setup_plan_id": "plan-1",
        "server_id": "srv-1",
        "approval_status": "approved",
        "approved_at": "2026-12-31T00:00:00Z",
        "plan_data": {
            "installation_method": "npm",
            "installation_target": "@modelcontextprotocol/server-filesystem",
            "package_name": "@modelcontextprotocol/server-filesystem",
            "server_identifier": "filesystem",
        },
        "user_config": {},
        "target_client": "vscode",
        "overwrite_approved": False,
    }
    payload.update(overrides)
    return payload


class _FakeWS:
    """Async context-manager WebSocket fake for AgentWebSocketClient tests."""

    def __init__(
        self,
        incoming: list[str] | None = None,
        *,
        on_send: Any = None,
        close_after: bool = True,
    ) -> None:
        self._queue: asyncio.Queue[str | None] = asyncio.Queue()
        for msg in incoming or []:
            self._queue.put_nowait(msg)
        if close_after:
            self._queue.put_nowait(None)
        self.sent: list[dict[str, Any]] = []
        self.closed = False
        self._on_send = on_send

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_exc: object) -> bool:
        self.closed = True
        return False

    async def send(self, data: str) -> None:
        parsed = json.loads(data)
        self.sent.append(parsed)
        if self._on_send is not None:
            self._on_send(parsed, self)

    async def close(self) -> None:
        self.closed = True
        self._queue.put_nowait(None)

    def __aiter__(self) -> _FakeWS:
        return self

    async def __anext__(self) -> str:
        item = await self._queue.get()
        if item is None:
            raise StopAsyncIteration
        return item


class _FakeKeyringModule:
    """In-memory mock matching the keyring package API."""

    def __init__(self, backend: Any | None = None) -> None:
        self._store: dict[tuple[str, str], str] = {}
        self._backend = backend if backend is not None else _UsableBackend()

    def get_keyring(self) -> Any:
        return self._backend

    def set_password(self, service: str, username: str, password: str) -> None:
        self._store[(service, username)] = password

    def get_password(self, service: str, username: str) -> str | None:
        return self._store.get((service, username))

    def delete_password(self, service: str, username: str) -> None:
        if (service, username) not in self._store:

            class PasswordDeleteError(Exception):
                pass

            raise PasswordDeleteError("missing")
        del self._store[(service, username)]


class _UsableBackend:
    priority = 10


# ---------------------------------------------------------------------------
# Static security checks
# ---------------------------------------------------------------------------


def test_no_shell_true_or_inbound_servers_in_local_agent_src() -> None:
    py_files = sorted(LOCAL_AGENT_SRC.rglob("*.py"))
    assert py_files, "Expected local_agent source files to exist"

    forbidden_tokens = ("shell=True", "shell = True", "HTTPServer", "TCPServer", "uvicorn", "Flask")
    for path in py_files:
        text = path.read_text(encoding="utf-8")
        for token in forbidden_tokens:
            assert token not in text, f"Forbidden token {token!r} found in {path}"


# ---------------------------------------------------------------------------
# Startup, config, and redaction tests
# ---------------------------------------------------------------------------


def test_main_exits_cleanly_when_token_unset_without_printing_secret(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    unset_settings = _make_settings(agent_token="")
    monkeypatch.setattr(agent_main, "settings", unset_settings)

    with pytest.raises(SystemExit) as exc_info:
        agent_main.main()
    assert exc_info.value.code == 1
    assert "LOCAL_AGENT_TOKEN" in caplog.text


def test_settings_ws_url_derivation_and_secret_masking() -> None:
    s_http = _make_settings(backend_api_url="http://127.0.0.1:8000/api/v1")
    assert s_http.ws_endpoint_url == "ws://127.0.0.1:8000/api/v1/agents/ws"

    s_https = _make_settings(backend_api_url="https://api.example.com/api/v1/")
    assert s_https.ws_endpoint_url == "wss://api.example.com/api/v1/agents/ws"

    s_override = _make_settings(backend_ws_url="wss://custom.example.com/ws")
    assert s_override.ws_endpoint_url == "wss://custom.example.com/ws"

    assert s_http.agent_token not in repr(s_http)
    assert s_http.agent_token not in str(s_http)
    assert "<configured>" in repr(s_http)

    s_empty = _make_settings(agent_token="")
    assert "<unset>" in repr(s_empty)


def test_redaction_masks_known_patterns_and_extras() -> None:
    text = (
        "postgres://admin:SuperPass99@host:5432/db "
        "Bearer myBearer123 sk-1234567890abcdef "
        "GITHUB_TOKEN=ghp_abc123def456ghi789"
    )
    cleaned = redact_secrets(text, extra_secrets=["myCustomSecret"])
    for raw in ("SuperPass99", "myBearer123", "sk-1234567890abcdef", "ghp_abc123def456ghi789"):
        assert raw not in cleaned

    payload = redact_payload(
        {"api_key": "raw-key", "max_tokens": 256, "msg": "myCustomSecret"},
        extra_secrets=["myCustomSecret"],
    )
    assert payload["api_key"] == REDACTED
    assert payload["max_tokens"] == 256
    assert payload["msg"] == REDACTED


def test_redaction_extended_patterns_and_payload_keys() -> None:
    mysql_url = "mysql://root:MysqlPass99@db.example.com:3306/app"
    redis_url = "redis://:RedisPass88@cache.example.com:6379/0"
    mongo_url = "mongodb+srv://appuser:MongoPass77@cluster.example.net/db"
    amqp_url = "amqp://mqadmin:AmqpPass66@broker.example.com:5672/"
    https_cred_url = "https://alice:HttpsPass55@api.example.com/mcp"
    env_secret = "APP_SECRET=SuperSecretAssign44"
    env_secret_colon = 'client_secret: "ColonSecret33"'
    env_passwd = "DB_PASSWD=PasswdAssign22"
    env_cred = "API_CREDENTIAL='CredAssign11'"
    google_key = "AIzaSyD1234567890abcdefghijklmnopqrs"
    ghs_tok = "ghs_1234567890abcdefghij"
    ghu_tok = "ghu_0987654321jihgfedcba"
    ghr_tok = "ghr_1122334455aabbccddee"
    gho_tok = "gho_5544332211eeddccbbaa"
    gh_pat = "github_pat_11AABBCC001122334455"
    slack_tok = "xoxa-1234567890-abcdef"
    aws_key = "AKIAIOSFODNN7EXAMPLE"
    jwt_tok = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NSJ9.signaturePartHere"
    groq_key = "gsk_1234567890abcdefghij"
    anthropic_key = "sk-ant-api03-1234567890abcdef"

    cleaned = redact_secrets(
        f"{mysql_url} {redis_url} {mongo_url} {amqp_url} {https_cred_url} "
        f"{env_secret} {env_secret_colon} {env_passwd} {env_cred} {google_key} "
        f"{ghs_tok} {ghu_tok} {ghr_tok} {gho_tok} {gh_pat} {slack_tok} "
        f"{aws_key} {jwt_tok} {groq_key} {anthropic_key}"
    )
    for leaked in (
        "MysqlPass99",
        "RedisPass88",
        "MongoPass77",
        "AmqpPass66",
        "HttpsPass55",
        "SuperSecretAssign44",
        "ColonSecret33",
        "PasswdAssign22",
        "CredAssign11",
        google_key,
        ghs_tok,
        ghu_tok,
        ghr_tok,
        gho_tok,
        gh_pat,
        slack_tok,
        aws_key,
        jwt_tok,
        groq_key,
        anthropic_key,
    ):
        assert leaked not in cleaned, f"Secret leaked after redact_secrets: {leaked}"

    # Idempotency and non-secret counter preservation
    assert redact_secrets(cleaned) == cleaned
    assert "]]" not in redact_secrets("MY_TOKEN=[REDACTED] Bearer [REDACTED]")
    assert "max_tokens=256" in redact_secrets("max_tokens=256 prompt_tokens=12 total_tokens=268")

    payload = redact_payload(
        {
            "api_key": "k1",
            "apikey": "k2",
            "token": "k3",
            "secret": "k4",
            "password": "k5",
            "passwd": "k6",
            "db_passwd": "k6b",
            "pwd": "k7",
            "authorization": "Bearer abc",
            "cookie": "sid=xyz",
            "credential": "cred123",
            "private_key": "PEM",
            "dsn": "postgres://u:p@h/d",
            "database_url": "mysql://u:p@h/d",
            "connection_string": "redis://:p@h",
            "auth_header": "Basic abc",
            "bearer": "xyz",
            "max_tokens": 512,
            "prompt_tokens": 64,
            "completion_tokens": 128,
            "total_tokens": 192,
            "nested": {"note": f"{google_key} {https_cred_url}"},
        }
    )
    for secret_key in (
        "api_key",
        "apikey",
        "token",
        "secret",
        "password",
        "passwd",
        "db_passwd",
        "pwd",
        "authorization",
        "cookie",
        "credential",
        "private_key",
        "dsn",
        "database_url",
        "connection_string",
        "auth_header",
        "bearer",
    ):
        assert payload[secret_key] == REDACTED, f"Key not redacted: {secret_key}"

    assert payload["max_tokens"] == 512
    assert payload["prompt_tokens"] == 64
    assert payload["completion_tokens"] == 128
    assert payload["total_tokens"] == 192
    assert google_key not in payload["nested"]["note"]
    assert "HttpsPass55" not in payload["nested"]["note"]


def test_client_adapters_ssrf_and_url_validation() -> None:
    # Valid public URLs must be allowed
    for good_url in (
        "https://mcp.figma.com/mcp",
        "https://mcp.example.com/sse",
        "http://api.example.org:8080/mcp",
        "https://1.1.1.1/mcp",
    ):
        assert _is_valid_http_url(good_url) is True, f"Expected valid URL: {good_url}"

    entry = build_server_entry(
        {"installation_method": "remote", "installation_target": "https://mcp.figma.com/mcp"},
        {},
        {},
        [],
        client_id="vscode",
    )
    assert entry == {"type": "http", "url": "https://mcp.figma.com/mcp"}

    # Unsafe/SSRF/invalid URLs must be rejected by both _is_valid_http_url and build_server_entry
    blocked_urls = (
        "http://127.0.0.1:8000/mcp",
        "http://127.0.0.2/mcp",
        "http://[::1]:8000/mcp",
        "http://[::ffff:127.0.0.1]/mcp",
        "http://0.0.0.0/mcp",
        "http://[::]/mcp",
        "http://10.0.0.1/mcp",
        "http://172.16.0.5/mcp",
        "http://192.168.1.10/mcp",
        "http://169.254.169.254/latest/meta-data/",
        "http://[fe80::1]/mcp",
        "http://[fd00:ec2::254]/latest/meta-data/",
        "http://[fc00::1]/mcp",
        "http://224.0.0.1/mcp",
        "http://localhost/mcp",
        "http://LOCALHOST:3000/mcp",
        "http://service.localhost/mcp",
        "http://printer.local/mcp",
        "http://api.internal/mcp",
        "https://metadata.google.internal/computeMetadata/v1/",
        "https://metadata.goog/",
        "http://intranet/mcp",
        "http://redis:6379/",
        "http://0177.0.0.1/mcp",
        "http://2130706433/mcp",
        "javascript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "file:///etc/passwd",
        "ftp://mcp.example.com/file",
        "https://user:pass@mcp.example.com/mcp",
        "https://token@mcp.example.com/mcp",
        "https://mcp.example.com/mcp with spaces",
        "https://mcp.example.com/\nnewline",
        "https://mcp.example.com/" + "a" * 500,
    )
    for bad_url in blocked_urls:
        assert _is_valid_http_url(bad_url) is False, f"Expected blocked URL: {bad_url}"
        with pytest.raises(ValueError, match="public http:// or https://"):
            build_server_entry(
                {"installation_method": "remote", "installation_target": bad_url},
                {},
                {},
                [],
                client_id="vscode",
            )


# ---------------------------------------------------------------------------
# WebSocket client tests
# ---------------------------------------------------------------------------


def test_ws_client_auth_header_register_heartbeat_and_redacted_job_execution() -> None:
    async def _run() -> None:
        cfg = _make_settings(heartbeat_interval_seconds=1.0)
        captured_calls: list[tuple[str, dict[str, str]]] = []
        ws_holder: list[_FakeWS] = []

        async def fake_handler(
            _payload: dict[str, Any],
            report_update: Any,
            _is_cancelled: Any,
        ) -> dict[str, Any]:
            await report_update(
                status="installing",
                message="Installing with sk-secretLeakyToken123456789",
            )
            return {
                "status": "completed",
                "message": f"Done (leaked {cfg.agent_token})",
                "result": {"token": "raw-token-value"},
            }

        def connect_fn(url: str, *, additional_headers: dict[str, str]) -> _FakeWS:
            captured_calls.append((url, additional_headers))

            def on_send(msg: dict[str, Any], ws: _FakeWS) -> None:
                if msg["type"] == "heartbeat":
                    client.request_stop()
                    ws._queue.put_nowait(None)

            fake_ws = _FakeWS(
                incoming=[
                    json.dumps({"type": "registered", "agent_id": cfg.agent_id}),
                    json.dumps(
                        {
                            "type": "execute_job",
                            "job_id": "job-unapproved",
                            "approval_status": "draft",
                        }
                    ),
                    json.dumps(
                        {
                            "type": "execute_job",
                            "job_id": "job-ok",
                            "approval_status": "approved",
                        }
                    ),
                ],
                on_send=on_send,
                close_after=False,
            )
            ws_holder.append(fake_ws)
            return fake_ws

        client = AgentWebSocketClient(
            settings=cfg,
            job_handler=fake_handler,
            capabilities_provider=lambda: {"runtimes": {"python": True}},
            connect_fn=connect_fn,
        )
        await client.run()

        assert captured_calls[0][0] == "ws://127.0.0.1:8000/api/v1/agents/ws"
        assert captured_calls[0][1] == {"X-Agent-Token": cfg.agent_token}

        sent = ws_holder[0].sent
        assert sent[0]["type"] == "register"
        assert sent[0]["agent_id"] == cfg.agent_id

        # Unapproved job refused immediately
        refused = [m for m in sent if m.get("job_id") == "job-unapproved"]
        assert refused and refused[0]["status"] == "failed"
        assert "not 'approved'" in refused[0]["message"]

        # Approved job ran and outbound secrets were redacted
        ok_msgs = [m for m in sent if m.get("job_id") == "job-ok"]
        serialized = json.dumps(ok_msgs)
        assert "sk-secretLeakyToken123456789" not in serialized
        assert cfg.agent_token not in serialized
        assert "raw-token-value" not in serialized
        assert any(m.get("status") == "completed" for m in ok_msgs)
        assert any(m.get("type") == "heartbeat" for m in sent)

    asyncio.run(_run())


def test_ws_client_reconnect_backoff_and_cancel_job() -> None:
    async def _run() -> None:
        cfg = _make_settings(
            reconnect_base_delay_seconds=0.05,
            reconnect_max_delay_seconds=0.2,
            heartbeat_interval_seconds=60.0,
        )
        attempts = 0
        cancelled_seen = False
        ws_ref: list[_FakeWS] = []

        async def blocking_handler(
            _payload: dict[str, Any],
            report_update: Any,
            is_cancelled: Any,
        ) -> dict[str, Any]:
            nonlocal cancelled_seen
            await report_update(status="installing", message="Started blocking work")
            try:
                await asyncio.sleep(5.0)
            except asyncio.CancelledError:
                cancelled_seen = bool(is_cancelled())
                raise
            return {"status": "completed"}

        def connect_fn(_url: str, *, additional_headers: dict[str, str]) -> Any:
            nonlocal attempts
            _ = additional_headers
            attempts += 1
            if attempts == 1:
                raise ConnectionClosedError(Close(1006, "transient"), None)

            def on_send(msg: dict[str, Any], ws: _FakeWS) -> None:
                if msg.get("status") == "installing":
                    ws._queue.put_nowait(
                        json.dumps({"type": "cancel_job", "job_id": "job-cancel"})
                    )
                elif msg["type"] == "job_cancel_ack":
                    client.request_stop()
                    ws._queue.put_nowait(None)

            ws = _FakeWS(
                incoming=[
                    json.dumps(
                        {
                            "type": "execute_job",
                            "job_id": "job-cancel",
                            "approval_status": "approved",
                        }
                    ),
                ],
                on_send=on_send,
                close_after=False,
            )
            ws_ref.append(ws)
            return ws

        client = AgentWebSocketClient(
            settings=cfg,
            job_handler=blocking_handler,
            connect_fn=connect_fn,
        )
        await client.run()

        assert attempts == 2
        assert cancelled_seen is True
        assert any(
            m["type"] == "job_cancel_ack" and m["job_id"] == "job-cancel" for m in ws_ref[0].sent
        )

    asyncio.run(_run())


# ---------------------------------------------------------------------------
# Installation adapter tests (100% mocked, zero real installs)
# ---------------------------------------------------------------------------


def test_npm_adapter_validation_install_verify_and_rollback(tmp_path: Path) -> None:
    recorded_cmds: list[list[str]] = []

    def fake_runner(args: list[str], *, cwd: Path | None = None, timeout: float = 120.0) -> CommandResult:
        _ = (cwd, timeout)
        recorded_cmds.append(args)
        if args[1] == "--version":
            return CommandResult(0, "v20.11.0\n", "")
        if "install" in args:
            prefix = Path(args[args.index("--prefix") + 1])
            pkg_dir = prefix / "node_modules" / "@modelcontextprotocol" / "server-filesystem"
            pkg_dir.mkdir(parents=True, exist_ok=True)
            (pkg_dir / "package.json").write_text('{"version": "1.0.5"}', encoding="utf-8")
            return CommandResult(0, "added 1 package\n", "")
        return CommandResult(1, "", "unexpected")

    adapter = NpmAdapter(
        allowed_scopes={"@modelcontextprotocol"},
        command_runner=fake_runner,
        which_fn=lambda tool: f"/usr/bin/{tool}",
    )

    assert adapter.check_prerequisites().ok is True
    res = adapter.install("@modelcontextprotocol/server-filesystem", install_dir=tmp_path)
    assert res.success is True
    assert res.installed_version == "1.0.5"
    install_cmd = recorded_cmds[-1]
    assert "--ignore-scripts" in install_cmd
    assert isinstance(install_cmd, list)

    ok, msg = adapter.verify("@modelcontextprotocol/server-filesystem", install_dir=tmp_path)
    assert ok is True
    assert "1.0.5" in msg

    rb_msg = adapter.rollback("@modelcontextprotocol/server-filesystem", install_dir=tmp_path)
    assert "Removed" in rb_msg
    assert not Path(res.install_path or "").exists()

    # Reject disallowed scopes, flags, traversal, and shell injection
    for bad in (
        "@evil/pkg",
        "unscoped-pkg",
        "--flag",
        "pkg; rm -rf /",
        "pkg && echo pwned",
        "../escape",
    ):
        with pytest.raises(InstallationValidationError):
            adapter.validate_target(bad)


def test_pypi_adapter_validation_install_verify_and_rollback(tmp_path: Path) -> None:
    recorded_cmds: list[list[str]] = []

    def fake_runner(args: list[str], *, cwd: Path | None = None, timeout: float = 120.0) -> CommandResult:
        _ = (cwd, timeout)
        recorded_cmds.append(args)
        if args[0].endswith("uv") and args[1] == "venv":
            venv_dir = Path(args[2])
            py_bin = venv_dir / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
            py_bin.parent.mkdir(parents=True, exist_ok=True)
            py_bin.write_text("", encoding="utf-8")
            return CommandResult(0, "created venv\n", "")
        if "importlib.metadata" in " ".join(args):
            return CommandResult(0, "2.3.4\n", "")
        return CommandResult(0, "ok\n", "")

    adapter = PypiAdapter(
        command_runner=fake_runner,
        which_fn=lambda tool: f"/usr/bin/{tool}" if tool == "uv" else None,
    )

    res = adapter.install("mcp-server-sqlite==2.3.4", install_dir=tmp_path)
    assert res.success is True
    assert res.installed_version == "2.3.4"
    assert any("venv" in cmd for cmd in recorded_cmds)
    assert any("--python" in cmd for cmd in recorded_cmds)

    ok, _ = adapter.verify("mcp-server-sqlite==2.3.4", install_dir=tmp_path)
    assert ok is True
    assert "Removed" in adapter.rollback("mcp-server-sqlite==2.3.4", install_dir=tmp_path)

    for bad in (
        "git+https://github.com/evil/repo.git",
        "https://evil.com/pkg.whl",
        "pkg @ https://evil.com/x.whl",
        "pkg; id",
        "-r requirements.txt",
        "../pkg",
    ):
        with pytest.raises(InstallationValidationError):
            adapter.validate_target(bad)


def test_docker_adapter_validation_pull_verify_and_noop_rollback(tmp_path: Path) -> None:
    recorded_cmds: list[list[str]] = []

    def fake_runner(args: list[str], *, cwd: Path | None = None, timeout: float = 120.0) -> CommandResult:
        _ = (cwd, timeout)
        recorded_cmds.append(args)
        if args[1] == "pull":
            return CommandResult(0, "Pulled\n", "")
        if args[1] == "image" and args[2] == "inspect":
            return CommandResult(0, "sha256:abcdef0123456789\n", "")
        return CommandResult(0, "Docker version 27.0\n", "")

    adapter = DockerAdapter(
        command_runner=fake_runner,
        which_fn=lambda _tool: "/usr/bin/docker",
    )
    image = "ghcr.io/github/github-mcp-server:1.0.0"
    res = adapter.install(image, install_dir=tmp_path)
    assert res.success is True
    assert res.installed_version == "1.0.0"
    assert recorded_cmds[0][:2] == ["/usr/bin/docker", "pull"]

    ok, _ = adapter.verify(image, install_dir=tmp_path)
    assert ok is True
    rb_msg = adapter.rollback(image, install_dir=tmp_path)
    assert "Skipped deleting Docker image" in rb_msg

    for bad in (
        "evil.registry.example/app:latest",
        "ghcr.io/org/app:latest; sh",
        "--privileged",
        "ghcr.io/org/../evil:1",
    ):
        with pytest.raises(InstallationValidationError):
            adapter.validate_target(bad)


def test_remote_adapter_reachability_no_redirect_and_ssrf_blocks(tmp_path: Path) -> None:
    def make_factory(status_code: int) -> Any:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(status_code, request=request)

        transport = httpx.MockTransport(handler)
        return lambda timeout: httpx.Client(
            transport=transport,
            timeout=timeout,
            follow_redirects=False,
        )

    for ok_status in (200, 405):
        res = RemoteAdapter(client_factory=make_factory(ok_status)).install(
            "https://mcp.example.com/sse", install_dir=tmp_path
        )
        assert res.success is True
        assert res.requires_user_action is False

    res_401 = RemoteAdapter(client_factory=make_factory(401)).install(
        "https://mcp.example.com/sse", install_dir=tmp_path
    )
    assert res_401.success is True
    assert res_401.requires_user_action is True

    res_302 = RemoteAdapter(client_factory=make_factory(302)).install(
        "https://mcp.example.com/sse", install_dir=tmp_path
    )
    assert res_302.success is False
    assert "redirect" in (res_302.error or "").lower()

    adapter = RemoteAdapter()
    for bad in (
        "http://169.254.169.254/latest/meta-data/",
        "http://127.0.0.1:8000/secret",
        "http://localhost/admin",
        "https://metadata.google.internal/",
        "javascript:alert(1)",
        "file:///etc/passwd",
        "https://user:pass@mcp.example.com/",
    ):
        with pytest.raises(InstallationValidationError):
            adapter.validate_target(bad)


def test_adapter_registry_rejects_unknown_and_disabled() -> None:
    with pytest.raises(InstallationValidationError):
        get_adapter("unknown")
    with pytest.raises(InstallationValidationError):
        get_adapter("npm", allow_npm=False)
    with pytest.raises(InstallationValidationError):
        get_adapter("pypi", allow_pypi=False)
    with pytest.raises(InstallationValidationError):
        get_adapter("docker", allow_docker=False)
    assert isinstance(get_adapter("npm"), NpmAdapter)


# ---------------------------------------------------------------------------
# JobExecutor lifecycle tests
# ---------------------------------------------------------------------------


class _StubAdapter:
    method = "npm"

    def __init__(
        self,
        *,
        install_ok: bool = True,
        verify_ok: bool = True,
        cancel_during_install: bool = False,
    ) -> None:
        self.install_ok = install_ok
        self.verify_ok = verify_ok
        self.cancel_during_install = cancel_during_install
        self.rolled_back = False

    def check_prerequisites(self) -> PrerequisiteCheck:
        return PrerequisiteCheck(True, "node", "npm", "v20", "ok")

    def validate_target(self, target: str) -> str:
        if ";" in target:
            raise InstallationValidationError("bad target")
        return target

    def install(
        self,
        target: str,
        *,
        install_dir: Path,
        timeout: float = 120.0,
        cancel_check: Any = None,
    ) -> InstallResult:
        _ = (install_dir, timeout, cancel_check)
        if self.cancel_during_install:
            return InstallResult(False, "npm", target, None, None, "cancelled", error="cancelled")
        return InstallResult(
            success=self.install_ok,
            installation_method="npm",
            target=target,
            installed_version="1.0.0" if self.install_ok else None,
            install_path=str(install_dir),
            message="ok" if self.install_ok else "install boom",
            error=None if self.install_ok else "boom",
        )

    def verify(self, target: str, *, install_dir: Path, timeout: float = 30.0) -> tuple[bool, str]:
        _ = (target, install_dir, timeout)
        return (self.verify_ok, "verified" if self.verify_ok else "verify failed")

    def rollback(self, target: str, *, install_dir: Path) -> str:
        _ = (target, install_dir)
        self.rolled_back = True
        return "rolled back"


def test_job_executor_unapproved_happy_path_rollback_cancel_and_missing_secret(
    tmp_path: Path,
) -> None:
    async def _run() -> None:
        # 1. Unapproved payload rejected
        events: list[dict[str, Any]] = []
        executor = JobExecutor(tmp_path, adapter_factory=lambda _m: _StubAdapter())  # type: ignore[arg-type,return-value]
        res_unapproved = await executor.execute(
            _approved_job_payload(approval_status="draft"),
            report_update=events.append,
        )
        assert res_unapproved["status"] == "failed"
        assert "approval" in res_unapproved["message"].lower()

        # 2. Happy path emits full stage progression
        events.clear()
        res_ok = await executor.execute(_approved_job_payload(), report_update=events.append)
        assert res_ok["status"] == "completed"
        assert res_ok["progress"] == 100
        assert [e["stage"] for e in events] == [
            "validating",
            "installing",
            "configuring",
            "verifying",
            "completed",
        ]

        # 3. Failure triggers rollback
        failing_adapter = _StubAdapter(install_ok=False)
        fail_exec = JobExecutor(tmp_path, adapter_factory=lambda _m: failing_adapter)  # type: ignore[arg-type,return-value]
        res_fail = await fail_exec.execute(_approved_job_payload())
        assert res_fail["status"] == "failed"
        assert failing_adapter.rolled_back is True
        assert res_fail["rollback_message"] == "rolled back"

        # 4. Cancellation triggers rollback and stops cleanly
        cancel_adapter = _StubAdapter(cancel_during_install=True)
        cancel_exec = JobExecutor(tmp_path, adapter_factory=lambda _m: cancel_adapter)  # type: ignore[arg-type,return-value]
        res_cancel = await cancel_exec.execute(_approved_job_payload(), is_cancelled=lambda: False)
        assert res_cancel["status"] == "cancelled"
        assert cancel_adapter.rolled_back is True

        # 5. Missing required secret returns requires_user_action without leaking values
        payload_with_secret = _approved_job_payload(
            plan_data={
                "installation_method": "npm",
                "installation_target": "@modelcontextprotocol/server-filesystem",
                "required_env_vars": [{"name": "API_TOKEN", "required": True}],
            },
            user_config={"env": {"OTHER": "value"}},
        )
        res_secret = await executor.execute(payload_with_secret)
        assert res_secret["status"] == "requires_user_action"
        assert res_secret["requires_user_action"] is True
        assert any("API_TOKEN" in r for r in res_secret["user_action_reasons"])

    asyncio.run(_run())


# ---------------------------------------------------------------------------
# CredentialStore & ConfigManager tests
# ---------------------------------------------------------------------------


def test_credential_store_fallback_and_mock_crud(monkeypatch: pytest.MonkeyPatch) -> None:
    # Unavailable fallback when keyring import fails
    monkeypatch.setitem(sys.modules, "keyring", None)
    store_unavail = CredentialStore()
    assert store_unavail.is_available() is False
    assert store_unavail.backend_name() == "unavailable"

    # Mock usable keyring CRUD
    fake_kr = _FakeKeyringModule()
    monkeypatch.setitem(sys.modules, "keyring", fake_kr)
    store = CredentialStore()
    assert store.is_available() is True

    store.set_secret("github", "GITHUB_TOKEN", "ghp_superSecret123")
    assert store.get_secret("github", "GITHUB_TOKEN") == "ghp_superSecret123"
    statuses = store.check_required_env_vars("github", [{"name": "GITHUB_TOKEN", "required": True}])
    assert statuses[0].present is True
    assert "ghp_superSecret123" not in repr(statuses[0])
    assert store.delete_secret("github", "GITHUB_TOKEN") is True
    assert store.get_secret("github", "GITHUB_TOKEN") is None
    assert store.delete_secret("github", "GITHUB_TOKEN") is False


def test_config_manager_all_clients_backup_overwrite_corrupt_and_rollback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "keyring", None)
    cred_store = CredentialStore()
    backup_dir = tmp_path / "backups"
    manager = ConfigManager(backup_dir=backup_dir, credential_store=cred_store)

    plan_data = {
        "installation_method": "npm",
        "server_identifier": "github",
        "package_name": "@modelcontextprotocol/server-github",
        "required_env_vars": [{"name": "GITHUB_TOKEN", "required": True, "is_secret": True}],
    }
    install_result = {"entrypoint": "/safe/path/index.js"}
    secret_val = "ghp_DO_NOT_WRITE_PLAINTEXT_12345"
    user_config = {"env": {"GITHUB_TOKEN": secret_val, "LOG_LEVEL": "info"}}

    # Test all 3 client adapters write secret-free configs
    for client_id, expected_top_key, expected_placeholder in (
        ("claude_desktop", "mcpServers", "<GITHUB_TOKEN>"),
        ("cursor", "mcpServers", "<GITHUB_TOKEN>"),
        ("vscode", "servers", "${env:GITHUB_TOKEN}"),
    ):
        cfg_path = tmp_path / f"{client_id}.json"
        res = manager.apply_configuration(
            plan_data,
            install_result,
            user_config,
            target_client=client_id,
            config_path_override=cfg_path,
            overwrite_approved=False,
        )
        assert res.success is True
        raw_text = cfg_path.read_text(encoding="utf-8")
        assert secret_val not in raw_text
        parsed = json.loads(raw_text)
        assert expected_top_key in parsed
        assert parsed[expected_top_key]["github"]["env"]["GITHUB_TOKEN"] == expected_placeholder

    # Sanity-check default adapter classes
    assert ClaudeDesktopConfigAdapter().top_level_key == "mcpServers"
    assert CursorConfigAdapter().top_level_key == "mcpServers"
    assert VSCodeConfigAdapter().top_level_key == "servers"

    # Overwrite refusal when overwrite_approved=False
    vscode_path = tmp_path / "vscode.json"
    refused = manager.apply_configuration(
        plan_data,
        install_result,
        user_config,
        target_client="vscode",
        config_path_override=vscode_path,
        overwrite_approved=False,
    )
    assert refused.success is False
    assert refused.status == "requires_user_action"

    # Overwrite succeeds when approved and creates a backup
    allowed = manager.apply_configuration(
        plan_data,
        {"entrypoint": "/safe/path/v2.js"},
        user_config,
        target_client="vscode",
        config_path_override=vscode_path,
        overwrite_approved=True,
    )
    assert allowed.success is True
    assert allowed.backup_path is not None
    assert Path(allowed.backup_path).is_file()

    # Rollback restores previous version
    assert manager.rollback(allowed.backup_path, vscode_path) is True
    restored = json.loads(vscode_path.read_text(encoding="utf-8"))
    assert restored["servers"]["github"]["args"] == ["/safe/path/index.js"]

    # Corrupted JSON refusal leaves file untouched
    corrupt_path = tmp_path / "corrupt.json"
    corrupt_path.write_text("{not valid json", encoding="utf-8")
    corrupt_res = manager.apply_configuration(
        plan_data,
        install_result,
        user_config,
        target_client="cursor",
        config_path_override=corrupt_path,
        overwrite_approved=True,
    )
    assert corrupt_res.success is False
    assert corrupt_res.status == "failed"
    assert corrupt_path.read_text(encoding="utf-8") == "{not valid json"


def test_config_manager_configure_server_accepts_slotted_install_result(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    fake_kr = _FakeKeyringModule()
    monkeypatch.setitem(sys.modules, "keyring", fake_kr)
    appdata_dir = tmp_path / "appdata"
    (appdata_dir / "Claude").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("APPDATA", str(appdata_dir))

    manager = ConfigManager(tmp_path / "backups", CredentialStore())
    result = InstallResult(
        success=True,
        installation_method="remote",
        target="https://mcp.figma.com/mcp",
        installed_version=None,
        install_path=None,
        message="Validated remote MCP endpoint",
    )
    outcome = manager.configure_server(
        target_client="claude_desktop",
        server_name="figma",
        install_result=result,
        plan_data={
            "server_identifier": "figma",
            "installation_method": "remote",
            "installation_target": "https://mcp.figma.com/mcp",
        },
        user_config={},
        overwrite_approved=True,
    )
    assert outcome["applied"] is True, outcome
    assert outcome["status"] == "configured"
