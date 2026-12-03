"""from_linear.py reads briefs with landing-engine's parser when a skill ships it beside the file, else its own copy.

A Landing Loop skill that copies this collector can then drop its own copy of landing_brief.py.
"""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "skills" / "product-engineering-update" / "scripts"
PROBE = "import from_linear; print(from_linear.landing_brief.__name__)"


def parser_used(folder: Path) -> str:
    done = subprocess.run([sys.executable, "-c", PROBE], cwd=folder, capture_output=True, text=True, check=True)  # noqa: S603  (fixed arguments)
    return done.stdout.strip()


class LinearParser(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        for name in ("from_linear.py", "collect.py"):
            shutil.copy(SCRIPTS / name, self.dir / name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_uses_the_engine_when_it_sits_beside_the_collector(self):
        engine = self.dir / "landing_engine"
        engine.mkdir()
        (engine / "__init__.py").write_text("", encoding="utf-8")
        shutil.copy(SCRIPTS / "landing_brief.py", engine / "brief.py")
        self.assertEqual(parser_used(self.dir), "landing_engine.brief")

    def test_falls_back_to_its_own_copy(self):
        shutil.copy(SCRIPTS / "landing_brief.py", self.dir / "landing_brief.py")
        self.assertEqual(parser_used(self.dir), "landing_brief")


if __name__ == "__main__":
    unittest.main()
