"""Persistent server profiles. Imported server folders are never copied or moved."""
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import tempfile
from uuid import uuid4


@dataclass
class Profile:
    id: str
    name: str
    folder: str
    jar: str = "server.jar"
    java: str = "java"
    min_gb: int = 2
    max_gb: int = 4
    description: str = ""
    launch_args: list[str] | None = None
    loader: str = ""
    join_address: str = ""

    @classmethod
    def create(cls, folder: str) -> "Profile":
        path = Path(folder).resolve()
        jars = sorted(p.name for p in path.glob("*.jar") if p.is_file())
        if not path.is_dir() or not jars:
            raise ValueError("Choose a folder containing a server JAR.")
        jar = "server.jar" if "server.jar" in jars else jars[0]
        lower_jar = jar.lower()
        loader = ("Velocity" if "velocity" in lower_jar or (path / "velocity.toml").is_file()
                  else "Paper" if lower_jar.startswith("paper") or ((path / "plugins").is_dir() and not (path / "mods").is_dir())
                  else "")
        return cls(str(uuid4()), path.name, str(path), jar, loader=loader)

    def validate(self) -> None:
        if not self.name.strip() or not self.java.strip():
            raise ValueError("Name and Java executable are required.")
        if not Path(self.folder).is_dir():
            raise ValueError("The server folder no longer exists.")
        if self.launch_args:
            for arg in self.launch_args:
                if arg.startswith("@") and not (Path(self.folder) / arg[1:]).is_file():
                    raise ValueError("The server's Java argument file does not exist.")
        else:
            if Path(self.jar).name != self.jar or not self.jar.lower().endswith(".jar"):
                raise ValueError("Select a JAR in the server folder.")
            if not (Path(self.folder) / self.jar).is_file():
                raise ValueError("The selected JAR does not exist.")
        if not 1 <= self.min_gb <= self.max_gb <= 256:
            raise ValueError("RAM must satisfy 1 ≤ minimum ≤ maximum ≤ 256 GB.")

    def command(self) -> list[str]:
        self.validate()
        launch = self.launch_args or ["-jar", self.jar, "nogui"]
        java = self.java
        if Path(java).parts and Path(java).parts[0] == ".blockconsole":
            java = str(Path(self.folder) / java)
        return [java, f"-Xms{self.min_gb}G", f"-Xmx{self.max_gb}G", *launch]


def is_paper(profile):
    if not profile: return False
    if profile.loader: return profile.loader == "Paper"
    root = Path(profile.folder)
    return profile.jar.lower().startswith("paper") or ((root / "plugins").is_dir() and not (root / "mods").is_dir())


def is_plugin_server(profile):
    return bool(profile and (is_paper(profile) or profile.loader == "Velocity"))


def default_path() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share"))
    return base / "BlockConsole" / "profiles.json"


class Store:
    def __init__(self, path: Path | None = None):
        self.path = path or default_path()

    def load(self) -> list[Profile]:
        if not self.path.exists():
            return []
        data = json.loads(self.path.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise ValueError("Invalid profile storage format.")
        return [Profile(**item) for item in data]

    def save(self, profiles: list[Profile]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps([asdict(p) for p in profiles], indent=2, ensure_ascii=False)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent,
                                         delete=False) as f:
            temp = Path(f.name)
            f.write(payload)
        try:
            os.replace(temp, self.path)
        finally:
            temp.unlink(missing_ok=True)

