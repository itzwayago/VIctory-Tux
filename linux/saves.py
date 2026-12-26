"""Retain the five most recent complete snapshots. Ignore partial copies."""
import re
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path


def snapshot(runtime: Path, folder: str = "data") -> Path:
    source, root = runtime / folder, runtime / ("saves-backup" + folder.removeprefix("data"))
    if root.is_symlink() or source.is_symlink():
        raise ValueError("Automatic backups require real directories for the saves and their backups")
    root.mkdir(exist_ok=True)
    name = datetime.now().strftime("tux-%Y%m%d-%H%M%S-%f")
    with tempfile.TemporaryDirectory(dir=root, prefix=".copy-") as tmp:
        pending = Path(tmp) / "data"
        shutil.copytree(source, pending, symlinks=True)
        pending.rename(root / name)
    backups = sorted(
        p for p in root.iterdir()
        if re.fullmatch(r"tux-\d{8}-\d{6}-\d{6}", p.name) and not p.is_symlink() and p.is_dir()
    )
    for old in backups[:-5]:
        shutil.rmtree(old)
    return root / name


if __name__ == "__main__":
    try:
        snapshot(Path(sys.argv[1]), *sys.argv[2:3])
    except (ValueError, OSError) as exc:
        sys.exit(f"Save backup failed. Launch cancelled. {exc}")
