import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from blockconsole.providers import Project, File, Dependency, Modrinth
from blockconsole.dependencies import resolve, commit_plan
from blockconsole.storage import apply_changes, read_json, state_dir


def make_file(project, version, deps=()):
    return File(version, project+".jar", "https://example.test/"+project, {}, project_id=project,
                version_id=version, required=deps, game_versions=("1.21.11",), loaders=("fabric",))


class Fake:
    def __init__(self):
        self.files = {"b": make_file("b","b1",(Dependency("c"),)),
                      "c": make_file("c","c1",(Dependency("a"),))}
    def dependency_file(self, dep, game, loader):
        return dep.project_id, self.files[dep.project_id]


class DependencyTests(unittest.TestCase):
    def test_nested_cycle_and_commit(self):
        with TemporaryDirectory() as root:
            a=make_file("a","a1",(Dependency("b"),))
            fake=Fake()
            fake.files["a"]=a
            project=Project("a","A","","")
            plan=resolve(fake,"Modrinth",project,a,"mod","1.21.11","Fabric",root)
            self.assertEqual([x.file.project_id for x in plan],["a","b","c"])
            commit_plan(root,"mod","Modrinth",[(x,x.file.project_id.encode()) for x in plan],False)
            self.assertTrue((Path(root)/"mods"/"c.jar").exists())
            again=resolve(fake,"Modrinth",project,a,"mod","1.21.11","Fabric",root)
            self.assertEqual([x.status for x in again],["Installed"]*3)

    def test_deferred_bundle(self):
        with TemporaryDirectory() as root:
            a=make_file("a","a1")
            plan=resolve(Fake(),"Modrinth",Project("a","A","",""),a,"mod","1.21.11","Fabric",root)
            commit_plan(root,"mod","Modrinth",[(plan[0],b"data")],True)
            self.assertFalse((Path(root)/"mods"/"a.jar").exists())
            apply_changes(root)
            self.assertEqual((Path(root)/"mods"/"a.jar").read_bytes(),b"data")

    def test_no_overwrite(self):
        with TemporaryDirectory() as root:
            mods=Path(root)/"mods"; mods.mkdir()
            (mods/"a.jar").write_bytes(b"existing")
            a=make_file("a","a1")
            with self.assertRaises(ValueError):
                resolve(Fake(),"Modrinth",Project("a","A","",""),a,"mod","1.21.11","Fabric",root)
            self.assertEqual((mods/"a.jar").read_bytes(),b"existing")

    def test_loader_required(self):
        with TemporaryDirectory() as root:
            with self.assertRaises(ValueError):
                resolve(Fake(),"Modrinth",Project("a","A","",""),make_file("a","a1"),"mod","1.21.11","",root)


if __name__ == "__main__": unittest.main()

