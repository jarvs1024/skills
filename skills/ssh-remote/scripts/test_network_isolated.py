# Tests for network_isolated internal-mirror whitelist.
from ssh_ops import (
    _is_internal_host,
    _extract_urls,
    _extract_host_from_url,
    _extract_bare_hosts,
    _all_internal_targets,
    _is_internal_host_with_cfg,
    _extract_inline_mirror_sources,
    _command_needs_public_network,
    _build_client,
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


# --- v4.4: cfg-driven internal_hosts whitelist --- #

def test_is_internal_host_with_cfg_whitelist_exact():
    """User-listed hostnames are accepted as internal."""
    assert _is_internal_host_with_cfg("gitlab.corp", ["gitlab.corp"]) is True
    assert _is_internal_host_with_cfg("internal-docker", ["internal-docker"]) is True


def test_is_internal_host_with_cfg_subdomain():
    """Sub.host of cfg entry also matches."""
    assert _is_internal_host_with_cfg("api.gitlab.corp", ["gitlab.corp"]) is True


def test_is_internal_host_with_cfg_no_match():
    assert _is_internal_host_with_cfg("evil.com", ["gitlab.corp"]) is False
    assert _is_internal_host_with_cfg("foo.bar", []) is False


def test_is_internal_host_with_cfg_case_insensitive():
    assert _is_internal_host_with_cfg("GITLAB.CORP", ["gitlab.corp"]) is True


# --- v4.4: inline mirror-source extraction --- #

def test_extract_inline_mirror_sources_pip_index():
    assert _extract_inline_mirror_sources("pip install -i http://gitlab.corp/simple foo") \
        == ["http://gitlab.corp/simple"]


def test_extract_inline_mirror_sources_pip_index_url():
    assert _extract_inline_mirror_sources(
        "pip3 install --index-url http://pypi.corp/requests foo"
    ) == ["http://pypi.corp/requests"]


def test_extract_inline_mirror_sources_npm_registry():
    assert _extract_inline_mirror_sources(
        "npm install --registry=http://npm.corp/ lodash"
    ) == ["http://npm.corp/"]


def test_extract_inline_mirror_sources_helm_repo():
    assert _extract_inline_mirror_sources(
        "helm install --repo http://chart.internal/app"
    ) == ["http://chart.internal/app"]


def test_extract_inline_mirror_sources_terraform_backend():
    assert _extract_inline_mirror_sources(
        "terraform init -backend=s3://tfstate.internal/path"
    ) == ["s3://tfstate.internal/path"]


def test_extract_inline_mirror_sources_kubectl_context():
    assert _extract_inline_mirror_sources(
        "kubectl --context internal-cluster get nodes"
    ) == ["internal-cluster"]
    assert _extract_inline_mirror_sources(
        "kubectl config use-context staging.corp"
    ) == ["staging.corp"]


def test_extract_inline_mirror_sources_docker_pull_host():
    out = _extract_inline_mirror_sources("docker pull internal-docker.corp/foo:tag")
    assert out == ["internal-docker.corp"]


def test_extract_inline_mirror_sources_empty():
    assert _extract_inline_mirror_sources("") == []
    assert _extract_inline_mirror_sources("rm -rf /tmp/foo.tar.gz") == []


# --- v4.4: end-to-end network_isolated with cfg.hosts.internal_hosts --- #

def test_pip_install_inline_mirror_allowed_via_cfg():
    """pip install -i http://gitlab.corp/foo with internal_hosts=['gitlab.corp']
    is treated as internal-only (no public URL, no probe needed)."""
    needs, _ = _command_needs_public_network(
        "pip install -i http://gitlab.corp/simple requests",
        cfg_internal_hosts=["gitlab.corp"],
    )
    assert needs is False


def test_helm_install_inline_mirror_allowed():
    needs, _ = _command_needs_public_network(
        "helm install --repo http://chart.corp/cluster1 my-release",
        cfg_internal_hosts=["chart.corp"],
    )
    assert needs is False


def test_docker_pull_cfg_host_allowed():
    needs, _ = _command_needs_public_network(
        "docker pull internal-docker.corp/foo:tag",
        cfg_internal_hosts=["internal-docker.corp"],
    )
    assert needs is False


def test_pip_install_inline_mirror_public_blocked():
    """If -i URL points to a public host (not in cfg whitelist), still blocked."""
    needs, _ = _command_needs_public_network(
        "pip install -i https://pypi.org/simple requests",
    )
    assert needs is True


# --- v4.4: known_hosts preservation regression --- #
# On Windows + Git Bash, paramiko's load_system_host_keys() resolves ~/.ssh/
# known_hosts via os.path.expanduser which can land on a *different* path
# than Path.home()/.ssh. The fix in _build_client pins both load and save to
# the same Path.home()-derived kh_file, so save() doesn't truncate previously-
# known hosts to just the newly-trusted one.
_DUMMY_KH_LINE = None  # filled by a fixture below


def test_known_hosts_save_preserves_existing_entries(tmp_path):
    """HostKeys.save() must preserve previously-loaded entries.

    This is the contract that breaks when load and save target different
    files: a successful connect with --trust-host calls save() which
    truncates the file (mode='w') before writing the in-memory collection.
    If load had previously populated the in-memory HostKeys from the same
    file, all original entries are still there and get rewritten.
    """
    import paramiko
    from paramiko.hostkeys import HostKeys

    kh_file = tmp_path / "known_hosts"
    ssh_dir = tmp_path / ".ssh"
    ssh_dir.mkdir(exist_ok=True)
    key = paramiko.RSAKey.generate(1024)
    kh_file.write_text(
        "existing.example.com ssh-rsa " + key.get_base64() + "\n"
    )

    hk = HostKeys()
    hk.load(str(kh_file))
    assert len(hk) == 1, "pre-load count"

    hk.add("new.example.com", "ssh-rsa", key)
    hk.save(str(kh_file))

    hk2 = HostKeys()
    hk2.load(str(kh_file))
    assert len(hk2) == 2, (
        f"save() must preserve loaded entries; got {len(hk2)}, "
        f"would have been 1 (truncated to just the new entry)"
    )


def test_build_client_pins_known_hosts_to_path_home(monkeypatch, tmp_path):
    """_build_client must load + save known_hosts using Path.home()/.ssh,
    not os.path.expanduser which can diverge on Windows + Git Bash.
    """
    # Force Path.home() to our temp dir.
    monkeypatch.setattr(
        "ssh_ops.Path.home", staticmethod(lambda: tmp_path)
    )

    loaded_files: list[str] = []

    class _StubClient:
        def __init__(self):
            self._hk = []
        def load_host_keys(self, path):
            loaded_files.append(str(path))
        def load_system_host_keys(self):
            loaded_files.append("system:")
        def set_missing_host_key_policy(self, _p):
            pass
        def get_host_keys(self):
            return _StubHostKeys()
        def connect(self, **_kw):
            pass
        def close(self):
            pass

    class _StubHostKeys:
        def save(self, _path):
            pass

    import paramiko
    monkeypatch.setattr(paramiko, "SSHClient", _StubClient)
    monkeypatch.setattr(paramiko, "RejectPolicy", lambda: object())

    target = {"host": "1.2.3.4", "port": 22, "user": "u", "password": "p", "key_file": None}
    class _A: pass
    a = _A(); a.timeout = 5; a.trust_host = False; a.insecure = False
    a.host_key = None
    _build_client(target, a)

    expected = str(tmp_path / ".ssh" / "known_hosts")
    assert expected in loaded_files, (
        f"_build_client must load from {expected}, got {loaded_files}"
    )
