import unittest
from pathlib import Path

from scripts.webapp_paths import resolve_repo_path


class TestResolveRepoPath(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).resolve().parent.parent

    def test_resolves_path_inside_repo(self):
        result = resolve_repo_path(self.root, "data/README.md")
        self.assertEqual(result, (self.root / "data/README.md").resolve())

    def test_blocks_path_traversal_outside_repo(self):
        result = resolve_repo_path(self.root, "../../etc/passwd")
        self.assertIsNone(result)

    def test_blocks_absolute_path_outside_repo(self):
        result = resolve_repo_path(self.root, "/etc/passwd")
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
