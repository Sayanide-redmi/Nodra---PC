"""Resolve catalog-declared required dependencies before installing any files."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import os
import tempfile
from .providers import Dependency, download
from .storage import CONTENT_DIRS, state_dir, read_json, write_json, safe_name


@dataclass
class Entry:
    title: str
    file: object
    status: str = "Download"


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""): h.update(chunk)
    return h.hexdigest()


def resolve(adapter, provider, project, root_file, kind, game, loader, folder):
    if kind == "mod" and (not game or not loader):
        raise ValueError("Choose a game version and loader before downloading mods.")
    root = Path(folder)
    manifest = read_json(state_dir(root) / "content-manifest.json", {})
    pending = read_json(state_dir(root) / "pending.json", [])
    entries, seen, visiting = [], {}, set()
    def visit(title, file, pinned=""):
        key = file.project_id or file.filename
        if key in seen:
            if pinned and seen[key].version_id != pinned:
                raise ValueError("Conflicting required versions for " + title)
            return
        if len(seen) >= 100: raise ValueError("Dependency tree exceeds 100 projects.")
        seen[key] = file
        safe_name(file.filename)
        ident = provider + ":" + key
        target = root / CONTENT_DIRS[kind] / file.filename
        record = manifest.get(ident)
        status = "Download"
        if kind in ("mod", "plugin"):
            disabled = state_dir(root) / ("disabled-mods" if kind == "mod" else "disabled-plugins") / file.filename
            if disabled.exists() and not target.exists():
                raise ValueError(f"{title} is disabled. Enable it before continuing.")
        if record and record.get("filename") != file.filename:
            old = root / CONTENT_DIRS.get(record.get("kind"), CONTENT_DIRS[kind]) / safe_name(record["filename"])
            if old.exists() or any(x["name"] == record["filename"] for x in pending):
                raise ValueError(f"{title} has another version installed or queued. Remove it before continuing.")
        if target.exists():
            if record and record.get("sha256") == digest(target) and record.get("version") == file.version_id:
                status = "Installed"
            else:
                hashes = file.hashes
                algo = next((a for a in ("sha512", "sha1", "md5") if a in hashes), None)
                h = hashlib.new(algo) if algo else None
                if h:
                    with target.open("rb") as stream:
                        for chunk in iter(lambda: stream.read(1024*1024), b""): h.update(chunk)
                if not h or h.hexdigest().lower() != hashes[algo].lower():
                    raise ValueError(f"An unrelated or different file already exists: {file.filename}")
                status = "Installed"
        elif any(x["name"] == file.filename and x["kind"] == kind for x in pending):
            raise ValueError(f"{file.filename} is already queued. Restart the server before continuing.")
        if status == "Download" and not file.url:
            raise ValueError(f"{title} does not permit direct downloads.")
        entries.append(Entry(title, file, status))
        for dep in file.required:
            dep_key = dep.project_id
            if dep_key and dep_key in seen:
                if dep.version_id and seen[dep_key].version_id != dep.version_id:
                    raise ValueError(f"Conflicting required versions for {dep_key}.")
                continue
            name, child = adapter.dependency_file(dep, game, loader)
            visit(name, child, dep.version_id)
    visit(project.title, root_file)
    return entries


def fetch_plan(entries):
    payload, total = [], 0
    for entry in entries:
        if entry.status != "Download": continue
        data = download(entry.file)
        total += len(data)
        if total > 1024 * 1024 * 1024: raise ValueError("Combined downloads exceed 1 GB.")
        payload.append((entry, data))
    return payload


def commit_plan(folder, kind, provider, payload, defer):
    root, state = Path(folder), state_dir(folder)
    state.mkdir(parents=True, exist_ok=True)
    manifest_path = state / "content-manifest.json"
    pending_path = state / "pending.json"
    manifest = read_json(manifest_path, {})
    pending = read_json(pending_path, [])
    next_manifest, next_pending = dict(manifest), list(pending)
    created, pending_written = [], False
    try:
        with tempfile.TemporaryDirectory(prefix="bundle-", dir=state) as temp:
            for i, (entry, data) in enumerate(payload):
                file = entry.file
                name = safe_name(file.filename)
                target = root / CONTENT_DIRS[kind] / name
                if target.exists() or any(x["name"] == name and x["kind"] == kind for x in next_pending):
                    raise FileExistsError("Already installed or queued: " + name)
                stage = Path(temp) / str(i)
                stage.write_bytes(data)
                if defer:
                    from uuid import uuid4
                    token = uuid4().hex + ".part"
                    dest = state / "staging" / token
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    os.link(stage, dest)
                    created.append(dest)
                    next_pending.append({"stage": token, "kind": kind, "name": name})
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    os.link(stage, target)
                    created.append(target)
                key = provider + ":" + (file.project_id or name)
                next_manifest[key] = {"filename": name, "version": file.version_id, "kind": kind,
                                      "sha256": hashlib.sha256(data).hexdigest()}
            if defer:
                write_json(pending_path, next_pending)
                pending_written = True
            write_json(manifest_path, next_manifest)
    except BaseException:
        for path in created: path.unlink(missing_ok=True)
        if pending_written: write_json(pending_path, pending)
        raise

