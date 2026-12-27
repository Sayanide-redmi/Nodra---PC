"""Provision Java servers in a new staging directory."""
from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import secrets
import shutil
import subprocess
import tempfile
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET
import zipfile
from uuid import uuid4
from .profiles import Profile
from .processes import NO_WINDOW
from .storage import write_motd

MANIFEST = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
FABRIC = "https://meta.fabricmc.net/v2"
QUILT = "https://meta.quiltmc.org/v3"
FORGE = "https://maven.minecraftforge.net/net/minecraftforge/forge"
NEO = "https://maven.neoforged.net/releases/net/neoforged/neoforge"
QUILT_INSTALLER = "https://maven.quiltmc.org/repository/release/org/quiltmc/quilt-installer"
UA = "Nodra/1.0 (https://github.com/Sayanide-redmi/Nodra---PC)"

DEFAULTS = {
    "gamemode": "survival", "difficulty": "normal", "hardcore": False, "pvp": True,
    "max-players": 20, "level-name": "world", "level-seed": "", "level-type": "minecraft:normal",
    "generate-structures": True, "allow-flight": False, "spawn-animals": True,
    "spawn-monsters": True, "spawn-npcs": True, "enable-command-block": False,
    "force-gamemode": False, "view-distance": 10, "simulation-distance": 10, "server-port": 25565,
    "spawn-protection": 16, "max-world-size": 29999984, "entity-broadcast-range-percentage": 100,
    "player-idle-timeout": 0, "max-tick-time": 60000, "network-compression-threshold": 256,
}
CHOICES = {"gamemode": ["survival", "creative", "adventure", "spectator"],
           "difficulty": ["peaceful", "easy", "normal", "hard"],
           "level-type": ["minecraft:normal", "minecraft:flat", "minecraft:large_biomes",
                          "minecraft:amplified", "minecraft:single_biome_surface"]}
RANGES = {"max-players": (1, 1000), "server-port": (1, 65535), "view-distance": (2, 32), "simulation-distance": (2, 32),
          "spawn-protection": (0, 1000), "max-world-size": (1, 29999984),
          "entity-broadcast-range-percentage": (10, 1000), "player-idle-timeout": (0, 100000),
          "max-tick-time": (-1, 2147483647), "network-compression-threshold": (-1, 1000000)}


def get_bytes(url, limit=512 * 1024 * 1024):
    with urlopen(Request(url, headers={"User-Agent": UA}), timeout=45) as response:
        data = response.read(limit + 1)
    if len(data) > limit: raise ValueError("Download exceeds the size limit.")
    return data


def get_json(url):
    return json.loads(get_bytes(url, 32 * 1024 * 1024))


def maven_versions(base):
    root = ET.fromstring(get_bytes(base + "/maven-metadata.xml", 8 * 1024 * 1024))
    return [e.text for e in root.findall("./versioning/versions/version") if e.text]


def releases():
    return [v["id"] for v in get_json(MANIFEST)["versions"] if v["type"] == "release"]


def game_metadata(game):
    versions = get_json(MANIFEST)["versions"]
    entry = next((v for v in versions if v["id"] == game and v["type"] == "release"), None)
    if not entry: raise ValueError("This Minecraft release is unavailable.")
    data = get_bytes(entry["url"], 16 * 1024 * 1024)
    if entry.get("sha1") and hashlib.sha1(data).hexdigest() != entry["sha1"]:
        raise ValueError("Minecraft metadata checksum mismatch.")
    return json.loads(data)


def save_download(url, path, sha1=None):
    data = get_bytes(url)
    if sha1 and hashlib.sha1(data).hexdigest() != sha1:
        raise ValueError("Downloaded file checksum mismatch.")
    path.write_bytes(data)
    if path.suffix == ".jar" and not zipfile.is_zipfile(path):
        raise ValueError("Downloaded file is not a valid JAR.")


