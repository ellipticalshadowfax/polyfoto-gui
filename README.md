# Polyfoto

Create image mosaics.

## Showcase

*"Before and After Science" by Brian Eno*|*"Scott 3" by Scott Walker*
-|-
<img src="docs/bna_science_mosaic.jpg" width="100%" height="auto">|<img src="docs/scott3_mosaic.jpg" width="100%" height="auto">

## New in 0.4.0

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
- **Graphical interface**: a Tkinter GUI (`python polyfoto.py --gui` or
  `python polyfoto_gui.py`) with a mode selector, all options, Stop button,
  progress log, and output preview.
- **Progress / cancel**: engine functions accept `on_progress` and `cancel`
  hooks so long runs can report status and be stopped.

## Installation

Clone this repository to your local machine with git, then install with
Python.

```bash
git clone https://github.com/shanedrabing/polyfoto.git
cd polyfoto
python setup.py install
```

Polyfoto depends on `opencv-python` and `numpy`.

## Getting Started

Run the program with Python.

```bash
python polyfoto.py -f input.png -d sources -o output.png -n 16
```

### Modes

Pass `--mode` to pick the mosaic algorithm.

```bash
# strip mode (default)
python polyfoto.py -f input.png -d sources -o output.png -n 16

# grid mode, 8 columns
python polyfoto.py -f input.png -d sources -o output.png -n 16 --mode grid --grid-cols 8

# antimosaic mode (no -d needed; uses the target itself as the tile source)
python polyfoto.py -f input.png -o output.png -n 16 --mode antimosaic

# antimosaic from a different source image
python polyfoto.py -f input.png -o output.png -n 16 --mode antimosaic -a other.png

# antimosaic with forbid-reconstruction and a 30% cheat overlay
python polyfoto.py -f input.png -o output.png -n 16 --mode antimosaic --forbid-reconstruction 4 --cheat 30

# grid-style antimosaic from a different source image
python polyfoto.py -f input.png -o output.png -n 16 --mode antimosaic --antimosaic-style grid -a other.png

# antimosaic scrambled for a creative effect
python polyfoto.py -f input.png -o output.png -n 16 --mode antimosaic --scramble

# auto-tune tile brightness so the mosaic tracks the target's tonal range
python polyfoto.py -f input.png -d sources -o output.png -n 16 --autotune

# recommend a seamless resolution for a 48x14ft billboard viewed from 250ft
python polyfoto.py --suggest -D 250 --print-w 576 --print-h 168

# render the mosaic at an exact output size (height auto-derives)
python polyfoto.py -f input.png -d sources -o output.png -n 16 --out-w 8000

# target a 100 megapixel output at a 3:2 aspect, and check tile sharpness
python polyfoto.py --suggest -D 250 --print-w 576 --print-h 168 --mp 100 --aspect 3:2 --tile-h 3000
```

### GUI Usage

Launch the Tkinter interface with either command:

```bash
python polyfoto.py --gui
python polyfoto_gui.py
```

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

## License

[MIT](https://choosealicense.com/licenses/mit/)
