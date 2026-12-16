from pathlib import Path
from unittest.mock import MagicMock

from cleanup import CleanupRegistry, is_safe_to_delete, run_id


def test_is_safe_to_delete_rejects_parent_traversal():
    assert not is_safe_to_delete("/tmp/abc/../etc")


def test_is_safe_to_delete_rejects_non_tmp_remote():
    assert not is_safe_to_delete("/opt/staging")
    assert not is_safe_to_delete("/var/tmp/abc")
    assert not is_safe_to_delete("/home/user/transfer")


def test_is_safe_to_delete_rejects_windows_system_dirs():
    assert not is_safe_to_delete(r"C:\Windows")
    assert not is_safe_to_delete(r"C:\Windows\System32")
    assert not is_safe_to_delete(r"C:\Program Files")
    assert not is_safe_to_delete(r"C:\Program Files (x86)")


def test_is_safe_to_delete_rejects_user_home():
    assert not is_safe_to_delete(str(Path.home()))


def test_is_safe_to_delete_allows_windows_local_staging():
    p = Path.home() / ".ssh-remote" / "tmp" / run_id()
    assert is_safe_to_delete(str(p))


def test_registry_skips_unsafe_system_paths_during_cleanup(capsys):
    """Registry.add_remote should record, but cleanup() should refuse to remove /etc."""
    reg = CleanupRegistry()
    reg.add_remote(MagicMock(), "/etc")
    reg.add_local(Path(r"C:\Windows"))
    reg.cleanup()
    captured = capsys.readouterr().out
    assert "refusing to clean" in captured


# --- CleanupRegistry.summary --- #
# P4 from the over-strict audit: surface skip/fail counts that were
# previously only printed as [WARN] lines (lost in scrollback).

def test_summary_counts_cleaned(tmp_path, capsys):
    """A successful local-path cleanup is reflected in summary counters."""
    p = tmp_path / "junk.txt"
    p.write_text("x")
    reg = CleanupRegistry()
    reg.add_local(p)
    reg.cleanup()
    summary = reg.summary()
    assert "cleaned=1" in summary
    assert "skipped=0" in summary
    assert "failed=0" in summary


def test_summary_counts_skipped(capsys):
    """Refused (system path) entries increment skipped, not cleaned."""
    reg = CleanupRegistry()
    reg.add_remote(MagicMock(), "/etc")
    reg.add_local(Path(r"C:\Windows"))
    reg.cleanup()
    summary = reg.summary()
    assert "skipped=2" in summary
    assert "cleaned=0" in summary
    assert "failed=0" in summary


def test_summary_tracks_skipped_paths(capsys):
    reg = CleanupRegistry()
    reg.add_remote(MagicMock(), "/etc")
    reg.cleanup()
    assert any(p == "remote:/etc" for p in reg.last_skipped_paths)


def test_summary_dry_run_counted(capsys):
    reg = CleanupRegistry()
    reg.add_local(Path("/tmp/nonexistent-but-allowed-path"))
    # Note: not relying on actual cleanup; dry_run=True keeps file alive.
    p = Path("/tmp") / ("ssh-remote-" + run_id())
    p.mkdir(parents=True, exist_ok=True)
    reg2 = CleanupRegistry()
    reg2.add_local(p)
    reg2.cleanup(dry_run=True)
    summary = reg2.summary()
    assert "dry_run=1" in summary
    assert "cleaned=0" in summary


def test_summary_resets_between_cleanups(tmp_path):
    """Counters are zeroed at the start of each cleanup() invocation so a
    stale summary isn't returned across multiple calls."""
    p = tmp_path / "junk.txt"
    p.write_text("x")
    reg = CleanupRegistry()
    reg.add_local(p)
    reg.cleanup()  # first call: cleaned=1
    assert "cleaned=1" in reg.summary()
    p2 = tmp_path / "junk2.txt"
    p2.write_text("x")
    reg2 = CleanupRegistry()
    reg2.add_local(p2)
    reg2.cleanup()  # second call: cleaned=1 (not 2)
    assert "cleaned=1" in reg2.summary()


def test_summary_format_includes_all_counters(tmp_path):
    """Verify the canonical [CLEANUP-SUMMARY] format the main() prints."""
    junk = tmp_path / "junk.txt"
    junk.write_text("x")
    reg = CleanupRegistry()
    reg.add_local(junk)
    reg.cleanup()
    s = reg.summary()
    assert s.startswith("[CLEANUP-SUMMARY]")
    for k in ("cleaned=", "skipped=", "failed=", "dry_run="):
        assert k in s, f"missing {k} in summary: {s}"
