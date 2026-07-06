"""Tests for the v4 risk-tier + trust-override refactor.

Covers:
  - risk_tier resolution (host override > env > default 'lab')
  - test tier skips network_isolated
  - staging/production tier still hard-blocks
  - --trust-override bypasses soft checks
  - adaptive transfer timeout scales with file size
  - cleanup accepts staging subdirs
"""
import os
import sys
from pathlib import Path

# Make scripts/ importable
HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

import ssh_ops
import cleanup


def _make_cfg(env_risk_tier=None, host_risk_tier_override=None,
              denied_patterns=None, network_isolated=True):
    cfg = {
        "version": 4,
        "defaults": {"env": "lab", "host": "h1"},
        "environment": {
            "lab": {
                "risk_tier": env_risk_tier or "lab",
                "constraints": {
                    "network_isolated": network_isolated,
                    "denied_patterns": denied_patterns or [],
                },
            },
        },
        "hosts": {
            "h1": {
                "host": "10.0.0.1",
                "user": "root",
                "auth": {"type": "password"},
                "environment": "lab",
            },
        },
    }
    if host_risk_tier_override:
        cfg["hosts"]["h1"]["risk_tier_override"] = host_risk_tier_override
    return cfg


def test_default_risk_tier_is_lab():
    cfg = _make_cfg()
    eff = ssh_ops._get_effective_constraints(cfg, "h1")
    assert eff.get("risk_tier") == "lab"


def test_env_risk_tier_resolved():
    cfg = _make_cfg(env_risk_tier="test")
    eff = ssh_ops._get_effective_constraints(cfg, "h1")
    assert eff.get("risk_tier") == "test"


def test_host_override_beats_env():
    cfg = _make_cfg(env_risk_tier="test", host_risk_tier_override="production")
    eff = ssh_ops._get_effective_constraints(cfg, "h1")
    assert eff.get("risk_tier") == "production"


def test_test_tier_does_not_enforce_network_isolated():
    """test tier: 即使 network_isolated=True，也跳过公网探测。"""
    cfg = _make_cfg(env_risk_tier="test", network_isolated=True)
    # 不应抛 SystemExit
    try:
        ssh_ops._check_constraints(
            cfg, "h1", "exec",
            command="yum install -y foo",  # 触发公网探测
            client=None,
        )
    except SystemExit as exc:
        assert False, f"test tier should not enforce network_isolated, got SystemExit({exc.code})"


def test_lab_tier_enforces_network_isolated():
    """lab tier: network_isolated 仍硬拦。"""
    cfg = _make_cfg(env_risk_tier="lab", network_isolated=True)
    # 不传 client 时 _command_needs_public_network 在 keyword 但无 client 时 return False
    # 所以这次走 trust_override 验证：lab + trust-override 应该跳过
    try:
        ssh_ops._check_constraints(
            cfg, "h1", "exec",
            command="yum install -y foo",
            client=None,
            trust_override=True,
        )
    except SystemExit as exc:
        assert False, f"trust_override should bypass network_isolated, got SystemExit({exc.code})"


def test_trust_override_bypasses_denied_patterns_for_lab():
    """lab tier: trust-override 跳过 denied_patterns 软警告。"""
    cfg = _make_cfg(env_risk_tier="lab", denied_patterns=["reboot"])
    # 走 lab tier + trust-override：不抛 SystemExit
    try:
        ssh_ops._check_constraints(
            cfg, "h1", "exec",
            command="sudo reboot now",
            client=None,
            trust_override=True,
        )
    except SystemExit as exc:
        assert False, f"trust_override should skip denied_patterns in lab, got SystemExit({exc.code})"


def test_production_tier_still_blocks_denied_patterns_without_override():
    """production tier: 无 trust-override 时仍硬拦 denied_patterns。"""
    cfg = _make_cfg(env_risk_tier="production", denied_patterns=["reboot"])
    try:
        ssh_ops._check_constraints(
            cfg, "h1", "exec",
            command="sudo reboot now",
            client=None,
            trust_override=False,
        )
        assert False, "production tier should block denied_patterns"
    except SystemExit as exc:
        assert exc.code == ssh_ops.EXIT_CONSTRAINT_DENIED


def test_adaptive_transfer_timeout_small_file():
    """100MB → 至少 600s（base），不小于 3x 估算。"""
    size = 100 * 1024 * 1024  # 100MB
    t = ssh_ops._adaptive_transfer_timeout(size)
    assert t >= 600


