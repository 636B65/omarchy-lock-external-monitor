import os
from pathlib import Path
import subprocess
import tempfile
import time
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

    def test_upgrade_replaces_an_older_patch(self):
        with tempfile.TemporaryDirectory() as work:
            target = Path(work) / "brightness"
            env = dict(os.environ, TARGET=str(target))
            target.write_text("# ddc-dim-external: an older patch\n")
            missing = subprocess.run(["bash", PATCH], env=env, capture_output=True, text=True)
            self.assertEqual(missing.returncode, 1)
            self.assertFalse(target.with_suffix(".orig").exists(), "a patched file is no backup")

            target.with_suffix(".orig").write_text(STOCK)
            subprocess.run(["bash", PATCH], env=env, check=True)
            self.assertIn("ddc_restore", target.read_text())
            self.assertEqual(target.with_suffix(".orig").read_text(), STOCK)

    def test_unlock_during_dimming_restores_the_monitor(self):
        with tempfile.TemporaryDirectory() as work:
            tmp = Path(work)
            target = tmp / "brightness"
            target.write_text(STOCK.replace("#!/bin/bash\n", "#!/bin/bash\nstep=$1\n"))
            env = dict(os.environ, TARGET=str(target), XDG_RUNTIME_DIR=work, MOCK=work,
                       PATH=f"{tmp}/bin:{os.environ['PATH']}")
            subprocess.run(["bash", PATCH], env=env, check=True)
            (tmp / "bin").mkdir()
            (tmp / "10").write_text("70")
            (tmp / "12").write_text("60")
            commands = {
                "hyprctl": """if [[ $1 == monitors && $PAUSE == discovery ]]; then
  : >"$MOCK/discovery"; sleep 1
fi
[[ $1 == monitors ]] && echo '[{"name":"eDP-1"},{"name":"HDMI-A-1"}]'; exit 0""",
                # A monitor whose brightness and contrast are the files 10 and 12.
                "ddcutil": """case "$*" in
  *detect*) if [[ $PAUSE == dimming ]]; then : >"$MOCK/dimming"; sleep 1; fi
    printf 'Display 1\\n   I2C bus: /dev/i2c-5\\n   DRM connector: card1-HDMI-A-1\\n' ;;
  *getvcp*) code=${!#}; echo "VCP $code C $(cat "$MOCK/$code") 100" ;;
  *setvcp*) echo "$5" >"$MOCK/$4" ;;
esac""",
            }
            for name, body in commands.items():
                (tmp / "bin" / name).write_text(f"#!/bin/bash\n{body}\n")
                (tmp / "bin" / name).chmod(0o755)

            def levels():
                return (tmp / "10").read_text().strip(), (tmp / "12").read_text().strip()

            subprocess.run(["bash", target, "off"], env=env, check=True)
            self.assertEqual(levels(), ("0", "0"))
            subprocess.run(["bash", target, "on"], env=env, check=True)
            self.assertEqual(levels(), ("70", "60"))

            for stage in ("discovery", "dimming"):
                with self.subTest(stage=stage):
                    env["PAUSE"] = stage
                    with subprocess.Popen(["bash", target, "off"], env=env) as off:
                        deadline = time.monotonic() + 10
                        while not (tmp / stage).exists():
                            self.assertIsNone(off.poll(), "off exited before the pause")
                            self.assertLess(time.monotonic(), deadline, "pause not reached")
                            time.sleep(0.01)
                        subprocess.run(["bash", target, "on"], env=env, check=True, timeout=15)
                        self.assertEqual(off.wait(timeout=15), 0)
                    self.assertEqual(levels(), ("70", "60"))
