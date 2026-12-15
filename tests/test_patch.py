import os
from pathlib import Path
import subprocess
import tempfile
import unittest

PATCH = Path(__file__).resolve().parents[1] / "bin/omarchy-dpms-patch"
STOCK = """#!/bin/bash
if [[ $step == "off" ]]; then
  hyprctl dispatch 'hl.dsp.dpms({ action = "disable" })' >/dev/null 2>&1
  exit 0
elif [[ $step == "on" ]]; then
  :
fi
"""


class PatchTest(unittest.TestCase):
    def test_patches_fixture_and_keeps_executable_mode(self):
        with tempfile.TemporaryDirectory() as work:
            target = Path(work) / "brightness"
            target.write_text(STOCK)
            target.chmod(0o751)
            env = dict(os.environ, TARGET=str(target))
            subprocess.run(["bash", "-n", PATCH], check=True)
            subprocess.run(["bash", PATCH], env=env, check=True)
            subprocess.run(["bash", "-n", target], check=True)
            self.assertEqual(target.stat().st_mode & 0o777, 0o751)
            self.assertEqual(target.with_suffix(".orig").read_text(), STOCK)
            self.assertFalse(list(Path(work).glob("*.patch.*")))
            patched = target.read_text()
            self.assertIn("ddc-dim-external", patched)
            subprocess.run(["bash", PATCH], env=env, check=True)
            self.assertEqual(target.read_text(), patched)