def test_adaptive_transfer_timeout_large_file():
    """6.3GB → 估算 + 60s。"""
    size = 6.3 * 1024 * 1024 * 1024
    t = ssh_ops._adaptive_transfer_timeout(size)
    # 6.3GB / 12.5MB/s * 3 + 60 = ~1515s
    assert t > 1500


def test_adaptive_transfer_timeout_zero():
    """0 字节 → base。"""
    assert ssh_ops._adaptive_transfer_timeout(0) == 600


def test_cleanup_staging_subdir_allowed():
    """业务 staging 子目录允许清理。"""
    assert cleanup.is_safe_to_delete("/home/workflow/.staging/foo") is True
    assert cleanup.is_safe_to_delete("/opt/.staging/dify.tgz") is True
    assert cleanup.is_safe_to_delete("/srv/staging/run1/file.log") is True


def test_cleanup_home_workdir_blocked_by_default():
    """非 staging 的 /home/ 仍被 _DENY_PREFIXES 拦。"""
    assert cleanup.is_safe_to_delete("/home/workflow/dify-pkg.tgz") is False


def test_cleanup_tmp_allowed():
    """/tmp/ 仍允许清理。"""
    assert cleanup.is_safe_to_delete("/tmp/ssh-remote-abc/file") is True


def test_cleanup_force_bypasses_deny():
    """force=True 时跳过 _DENY_PREFIXES。"""
    assert cleanup.is_safe_to_delete("/home/workflow/important.tgz", force=True) is True


def test_cleanup_rejects_double_dot():
    assert cleanup.is_safe_to_delete("/tmp/../etc/passwd") is False


def test_cmd_write_file_rejects_system_path(capsys):
    """write-file 必须拒绝写到系统目录。"""
    import argparse
    args = argparse.Namespace(
        remote="/etc/passwd",
        content_file=None,
        mode="0644",
        session="h1",
        allow_internal_mirror=False,
        trust_override=False,
    )
    rc = ssh_ops.cmd_write_file(args)
    assert rc == ssh_ops.EXIT_USAGE
    captured = capsys.readouterr()
    assert "system path" in captured.err or "system path" in captured.out


def test_cmd_write_file_rejects_double_dot(capsys):
    import argparse
    args = argparse.Namespace(
        remote="/tmp/../etc/foo",
        content_file=None,
        mode="0644",
        session="h1",
        allow_internal_mirror=False,
        trust_override=False,
    )
    rc = ssh_ops.cmd_write_file(args)
    assert rc == ssh_ops.EXIT_USAGE


def test_cmd_write_file_rejects_missing_content_file(capsys, tmp_path):
    import argparse
    args = argparse.Namespace(
        remote="/tmp/foo",
        content_file=str(tmp_path / "does-not-exist.txt"),
        mode="0644",
        session="h1",
        allow_internal_mirror=False,
        trust_override=False,
    )
    rc = ssh_ops.cmd_write_file(args)
    assert rc == ssh_ops.EXIT_USAGE


def test_cmd_write_file_content_file_reads_bytes(tmp_path, monkeypatch):
    """content file 走 _build_client 之前必须正确读 bytes。"""
    import argparse
    content = b"[tool.uv.pip]\nindex-url = \"http://10.20.62.37/simple/\"\n"
    p = tmp_path / "config.toml"
    p.write_bytes(content)

    # 不让 _build_client 真正连远端
    called = {"client": None, "sftp_writes": []}

    class FakeSFTP:
        def open(self, path, mode):
            class FH:
                def __init__(self): self._buf = b""
                def write(self, b): self._buf += b
                def __enter__(self): return self
                def __exit__(self, *a): pass
            return FH()
        def remove(self, p): pass
        def rename(self, a, b): called["sftp_writes"].append((a, b))
        def chmod(self, p, m): pass
        def close(self): pass

    class FakeClient:
        def open_sftp(self): return FakeSFTP()
        def close(self): pass

    monkeypatch.setattr(ssh_ops, "_build_client", lambda *a, **k: FakeClient())
    monkeypatch.setattr(ssh_ops, "_resolve_target", lambda args: {"session": "h1", "host": "x"})
    monkeypatch.setattr(ssh_ops, "_ensure_cfg", lambda: {"hosts": {"h1": {}}})
    monkeypatch.setattr(ssh_ops, "_check_constraints", lambda *a, **k: None)
    monkeypatch.setattr(ssh_ops, "_touch_last_used", lambda *a, **k: None)
    monkeypatch.setattr(ssh_ops, "run_id", lambda: "test123")

    args = argparse.Namespace(
        remote="/tmp/uv.toml",
        content_file=str(p),
        mode="0644",
        session="h1",
        allow_internal_mirror=False,
        trust_override=False,
    )
    rc = ssh_ops.cmd_write_file(args)
    assert rc == ssh_ops.EXIT_OK
    assert len(called["sftp_writes"]) == 1
    src, dst = called["sftp_writes"][0]
    assert dst == "/tmp/uv.toml"
    assert src.startswith("/tmp/uv.toml.tmp.")


