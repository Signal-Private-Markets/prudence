"""Regression checks for isolated canonical publication; never deploys."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("build_pages", ROOT/"tools/build_pages.py")
pages = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pages)


class PublicationTests(unittest.TestCase):
    def test_artifact_keeps_legacy_bytes_and_isolates_schema_ids(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)/"site"
            pages.assemble(out)
            v1 = out/"open/core/v0.1"
            v2 = out/"open/core/v0.2"
            self.assertEqual({p.relative_to(v1).as_posix() for p in v1.rglob("*") if p.is_file()},
                             set(pages.V01_PATHS))
            for path in pages.V01_PATHS:
                self.assertEqual((v1/path).read_bytes(), pages.git_file(pages.V01_COMMIT, path))
            self.assertFalse((v1/"schema/v0.2").exists())
            self.assertFalse((v1/"examples/v0.2").exists())
            for file in pages.SCHEMAS:
                for ver, folder in (("0.1", v1), ("0.2", v2)):
                    doc = json.loads((folder/"schema"/file).read_bytes())
                    self.assertEqual(doc["$id"], f"https://prudence.signalprivatemarkets.com/open/core/v{ver}/schema/{file}")
            self.assertEqual(json.loads((v2/"publication.json").read_bytes())["status"],"local-test-only")
            self.assertFalse((v2/"schema/v0.2").exists())
            self.assertFalse((out/".git").exists())

    def test_workflow_is_manual_only_and_ci_runs_tests(self):
        release = (ROOT/".github/workflows/pages.yml").read_text()
        ci = (ROOT/".github/workflows/ci.yml").read_text()
        self.assertNotIn("push:", release)
        self.assertIn("workflow_dispatch:", release)
        self.assertIn("approval_reference:", release)
        self.assertIn("refs/tags/v0.2", release)
        self.assertIn("github-pages", release)
        self.assertIn("pull_request:", ci)
        self.assertIn("python -m unittest discover -s validate", ci)
        self.assertIn("git diff --exit-code -- schema/v0.2", ci)


if __name__ == "__main__":
    unittest.main()
