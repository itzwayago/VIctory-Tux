"""One Proton discovery order for play.sh, the Qt launcher and the installer."""
import os
import re
import sys
from pathlib import Path


def usable(path):
    for subdir in ("files/bin", "bin"):
        wine = path / subdir / "wine"
        if wine.is_file() and os.access(wine, os.X_OK):
            server = wine.with_name("wineserver")
            return server.is_file() and os.access(server, os.X_OK)
    return False


def preference(path):
    name = path.name.lower()
    ge = re.fullmatch(r"ge-proton(\d+)-(\d+)(?:[-.].*)?", name)
    # Match the GE 11-16 threshold used by VODKA 0.9.2, with a Tux
    # fallback for local CachyOS installations and numbered Steam builds.
    if ge:
        major, minor = map(int, ge.groups())
        return (0 if (major, minor) >= (11, 16) else 3, -major, -minor)
    if name == "proton - experimental":
        return (1, 0, 0)
    if name.startswith("proton-cachyos"):
        return (2, 0, 0)
    if name.startswith("ge-proton"):
        return (4, 0, 0)
    parts = [int(x) for x in re.findall(r"\d+", name)[:2]]
    major, minor = (parts + [0, 0])[:2]
    return (5, -major, -minor)


def steam_roots(home):
    for root in (home / ".local/share/Steam", home / ".steam/root", home / ".steam/steam",
                 home / ".var/app/com.valvesoftware.Steam/.local/share/Steam"):
        yield root / "compatibilitytools.d"
        yield root / "steamapps/common"
    yield Path("/usr/share/steam/compatibilitytools.d")


def discover(base, spec="auto", roots=None):
    if spec not in ("auto", "v3", "nightly", "v4", "v4-llvm"):
        path = Path(spec).expanduser()
        return path.resolve() if usable(path) else None
    local = "proton-cachyos-v4-llvm" if spec in ("v4", "v4-llvm") else "proton-cachyos-nightly"
    candidates = [base / local, base.parent / local]
    if spec != "auto":
        selected = next((p for p in candidates if usable(p)), None)
        if selected or spec in ("v4", "v4-llvm"):
            return selected
    for root in steam_roots(Path.home()) if roots is None else roots:
        try:
            candidates.extend(p for p in sorted(root.iterdir()) if "proton" in p.name.lower())
        except OSError:
            continue
    for candidate in sorted(candidates, key=preference):
        if usable(candidate):
            return candidate.resolve()
    return None


if __name__ == "__main__":
    selected = discover(Path(sys.argv[1]), sys.argv[2])
    if not selected:
        sys.exit(1)
    print(selected)