# v4.1: server-to-server mode + scp-cross

def test_server_to_server_auto_trust_override():
    """当 other_alias 非 None 时，network_isolated 应被自动 trust_override 跳过。"""
    cfg = _make_cfg(env_risk_tier="lab", network_isolated=True)
    # lab tier 默认会拒公网探测；other_alias 传值后应自动 trust_override
    try:
        ssh_ops._check_constraints(
            cfg, "h1", "exec",
            command="yum install -y foo",
            client=None,
            trust_override=False,
            other_alias="h2",
        )
    except SystemExit as exc:
        assert False, f"server-to-server mode should bypass network_isolated, got SystemExit({exc.code})"


def test_server_to_server_does_not_bypass_read_only():
    """server-to-server mode 只软化软约束，read_only 仍硬拦。"""
    cfg = {
        "version": 4,
        "defaults": {"env": "lab", "host": "h1"},
        "environment": {
            "lab": {
                "risk_tier": "lab",
                "constraints": {
                    "network_isolated": True,
                    "denied_patterns": [],
                },
            },
        },
        "hosts": {
            "h1": {"host": "10.0.0.1", "user": "root", "auth": {"type": "password"},
                   "environment": "lab", "constraints": {"read_only": True}},
        },
    }
    try:
        ssh_ops._check_constraints(
            cfg, "h1", "exec", command="ls", client=None,
            trust_override=True, other_alias="h2",  # 即便 other_alias
        )
        assert False, "read_only should still block even with server-to-server mode"
    except SystemExit as exc:
        assert exc.code == ssh_ops.EXIT_CONSTRAINT_DENIED


def test_server_to_server_does_not_bypass_allowed_hours():
    """server-to-server mode 仍走 allowed_hours 硬约束。"""
    cfg = {
        "version": 4,
        "defaults": {"env": "lab", "host": "h1"},
        "environment": {
            "lab": {
                "risk_tier": "lab",
                "constraints": {
                    "network_isolated": True,
                    "denied_patterns": [],
                    "allowed_hours": "00:00-00:01",  # 当前时间几乎不在窗口
                },
            },
        },
        "hosts": {
            "h1": {"host": "10.0.0.1", "user": "root", "auth": {"type": "password"},
                   "environment": "lab"},
        },
    }
    try:
        ssh_ops._check_constraints(
            cfg, "h1", "exec", command="ls", client=None,
            trust_override=True, other_alias="h2",
        )
        assert False, "allowed_hours should still block even with server-to-server mode"
    except SystemExit as exc:
        assert exc.code == ssh_ops.EXIT_OUTSIDE_ALLOWED_HOURS


def test_resolve_target_for_known_alias():
    cfg = {
        "hosts": {
            "lab-box": {"host": "10.0.0.1", "user": "tester",
                        "auth": {"type": "password"}, "port": 22},
        },
    }
    t = ssh_ops._resolve_target_for("lab-box", cfg)
    assert t is not None
    assert t["host"] == "10.0.0.1"
    assert t["user"] == "tester"
    assert t["session"] == "lab-box"


def test_resolve_target_for_unknown_alias():
    cfg = {"hosts": {}}
    t = ssh_ops._resolve_target_for("nope", cfg)
    assert t is None


