# Tux engine

The runtime behind `--engine=tux`, a Windows executable (`victory-tux.exe`) that runs under Proton. It is a Cargo workspace of its own. The classic runtime in the parent folder does not depend on it.

```bash
bash linux/build.sh release --engine=tux --dest="$PWD/runtime/bin"
```

That needs cargo-xwin and clang-cl. On Windows with MSVC, run `cargo build --release --locked -p larp` in this folder. Crates and settings keep their upstream names (`larp-*`, `LARP_*`), which makes fixes easier to bring over in both directions.

`linux/engine.sh` maps the launcher options to the engine's settings. See [CREDITS.md](CREDITS.md) for the sources and what Tux changed.
