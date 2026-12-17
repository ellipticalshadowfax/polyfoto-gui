# AGENTS.md

## Project

Polyfoto: Python 3 image-mosaic tool. `polyfoto.py` holds the engine + CLI,
`polyfoto_gui.py` is the Tkinter GUI (complete). Deps: `opencv-python`, `numpy`;
on Linux the GUI also needs Tkinter (`python3-tk` / `python3-tkinter`).

## Environment

- Create/use a local venv: `python3 -m venv .venv`, `source .venv/bin/activate`,
  `python -m pip install -e .`, then `.venv/bin/python` for everything — the
  system Python has no numpy/cv2.
- No test suite. Verify with: `python -m py_compile polyfoto.py polyfoto_gui.py`
  plus functional smoke tests (create a source folder, run `python -m polyfoto ...`,
  check output exists). Run the GUI with `polyfoto-gui`.

## Status

- All planned sessions are complete; v0.1.0b1 released.
- `plans/polyfoto-gui-plan.txt` is historical development notes only — not
  required to install or run, and its paths/venv notes are stale.

## Conventions

- No code comments unless asked.
- Keep existing code style: plain functions, tuple-driven argparse in `__main__`.
- `thumbs` entries are `(name, im, origin_row)` 3-tuples (`origin_row` is None
  for regular folder thumbs). Unpack with `name, im, *rest`.
- Progress/cancel: `convert_or_load`, `build`, `build_grid` take
  `on_progress=None` (defaults to `print()`) and `cancel=None`
  (`threading.Event`). Always pass these through when calling them.
- Only commit when explicitly asked. Check `git status`/`git diff` first.