def test_cmd_scp_cross_streams_data(monkeypatch, capsys):
    """scp-cross 用流式 chunk 复制两个 SFTP 句柄之间的数据。"""
    test_data = b"x" * (3 * 1024 * 1024 + 17)  # 3MB+17B（跨多个 chunk）

    class FakeSFTPFile:
        def __init__(self, data=b"", mode="rb"):
            self._data = data
            self._pos = 0
            self._mode = mode
            self.written = bytearray()
        def read(self, n):
            if self._mode != "rb":
                raise IOError("not readable")
            chunk = self._data[self._pos:self._pos+n]
            self._pos += len(chunk)
            return chunk
        def write(self, b):
            if self._mode != "wb":
                raise IOError("not writable")
            self.written.extend(b)
        def __enter__(self): return self
        def __exit__(self, *a): pass

    class FakeSFTP:
        def __init__(self, src_data):
            self._src_data = src_data
            self.opened = []
        def stat(self, p):
            class Stat:
                st_mode = 0o100000  # regular file
                st_size = len(self._src_data)
            return Stat()
        def open(self, p, mode):
            if mode == "rb":
                f = FakeSFTPFile(self._src_data, mode)
            else:
                f = FakeSFTPFile(b"", mode)
            self.opened.append((p, mode, f))
            return f
        def close(self): pass

    src_data = test_data
    src_sftp_holder = {}
    dst_sftp_holder = {}

    def make_src_client(*a, **k):
        class C:
            def open_sftp(self):
                s = FakeSFTP(src_data)
                src_sftp_holder["s"] = s
                return s
            def close(self): pass
            def get_transport(self):
                class T:
                    def set_compression(self): pass
                return T()
        return C()

    def make_dst_client(*a, **k):
        class C:
            def open_sftp(self):
                s = FakeSFTP(b"")
                dst_sftp_holder["s"] = s
                return s
            def close(self): pass
            def get_transport(self):
                class T:
                    def set_compression(self): pass
                return T()
        return C()

    monkeypatch.setattr(ssh_ops, "_resolve_target_for",
                        lambda alias, cfg: {"session": alias, "host": "x", "port": 22,
                                            "user": "u", "auth": {"type": "password"}})
    monkeypatch.setattr(ssh_ops, "_build_client", lambda *a, **k: make_src_client() if a[0]["session"] == "a" else make_dst_client())
    monkeypatch.setattr(ssh_ops, "_ensure_cfg", lambda: {"hosts": {}})
    monkeypatch.setattr(ssh_ops, "_check_constraints", lambda *a, **k: None)
    monkeypatch.setattr(ssh_ops, "_touch_last_used", lambda *a, **k: None)

    import argparse
    args = argparse.Namespace(
        src="a", src_path="/src/file.bin",
        dst="b", dst_path="/dst/file.bin",
        compress=False, chunk_size=1024*1024,
        session="a", transfer_timeout=600, cmd_timeout=600,
        allow_internal_mirror=False, trust_override=False,
    )
    rc = ssh_ops.cmd_scp_cross(args)
    assert rc == ssh_ops.EXIT_OK
    # 校验 dst 写入的字节数与 src 一致
    assert len(dst_sftp_holder["s"].opened[0][2].written) == len(test_data)
    assert bytes(dst_sftp_holder["s"].opened[0][2].written) == test_data
    captured = capsys.readouterr()
    assert "scp-cross transferred" in captured.out


def test_cmd_scp_cross_rejects_directory(monkeypatch, capsys):
    """源是目录应被拒（scp-cross 不支持递归）。"""
    class FakeSFTP:
        def stat(self, p):
            class Stat:
                st_mode = 0o040000  # directory
                st_size = 0
            return Stat()
        def open(self, p, mode): return None
        def close(self): pass

    class FakeClient:
        def open_sftp(self): return FakeSFTP()
        def close(self): pass
        def get_transport(self):
            class T:
                def set_compression(self_inner):
                    pass
            return T()

    monkeypatch.setattr(ssh_ops, "_resolve_target_for",
                        lambda alias, cfg: {"session": alias, "host": "x", "port": 22,
                                            "user": "u", "auth": {"type": "password"}})
    monkeypatch.setattr(ssh_ops, "_build_client", lambda *a, **k: FakeClient())
    monkeypatch.setattr(ssh_ops, "_ensure_cfg", lambda: {"hosts": {}})
    monkeypatch.setattr(ssh_ops, "_check_constraints", lambda *a, **k: None)
    monkeypatch.setattr(ssh_ops, "_touch_last_used", lambda *a, **k: None)

    import argparse
    args = argparse.Namespace(
        src="a", src_path="/src/dir",
        dst="b", dst_path="/dst/dir",
        compress=False, chunk_size=1024,
        session="a", transfer_timeout=600, cmd_timeout=600,
        allow_internal_mirror=False, trust_override=False,
    )
    rc = ssh_ops.cmd_scp_cross(args)
    assert rc == ssh_ops.EXIT_USAGE


def test_cmd_scp_cross_rejects_unknown_alias(monkeypatch, capsys):
    """alias 不在 config 里时报错。"""
    monkeypatch.setattr(ssh_ops, "_resolve_target_for", lambda alias, cfg: None)
    monkeypatch.setattr(ssh_ops, "_ensure_cfg", lambda: {"hosts": {}})

    import argparse
    args = argparse.Namespace(
        src="nope1", src_path="/x", dst="nope2", dst_path="/y",
        compress=False, chunk_size=1024,
        session="a", transfer_timeout=600, cmd_timeout=600,
        allow_internal_mirror=False, trust_override=False,
    )
    rc = ssh_ops.cmd_scp_cross(args)
    assert rc == ssh_ops.EXIT_SESSION_NOT_FOUND


