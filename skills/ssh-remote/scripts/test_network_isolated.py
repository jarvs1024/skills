# Tests for network_isolated internal-mirror whitelist.
from ssh_ops import (
    _is_internal_host,
    _extract_urls,
    _extract_host_from_url,
    _extract_bare_hosts,
    _all_internal_targets,
    _command_needs_public_network,
)


# --- _is_internal_host --- #

def test_is_internal_rfc1918_ipv4():
    assert _is_internal_host("10.0.0.1")
    assert _is_internal_host("172.16.5.10")
    assert _is_internal_host("192.168.1.100")


def test_is_internal_loopback():
    assert _is_internal_host("127.0.0.1")
    assert _is_internal_host("localhost")
    assert _is_internal_host("0.0.0.0")


def test_is_internal_suffix():
    assert _is_internal_host("repo.corp")
    assert _is_internal_host("pypi.internal")
    assert _is_internal_host("artifacts.lan")
    assert _is_internal_host("npm.intranet")
    assert _is_internal_host("Pypi.INTERNAL")  # case-insensitive


def test_is_internal_public_domain():
    assert not _is_internal_host("pypi.org")
    assert not _is_internal_host("github.com")
    assert not _is_internal_host("8.8.8.8")


def test_is_internal_edge_cases():
    assert not _is_internal_host("")
    assert not _is_internal_host("not-a-host")
    # URL with userinfo/port
    assert _is_internal_host("user@10.0.0.1:8080")
    assert not _is_internal_host("user@pypi.org:443")


# --- _extract_urls --- #

def test_extract_urls_basic():
    assert _extract_urls("curl http://10.0.0.5:8080/x") == ["http://10.0.0.5:8080/x"]
    assert _extract_urls("curl https://github.com") == ["https://github.com"]


def test_extract_urls_multiple():
    cmd = "wget https://a.com/x ftp://b.local/file ssh://git@c.com/repo"
    urls = _extract_urls(cmd)
    assert len(urls) == 3
    assert "https://a.com/x" in urls
    assert "ftp://b.local/file" in urls
    assert "ssh://git@c.com/repo" in urls


def test_extract_urls_none():
    assert _extract_urls("yum install htop") == []
    assert _extract_urls("") == []


# --- _extract_host_from_url --- #

def test_extract_host_simple():
    assert _extract_host_from_url("https://github.com/x") == "github.com"
    assert _extract_host_from_url("http://10.0.0.5:8080/x") == "10.0.0.5"
    assert _extract_host_from_url("ssh://git@github.com/repo") == "github.com"


def test_extract_host_invalid():
    assert _extract_host_from_url("not-a-url") == ""
    assert _extract_host_from_url("") == ""


# --- _command_needs_public_network --- #

def test_needs_public_returns_tuple():
    result = _command_needs_public_network("uname -a")
    assert result == (False, "")


def test_needs_public_explicit_public_url():
    needs, reason = _command_needs_public_network("curl https://github.com")
    assert needs is True
    assert "github.com" in reason


def test_needs_public_explicit_internal_url():
    needs, reason = _command_needs_public_network("curl http://10.0.0.5:8080/x")
    assert needs is False


def test_needs_public_no_url_keyword_conservative():
    # Keyword without URL, no client -> deferred to post-build re-check.
    needs, reason = _command_needs_public_network("yum install -y htop")
    assert needs is False
    assert reason == ""


def test_needs_public_safe_command():
    needs, reason = _command_needs_public_network("uname -a")
    assert needs is False
    assert reason == ""


def test_needs_public_allow_internal_mirror_bypasses():
    needs, reason = _command_needs_public_network(
        "curl https://github.com", allow_internal_mirror=True
    )
    assert needs is False
    assert reason == ""


def test_needs_public_empty_command():
    needs, reason = _command_needs_public_network("")
    assert needs is False
    assert reason == ""


def test_needs_public_pip_internal_index_allowed():
    needs, reason = _command_needs_public_network(
        "pip install -i http://pypi.corp/simple requests"
    )
    assert needs is False


def test_needs_public_pip_public_index_blocked():
    needs, reason = _command_needs_public_network(
        "pip install -i https://pypi.org/simple requests"
    )
    assert needs is True