def download_paper(game, path, contact):
    if not contact.strip():
        raise ValueError("Enter a contact email or project URL for the Paper download service.")
    agent = f"BlockConsole/6.0 ({contact.strip()})"
    url = f"https://fill.papermc.io/v3/projects/paper/versions/{game}/builds"
    with urlopen(Request(url, headers={"User-Agent": agent}), timeout=45) as response:
        builds = json.load(response)
    stable = [b for b in builds if b.get("channel") == "STABLE"]
    if not stable:
        raise ValueError("Paper has no stable build for this Minecraft version.")
    build = max(stable, key=lambda b: int(b["id"]))
    artifact = build["downloads"]["server:default"]
    with urlopen(Request(artifact["url"], headers={"User-Agent": agent}), timeout=90) as response:
        data = response.read(512 * 1024 * 1024 + 1)
    if len(data) > 512 * 1024 * 1024:
        raise ValueError("Paper download exceeds the size limit.")
    checksum = artifact.get("checksums", {}).get("sha256") or artifact.get("sha256")
    if checksum and hashlib.sha256(data).hexdigest().lower() != checksum.lower():
        raise ValueError("Paper download checksum mismatch.")
    path.write_bytes(data)
    if not zipfile.is_zipfile(path):
        raise ValueError("Paper download is not a valid JAR.")


def download_velocity(path, progress):
    """Install the newest stable Velocity build and verify its published digest."""
    project = get_json("https://fill.papermc.io/v3/projects/velocity")
    groups = project.get("versions") or {}
    candidates = []
    for values in groups.values():
        for version in values or ():
            if isinstance(version, str) and "snapshot" not in version.lower():
                numbers = tuple(int(part) if part.isdigit() else 0 for part in version.split("."))
                candidates.append((numbers, version))
    for _, version in sorted(set(candidates), reverse=True):
        builds = get_json(f"https://fill.papermc.io/v3/projects/velocity/versions/{version}/builds")
        stable = next((build for build in builds if build.get("channel") == "STABLE"), None)
        artifact = (stable or {}).get("downloads", {}).get("server:default")
        if artifact and artifact.get("url"):
            progress(f"Downloading stable Velocity {version}…")
            url = artifact["url"]
            if not url.startswith("https://fill-data.papermc.io/"):
                raise ValueError("PaperMC returned an unexpected Velocity download address.")
            data = get_bytes(url)
            digest = (artifact.get("checksums") or {}).get("sha256")
            if not digest or hashlib.sha256(data).hexdigest().lower() != digest.lower():
                raise ValueError("Velocity download failed its SHA-256 integrity check.")
            path.write_bytes(data)
            if not zipfile.is_zipfile(path):
                raise ValueError("Velocity download is not a valid JAR.")
            return version
    raise ValueError("PaperMC has no stable Velocity build available.")


def java_major(java):
    p = subprocess.run([java, "-version"], capture_output=True, text=True, timeout=15, creationflags=NO_WINDOW)
    text = p.stderr + p.stdout
    match = re.search(r'(?:version\s+"|openjdk\s+)(\d+)(?:\.(\d+))?', text)
    if p.returncode or not match: raise ValueError("Could not determine the Java version.")
    return int(match.group(2) if match.group(1) == "1" else match.group(1))


def latest_stable(entries):
    if not entries: raise ValueError("No compatible loader version is available.")
    stable = [v for v in entries if v.get("stable")]
    if stable: return stable[0]["version"]
    releases = [v for v in entries if not re.search(r"(alpha|beta|rc|snapshot)", v["version"], re.I)]
    candidates = releases or entries
    return max(candidates, key=lambda v: tuple(int(n) for n in re.findall(r"\d+", v["version"])))["version"]


def installer_version(base):
    root = ET.fromstring(get_bytes(base + "/maven-metadata.xml", 8 * 1024 * 1024))
    return root.findtext("./versioning/release") or root.findtext("./versioning/latest")


def run_installer(java, jar, args, root, progress):
    log = root / ".blockconsole" / "install.log"
    log.parent.mkdir(exist_ok=True)
    progress("Running the official loader installer. This can take several minutes…")
    with log.open("wb") as out:
        result = subprocess.run([java, "-jar", str(jar), *args], cwd=root,
                                stdout=out, stderr=subprocess.STDOUT, timeout=1800, creationflags=NO_WINDOW)
    if result.returncode:
        tail = log.read_text(encoding="utf-8", errors="replace")[-3000:]
        raise RuntimeError(f"Installer exited with code {result.returncode}.\n{tail}")


@dataclass
class ServerSpec:
    parent: str
    name: str
    description: str
    motd: str
    game: str
    loader: str
    java: str = "java"
    min_gb: int = 2
    max_gb: int = 4
    icon: bytes | None = None
    properties: dict = field(default_factory=dict)
    eula: bool = False
    auto_java: bool = False
    paper_contact: str = ""


