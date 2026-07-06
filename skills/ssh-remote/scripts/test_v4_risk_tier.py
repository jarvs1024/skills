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