def test_needs_public_mixed_urls_any_public_blocks():
    needs, reason = _command_needs_public_network(
        "wget http://internal.corp/file1 https://github.com/file2"
    )
    assert needs is True
    assert "github.com" in reason


def test_needs_public_ssh_internal_allowed():
    needs, reason = _command_needs_public_network(
        "git clone ssh://git@gitlab.internal/repo"
    )
    assert needs is False


# --- _extract_bare_hosts / _all_internal_targets --- #
# Fix for the user-reported false positives: `ping 10.20.68.86` and
# `ssh user@gitlab.internal` should not fall through to mirror probe when
# the target is internal.

def test_extract_bare_hosts_ipv4():
    assert _extract_bare_hosts("ping 10.0.0.1") == ["10.0.0.1"]
    assert _extract_bare_hosts("ping 10.20.68.86") == ["10.20.68.86"]


def test_extract_bare_hosts_user_at_ip():
    assert _extract_bare_hosts("ssh user@10.0.0.5") == ["10.0.0.5"]
    assert _extract_bare_hosts("scp f user@10.0.0.5:/x /y") == ["10.0.0.5"]


def test_extract_bare_hosts_private_suffix():
    assert _extract_bare_hosts("ssh user@gitlab.internal") == ["gitlab.internal"]
    assert _extract_bare_hosts("ssh user@fileserver.corp") == ["fileserver.corp"]


def test_extract_bare_hosts_skips_filesystems():
    # Filesystem paths must not be parsed as hostnames.
    assert _extract_bare_hosts("rm -rf /tmp/foo.tar.gz") == []
    assert _extract_bare_hosts("yum install -y foo") == []
    assert _extract_bare_hosts("") == []


def test_extract_bare_hosts_dev_tcp():
    """bash /dev/tcp/<host>/<port> is a valid internal-host bare target."""
    assert _extract_bare_hosts("/dev/tcp/10.0.0.5/22") == ["10.0.0.5"]


def test_all_internal_targets_internal_only():
    ok, hosts = _all_internal_targets("ping 10.20.68.86")
    assert ok is True
    assert hosts == ["10.20.68.86"]


def test_all_internal_targets_mixed_public_falls_through():
    """`ping 10.0.0.1 8.8.8.8` has a public target -> not internal-only."""
    ok, _ = _all_internal_targets("ping 10.0.0.1 8.8.8.8")
    assert ok is False


def test_all_internal_targets_empty_command():
    ok, hosts = _all_internal_targets("")
    assert ok is False
    assert hosts == []


# --- _command_needs_public_network: bare-target shortcut --- #

def test_ping_internal_ip_short_circuits():
    """Bare-IPv4 path: keyword triggers, no URL, all internal -> allow."""
    needs, reason = _command_needs_public_network("ping 10.20.68.86")
    assert needs is False
    assert reason == ""


def test_ssh_user_at_internal_hostname_short_circuits():
    needs, reason = _command_needs_public_network("ssh user@gitlab.internal")
    assert needs is False


def test_scp_user_at_internal_ip_short_circuits():
    needs, _ = _command_needs_public_network("scp f.tar user@10.0.0.5:/tmp/")
    assert needs is False


def test_rsync_internal_target_short_circuits():
    needs, _ = _command_needs_public_network(
        "rsync -avz user@storage.internal:/data /backup"
    )
    assert needs is False


def test_nslookup_internal_suffix_short_circuits():
    needs, _ = _command_needs_public_network("nslookup fileserver.corp")
    assert needs is False


def test_ping_public_ip_falls_through_to_probe():
    """8.8.8.8 is extracted but not internal -> falls through. client=None
    returns (False, '') (deferred to post-build re-check), not denied."""
    needs, _ = _command_needs_public_network("ping 8.8.8.8")
    assert needs is False


def test_ssh_public_hostname_falls_through():
    """`ssh user@evil.com` has no private suffix, no IP -> nothing extracted,
    falls through to mirror probe (deferred without client)."""
    needs, _ = _command_needs_public_network("ssh user@evil.com")
    assert needs is False