def private_java(root, major, progress):
    arch = {"AMD64": "x64", "X86_64": "x64", "ARM64": "aarch64"}.get(platform.machine().upper())
    if not arch: raise ValueError("No private Java runtime is available for this architecture.")
    progress(f"Downloading Eclipse Temurin Java {major}…")
    assets = get_json(f"https://api.adoptium.net/v3/assets/latest/{major}/hotspot"
                      f"?architecture={arch}&image_type=jre&os=windows&vendor=eclipse")
    if not assets: raise ValueError("No matching Eclipse Temurin runtime is available.")
    package = assets[0]["binary"]["package"]
    data = get_bytes(package["link"])
    if hashlib.sha256(data).hexdigest().lower() != package["checksum"].lower():
        raise ValueError("Java runtime checksum mismatch.")
    runtime = root / ".blockconsole" / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    archive = runtime / "runtime.zip"
    archive.write_bytes(data)
    with zipfile.ZipFile(archive) as z:
        for entry in z.infolist():
            destination = (runtime / entry.filename).resolve()
            if not destination.is_relative_to(runtime.resolve()):
                raise ValueError("Invalid runtime archive path.")
        z.extractall(runtime)
    archive.unlink()
    candidates = list(runtime.rglob("bin/java.exe"))
    if len(candidates) != 1: raise ValueError("The downloaded Java runtime is incomplete.")
    if java_major(str(candidates[0])) < major:
        raise ValueError("The downloaded Java runtime is older than required.")
    return candidates[0]


def validate_name(name):
    if not name.strip() or name != name.strip() or name in (".", "..") or re.search(r'[<>:"/\\|?*\x00-\x1f]', name):
        raise ValueError("Enter a valid Windows folder name.")
    if name.endswith(".") or name.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL", *[f"COM{i}" for i in range(1, 10)], *[f"LPT{i}" for i in range(1, 10)]}:
        raise ValueError("This name is reserved on Windows.")


