import tempfile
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

    def test_blocks_sibling_directory_with_matching_prefix(self):
        """A sibling directory whose name starts with the repo root's name
        (e.g. /tmp/repo vs /tmp/repo-evil) must not pass containment via a
        naive string-prefix check."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir) / "repo"
            sibling = Path(tmpdir) / "repo-evil"
            root.mkdir()
            sibling.mkdir()
            (sibling / "secrets.txt").write_text("secret")

            result = resolve_repo_path(root, "../repo-evil/secrets.txt")

            self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
