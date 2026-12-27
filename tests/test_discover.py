import unittest
from unittest.mock import patch
from blockconsole.providers import Modrinth, CurseForge, Project


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.project = Project("abc123", "Example", "Summary", "https://example.test")

    @patch("blockconsole.providers.request")
    def test_modrinth_readme_and_compatibility(self, request):
        request.return_value = {"body": "# Example", "game_versions": ["1.21.11"],
                                "loaders": ["fabric"], "categories": ["utility"],
                                "followers": 42, "client_side": "optional"}
        details = Modrinth().details(self.project)
        self.assertEqual(details.body, "# Example")
        self.assertFalse(details.html)
        self.assertEqual(details.loaders, ("fabric",))
        self.assertEqual(details.followers, 42)
        request.assert_called_once()

    @patch("blockconsole.providers.request")
    def test_curseforge_description(self, request):
        request.side_effect = [
            {"data": {"latestFilesIndexes": [{"gameVersion": "1.21.11"}],
                      "categories": [{"name": "Utility"}]}},
            {"data": "<h1>Example</h1>"},
        ]
        details = CurseForge("test-key").details(self.project)
        self.assertTrue(details.html)
        self.assertEqual(details.body, "<h1>Example</h1>")
        self.assertEqual(details.versions, ("1.21.11",))

    @patch("blockconsole.providers.request")
    def test_modrinth_sort(self, request):
        request.return_value = {"hits": []}
        Modrinth().search("example", "mod", "1.21.11", "Fabric", "Downloads")
        self.assertIn("index=downloads", request.call_args.args[0])


if __name__ == "__main__":
    unittest.main()

