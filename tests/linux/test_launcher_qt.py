"""Offscreen interaction tests with temporary settings and no game session."""
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "linux"))
import tux_window
from PySide6 import QtCore, QtWidgets
from PySide6.QtTest import QTest

spec = importlib.util.spec_from_file_location("launcher", ROOT / "linux/victory-launcher.py")
ui = importlib.util.module_from_spec(spec)
sys.modules["launcher"] = ui
spec.loader.exec_module(ui)


class LauncherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        env = patch.dict(os.environ, {"VICTORY_RUNTIME_DIR": str(self.root),
                                     "VICTORY_GAME_DIR": str(self.root / "game")})
        env.start()
        self.addCleanup(env.stop)
        self.win = tux_window.create_window(ui, "PySide6", self.app)
        self.win.show()
        self.app.processEvents()
        self.addCleanup(self.win.close)

    def test_sidebar_and_compact_mode(self):
        for size in [(880, 610), (1200, 776)]:
            self.win.resize(*size)
            for i, key in enumerate(tux_window.PAGES):
                self.win.nav[key].click()
                self.app.processEvents()
                self.assertEqual(self.win.stack.currentIndex(), i)
                self.assertTrue(self.win.nav[key].isChecked())
                self.assertEqual(self.win.stack.currentWidget().horizontalScrollBar().maximum(), 0, key)
        engine = self.win.controls["engine"][0]
        engine.setCurrentIndex(engine.findData("classic"))
        self.win.goto("graphics")
        self.win.more.click()
        self.assertTrue(self.win.advanced.isVisible())

    def test_controls_and_reload(self):
        w = self.win
        self.assertTrue(not w.tux_only.isHidden() and w.classic_only.isHidden())
        w.controls["ray_tracing"][0].click()
        self.assertIn("--no-rt", w.preview.text())
        engine = w.controls["engine"][0]
        engine.setCurrentIndex(engine.findData("classic"))
        self.assertTrue(w.tux_only.isHidden() and not w.classic_only.isHidden())
        self.assertNotIn("--no-rt", w.preview.text())
        w.controls["bench"][0].click()
        self.assertTrue(w.controls["bench"][1].isChecked())
        w.controls["gpu_detile"][0].click()
        w.profile_buttons["safe"].click()
        self.assertNotIn("--gpu-detile", w.preview.text())
        w.profile_buttons["balanced"].click()
        w.controls["upscaler"][0].setCurrentIndex(3)
        w.controls["scale_mode"][0].setCurrentIndex(2)
        self.assertIn("--fsr=balanced --pc-fsr", w.preview.text())
        self.assertEqual(w.controls["upscaler"][1].currentData(), "pc-fsr")
        w.controls["sharp_1440p"][0].click()
        self.assertTrue(w.cfg.gamescope)
        w.controls["gamescope"][0].click()
        self.assertFalse(w.cfg.sharp_1440p)
        w.paths["runtime_dir"].setText(str(self.root / "custom runtime"))
        w.commit_paths()
        self.assertEqual(ui.load_config(self.root), w.cfg)

    def wait_for_job(self):
        for _ in range(150):
            if self.win.proc is None:
                return
            QTest.qWait(40)
        self.fail("job did not finish")

    def test_csv_report_and_command_output(self):
        w = self.win
        csv = self.root / "test capture.csv"
        csv.write_text("frame,elapsed_ms,frame_ms,draws\n1,10,10,20\n2,40,30,20\n")
        with patch.object(QtWidgets.QFileDialog, "getOpenFileName", return_value=(str(csv), "")):
            w.report()
        self.wait_for_job()
        self.assertEqual(w.stats["avg_fps"].text(), "50.0")
        self.assertTrue(w.copy.isEnabled())
        self.assertNotIn(str(self.root), w.report_text)
        w.start([sys.executable, "-c", "print(2+2)"])
        self.wait_for_job()
        self.assertIn("\n4", w.console.toPlainText())
        self.assertFalse(w.stop.isEnabled())
        self.assertEqual(w.current, "console")

    def test_compare_two_full_captures_in_the_launcher(self):
        w = self.win
        w.goto("benchmarks")
        current = self.root / "test.csv"
        current.write_text("frame,elapsed_ms,frame_ms,draws\n" +
                           "".join(f"{i},{i * 20},20,100\n" for i in range(1, 6001)))
        other = self.root / "baseline.us"
        other.write_text("# secret label\n" + "25000\n" * 4800)
        self.assertFalse(w.compare.isEnabled())
        with patch.object(QtWidgets.QFileDialog, "getOpenFileName", side_effect=[(str(current), ""), (str(other), "")]):
            w.report()
            self.wait_for_job()
            self.assertTrue(w.compare.isEnabled())
            w.compare.click()
            self.wait_for_job()
        self.assertIn("FPS +25.0%", w.duration.text())
        self.assertIn("P99 -20.0%", w.duration.text())
        self.assertEqual(json.loads(w.report_text)["baseline"]["format"], "larp-us")
        self.assertNotIn("secret", w.report_text)
        self.assertNotIn(str(self.root), w.report_text)

    def test_missing_command_does_not_lock_ui(self):
        w = self.win
        w.start([str(self.root / "missing-command")])
        self.wait_for_job()
        self.assertTrue(w.dry.isEnabled())
        self.assertFalse(w.stop.isEnabled())

    def test_proton_and_driver_overrides(self):
        w = self.win
        engine = w.controls["engine"][0]
        engine.setCurrentIndex(engine.findData("classic"))
        w.paths["proton_dir"].setText(str(self.root / "custom Proton"))
        w.commit_paths()
        self.assertEqual(ui.build_launch_env(w.cfg)["VICTORY_PROTON_DIR"], str(self.root / "custom Proton"))
        w.controls["gpu_profile"][0].setCurrentIndex(1)
        cap = w.controls["fps_cap"][0]
        split = w.controls["split_pacing"][0]
        self.assertFalse(split.isEnabled())
        cap.setCurrentIndex(cap.findData("60"))
        split.click()
        self.assertIn("--split-pacing", w.preview.text())
        fg = w.controls["frame_gen"][0]
        fg.setCurrentIndex(fg.findData("on"))
        self.assertFalse(split.isEnabled())
        self.assertNotIn("--split-pacing", w.preview.text())
        fg.setCurrentIndex(fg.findData("off"))
        self.assertTrue(split.isChecked())
        cap.setCurrentIndex(cap.findData("off"))
        self.assertFalse(split.isEnabled())
        cap.setCurrentIndex(cap.findData("60"))
        w.controls["gamemode"][0].click()
        self.assertTrue({"--fps=60", "--no-gamemode", "--gpu=amd"}.issubset(ui.build_play_args(w.cfg)))

    def test_old_profile_does_not_mix_with_explicit_runtime(self):
        cfg = self.root / "launcher-ui.json"
        cfg.write_text(json.dumps({"profile": "perf", "upscaler": "stale", "fg_type": "fsr3"}))
        loaded = ui.load_config(self.root)
        self.assertEqual((loaded.profile, loaded.upscaler, loaded.fg_type), ("perf", "auto", "fsr"))
        self.assertEqual(ui.load_config(self.root / "fresh").profile, "balanced")


if __name__ == "__main__":
    unittest.main()
