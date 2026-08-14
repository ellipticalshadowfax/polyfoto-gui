# AGENTS.md

## Project

Polyfoto: Python 3 image-mosaic tool. `polyfoto.py` holds the engine + CLI,
`polyfoto_gui.py` is a Tkinter GUI (in progress). Deps: `opencv-python`, `numpy`.

## Environment

- Use `.venv/bin/python` for everything — the system Python has no numpy/cv2.
- No test suite. Verify with: `python -m py_compile polyfoto.py polyfoto_gui.py`
  plus functional smoke tests (create a source folder, run the CLI, check output exists).

## Current work

- Follow `plans/polyfoto-gui-plan.txt` session-by-session (in order). Each
  session ends by writing its HANDOFF block into that file.
- Sessite 1 & 2 done: engine refactor + CLI flags. Sessions 3 (GUI) & 4
  (README + smoke test) remain.

## Conventions

- No code comments unless asked.
- Keep existing code style: plain functions, tuple-driven argparse in `__main__`.
- `thumbs` entries are `(name, im, origin_row)` 3-tuples (`origin_row` is None
  for regular folder thumbs). Unpack with `name, im, *rest`.
- Progress/cancel: `convert_or_load`, `build`, `build_grid` take
  `on_progress=None` (defaults to `print()`) and `cancel=None`
  (`threading.Event`). Always pass these through when calling them.
- Only commit when explicitly asked. Check `git status`/`git diff` first.
