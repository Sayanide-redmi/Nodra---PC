"""Server-local settings and reversible file operations."""
from pathlib import Path
import json
import re
import shutil
import tempfile
import os
import tomllib


def state_dir(folder):
    return Path(folder) / ".blockconsole"


def read_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        json.dump(data, f, ensure_ascii=False, indent=2)
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def safe_name(name):
    if not name or name in (".", "..") or any(c in name for c in "/\\:") or Path(name).name != name:
        raise ValueError("Invalid file name.")
    return name


def content_paths(root, kind):
    if kind not in ("mod", "plugin"): raise ValueError("Unknown content type.")
    plural = "mods" if kind == "mod" else "plugins"
    return root / plural, state_dir(root) / ("disabled-" + plural), state_dir(root) / (kind + "-state.json")


def list_mods(folder, kind="mod"):
    root = Path(folder)
    enabled, disabled, state = content_paths(root, kind)
    result = {}
    for directory, active in ((disabled, False), (enabled, True)):
        if directory.exists():
            for p in directory.glob("*.jar"):
                result[p.name] = active
    desired = read_json(state, {})
    return [(name, active, desired.get(name, active)) for name, active in sorted(result.items(), key=lambda x: x[0].lower())]


def request_mod(folder, name, enabled, apply_now, kind="mod"):
    safe_name(name)
    root = Path(folder)
    if not any(n == name for n, _, _ in list_mods(root, kind)):
        raise ValueError("Content no longer exists.")
    _, _, path = content_paths(root, kind)
    desired = read_json(path, {})
    desired[name] = bool(enabled)
    write_json(path, desired)
    if apply_now:
        apply_changes(root)


def apply_changes(folder):
    root = Path(folder)
    state = state_dir(root)
    from .files import apply_pending_trash
    apply_pending_trash(root)
    for kind in ("mod", "plugin"):
        enabled, disabled, desired_path = content_paths(root, kind)
        desired = read_json(desired_path, {})
        for name, active in desired.items():
            safe_name(name)
            source = (disabled if active else enabled) / name
            target = (enabled if active else disabled) / name
            if source.exists():
                if target.exists(): raise FileExistsError(f"Both copies exist: {name}")
                target.parent.mkdir(parents=True, exist_ok=True)
                source.rename(target)
        if desired_path.exists():
            write_json(desired_path, {})
    pending_path = state / "pending.json"
    pending = read_json(pending_path, [])
    for item in pending:
        name = safe_name(item["name"])
        kind = item["kind"]
        if kind not in CONTENT_DIRS:
            raise ValueError("Unknown content type.")
        source = state / "staging" / safe_name(item["stage"])
        target = root / CONTENT_DIRS[kind] / name
        if source.exists():
            if target.exists():
                raise FileExistsError(f"File already exists: {target}")
            target.parent.mkdir(parents=True, exist_ok=True)
            source.rename(target)
    if pending_path.exists():
        write_json(pending_path, [])


CONTENT_DIRS = {"mod": "mods", "plugin": "plugins", "resourcepack": "resourcepacks", "shader": "shaderpacks",
                "datapack": "world/datapacks", "modpack": "downloads"}


def install_file(folder, kind, name, data, defer):
    safe_name(name)
    if kind not in CONTENT_DIRS:
        raise ValueError("Unsupported content type.")
    root = Path(folder)
    target = root / CONTENT_DIRS[kind] / name
    if target.exists():
        raise FileExistsError(f"Already exists: {target}")
    if defer:
        from uuid import uuid4
        state = state_dir(root)
        stage = uuid4().hex + ".part"
        (state / "staging").mkdir(parents=True, exist_ok=True)
        pending_path = state / "pending.json"
        pending = read_json(pending_path, [])
        if any(x["name"] == name and x["kind"] == kind for x in pending):
            raise FileExistsError("This file is already queued.")
        (state / "staging" / stage).write_bytes(data)
        pending.append({"stage": stage, "kind": kind, "name": name})
        write_json(pending_path, pending)
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as f:
            f.write(data)


def decode_property(value):
    def sub(m):
        token = m.group(1)
        if token.startswith("u") and len(token) == 5:
            return chr(int(token[1:], 16))
        return {"n": "\n", "r": "\r", "t": "\t", "f": "\f"}.get(token, token)
    result = re.sub(r"\\(u[0-9a-fA-F]{4}|.)", sub, value)
    return result.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def encode_property(value):
    out = []
    for c in value:
        if c == "\\": out.append("\\\\")
        elif c == "\n": out.append("\\n")
        elif c == "\r": out.append("\\r")
        elif c == "\t": out.append("\\t")
        elif ord(c) < 32 or ord(c) > 126:
            raw = c.encode("utf-16-be")
            out.extend("\\u" + raw[i:i+2].hex() for i in range(0, len(raw), 2))
        else: out.append(c)
    return "".join(out)


def read_motd(folder):
    velocity = Path(folder) / "velocity.toml"
    if velocity.is_file():
        try:
            value = tomllib.loads(velocity.read_text(encoding="utf-8-sig")).get("motd")
            if isinstance(value, str): return value
        except (OSError, UnicodeError, tomllib.TOMLDecodeError):
            pass
    path = Path(folder) / "server.properties"
    if path.exists():
        for line in path.read_text(encoding="latin-1").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() == "motd":
                return decode_property(value)
    return "A Minecraft Server"


def write_motd(folder, value):
    velocity = Path(folder) / "velocity.toml"
    if velocity.is_file():
        lines = velocity.read_text(encoding="utf-8-sig").splitlines()
        table = next((i for i, line in enumerate(lines) if line.lstrip().startswith("[")), len(lines))
        match = next((i for i, line in enumerate(lines[:table]) if line.lstrip().startswith("motd =")), None)
        entry = "motd = " + json.dumps(value, ensure_ascii=False)
        if match is None:
            lines.insert(table, entry)
        else:
            lines[match] = entry
        from .files import atomic_bytes
        atomic_bytes(velocity, ("\n".join(lines).rstrip() + "\n").encode("utf-8"))
        return
    path = Path(folder) / "server.properties"
    lines = path.read_text(encoding="latin-1").splitlines() if path.exists() else []
    entry = "motd=" + encode_property(value)
    for i, line in enumerate(lines):
        if line.partition("=")[0].strip() == "motd":
            lines[i] = entry
            break
    else:
        lines.append(entry)
    path.write_bytes(("\n".join(lines) + "\n").encode("latin-1"))


def apply_appearance(folder):
    state = state_dir(folder)
    config = read_json(state / "appearance.json", {})
    presets = config.get("motds", [])
    if presets:
        index = int(config.get("index", 0)) % len(presets)
        write_motd(folder, presets[index])
        if config.get("rotate"):
            config["index"] = (index + 1) % len(presets)
            write_json(state / "appearance.json", config)
    icon = state / "server-icon.png"
    if icon.exists():
        shutil.copy2(icon, Path(folder) / "server-icon.png")

