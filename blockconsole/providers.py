"""Modrinth and CurseForge catalog adapters."""
from dataclasses import dataclass
import hashlib
import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

USER_AGENT = "BlockConsole/3.0 (local Minecraft manager)"
MR = "https://api.modrinth.com/v2"
CF = "https://api.curseforge.com/v1"
LOADERS = {"Fabric": 4, "Forge": 1, "Quilt": 5, "NeoForge": 6}
PLATFORMS = {"fabric", "forge", "quilt", "neoforge", "paper", "spigot", "bukkit", "purpur", "folia", "velocity"}


def request(url, key=None, binary=False):
    headers = {"User-Agent": USER_AGENT, "Accept": "application/octet-stream" if binary else "application/json"}
    if key:
        headers["x-api-key"] = key
    try:
        with urlopen(Request(url, headers=headers), timeout=30) as response:
            limit = 512 * 1024 * 1024 if binary else 16 * 1024 * 1024
            data = response.read(limit + 1)
            if len(data) > limit:
                raise ValueError("Download exceeds the size limit.")
            return data if binary else json.loads(data)
    except HTTPError as exc:
        raise RuntimeError(f"Catalog returned HTTP {exc.code}. Check the selected provider and API key.") from exc
    except URLError as exc:
        raise RuntimeError(f"Catalog connection failed: {exc.reason}") from exc


def query(base, params):
    return base + "?" + urlencode({k: v for k, v in params.items() if v is not None and v != ""})


@dataclass
class Project:
    id: str
    title: str
    description: str
    url: str
    icon: str = ""
    cover: str = ""
    author: str = ""
    downloads: int = 0
    categories: tuple = ()
    loaders: tuple = ()
    client: str = ""
    server: str = ""
    updated: str = ""
    followers: int = 0


@dataclass(frozen=True)
class Dependency:
    project_id: str
    version_id: str = ""


@dataclass
class File:
    name: str
    filename: str
    url: str | None
    hashes: dict
    dependencies: str = ""
    project_id: str = ""
    version_id: str = ""
    required: tuple = ()
    game_versions: tuple = ()
    loaders: tuple = ()
    published: str = ""
    downloads: int = 0
    channel: str = ""


@dataclass(frozen=True)
class GalleryImage:
    url: str
    title: str = ""
    description: str = ""
    created: str = ""


def parse_gallery(items):
    result = []
    for item in items or ():
        if isinstance(item, str): item = {"url": item}
        url = item.get("url") or item.get("thumbnailUrl") or ""
        if url.startswith("https://"):
            result.append(GalleryImage(url, item.get("title") or "", item.get("description") or "",
                                       item.get("created") or item.get("dateCreated") or ""))
    return tuple(result)


@dataclass
class Details:
    body: str = ""
    html: bool = False
    versions: tuple = ()
    loaders: tuple = ()
    categories: tuple = ()
    followers: int = 0
    client: str = ""
    server: str = ""
    updated: str = ""
    gallery: tuple = ()


