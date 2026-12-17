# Polyfoto

Create image mosaics.

Polyfoto runs fully offline at runtime: no API keys, model files, LLM, or MCP
services are required to install or use it.

## Showcase

*"Before and After Science" by Brian Eno*|*"Scott 3" by Scott Walker*
-|-
<img src="docs/bna_science_mosaic.jpg" width="100%" height="auto">|<img src="docs/scott3_mosaic.jpg" width="100%" height="auto">

## New in 0.1.0b1 (beta)

- **Antimosaic mode** (`--mode antimosaic`): slice a single image into tiles and
  use those as the tile pool for a self-mosaic. Tiles can be full-width row
  strips (`--antimosaic-style strip`) or a fine grid of cells
  (`--antimosaic-style grid`).
- **Scramble** (`--scramble`): in antimosaic mode, force forbid-reconstruction
  so the tiles are visibly rearranged instead of reconstructing the source.
- **Auto-tune brightness** (`--autotune`): scale each tile's brightness to
  match the target region it fills, so the mosaic tracks the target's tonal
  range. Applies to all modes.
- **Seamless print suggester** (`--suggest` and the GUI **Suggest** button):
  recommends a row/column count for a large-format print so individual tiles
  look seamless until the viewer gets closer than the design viewing distance,
  based on the 1-arcmin (20/20) resolving power of the eye.
- **Absolute output resolution** (`--out-w` / `--out-h` and the GUI **Output
  size** control): render the mosaic at an exact pixel size instead of the
  `-s` rescale factor. A blank axis auto-derives from the target's aspect
  ratio, and a mismatched aspect is letterboxed (scale-to-fit on a black
  canvas) instead of distorted.
- **Megapixel target** (`--suggest --mp N --aspect 3:2` and the GUI **Suggest**
  popup): compute the pixel width/height for a target megapixel count and
  aspect ratio, plus the resulting print DPI. **Apply MP** sets the main
  form's output size so the run resamples the target to exactly that size.
- **Tile-detail suggester** (`--suggest --tile-h N` and the GUI **Suggest**
  popup): reports how each tile is rendered (upscaled or downscaled vs its
  native pixel height) and the minimum viewing distance at which individual
  tile pixels stay below the eye's resolving power.
- **Grid mode** (`--mode grid`): classic equal-rectangle tile matrix instead of
  variable-width strip rows.
- **Cheat overlay** (`--cheat N`): blend the finished mosaic with the original
  target image for a subtle "cheat" effect.
- **Forbid reconstruction** (`--forbid-reconstruction N`): in antimosaic mode,
  skip tiles whose origin row is closer than `N` rows to the current target row.
- **Recursive folders** (`--recursive`): include subfolders of the source
  folder when building the tile pool.
- **Graphical interface**: a Tkinter GUI (`polyfoto-gui`, or
  `python -m polyfoto --gui`) with a mode selector, all options, Stop button,
  progress log, and output preview.

## Prerequisites

- Python 3.8 or newer with `venv` and `pip`. The dependencies
  (`opencv-python`, `numpy`) are installed automatically by pip.
- **GUI only:** Tkinter, which is bundled with many Python installations. On
  Debian/Ubuntu install it with `sudo apt install python3-tk`; on Fedora use
  `sudo dnf install python3-tkinter`.
- **GUI only:** a graphical display (X11 or Wayland). On a headless machine
  use X forwarding or Xvfb. The CLI works headless and needs no display.

## Installation

Polyfoto runs fully offline at runtime; no API keys, model files, or LLM/MCP
services are required.

Clone this repository and install into a virtual environment:

```bash
git clone https://github.com/ellipticalshadowfax/polyfoto-gui.git
cd polyfoto-gui
python3 -m venv .venv
source .venv/bin/activate        # Linux/macOS
# Windows: .venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install .
```

For development, install in editable mode instead:

```bash
python -m pip install -e .
```

After installation, `polyfoto-gui` launches the GUI and `python -m polyfoto`
runs the CLI. In a source checkout you can also run `python polyfoto.py ...`
directly.

To build a wheel/sdist locally (the `dist/` directory is gitignored, so a
fresh clone must build its own):

```bash
python -m pip install build
python -m build
```

`polyfoto-gui` is not yet published on PyPI; install from source as above.

## Getting Started

Run the CLI:

```bash
python -m polyfoto -f input.png -d sources -o output.png -n 16
```

Or launch the GUI:

```bash
polyfoto-gui
```

If you are running from a source checkout without installing, replace
`python -m polyfoto` with `python polyfoto.py`.

### Modes

Pass `--mode` to pick the mosaic algorithm.

```bash
# strip mode (default)
python -m polyfoto -f input.png -d sources -o output.png -n 16

# grid mode, 8 columns
python -m polyfoto -f input.png -d sources -o output.png -n 16 --mode grid --grid-cols 8

# antimosaic mode (no -d needed; uses the target itself as the tile source)
python -m polyfoto -f input.png -o output.png -n 16 --mode antimosaic

# antimosaic from a different source image
python -m polyfoto -f input.png -o output.png -n 16 --mode antimosaic -a other.png

# antimosaic with forbid-reconstruction and a 30% cheat overlay
python -m polyfoto -f input.png -o output.png -n 16 --mode antimosaic --forbid-reconstruction 4 --cheat 30

# grid-style antimosaic from a different source image
python -m polyfoto -f input.png -o output.png -n 16 --mode antimosaic --antimosaic-style grid -a other.png

# antimosaic scrambled for a creative effect
python -m polyfoto -f input.png -o output.png -n 16 --mode antimosaic --scramble

# auto-tune tile brightness so the mosaic tracks the target's tonal range
python -m polyfoto -f input.png -d sources -o output.png -n 16 --autotune

# recommend a seamless resolution for a 48x14ft billboard viewed from 250ft
python -m polyfoto --suggest -D 250 --print-w 576 --print-h 168

# render the mosaic at an exact output size (height auto-derives)
python -m polyfoto -f input.png -d sources -o output.png -n 16 --out-w 8000

# target a 100 megapixel output at a 3:2 aspect, and check tile sharpness
python -m polyfoto --suggest -D 250 --print-w 576 --print-h 168 --mp 100 --aspect 3:2 --tile-h 3000
```

### GUI Usage

Launch the Tkinter interface with:

```bash
polyfoto-gui
```

In a source checkout you can also run `python -m polyfoto --gui` or
`python polyfoto_gui.py`.

Pick a mode, fill in the input/output fields, and press **Run**. Use **Stop**
to cancel a long run; the progress log and preview update live.

The **Output size** control toggles between the Rescale factor and an exact
pixel output (width/height; blank = auto-derive). The **Suggest** button opens
a calculator that recommends seamless rows/columns from viewing distance and
print size, converts a target megapixel count and aspect ratio into an output
size (+ print DPI, **Apply MP** sets it on the form), and checks whether
individual tiles are up- or downscaled given their native pixel height.

### Required arguments

- `-f` : Input file name. This is the target to recreate.
- `-d` : Input folder name. Contains images used to recreate the target.
  Not needed in antimosaic mode.
- `-o` : Output file name. Name of the rendered canvas.
- `-n` : Number of rows. How many rows of images should be used in recreation?

### Optional arguments

- `--mode` : Mosaic mode. One of `strip`, `grid`, `antimosaic`. Default `strip`.
- `-a`, `--antimosaic` : Antimosaic source image file. Defaults to the target
  image. Only used in antimosaic mode.
- `--forbid-reconstruction` : Minimum row distance for forbid-reconstruction.
  Only used in antimosaic mode.
- `--antimosaic-style` : Antimosaic tile shape. One of `strip` (full-width row
  strips) or `grid` (fine grid of cells). Default `strip`. Only used in
  antimosaic mode.
- `--scramble` : In antimosaic mode, force forbid-reconstruction so tiles are
  visibly rearranged instead of reconstructing the source.
- `--autotune` : Scale each tile's brightness to match the target region it
  fills. Applies to all modes.
- `--cheat` : Cheat overlay percentage (0-100). `0` disables the overlay.
- `--grid-cols` : Grid columns for grid mode. Auto-derived from the aspect
  ratio if omitted.
- `--recursive` : Include subfolders of the source folder.
- `--workers` : Worker threads for building. `0` = auto (default), `1` =
  serial. Parallel building is automatically disabled when `-c` (consume) is
  greater than `0`.
- `--suggest` : Print a recommended seamless resolution and exit. Needs
  `-D`, `--print-w` and `--print-h`.
- `-D`, `--view-distance` : Viewing distance in feet for `--suggest`.
- `--print-w`, `--print-h` : Print width/height in inches for `--suggest`.
- `--acuity` : Visual acuity in arcminutes for `--suggest`. `1.0` is 20/20;
  lower is sharper (e.g. `0.75`), higher is more relaxed.
- `-p` : Proportional center of construction. 0 being the top of the canvas, 1
  being the bottom.
- `-c` : Proportional chance to consume image. 0 means no image is consumed, 1 each image always consumed
- `-s` : Rescaling factor. Normally 4x target size. Ignored when `--out-w` or
  `--out-h` is given.
- `--out-w`, `--out-h` : Output pixel width/height. Overrides `-s`. A blank
  axis auto-derives from the target's aspect ratio; mismatched aspects are
  letterboxed on a black canvas.
- `--mp` : Target megapixels for `--suggest`. Needs `--aspect`.
- `--aspect` : Aspect ratio W:H or float (e.g. `3:2`, `16:9`) for
  `--suggest --mp`.
- `--tile-h` : Native tile pixel height for `--suggest`; reports whether tiles
  are up- or downscaled and the minimum sharp viewing distance.
- `-t` : Pixel height of thumbnails. Used for the math operations, 16px height
  by default.
- `-x` : Output folder name for thumbnails. "tmp" by default.
- `--version` : Print the version and exit.
- `--gui` : Launch the GUI instead of running from the command line.

## Developer notes

- `polyfoto.py` contains the engine and CLI; `polyfoto_gui.py` contains the
  Tkinter GUI. See `AGENTS.md` for conventions.
- Engine functions (`convert_or_load`, `build`, `build_grid`) accept
  `on_progress=None` (defaults to printing to stdout) and `cancel=None`
  (a `threading.Event`) hooks so long runs can report status and be stopped.
- Thumbnail entries are `(name, im, origin_row)` 3-tuples; `origin_row` is
  `None` for regular folder thumbnails.
- No test suite is included; verify changes with
  `python -m py_compile polyfoto.py polyfoto_gui.py` plus a small CLI run.

## License

[MIT](https://choosealicense.com/licenses/mit/)
