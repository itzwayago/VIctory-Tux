"""Offline launcher tests without a GPU, Proton or game files."""
import csv
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


def module(path):
    spec = importlib.util.spec_from_file_location(Path(path).stem, ROOT / path)
    result = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = result
    spec.loader.exec_module(result)
    return result


report = module("tools/report.py")
saves = module("linux/saves.py")
ui = module("linux/victory-launcher.py")


class Nightly(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="tux tests ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def capture(self, times, name="frames.csv"):
        path = self.root / name
        with path.open("w", newline="") as stream:
            log = csv.writer(stream)
            log.writerow(["frame", "elapsed_ms", "frame_ms", "draws"])
            elapsed = 0
            for index, ms in enumerate(times, 1):
                elapsed += ms
                log.writerow([index, elapsed, ms, 1000])
        return path

    def test_slow_frames_count_even_with_warmup(self):
        path = self.capture([1000] + [10] * 99 + [110])
        data = report.summarize(path, skip=1)
        self.assertEqual(data["frames"], 100)
        self.assertEqual(data["avg_fps"], 90.91)
        self.assertEqual(data["low_1pct_fps"], 9.09)
        self.assertEqual(data["over_100ms"], 1)
        self.assertEqual(data["p99_ms"], 10)
        self.assertTrue(data["short_capture"])

    def test_window_does_not_count_partial_frames(self):
        data = report.summarize(self.capture([3000, 40] + [20] * 49), last=1)
        self.assertEqual(data["frames"], 49)
        self.assertIsNone(data["low_1pct_fps"])
        self.assertEqual(data["avg_fps"], 50)

    def test_reject_broken_capture(self):
        for times in ([], [0], [float("nan")], [float("inf")], [-10]):
            with self.assertRaises(ValueError):
                report.summarize(self.capture(times))
        path = self.capture([12])
        with path.open("a") as out:
            out.write("3,18,6,40\n")
        with self.assertRaises(ValueError):
            report.summarize(path)

    def test_local_comparison_contains_no_paths(self):
        a = self.capture([20] * 50)
        b = self.capture([10] * 100, "private.csv")
        command = [sys.executable, report.__file__, b, "--baseline", a, "--last", "1"]
        output = subprocess.check_output(command, text=True)
        self.assertNotIn("private", output)
        self.assertNotIn(str(self.root), output)
        self.assertEqual(json.loads(output)["avg_fps_delta_pct"], 100)

    def test_old_settings_round_trip(self):
        (self.root / "launcher-ui.json").write_text('{"profile":"perf","fg_type":"fsr3","bench":"no"}')
        cfg = ui.load_config(self.root)
        self.assertEqual(cfg.fg_type, "fsr")
        self.assertFalse(cfg.bench)
        cfg.bench = cfg.gpu_detile = True
        ui.save_config(cfg)
        cfg = ui.load_config(self.root)
        self.assertIn("--bench", ui.build_play_args(cfg))
        self.assertNotIn("--bench", ui.build_play_args(cfg, preload=True))
        self.assertIn("--gpu-detile", ui.build_play_args(cfg))
        cfg.profile = "safe"
        self.assertNotIn("--gpu-detile", ui.build_play_args(cfg))

    def test_release_identity_and_defaults(self):
        self.assertIn(f'version = "{ui.BUILD[1:]}"', (ROOT / "apps/victory/Cargo.toml").read_text())
        self.assertEqual(ui.build_play_args(ui.LauncherConfig()), ["balanced", "--mnk"])

    def test_rotate_only_completed_copies(self):
        data = self.root / "data"
        data.mkdir()
        (data / "test.txt").write_text("ok")
        keep = self.root / "saves-backup" / "save-my files"
        keep.mkdir(parents=True)
        for _ in range(7):
            saves.snapshot(self.root)
        with patch.object(saves.shutil, "copytree", side_effect=OSError):
            with self.assertRaises(OSError):
                saves.snapshot(self.root)
        self.assertTrue(keep.exists())
        self.assertEqual(len(list(keep.parent.glob("tux-*/test.txt"))), 5)
        self.assertEqual((data / "test.txt").read_text(), "ok")


if __name__ == "__main__":
    unittest.main()
