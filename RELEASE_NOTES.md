# polyfoto-gui v0.1.0b1 (beta)

Polyfoto-gui is a Python image-mosaic engine with a full-featured Tkinter GUI
and command-line interface — create photo mosaics, antimosaics, and grid
mosaics from any image library.

## What's in this beta

- **Antimosaic mode** (`--mode antimosaic`): slice a single image into tiles
  and use those as the tile pool for a self-mosaic. Supports full-width row
  strips (`--antimosaic-style strip`) or a fine grid of cells
  (`--antimosaic-style grid`).
- **Scramble** (`--scramble`): in antimosaic mode, force forbid-reconstruction
  so tiles are visibly rearranged instead of reconstructing the source.
- **Auto-tune brightness** (`--autotune`): scale each tile's brightness to
  match the target region it fills. Applies to all modes.
- **Grid mode** (`--mode grid`): classic equal-rectangle tile matrix with an
  auto-derived or explicit column count.
- **Cheat overlay** (`--cheat N`): blend the finished mosaic with the original
  target for a subtle effect.
- **Forbid reconstruction** (`--forbid-reconstruction N`): in antimosaic mode,
  skip tiles whose origin row is too close to the current target row.
- **Recursive folders** (`--recursive`): include subfolders when building the
  tile pool.
- **Absolute output resolution** (`--out-w` / `--out-h`): render at an exact
  pixel size; a blank axis auto-derives from the target's aspect ratio.
  Mismatched aspects are letterboxed on a black canvas.
- **Seamless print suggester** (`--suggest`): recommends a row/column count for
  large-format prints so tile seams stay invisible at a given viewing distance.
- **Megapixel target** (`--suggest --mp N --aspect W:H`): compute the pixel
  dimensions for a target megapixel count and aspect ratio, plus print DPI.
- **Tile-detail suggester** (`--suggest --tile-h N`): reports whether tiles are
  up- or downscaled vs their native resolution and the minimum sharp viewing
  distance.
- **Tkinter GUI** (`polyfoto-gui`, or `python -m polyfoto --gui`):
  mode selector, all options, Stop button, progress log, live output preview,
  and a Suggest popup calculator.
- **Progress / cancel**: engine functions expose `on_progress` and `cancel`
  hooks; long runs can report status and be stopped cleanly.
- **Multi-core build**: rows and grid cells are processed in parallel worker
  threads (disabled automatically when consume > 0).

## Installation

Polyfoto-gui is not yet published on PyPI. Install from source:

```bash
git clone https://github.com/ellipticalshadowfax/polyfoto-gui.git
cd polyfoto-gui
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install .
```

For development, use `python -m pip install -e .` instead of the last step.

Requires Python 3.8+ and will pull in `opencv-python` and `numpy`. The GUI
also requires Tkinter (`python3-tk` on Debian/Ubuntu, `python3-tkinter` on
Fedora) and a display; the CLI works headless. Polyfoto runs fully offline —
no API keys, model files, or LLM/MCP services are required.

### Quick start

```bash
# CLI
python -m polyfoto -f target.png -d sources/ -o mosaic.png -n 32

# GUI
polyfoto-gui
# or: python -m polyfoto --gui
```

## Known beta limitations

1. **Suggestion calculator undertested.** The `--suggest` CLI flag and the GUI
   Suggest popup (viewing distance, seamless rows/cols, megapixel target, tile
   detail) have had limited real-world testing. Results may be inaccurate —
   verify them independently before use in a production print workflow.

2. **Large or uncompressed runs may fill disk.** There is no storage guard.
   When tile images are uncompressed (e.g. BMP or PNG with large originals),
   the tmp thumbnail folder and final output file can grow very large at high
   output resolutions. Monitor free disk space before starting a large run.

3. **No resolution or file size cap.** The engine will attempt any output size
   requested via `--out-w`, `--out-h`, or `-s`. Very large values can exhaust
   system RAM or disk. A configurable cap is a planned fix in a future release.

## Reporting issues

Please open an issue at
https://github.com/ellipticalshadowfax/polyfoto-gui/issues