def provision(spec, progress=lambda message: None):
    validate_name(spec.name)
    if spec.loader != "Velocity" and not spec.eula:
        raise ValueError("Accept the Minecraft EULA before creating the server.")
    parent = Path(spec.parent).resolve()
    parent.mkdir(parents=True, exist_ok=True)
    target = parent / spec.name
    if target.exists(): raise FileExistsError("A folder with this name already exists.")
    if not 1 <= spec.min_gb <= spec.max_gb <= 256: raise ValueError("Invalid RAM range.")
    progress("Checking Minecraft metadata and Java…")
    meta = game_metadata(spec.game) if spec.loader != "Velocity" else None
    required = 25 if spec.loader == "Velocity" else (meta.get("javaVersion") or {}).get("majorVersion", 8)
    if spec.loader != "Velocity" and "server" not in (meta.get("downloads") or {}):
        raise ValueError("This release has no dedicated server download.")
    stage = Path(tempfile.mkdtemp(prefix=".blockconsole-creating-", dir=parent))
    jar, launch = "server.jar", None
    try:
        try: compatible = java_major(spec.java) >= required
        except (FileNotFoundError, ValueError): compatible = False
        java, saved_java = spec.java, spec.java
        if not compatible:
            if not spec.auto_java:
                raise ValueError(f"Minecraft {spec.game} requires Java {required} or newer.")
            runtime = private_java(stage, required, progress)
            java = str(runtime)
            saved_java = str(runtime.relative_to(stage))
        if spec.loader == "Paper":
            progress("Downloading the Paper server…")
            download_paper(spec.game, stage / "server.jar", spec.paper_contact)
        elif spec.loader == "Velocity":
            download_velocity(stage / "velocity-server.jar", progress)
            jar = "velocity-server.jar"
            secret = secrets.token_urlsafe(32)
            (stage / "forwarding.secret").write_text(secret, encoding="utf-8")
            (stage / "velocity.toml").write_text(
                '# Managed by Nodra. You can edit this file from Files.\n'
                'config-version = "2.9"\n'
                'bind = "127.0.0.1:25577"\n'
                f'motd = {json.dumps(spec.motd, ensure_ascii=False)}\n'
                'show-max-players = 100\n'
                'online-mode = true\n'
                'force-key-authentication = true\n'
                'prevent-client-proxy-connections = false\n'
                'player-info-forwarding-mode = "modern"\n'
                'forwarding-secret-file = "forwarding.secret"\n'
                'announce-forge = true\n'
                'kick-existing-players = false\n'
                'ping-passthrough = "DESCRIPTION"\n'
                'enable-player-address-logging = false\n'
                '\n[servers]\n'
                'try = []\n', encoding="utf-8")
        if spec.loader in ("Vanilla", "Fabric"):
            progress("Downloading the official Minecraft server…")
            server = meta["downloads"]["server"]
            save_download(server["url"], stage / "server.jar", server.get("sha1"))
        if spec.loader == "Fabric":
            progress("Downloading the Fabric server launcher…")
            loader = latest_stable([x["loader"] for x in get_json(FABRIC + "/versions/loader/" + spec.game)])
            installer = latest_stable(get_json(FABRIC + "/versions/installer"))
            jar = "fabric-server-launch.jar"
            save_download(f"{FABRIC}/versions/loader/{spec.game}/{loader}/{installer}/server/jar", stage / jar)
        elif spec.loader == "Quilt":
            loader = latest_stable([x["loader"] for x in get_json(QUILT + "/versions/loader/" + spec.game)])
            version = installer_version(QUILT_INSTALLER)
            installer = stage / "quilt-installer.jar"
            save_download(f"{QUILT_INSTALLER}/{version}/quilt-installer-{version}.jar", installer)
            run_installer(java, installer, ["install", "server", spec.game, loader, "--download-server"], stage, progress)
            installer.unlink()
            # Quilt's CLI defaults to a "server" subdirectory.
            nested = stage / "server"
            if nested.is_dir():
                for item in nested.iterdir():
                    if (stage / item.name).exists(): raise FileExistsError("Quilt output conflicts with a staged file.")
                    item.rename(stage / item.name)
                nested.rmdir()
            jar = "quilt-server-launch.jar"
        elif spec.loader in ("Forge", "NeoForge"):
            if spec.loader == "Forge":
                versions = [v for v in maven_versions(FORGE) if v.startswith(spec.game + "-") and not any(t in v for t in ("beta", "alpha"))]
                if not versions: raise ValueError("Forge has no installer for this Minecraft release.")
                version = versions[-1]
                url = f"{FORGE}/{version}/forge-{version}-installer.jar"
                argfile = f"libraries/net/minecraftforge/forge/{version}/win_args.txt"
            else:
                parts = spec.game.split(".")
                if len(parts) < 2 or parts[0] != "1": raise ValueError("NeoForge version mapping is unavailable for this release.")
                prefix = f"{parts[1]}.{parts[2] if len(parts) > 2 else '0'}."
                versions = [v for v in maven_versions(NEO) if v.startswith(prefix) and "-" not in v]
                if not versions: raise ValueError("NeoForge has no stable installer for this Minecraft release.")
                version = versions[-1]
                url = f"{NEO}/{version}/neoforge-{version}-installer.jar"
                argfile = f"libraries/net/neoforged/neoforge/{version}/win_args.txt"
            installer = stage / "loader-installer.jar"
            progress("Downloading the official loader installer…")
            save_download(url, installer)
            run_installer(java, installer, ["--installServer"], stage, progress)
            installer.unlink()
            if (stage / argfile).is_file():
                launch, jar = ["@" + argfile, "nogui"], ""
            else:
                jars = sorted(stage.glob("*-server.jar"))
                if not jars: raise RuntimeError("Installer did not create a recognized server launcher.")
                jar = jars[0].name
        elif spec.loader not in ("Vanilla", "Paper", "Velocity"):
            raise ValueError("Unsupported loader.")
        if not launch and not (stage / jar).is_file(): raise RuntimeError("Server launcher was not created.")
        progress("Writing server settings…")
        if spec.loader != "Velocity":
            (stage / "eula.txt").write_text("eula=true\n", encoding="ascii")
            props = {**DEFAULTS, **spec.properties}
            from .storage import encode_property
            def prop(v): return str(v).lower() if isinstance(v, bool) else str(v)
            (stage / "server.properties").write_text(
                "".join(f"{k}={encode_property(prop(v))}\n" for k, v in props.items()), encoding="ascii")
            write_motd(stage, spec.motd)
            if spec.icon: (stage / "server-icon.png").write_bytes(spec.icon)
            (stage / ("plugins" if spec.loader == "Paper" else "mods")).mkdir(exist_ok=True)
        elif spec.icon:
            (stage / "server-icon.png").write_bytes(spec.icon)
        if spec.loader == "Velocity":
            (stage / "plugins").mkdir(exist_ok=True)
        profile = Profile(str(uuid4()), spec.name, str(target), jar, saved_java, spec.min_gb, spec.max_gb,
                          spec.description, launch, spec.loader)
        if target.exists(): raise FileExistsError("The destination folder was created during installation.")
        os.rename(stage, target)
        return profile
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise

