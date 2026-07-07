from __future__ import annotations

import shutil
import secrets
import stat
import time
from pathlib import Path, PurePosixPath
from typing import Any, List

_DENY_PREFIXES = frozenset({
    "/etc", "/usr", "/var", "/bin", "/sbin", "/lib", "/lib64",
    "/boot", "/proc", "/sys", "/dev", "/home", "/root",
})

# P2: 业务 staging 子目录白名单。`/home/workflow/.staging/`、`/opt/.staging/`、
# `/srv/staging/` 这些明确是工作区下的临时目录，允许清理。
_ALLOW_STAGING_SUFFIXES = (
    "/.staging/",
    "/staging/",
    "/.tmp/",
)


def run_id() -> str:
    return f"ssh-remote-{int(time.time() * 1000)}-{secrets.token_hex(2)}"


def is_safe_to_delete(path: str, force: bool = False) -> bool:
    """Return True only if the path is under an obviously temporary location.

    Remote paths (starting with '/') must be under /tmp/ OR a known staging
    subdirectory (e.g. /home/workflow/.staging/, /opt/.staging/).

    Local paths must not be Windows system directories or the user home itself.

    `force=True` skips _DENY_PREFIXES check (use for explicit user-authorized
    cleanup of system paths).
    """
    if path.startswith("/"):
        # Remote POSIX path
        p = PurePosixPath(path)
        if len(p.parts) <= 1:
            return False
        if ".." in p.parts:
            return False
        s = str(p)
        # P2: 业务 staging 子目录白名单。staging 路径直接放行
        in_staging = any(suffix in s for suffix in _ALLOW_STAGING_SUFFIXES)
        if in_staging:
            return True
        # 必须在 /tmp/ 下（除非 force=True 显式授权）
        if not s.startswith("/tmp/"):
            if not force:
                return False
            # force=True：跳过 /tmp/ 限制，但仍走 DENY 检查
        if not force:
            for prefix in _DENY_PREFIXES:
                if s.startswith(prefix + "/") or s == prefix:
                    return False
        return True
    # Local path: Windows-aware safety checks
    p = Path(path).expanduser().resolve()
    if len(p.parts) <= 1:
        return False
    if ".." in p.parts:
        return False
    s = str(p)
    lower = s.lower()
    # Reject user home directory itself
    try:
        home = str(Path.home().resolve())
        if s == home or lower == home.lower():
            return False
    except Exception:
        pass
    # Reject Windows system directories
    for sys_dir in (
        "c:\\windows", "c:\\program files", "c:\\program files (x86)",
        "c:\\users\\all users", "c:\\users\\public", "c:\\users\\default",
        "c:\\perflogs", "c:\\programdata",
    ):
        if lower == sys_dir or lower.startswith(sys_dir + "\\"):
            return False
    return True


class CleanupRegistry:
    def __init__(self) -> None:
        self.local_paths: List[Path] = []
        self.remote_paths: List[tuple[Any, str]] = []
        self.dry_run: bool = False
        # Per-invocation counters reset by `cleanup()` and consumed by `summary()`.
        self.last_cleaned: int = 0
        self.last_skipped: int = 0
        self.last_failed: int = 0
        self.last_dry_run: int = 0
        self.last_skipped_paths: List[str] = []
        self.last_failed_paths: List[str] = []

    def add_local(self, path: Path | str) -> None:
        self.local_paths.append(Path(path).expanduser().resolve())

    def add_remote(self, client, remote_path: str) -> None:
        self.remote_paths.append((client, remote_path))

    def cleanup(self, dry_run: bool = False, force: bool = False) -> None:
        self.dry_run = dry_run
        # Reset per-invocation counters so a stale summary isn't returned.
        self.last_cleaned = 0
        self.last_skipped = 0
        self.last_failed = 0
        self.last_dry_run = 0
        self.last_skipped_paths = []
        self.last_failed_paths = []
        self._cleanup_remote(force=force)
        self._cleanup_local(force=force)

    def summary(self) -> str:
        """Return a one-line summary of the last cleanup() invocation.

        Format: ``[CLEANUP-SUMMARY] cleaned=<n> skipped=<n> failed=<n> dry_run=<n>``
        Use after `cleanup()` to surface failures that were previously
        only printed as [WARN] lines (and lost in scrollback).
        """
        return (
            f"[CLEANUP-SUMMARY] cleaned={self.last_cleaned} "
            f"skipped={self.last_skipped} "
            f"failed={self.last_failed} "
            f"dry_run={self.last_dry_run}"
        )

    def _cleanup_remote(self, force: bool = False) -> None:
        for client, remote_path in self.remote_paths:
            if not is_safe_to_delete(remote_path, force=force):
                print(f"[WARN] refusing to clean remote system path: {remote_path}")
                self.last_skipped += 1
                self.last_skipped_paths.append(f"remote:{remote_path}")
                continue
            if self.dry_run:
                print(f"[DRY-RUN] would clean remote: {remote_path}")
                self.last_dry_run += 1
                continue
            try:
                sftp = client.open_sftp()
                _sftp_rm_r(sftp, remote_path)
                sftp.close()
                print(f"[CLEANUP] remote: {remote_path}")
                self.last_cleaned += 1
            except Exception as exc:
                print(f"[WARN] failed to clean remote {remote_path}: {exc}")
                self.last_failed += 1
                self.last_failed_paths.append(f"remote:{remote_path}")

    def _cleanup_local(self, force: bool = False) -> None:
        for p in reversed(self.local_paths):
            if not is_safe_to_delete(str(p), force=force):
                print(f"[WARN] refusing to clean local system path: {p}")
                self.last_skipped += 1
                self.last_skipped_paths.append(f"local:{p}")
                continue
            if self.dry_run:
                print(f"[DRY-RUN] would clean local: {p}")
                self.last_dry_run += 1
                continue
            try:
                if p.is_dir():
                    shutil.rmtree(p)
                else:
                    p.unlink()
                print(f"[CLEANUP] local: {p}")
                self.last_cleaned += 1
            except Exception as exc:
                print(f"[WARN] failed to clean local {p}: {exc}")
                self.last_failed += 1
                self.last_failed_paths.append(f"local:{p}")


def _sftp_rm_r(sftp, remote_path: str) -> None:
    try:
        sftp.remove(remote_path)
    except IOError:
        for entry in sftp.listdir_attr(remote_path):
            child = remote_path.rstrip("/") + "/" + entry.filename
            if stat.S_ISDIR(entry.st_mode):
                _sftp_rm_r(sftp, child)
            else:
                try:
                    sftp.remove(child)
                except IOError:
                    pass
        sftp.rmdir(remote_path)
