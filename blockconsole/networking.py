"""Velocity routing and Playit tunnel helpers for locally hosted servers."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import tomllib
from urllib.request import Request, urlopen

import psutil

from .storage import state_dir, read_json, write_json

GITHUB_API = "https://api.github.com/repos/playit-cloud/playit-agent/releases/latest"
PLAYIT_ASSET = "playit-gui-windows-x86_64-signed.exe"
MAX_AGENT_SIZE = 32 * 1024 * 1024


def _read_text(path):
    try:
        return Path(path).read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return ""


def _property_port(folder):
    for line in _read_text(Path(folder) / "server.properties").splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() == "server-port":
            try:
                port = int(value.strip())
                return port if 1 <= port <= 65535 else 25565
            except ValueError:
                break
    return 25565


def local_port(profile):
    """Return the server's local listening port (including Velocity's bind)."""
    if not profile:
        return 25565
    if profile.loader == "Velocity" or (Path(profile.folder) / "velocity.toml").is_file():
        for line in _read_text(Path(profile.folder) / "velocity.toml").splitlines():
            match = re.match(r"\s*bind\s*=\s*(['\"])(.*?)\1\s*(?:#.*)?$", line)
            if match:
                try:
                    port = int(match.group(2).rsplit(":", 1)[1])
                    return port if 1 <= port <= 65535 else 25577
                except (ValueError, IndexError):
                    break
        return 25577
    return _property_port(profile.folder)


def velocity_routes(profile):
    if not profile or profile.loader != "Velocity":
        return ()
    try:
        data = tomllib.loads((Path(profile.folder) / "velocity.toml").read_text(encoding="utf-8-sig"))
        servers = data.get("servers") or {}
        if not isinstance(servers, dict):
            return ()
        return tuple((name, address) for name, address in servers.items()
                     if name != "try" and isinstance(address, str))
    except (OSError, UnicodeError, tomllib.TOMLDecodeError):
        return ()


def _safe_backend_name(name, existing):
    base = re.sub(r"[^A-Za-z0-9_-]+", "-", name.strip()).strip("-_").lower() or "backend"
    if not base[0].isalpha():
        base = "server-" + base
    result = base[:48]
    index = 2
    while result in existing:
        suffix = f"-{index}"
        result = base[:48-len(suffix)] + suffix
        index += 1
    return result


def _set_root_toml_values(text, values):
    lines = text.splitlines()
    first_table = next((i for i, line in enumerate(lines) if re.match(r"\s*\[", line)), len(lines))
    for key, value in values.items():
        pattern = re.compile(r"^\s*" + re.escape(key) + r"\s*=")
        found = next((i for i, line in enumerate(lines[:first_table]) if pattern.match(line)), None)
        if found is None:
            lines.insert(first_table, f"{key} = {json.dumps(value)}")
            first_table += 1
        else:
            lines[found] = f"{key} = {json.dumps(value)}"
    return "\n".join(lines).rstrip() + "\n"


def _set_server_table(text, servers, try_names):
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if line.strip() == "[servers]"), None)
    if start is None:
        if lines and lines[-1].strip():
            lines.append("")
        start = len(lines)
        lines.append("[servers]")
        end = len(lines)
    else:
        end = next((i for i in range(start + 1, len(lines)) if re.match(r"\s*\[", lines[i])), len(lines))
    body = [f"{json.dumps(name)} = {json.dumps(address)}" for name, address in servers.items()]
    body.append("try = " + json.dumps(try_names))
    lines[start + 1:end] = body
    return "\n".join(lines).rstrip() + "\n"


def _set_paper_velocity_yaml(text, secret, online_mode):
    block = ["  velocity:", "    enabled: true", f"    online-mode: {str(bool(online_mode)).lower()}",
             f"    secret: {json.dumps(secret)}"]
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if re.match(r"^proxies:\s*(?:#.*)?$", line)), None)
    if start is None:
        if lines and lines[-1].strip():
            lines.append("")
        lines.extend(["proxies:", *block])
        return "\n".join(lines).rstrip() + "\n"

    root_end = next((i for i in range(start + 1, len(lines))
                     if lines[i].strip() and not lines[i].lstrip().startswith("#")
                     and not lines[i].startswith((" ", "\t"))), len(lines))
    velocity = next((i for i in range(start + 1, root_end)
                     if re.match(r"^  velocity:\s*(?:#.*)?$", lines[i])), None)
    if velocity is None:
        lines[root_end:root_end] = block
    else:
        end = next((i for i in range(velocity + 1, root_end)
                    if lines[i].strip() and not lines[i].lstrip().startswith("#")
                    and not lines[i].startswith("   ") and not lines[i].startswith("\t")), root_end)
        lines[velocity:end] = block
    return "\n".join(lines).rstrip() + "\n"


def _set_property_text(text, changes):
    lines = text.splitlines()
    for key, value in changes.items():
        pattern = re.compile(r"^\s*" + re.escape(key) + r"\s*=")
        indexes = [i for i, line in enumerate(lines) if pattern.match(line) and not line.lstrip().startswith("#")]
        if indexes:
            lines[indexes[0]] = f"{key}={value}"
            for duplicate in reversed(indexes[1:]):
                del lines[duplicate]
        else:
            lines.append(f"{key}={value}")
    return "\n".join(lines).rstrip() + "\n"


def _backup_and_replace(changes, root):
    roots = root if isinstance(root, dict) else {Path(path): Path(root) for path in changes}
    originals = {Path(path): Path(path).read_bytes() if Path(path).exists() else None for path in changes}
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for path, data in originals.items():
        if data is not None:
            backups = state_dir(roots.get(path, path.parent)) / "network-backups"
            backups.mkdir(parents=True, exist_ok=True)
            backup = backups / f"{path.name}.{stamp}.bak"
            suffix = 1
            while backup.exists():
                backup = backups / f"{path.name}.{stamp}-{suffix}.bak"
                suffix += 1
            backup.write_bytes(data)
    written = []
    try:
        for path, content in changes.items():
            path = Path(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile("wb", dir=path.parent, delete=False) as stream:
                temp = Path(stream.name)
                stream.write(content.encode("utf-8"))
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.replace(temp, path)
            finally:
                temp.unlink(missing_ok=True)
            written.append(path)
    except BaseException:
        for path in reversed(written):
            old = originals[path]
            if old is None:
                path.unlink(missing_ok=True)
            else:
                path.write_bytes(old)
        raise


def configure_paper_backend(proxy, backend):
    """Route a Paper backend through Velocity modern forwarding and loopback."""
    proxy_root, backend_root = Path(proxy.folder), Path(backend.folder)
    if proxy.loader != "Velocity":
        raise ValueError("Select a Velocity profile as the active server first.")
    if proxy_root.resolve() == backend_root.resolve():
        raise ValueError("A proxy cannot route to itself.")
    config = proxy_root / "velocity.toml"
    secret_path = proxy_root / "forwarding.secret"
    paper_config = backend_root / "config" / "paper-global.yml"
    properties = backend_root / "server.properties"
    if not config.is_file() or not secret_path.is_file():
        raise ValueError("The Velocity profile is missing velocity.toml or forwarding.secret.")
    if not paper_config.is_file():
        raise ValueError("Start this Paper backend once, then stop it so Paper can create config/paper-global.yml.")
    try:
        secret = secret_path.read_text(encoding="utf-8").strip()
        raw_config = config.read_text(encoding="utf-8-sig")
        parsed = tomllib.loads(raw_config)
    except (OSError, UnicodeError, tomllib.TOMLDecodeError) as exc:
        raise ValueError(f"Could not read Velocity configuration: {exc}") from exc
    if not secret or len(secret) < 32:
        raise ValueError("Velocity forwarding.secret is missing or too short.")
    if "servers" in parsed and not isinstance(parsed["servers"], dict):
        raise ValueError("Velocity's [servers] section is not a TOML table.")
    servers = dict(parsed.get("servers", {}))
    try_names = servers.pop("try", [])
    servers = {name: address for name, address in servers.items()
               if isinstance(name, str) and isinstance(address, str)}
    if not isinstance(try_names, list) or not all(isinstance(value, str) for value in try_names):
        try_names = []
    preferred_name = _safe_backend_name(backend.name, set())
    backend_name = preferred_name if preferred_name in servers else _safe_backend_name(backend.name, set(servers))
    backend_port = _property_port(backend_root)
    servers[backend_name] = f"127.0.0.1:{backend_port}"
    if backend_name not in try_names:
        try_names.append(backend_name)

    proxy_online_mode = bool(parsed.get("online-mode", True))
    velocity_text = _set_root_toml_values(raw_config, {
        "bind": f"127.0.0.1:{local_port(proxy)}",
        "online-mode": proxy_online_mode,
        "player-info-forwarding-mode": "modern",
        "forwarding-secret-file": "forwarding.secret",
    })
    velocity_text = _set_server_table(velocity_text, servers, try_names)
    paper_text = _set_paper_velocity_yaml(_read_text(paper_config), secret, proxy_online_mode)
    properties_text = _set_property_text(_read_text(properties), {
        "server-ip": "127.0.0.1", "online-mode": "false"})
    _backup_and_replace({config: velocity_text, paper_config: paper_text,
                         properties: properties_text}, {config: proxy_root,
                                                       paper_config: backend_root,
                                                       properties: backend_root})
    return backend_name, backend_port


def bind_profile_to_loopback(profile):
    """Restrict a directly tunnelled game server to the local machine."""
    if not profile:
        raise ValueError("Select a server first.")
    if profile.loader == "Velocity":
        raise ValueError("Velocity is already configured to bind to 127.0.0.1.")
    root = Path(profile.folder)
    path = root / "server.properties"
    if not path.is_file():
        raise ValueError("Start the server once, then stop it so server.properties exists.")
    content = _set_property_text(_read_text(path), {"server-ip": "127.0.0.1"})
    _backup_and_replace({path: content}, root)
    return _property_port(root)


def agent_path():
    base = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share"))
    return base / "BlockConsole" / "tunnel" / PLAYIT_ASSET


def tunnel_autostart(profile):
    if not profile:
        return False
    settings = read_json(state_dir(profile.folder) / "network.json", {})
    return bool(settings.get("playitAutoStart", False)) if isinstance(settings, dict) else False


def set_tunnel_autostart(profile, enabled):
    if not profile:
        return
    path = state_dir(profile.folder) / "network.json"
    settings = read_json(path, {})
    if not isinstance(settings, dict):
        settings = {}
    settings["playitAutoStart"] = bool(enabled)
    write_json(path, settings)


def download_playit_agent():
    """Fetch the signed Playit GUI from its official GitHub release and verify digest."""
    headers = {"User-Agent": "Nodra/1.0 (https://github.com/Sayanide-redmi/Nodra---PC)",
               "Accept": "application/vnd.github+json"}
    with urlopen(Request(GITHUB_API, headers=headers), timeout=30) as response:
        release = json.loads(response.read(2 * 1024 * 1024))
    asset = next((item for item in release.get("assets", ()) if item.get("name") == PLAYIT_ASSET), None)
    if not asset:
        raise ValueError("The latest official Playit release has no signed Windows x64 agent.")
    url = asset.get("browser_download_url", "")
    digest = asset.get("digest", "")
    if not url.startswith("https://github.com/playit-cloud/playit-agent/releases/download/") or not re.fullmatch(r"sha256:[0-9a-fA-F]{64}", digest):
        raise ValueError("Playit release metadata did not include a trusted download and SHA-256 digest.")
    if int(asset.get("size") or 0) > MAX_AGENT_SIZE:
        raise ValueError("The Playit agent is larger than the allowed download limit.")
    with urlopen(Request(url, headers={"User-Agent": "Nodra/1.0"}), timeout=90) as response:
        data = response.read(MAX_AGENT_SIZE + 1)
    if len(data) > MAX_AGENT_SIZE or hashlib.sha256(data).hexdigest().lower() != digest.split(":", 1)[1].lower():
        raise ValueError("The Playit agent failed its SHA-256 integrity check.")
    destination = agent_path()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("wb", dir=destination.parent, delete=False) as stream:
        temp = Path(stream.name)
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        os.replace(temp, destination)
    finally:
        temp.unlink(missing_ok=True)
    return destination


def agent_running(path=None):
    path = Path(path or agent_path())
    if not path.is_file():
        return False
    target = str(path.resolve()).casefold()
    for process in psutil.process_iter(("exe",)):
        try:
            executable = process.info.get("exe")
            if executable and str(Path(executable).resolve()).casefold() == target:
                return True
        except (psutil.Error, OSError, RuntimeError):
            continue
    return False


def launch_agent(path=None):
    path = Path(path or agent_path())
    if not path.is_file():
        raise FileNotFoundError("Download the signed Playit agent first.")
    if agent_running(path):
        return False
    subprocess.Popen([str(path)], cwd=str(path.parent), close_fds=True)
    return True


def stop_agent(path=None):
    path = Path(path or agent_path())
    target = str(path.resolve()).casefold()
    stopped = False
    for process in psutil.process_iter(("exe",)):
        try:
            executable = process.info.get("exe")
            if executable and str(Path(executable).resolve()).casefold() == target:
                process.terminate()
                stopped = True
        except (psutil.Error, OSError, RuntimeError):
            continue
    return stopped
