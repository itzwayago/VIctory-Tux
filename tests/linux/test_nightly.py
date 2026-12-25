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
runner = module("linux/proton_runner.py")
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

    def test_rdna_and_tux_baselines_use_the_same_units(self):
        capture = self.capture([20] * 6000)
        baseline = self.root / "private.us"
        baseline.write_text("# private route\n" + "25000\n" * 2400 + "# halfway\n" + "25000\n" * 2400)
        output = subprocess.check_output([sys.executable, report.__file__, capture, "--baseline", baseline], text=True)
        self.assertNotIn("private", output)
        result = json.loads(output)
        self.assertEqual(result["baseline"]["format"], "larp-us")
        self.assertIsNone(result["baseline"]["zero_draw_frames"])
        self.assertEqual(result["session"]["format"], "tux-csv")
        self.assertEqual(result["avg_fps_delta_pct"], 25)
        self.assertEqual(result["low_1pct_fps_delta_pct"], 25)
        self.assertEqual(result["p99_ms_delta_pct"], -20)
        self.assertEqual(report.summarize(baseline, last=1, skip=119)["frames"], 40)

    def test_reject_invalid_larp_inputs_and_short_comparisons(self):
        capture = self.root / "frame times.log"
        for text in ("# only", "0", "16.66", "-20", "12,34", "10000\n# test\nabc", "inf", "1_000"):
            capture.write_text(text)
            with self.assertRaises(ValueError):
                report.summarize(capture)
        capture.write_text("16667\n")
        self.assertEqual(report.summarize(capture)["p99_ms"], 16.667)
        result = subprocess.run([sys.executable, report.__file__, capture, "--baseline", capture], capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn(b"full window", result.stderr)

    def test_runner_order_and_incomplete_installations(self):
        steam = self.root / "compatibilitytools.d"
        def make(name, complete=True):
            path = steam / name
            binaries = path / "files/bin"
            binaries.mkdir(parents=True)
            for program in (["wine", "wineserver"] if complete else ["wine"]):
                exe = binaries / program
                exe.touch()
                exe.chmod(0o755)
            return path.resolve()
        def choose():
            return runner.discover(self.root, roots=[self.root / "missing", steam])
        old = make("GE-Proton11-9")
        broken = make("GE-Proton12-4", False)
        self.assertEqual(choose(), old)
        self.assertIsNone(runner.discover(self.root, str(broken)))
        cachy = make("proton-cachyos-nightly")
        self.assertEqual(choose(), cachy)
        experimental = make("Proton - Experimental")
        self.assertEqual(choose(), experimental)
        ge = make("GE-Proton11-16")
        self.assertEqual(choose(), ge)
        self.assertEqual(runner.discover(self.root, str(old)), old)
        latest = make("GE-Proton11-102")
        self.assertEqual(choose(), latest)

    def test_legacy_fps_and_profile_guards(self):
        settings = self.root / "launcher-ui.json"
        settings.write_text('{"engine":"classic","fps60":true,"split_pacing":true,"wine_reserved_pages":true}')
        cfg = ui.load_config(self.root)
        self.assertEqual(cfg.fps_cap, "60")
        self.assertTrue({"--fps=60", "--split-pacing", "--wine-reserved-pages"}.issubset(ui.build_play_args(cfg)))
        cfg.profile = "framegen"
        self.assertNotIn("--split-pacing", ui.build_play_args(cfg))
        cfg.frame_gen = "off"
        self.assertIn("--split-pacing", ui.build_play_args(cfg))
        cfg.profile = "safe"
        self.assertFalse({"--fps=60", "--split-pacing", "--wine-reserved-pages"}.intersection(ui.build_play_args(cfg)))
        settings.write_text('{"fps60":true,"fps_cap":"-100"}')
        self.assertEqual(ui.load_config(self.root).fps_cap, "auto")

    def test_shader_and_memory_switches(self):
        flags = {"--previous-shaders", "--keep-targets"}
        cfg = ui.load_config(self.root)
        cfg.engine = "classic"
        self.assertFalse(flags.intersection(ui.build_play_args(cfg)))
        cfg.previous_shaders = cfg.keep_targets = True
        self.assertTrue(flags.issubset(ui.build_play_args(cfg)))
        cfg.profile = "safe"
        self.assertFalse(flags.intersection(ui.build_play_args(cfg)))

    def test_old_settings_round_trip(self):
        (self.root / "launcher-ui.json").write_text('{"engine":"classic","profile":"perf","fg_type":"fsr3","bench":"no"}')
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
        self.assertIn(f'version = "{ui.BUILD[1:]}"', (ROOT / "engine/apps/larp/Cargo.toml").read_text())

    def test_engine_choice(self):
        cfg = ui.LauncherConfig(previous_shaders=True, gpu_detile=True, rt_shadows=True, lighting="off", face_fix=True,
                                skip_probes=True, sampled_evict=True, keep_targets=True, wine_reserved_pages=True,
                                fps_cap="60", split_pacing=True, upscaler="pc-fsr", ray_tracing=False, simple_loops=True)
        self.assertEqual(ui.build_play_args(cfg), ["balanced", "--fsr", "--fps=60", "--no-rt", "--simple-loops", "--mnk"])
        self.assertEqual(ui.engine_exe(cfg), "victory-tux.exe")
        cfg.engine = "classic"
        args = ui.build_play_args(cfg)
        self.assertTrue({"--engine=classic", "--pc-fsr", "--rt", "--no-lit", "--split-pacing", "--face-fix"}.issubset(args))
        self.assertFalse({"--no-rt", "--simple-loops"}.intersection(args))
        self.assertEqual(ui.engine_exe(cfg), "victory.exe")
        (self.root / "launcher-ui.json").write_text('{"engine":"other"}')
        self.assertEqual(ui.load_config(self.root).engine, "tux")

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
        (self.root / "data-tux").mkdir()
        self.assertEqual(saves.snapshot(self.root, "data-tux").parent, self.root / "saves-backup-tux")


if __name__ == "__main__":
    unittest.main()
