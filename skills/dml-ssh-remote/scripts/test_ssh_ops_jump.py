"""Unit tests for ssh-remote jump host (bastion) support.

Run with:
    cd D:/code/skills/skills/dml-ssh-remote
    python -m pytest scripts/test_ssh_ops_jump.py -v
"""
from __future__ import annotations

import sys
import tempfile
import types
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import ssh_ops
from ssh_ops import (
    EXIT_SESSION_NOT_FOUND,
    EXIT_USAGE,
    _build_client,
    _cfg_path,
    _ensure_cfg,
    _format_target,
    _normalize_jump,
    _resolve_target,
    _resolve_target_for,
    _save_cfg,
    _session_add,
    cmd_config_show,
)


@pytest.fixture
def isolated_cfg(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        monkeypatch.setenv("SSHR_CONFIG_DIR", tmp)
        yield Path(tmp)


@pytest.fixture
def two_hosts(isolated_cfg):
    """bastion + inner host whose jump points at the bastion alias."""
    cfg = _ensure_cfg()
    cfg["hosts"]["bastion-65"] = {
        "host": "10.20.65.25",
        "port": 22,
        "user": "root",
        "password": "BastionPass",
        "auth": {"type": "password"},
        "environment": "test",
        "label": "bastion",
        "tags": [],
        "constraints": {},
        "created": "2026-01-01T00:00:00",
        "last_used": "",
    }
    cfg["hosts"]["test-189"] = {
        "host": "10.20.68.189",
        "port": 22,
        "user": "root",
        "password": "TestPass",
        "auth": {"type": "password"},
        "environment": "test",
        "label": "test node",
        "tags": [],
        "constraints": {},
        "jump": "bastion-65",
        "created": "2026-01-01T00:00:00",
        "last_used": "",
    }
    _save_cfg(cfg)
    return cfg


def make_args(**over):
    base = dict(
        session=None, host=None, user=None, port=22, label="", password=None,
        key_file=None, jump_session=None, jump_host=None, jump_port=22,
        jump_user=None, jump_password=None, jump_key_file=None,
    )
    base.update(over)
    return type("A", (), base)()


# --- _normalize_jump --- #

def test_normalize_jump_alias_string(two_hosts):
    jump = _normalize_jump("bastion-65", two_hosts)
    assert jump == {
        "host": "10.20.65.25", "port": 22, "user": "root",
        "password": "BastionPass", "key_file": None,
        "session": "bastion-65", "label": "bastion",
    }


def test_normalize_jump_alias_with_override(two_hosts):
    jump = _normalize_jump({"session": "bastion-65", "port": 2222}, two_hosts)
    assert jump["host"] == "10.20.65.25"
    assert jump["port"] == 2222


def test_normalize_jump_inline(tmp_path):
    cfg = _ensure_cfg()
    key = tmp_path / "id_rsa"
    key.write_text("dummy")
    jump = _normalize_jump(
        {"host": "10.20.65.25", "user": "root", "key_file": str(key)}, cfg
    )
    assert jump["host"] == "10.20.65.25"
    assert jump["key_file"] == str(key)


def test_normalize_jump_unknown_alias_exits(isolated_cfg):
    cfg = _ensure_cfg()
    with pytest.raises(SystemExit) as exc:
        _normalize_jump("nope", cfg)
    assert exc.value.code == EXIT_SESSION_NOT_FOUND


def test_normalize_jump_requires_credentials(isolated_cfg):
    cfg = _ensure_cfg()
    with pytest.raises(SystemExit) as exc:
        _normalize_jump({"host": "1.2.3.4", "user": "root"}, cfg)
    assert exc.value.code == EXIT_USAGE


# --- _resolve_target --- #

def test_resolve_target_reads_jump_from_config(two_hosts):
    args = make_args(session="test-189")
    target = _resolve_target(args)
    assert target["host"] == "10.20.68.189"
    assert target["jump"]["host"] == "10.20.65.25"
    assert target["jump"]["password"] == "BastionPass"


def test_resolve_target_cli_jump_overrides_config(two_hosts):
    args = make_args(session="test-189", jump_password="override")
    target = _resolve_target(args)
    assert target["jump"]["password"] == "override"
    assert target["jump"]["host"] == "10.20.65.25"  # still from alias


def test_resolve_target_cli_inline_jump_on_host_without_jump(isolated_cfg):
    cfg = _ensure_cfg()
    cfg["hosts"]["h1"] = {
        "host": "10.0.0.9", "port": 22, "user": "root", "password": "pw",
        "auth": {"type": "password"}, "environment": "", "label": "", "tags": [],
        "constraints": {}, "created": "", "last_used": "",
    }
    _save_cfg(cfg)
    args = make_args(
        session="h1", jump_host="10.20.65.25", jump_user="root", jump_password="pw2"
    )
    target = _resolve_target(args)
    assert target["jump"]["host"] == "10.20.65.25"
    assert target["jump"]["user"] == "root"


def test_resolve_target_rejects_self_jump(isolated_cfg):
    cfg = _ensure_cfg()
    cfg["hosts"]["h1"] = {
        "host": "10.0.0.9", "port": 22, "user": "root", "password": "pw",
        "auth": {"type": "password"}, "environment": "", "label": "", "tags": [],
        "constraints": {}, "created": "", "last_used": "",
    }
    _save_cfg(cfg)
    args = make_args(
        session="h1", jump_host="10.0.0.9", jump_user="root", jump_password="pw2"
    )
    with pytest.raises(SystemExit) as exc:
        _resolve_target(args)
    assert exc.value.code == EXIT_USAGE


def test_resolve_target_rejects_self_alias_jump(two_hosts):
    args = make_args(session="test-189", jump_session="test-189")
    with pytest.raises(SystemExit) as exc:
        _resolve_target(args)
    assert exc.value.code == EXIT_USAGE


def test_resolve_target_for_includes_jump(two_hosts):
    target = _resolve_target_for("test-189", two_hosts)
    assert target["jump"]["host"] == "10.20.65.25"


# --- session add / show / list / config show --- #

def test_session_add_persists_jump_session(two_hosts):
    args = make_args(
        name="test-190", host="10.20.68.190", user="root", password="pw",
        jump_session="bastion-65", tags=[],
    )
    _session_add(two_hosts, args)
    cfg = _ensure_cfg()
    assert cfg["hosts"]["test-190"]["jump"] == {"session": "bastion-65"}


def test_session_add_persists_inline_jump(isolated_cfg):
    cfg = _ensure_cfg()
    args = make_args(
        name="h2", host="10.0.0.10", user="root", password="pw",
        jump_host="10.20.65.25", jump_user="root", jump_password="jpw",
        jump_port=2222, tags=[],
    )
    _session_add(cfg, args)
    saved = _ensure_cfg()["hosts"]["h2"]["jump"]
    assert saved["host"] == "10.20.65.25"
    assert saved["port"] == 2222
    assert saved["user"] == "root"
    assert saved["password"] == "jpw"


def test_session_add_without_jump_flags_preserves_existing(two_hosts):
    args = make_args(
        name="test-189", host="10.20.68.189", user="root", password="newpw", tags=[]
    )
    _session_add(two_hosts, args)
    cfg = _ensure_cfg()
    assert cfg["hosts"]["test-189"]["jump"] == "bastion-65"
    assert cfg["hosts"]["test-189"]["password"] == "newpw"


def test_session_add_no_jump_clears(two_hosts):
    args = make_args(
        name="test-189", host="10.20.68.189", user="root", password="pw",
        no_jump=True, tags=[],
    )
    _session_add(two_hosts, args)
    assert "jump" not in _ensure_cfg()["hosts"]["test-189"]


def test_config_show_masks_jump_password(two_hosts, capsys):
    cmd_config_show(two_hosts, None)
    out = capsys.readouterr().out
    assert "BastionPass" not in out
    assert "TestPass" not in out
    assert "***" in out


def test_format_target_includes_jump(two_hosts):
    target = _resolve_target(make_args(session="test-189"))
    text = _format_target(target, "exec 'uname -a'")
    assert "jump   : root@10.20.65.25:22 (alias 'bastion-65')" in text


def test_session_list_shows_via_column(two_hosts, capsys):
    from ssh_ops import _session_list
    _session_list(two_hosts)
    out = capsys.readouterr().out
    assert "VIA" in out
    assert "root@10.20.65.25:22" in out


# --- CLI flag parsing --- #

def test_parser_jump_flags_before_subcommand():
    from ssh_ops import _build_parser
    parser = _build_parser()
    args = parser.parse_args([
        "--jump-session", "bastion-65",
        "exec", "uname -a", "--session", "test-189",
    ])
    assert args.jump_session == "bastion-65"
    assert args.command == "uname -a"


# --- _build_client: direct-tcpip tunnel --- #

class _FakeExceptions:
    class AuthenticationException(Exception):
        pass

    class SSHException(Exception):
        pass


def _install_fake_paramiko(monkeypatch):
    created = []
    opened = []

    class FakeTransport:
        def open_channel(self, kind, dest_addr, src_addr, **_kw):
            opened.append((kind, dest_addr, src_addr))
            return "CHANNEL"

    class FakeHostKeys:
        def save(self, _path):
            pass

    class FakeClient:
        def __init__(self):
            self.connected = None
            self.closed = False
            self.transport = FakeTransport()
            created.append(self)

        def load_host_keys(self, _p):
            pass

        def load_system_host_keys(self):
            pass

        def set_missing_host_key_policy(self, _p):
            pass

        def get_host_keys(self):
            return FakeHostKeys()

        def connect(self, **kw):
            self.connected = kw

        def get_transport(self):
            return self.transport

        def close(self):
            self.closed = True

        # allow attribute binding done by _bind_jump_lifecycle
        def __setattr__(self, name, value):
            object.__setattr__(self, name, value)

    fake = types.SimpleNamespace(
        SSHClient=FakeClient,
        AutoAddPolicy=lambda: object(),
        RejectPolicy=lambda: object(),
        AuthenticationException=_FakeExceptions.AuthenticationException,
        SSHException=_FakeExceptions.SSHException,
    )
    monkeypatch.setattr(ssh_ops, "paramiko", fake)
    return created, opened


def test_build_client_opens_jump_channel_and_passes_sock(monkeypatch, isolated_cfg, tmp_path):
    monkeypatch.setattr(ssh_ops.Path, "home", staticmethod(lambda: tmp_path))
    created, opened = _install_fake_paramiko(monkeypatch)

    target = {
        "host": "10.20.68.189", "port": 22, "user": "root", "password": "pw",
        "key_file": None,
        "jump": {
            "host": "10.20.65.25", "port": 22, "user": "root",
            "password": "jpw", "key_file": None, "session": "", "label": "",
        },
    }
    args = make_args(timeout=5, trust_host=False, insecure=False, host_key=None,
                     no_password_with_key=False)
    client = _build_client(target, args)

    assert len(created) == 2, "expected jump client + target client"
    jump_client, target_client = created
    assert jump_client.connected["hostname"] == "10.20.65.25"
    assert opened == [("direct-tcpip", ("10.20.68.189", 22), ("", 0))]
    assert target_client.connected["hostname"] == "10.20.68.189"
    assert target_client.connected["sock"] == "CHANNEL"

    client.close()
    assert target_client.closed is True
    assert jump_client.closed is True


def test_build_client_without_jump_does_not_open_channel(monkeypatch, isolated_cfg, tmp_path):
    monkeypatch.setattr(ssh_ops.Path, "home", staticmethod(lambda: tmp_path))
    created, opened = _install_fake_paramiko(monkeypatch)

    target = {
        "host": "10.20.65.25", "port": 22, "user": "root", "password": "pw",
        "key_file": None, "jump": None,
    }
    args = make_args(timeout=5, trust_host=False, insecure=False, host_key=None,
                     no_password_with_key=False)
    _build_client(target, args)

    assert len(created) == 1
    assert opened == []
    assert "sock" not in created[0].connected


def test_build_client_closes_jump_client_when_target_fails(monkeypatch, isolated_cfg, tmp_path):
    monkeypatch.setattr(ssh_ops.Path, "home", staticmethod(lambda: tmp_path))
    created, _opened = _install_fake_paramiko(monkeypatch)
    Exceptions = _FakeExceptions

    call_count = {"n": 0}
    import ssh_ops as mod
    real_client_cls = mod.paramiko.SSHClient

    # Fail only the second connect (the target behind the tunnel).
    class FlakyClient(real_client_cls):
        def connect(self, **kw):
            call_count["n"] += 1
            if call_count["n"] == 2:
                raise Exceptions.AuthenticationException("bad password")
            super().connect(**kw)

    mod.paramiko.SSHClient = FlakyClient
    try:
        target = {
            "host": "10.20.68.189", "port": 22, "user": "root", "password": "pw",
            "key_file": None,
            "jump": {
                "host": "10.20.65.25", "port": 22, "user": "root",
                "password": "jpw", "key_file": None, "session": "", "label": "",
            },
        }
        args = make_args(timeout=5, trust_host=False, insecure=False, host_key=None,
                         no_password_with_key=False)
        with pytest.raises(SystemExit) as exc:
            _build_client(target, args)
        assert exc.value.code == 13
    finally:
        mod.paramiko.SSHClient = real_client_cls

    assert created[0].closed is True, "jump client must be closed when target auth fails"