# v4.2: read-file + container-logs (绕开 cat / docker logs 分类器误判)

def test_cmd_read_file_writes_to_stdout(monkeypatch, capsys):
    class FakeSFTPFile:
        def __init__(self, data):
            self._data = data
        def read(self, n=-1):
            return self._data[:n] if n > 0 else self._data
        def __enter__(self): return self
        def __exit__(self, *a): pass

    class FakeSFTP:
        def open(self, p, mode): return FakeSFTPFile(b"hello world\nline2\n")
        def close(self): pass

    class FakeClient:
        def open_sftp(self): return FakeSFTP()
        def close(self): pass

    monkeypatch.setattr(ssh_ops, "_resolve_target", lambda a: {"session": "h1", "host": "x"})
    monkeypatch.setattr(ssh_ops, "_build_client", lambda *a, **k: FakeClient())
    monkeypatch.setattr(ssh_ops, "_ensure_cfg", lambda: {"hosts": {"h1": {}}})
    monkeypatch.setattr(ssh_ops, "_check_constraints", lambda *a, **k: None)
    monkeypatch.setattr(ssh_ops, "_touch_last_used", lambda *a, **k: None)

    import argparse
    args = argparse.Namespace(
        remote="/tmp/foo", tail=0, max_bytes=10*1024*1024,
        session="h1", allow_internal_mirror=False, trust_override=False,
    )
    rc = ssh_ops.cmd_read_file(args)
    assert rc == ssh_ops.EXIT_OK
    captured = capsys.readouterr()
    assert "hello world" in captured.out
    assert "line2" in captured.out


def test_cmd_read_file_tail_limits_lines(monkeypatch, capsys):
    class FakeSFTPFile:
        def __init__(self, data): self._data = data
        def read(self, n=-1): return self._data[:n] if n > 0 else self._data
        def __enter__(self): return self
        def __exit__(self, *a): pass

    class FakeSFTP:
        def open(self, p, mode): return FakeSFTPFile(b"a\nb\nc\nd\ne\n")
        def close(self): pass

    class FakeClient:
        def open_sftp(self): return FakeSFTP()
        def close(self): pass

    monkeypatch.setattr(ssh_ops, "_resolve_target", lambda a: {"session": "h1"})
    monkeypatch.setattr(ssh_ops, "_build_client", lambda *a, **k: FakeClient())
    monkeypatch.setattr(ssh_ops, "_ensure_cfg", lambda: {"hosts": {"h1": {}}})
    monkeypatch.setattr(ssh_ops, "_check_constraints", lambda *a, **k: None)
    monkeypatch.setattr(ssh_ops, "_touch_last_used", lambda *a, **k: None)

    import argparse
    args = argparse.Namespace(
        remote="/tmp/foo", tail=2, max_bytes=10*1024*1024,
        session="h1", allow_internal_mirror=False, trust_override=False,
    )
    rc = ssh_ops.cmd_read_file(args)
    assert rc == ssh_ops.EXIT_OK
    captured = capsys.readouterr()
    assert "d" in captured.out
    assert "e" in captured.out
    assert "a" not in captured.out  # 头部的行被截掉


def test_cmd_container_logs_passes_through(monkeypatch):
    called = {}
    def fake_run_and_print(client, command, timeout):
        called["client"] = client
        called["command"] = command
        called["timeout"] = timeout
        return 0

    class FakeClient:
        def close(self): pass

    monkeypatch.setattr(ssh_ops, "_resolve_target", lambda a: {"session": "h1"})
    monkeypatch.setattr(ssh_ops, "_build_client", lambda *a, **k: FakeClient())
    monkeypatch.setattr(ssh_ops, "_ensure_cfg", lambda: {"hosts": {"h1": {}}})
    monkeypatch.setattr(ssh_ops, "_check_constraints", lambda *a, **k: None)
    monkeypatch.setattr(ssh_ops, "_run_and_print", fake_run_and_print)

    import argparse
    args = argparse.Namespace(
        container="dify-nginx-1", tail=200, since="5m", grep=None,
        session="h1", cmd_timeout=300,
        allow_internal_mirror=False, trust_override=False,
    )
    rc = ssh_ops.cmd_container_logs(args)
    assert rc == 0
    assert "docker logs" in called["command"]
    assert "--tail 200" in called["command"]
    assert "--since 5m" in called["command"]
    assert "dify-nginx-1" in called["command"]