class Modrinth:
    def changelog(self, file):
        return request(MR + "/version/" + file.version_id).get("changelog") or ""

    @staticmethod
    def parse_file(version):
        files = version.get("files") or []
        if not files: return None
        f = next((item for item in files if item.get("primary")), files[0])
        deps = tuple(Dependency(str(d.get("project_id") or ""), str(d.get("version_id") or ""))
                     for d in version.get("dependencies", []) if d.get("dependency_type") == "required")
        return File(version.get("name") or version.get("version_number", ""), f["filename"], f.get("url"),
                    f.get("hashes", {}), ", ".join(d.project_id or d.version_id for d in deps),
                    version.get("project_id", ""), version.get("id", ""), deps,
                    tuple(version.get("game_versions") or ()), tuple(version.get("loaders") or ()),
                    version.get("date_published", ""), version.get("downloads", 0), version.get("version_type", ""))

    def dependency_file(self, dep, game, loader):
        if dep.version_id:
            data = request(MR + "/version/" + dep.version_id)
            if dep.project_id and data.get("project_id") != dep.project_id:
                raise ValueError("Dependency project and version do not match.")
            if game and game not in data.get("game_versions", []):
                raise ValueError("A required dependency does not support the selected game version.")
            allowed = {"paper", "spigot", "bukkit"} if loader == "Paper" else {loader.lower()}
            if loader and not allowed.intersection(data.get("loaders", [])):
                raise ValueError("A required dependency does not support the selected loader.")
            file = self.parse_file(data)
        else:
            if not dep.project_id: raise ValueError("A required dependency has no project or version ID.")
            files = self.files(Project(dep.project_id, "", "", ""), "mod", game, loader)
            file = next((f for f in files if f.channel == "release"), files[0] if files else None)
        if not file: raise ValueError("No compatible version exists for a required dependency.")
        project = request(MR + "/project/" + file.project_id)
        return project.get("title") or file.filename, file

    def details(self, project):
        data = request(MR + "/project/" + project.id)
        return Details(data.get("body") or "", False, tuple(data.get("game_versions") or ()),
                       tuple(data.get("loaders") or ()), tuple(data.get("categories") or ()),
                       data.get("followers") or 0, data.get("client_side") or "",
                       data.get("server_side") or "", data.get("updated") or "", parse_gallery(data.get("gallery")))

    def search_page(self, text, kind, game, loader, sort="Relevance", environment="Any", page=0):
        facets = [[f"project_type:{kind}"]]
        if game:
            facets.append([f"versions:{game}"])
        if kind == "plugin" and loader == "Paper":
            facets.append(["categories:paper", "categories:spigot", "categories:bukkit"])
        elif kind == "plugin" and loader == "Velocity":
            facets.append(["categories:velocity"])
        elif loader and kind == "mod":
            facets.append([f"categories:{loader.lower()}"])
        if environment in ("Client", "Server"):
            side = environment.lower() + "_side"
            facets.append([side + ":required", side + ":optional"])
        index = {"Relevance": "relevance", "Downloads": "downloads", "Recently updated": "updated"}[sort]
        page_size = 40
        data = request(query(MR + "/search", {"query": text, "facets": json.dumps(facets),
                                               "limit": page_size, "offset": max(0, page) * page_size,
                                               "index": index}))
        projects = [Project(x["project_id"], x["title"], x.get("description", ""),
                        "https://modrinth.com/" + x["project_type"] + "/" + x["slug"],
                        x.get("icon_url") or "", x.get("featured_gallery") or next(iter(x.get("gallery") or []), ""),
                        x.get("author") or "", x.get("downloads") or 0,
                        tuple(c for c in (x.get("display_categories") or ()) if c not in PLATFORMS),
                        tuple(c for c in (x.get("categories") or ()) if c in PLATFORMS), x.get("client_side") or "",
                        x.get("server_side") or "", x.get("date_modified") or "", x.get("follows") or 0)
                    for x in data["hits"]]
        total = int(data.get("total_hits") or 0)
        return projects, max(1, (total + page_size - 1) // page_size), total

    def search(self, text, kind, game, loader, sort="Relevance", environment="Any"):
        return self.search_page(text, kind, game, loader, sort, environment)[0]

    def files(self, project, kind, game, loader):
        params = {"include_changelog": "false"}
        if game: params["game_versions"] = json.dumps([game])
        if kind == "plugin" and loader == "Paper":
            params["loaders"] = json.dumps(["paper", "spigot", "bukkit"])
        elif kind == "plugin" and loader == "Velocity":
            params["loaders"] = json.dumps(["velocity"])
        elif loader and kind == "mod": params["loaders"] = json.dumps([loader.lower()])
        versions = request(query(MR + "/project/" + project.id + "/version", params))
        return [file for v in versions if (file := self.parse_file(v))]


class CurseForge:
    def changelog(self, file):
        data = request(CF + "/mods/" + file.project_id + "/files/" + file.version_id + "/changelog", self.key)
        return data.get("data") or ""

    @staticmethod
    def parse_file(f):
        hashes = {("sha1" if h["algo"] == 1 else "md5"): h["value"] for h in f.get("hashes", [])
                  if h["algo"] in (1, 2)}
        deps = tuple(Dependency(str(d["modId"])) for d in f.get("dependencies", []) if d.get("relationType") == 3)
        return File(f.get("displayName", f["fileName"]), f["fileName"], f.get("downloadUrl"), hashes,
                    ", ".join(d.project_id for d in deps), str(f.get("modId", "")), str(f.get("id", "")),
                    deps, tuple(f.get("gameVersions") or ()), (), f.get("fileDate", ""),
                    f.get("downloadCount", 0), {1:"release", 2:"beta", 3:"alpha"}.get(f.get("releaseType"), ""))

    def dependency_file(self, dep, game, loader):
        project = request(CF + "/mods/" + dep.project_id, self.key)["data"]
        files = self.files(Project(dep.project_id, project["name"], "", ""), "mod", game, loader)
        file = next((f for f in files if f.channel == "release"), files[0] if files else None)
        if not file: raise ValueError("No compatible version exists for " + project["name"])
        return project["name"], file

    def __init__(self, key):
        if not key.strip():
            raise ValueError("Enter a CurseForge API key first.")
        self.key = key.strip()
        self.classes = {}

    def details(self, project):
        base = CF + "/mods/" + project.id
        data = request(base, self.key).get("data") or {}
        body = request(base + "/description", self.key).get("data") or ""
        indexes = data.get("latestFilesIndexes") or []
        versions = tuple(dict.fromkeys(x["gameVersion"] for x in indexes if x.get("gameVersion")))
        return Details(body, True, versions, (), tuple(c["name"] for c in data.get("categories", []) if c.get("name")),
                       0, "", "", data.get("dateModified") or "", parse_gallery(data.get("screenshots")))

    def _class_id(self, kind):
        if not self.classes:
            data = request(query(CF + "/categories", {"gameId": 432, "classesOnly": "true"}), self.key)
            self.classes = {x["name"].lower(): x["id"] for x in data["data"]}
        names = {"mod": "mods", "plugin": "bukkit plugins", "resourcepack": "texture packs", "modpack": "modpacks",
                 "shader": "shaders", "datapack": "data packs"}
        if kind not in names or names[kind] not in self.classes:
            raise ValueError("This content type is unavailable from CurseForge's catalog.")
        return self.classes[names[kind]]

    def search_page(self, text, kind, game, loader, sort="Relevance", environment="Any", page=0):
        if kind == "plugin" and loader == "Velocity":
            raise ValueError("CurseForge does not provide a reliable Velocity plugin compatibility filter. Switch Source to Modrinth.")
        params = {"gameId": 432, "classId": self._class_id(kind), "searchFilter": text,
                  "gameVersion": game, "pageSize": 40, "index": max(0, page) * 40}
        if sort != "Relevance":
            params.update(sortField=2 if sort == "Downloads" else 3, sortOrder="desc")
        if kind == "mod" and loader in LOADERS:
            params["modLoaderType"] = LOADERS[loader]
        data = request(query(CF + "/mods/search", params), self.key)
        projects = [Project(str(x["id"]), x["name"], x.get("summary", ""), (x.get("links") or {}).get("websiteUrl", ""),
                        (x.get("logo") or {}).get("thumbnailUrl") or (x.get("logo") or {}).get("url", ""),
                        next((s.get("thumbnailUrl") or s.get("url", "") for s in (x.get("screenshots") or [])), ""),
                        ", ".join(a["name"] for a in (x.get("authors") or []) if a.get("name")),
                        x.get("downloadCount") or 0, tuple(c["name"] for c in x.get("categories", []) if c.get("name")),
                        (), "", "", x.get("dateModified") or  "") for x in data["data"]]
        total = int((data.get("pagination") or {}).get("totalCount") or 0)
        return projects, max(1, (total + 39) // 40), total

    def search(self, text, kind, game, loader, sort="Relevance", environment="Any"):
        return self.search_page(text, kind, game, loader, sort, environment)[0]

    def files(self, project, kind, game, loader):
        params = {"gameVersion": game, "pageSize": 50}
        if kind == "mod" and loader in LOADERS:
            params["modLoaderType"] = LOADERS[loader]
        data = request(query(CF + "/mods/" + project.id + "/files", params), self.key)
        return [self.parse_file(f) for f in data["data"]]


def download(file):
    if not file.url or urlparse(file.url).scheme != "https":
        raise ValueError("The author does not allow direct downloads. Use the project page.")
    data = request(file.url, binary=True)
    for algo in ("sha512", "sha1", "md5"):
        if algo in file.hashes:
            if hashlib.new(algo, data).hexdigest().lower() != file.hashes[algo].lower():
                raise ValueError("Downloaded file failed its integrity check.")
            break
    return data

