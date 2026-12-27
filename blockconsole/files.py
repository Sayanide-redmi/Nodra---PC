"""Local server file operations with staged writes and recoverable deletes."""
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import tempfile
from uuid import uuid4
import zipfile
from .storage import state_dir, write_json, read_json, safe_name

TEXT_EXT = {".txt", ".properties", ".json", ".yml", ".yaml", ".toml", ".cfg", ".conf",
            ".ini", ".mcfunction", ".md", ".log", ".xml", ".csv", ".sh", ".bat", ".ps1"}
MAX_EDIT = 2 * 1024 * 1024


def inside(root, path):
    original_root = Path(root).absolute()
    root = Path(root).resolve()
    path = Path(path)
    if not path.is_absolute(): path = root / path
    # Do not traverse links or Windows junctions in the managed tree.
    try: parts = path.relative_to(root).parts
    except ValueError:
        try: parts = path.relative_to(original_root).parts
        except ValueError: raise ValueError("Path is outside the server folder.")
    cursor = root
    for part in parts:
        if part == "..": raise ValueError("Parent traversal is unavailable.")
        cursor = cursor / part
        if cursor.is_symlink() or (hasattr(cursor, "is_junction") and cursor.is_junction()):
            raise ValueError("Linked files and folders are not managed here.")
    resolved = cursor.resolve()
    if not resolved.is_relative_to(root): raise ValueError("Path is outside the server folder.")
    return resolved


def managed(root, path):
    path = inside(root, path)
    root = Path(root).resolve()
    if path == root or path.is_relative_to(root / ".blockconsole"):
        raise ValueError("The server root and BlockConsole data cannot be changed here.")
    return path


def atomic_bytes(path, data):
    path = Path(path)
    with tempfile.NamedTemporaryFile("wb", dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    try: os.replace(temp, path)
    finally: temp.unlink(missing_ok=True)


def new_bytes(path, data):
    """Publish a complete new file without replacing an existing destination."""
    path = Path(path)
    with tempfile.NamedTemporaryFile("wb", dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.link(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def read_text(root, path):
    path = managed(root, path)
    if not path.is_file() or path.suffix.lower() not in TEXT_EXT or path.stat().st_size > MAX_EDIT:
        raise ValueError("This file is not supported by the text editor.")
    data = path.read_bytes()
    if b"\0" in data: raise ValueError("Binary files cannot be edited.")
    encoding = "utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8"
    try: text = data.decode(encoding)
    except UnicodeDecodeError:
        if path.suffix.lower() != ".properties": raise ValueError("This file is not UTF-8 text.")
        encoding = "latin-1"
        text = data.decode(encoding)
    return text, encoding, "\r\n" if b"\r\n" in data else "\n", data


def save_text(root, path, text, encoding, newline, original):
    path = managed(root, path)
    if path.read_bytes() != original: raise RuntimeError("The file changed on disk. Reopen it before saving.")
    if path.suffix.lower() == ".json": json.loads(text)
    data = text.replace("\r\n", "\n").replace("\n", newline).encode(encoding)
    if len(data) > MAX_EDIT: raise ValueError("The edited file exceeds the size limit.")
    backup = state_dir(root) / "file-backups"
    backup.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, backup / (uuid4().hex + "-" + path.name))
    atomic_bytes(path, data)


def create_folder(root, parent, name):
    path = managed(root, inside(root, parent) / safe_name(name))
    path.mkdir()
    return path


def trash(root, path):
    path = managed(root, path)
    base = state_dir(root) / "file-trash" / uuid4().hex
    base.mkdir(parents=True)
    write_json(base / "entry.json", {"path": str(path.relative_to(Path(root).resolve())), "name": path.name})
    path.rename(base / "payload")
    return base.name


def trash_entries(root):
    base = state_dir(root) / "file-trash"
    if not base.exists(): return []
    result = []
    for entry in base.iterdir():
        info = read_json(entry / "entry.json", {})
        if info and (entry / "payload").exists(): result.append((entry.name, info["path"]))
    return result


def restore(root, ident):
    safe_name(ident)
    base = state_dir(root) / "file-trash" / ident
    info = read_json(base / "entry.json", {})
    target = managed(root, info["path"])
    if target.exists(): raise FileExistsError("The original location is occupied.")
    if not target.parent.is_dir(): raise ValueError("The original parent folder no longer exists.")
    (base / "payload").rename(target)


def copy_file(source, target, overwrite=False):
    source, target = Path(source), Path(target)
    if source.resolve() == target.resolve(): raise ValueError("Source and destination are the same.")
    if target.exists() and not overwrite: raise FileExistsError("Destination already exists.")
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as f: temp = Path(f.name)
    try:
        shutil.copy2(source, temp)
        if target.exists() and not overwrite: raise FileExistsError("Destination already exists.")
        os.replace(temp, target)
    finally: temp.unlink(missing_ok=True)


def archive(root, source, target):
    source = managed(root, source)
    target = managed(root, target)
    if target.exists(): raise FileExistsError("Archive already exists.")
    if source.is_dir() and target.is_relative_to(source):
        raise ValueError("Place the archive outside the folder being archived.")
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as f: temp = Path(f.name)
    try:
        with zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as z:
            if source.is_file(): z.write(source, source.name)
            else:
                for directory, dirs, files in os.walk(source, followlinks=False):
                    directory = Path(directory)
                    dirs[:] = [d for d in dirs if not (directory / d).is_symlink()
                               and not (hasattr(directory / d, "is_junction") and (directory / d).is_junction())]
                    for name in files:
                        path = inside(root, directory / name)
                        z.write(path, str(path.relative_to(source.parent)))
        os.replace(temp, target)
    finally: temp.unlink(missing_ok=True)



def pending_trash(root):
    """Return queued, server-relative paths waiting for a safe move to trash."""
    raw = read_json(state_dir(root) / "pending-trash.json", [])
    result = []
    for item in raw:
        try:
            target = managed(root, item)
            result.append(str(target.relative_to(Path(root).resolve())).replace("\\", "/"))
        except (OSError, ValueError, TypeError):
            continue
    return result


def queue_trash(root, paths):
    path = state_dir(root) / "pending-trash.json"
    queued = read_json(path, [])
    if not isinstance(queued, list):
        queued = []
    safe = []
    for item in queued:
        try:
            safe.append(str(managed(root, item).relative_to(Path(root).resolve())).replace("\\", "/"))
        except (OSError, ValueError, TypeError):
            continue
    for item in paths:
        target = managed(root, item)
        if not target.exists():
            continue
        rel = str(target.relative_to(Path(root).resolve())).replace("\\", "/")
        if rel not in safe:
            safe.append(rel)
    write_json(path, safe)


def apply_pending_trash(root):
    """Move queued deletions individually; retain only paths that still fail."""
    path = state_dir(root) / "pending-trash.json"
    queued = read_json(path, [])
    if not isinstance(queued, list):
        raise ValueError("Invalid pending file deletion queue.")
    remaining = []
    for index, item in enumerate(queued):
        try:
            target = managed(root, item)
            if target.exists():
                trash(root, target)
        except (OSError, ValueError, RuntimeError):
            remaining.append(item)
        # Persist after each item so interruption cannot replay completed moves.
        write_json(path, remaining + queued[index + 1:])
    write_json(path, remaining)
    return len(queued) - len(remaining)
