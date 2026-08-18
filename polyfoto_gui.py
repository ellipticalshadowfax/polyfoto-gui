import base64
import math
import os
import queue
import sys
import threading
import traceback
import tkinter as tk
from tkinter import filedialog
from tkinter import messagebox
from tkinter import scrolledtext
from tkinter import ttk

import cv2

import polyfoto


class StdoutRedirect(object):
    def __init__(self, q):
        self.q = q

    def write(self, text):
        if text.strip():
            self.q.put(("log", text))
        return len(text)

    def flush(self):
        pass


class MosaicApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Polyfoto {}".format(polyfoto.__version__))
        self.minsize(900, 700)
        self._hide_hidden_files()
        self.queue = queue.Queue()
        self.cancel_event = threading.Event()
        self.worker = None
        self.inputs = list()
        self._build_layout()
        self._build_options()
        self._build_preview()
        self.var_mode.trace("w", self._on_mode_change)
        self._on_mode_change()
        self.var_resmode.trace("w", self._on_resmode_change)
        self._on_resmode_change()
        self.after(100, self._poll_queue)

    def _hide_hidden_files(self):
        # Tk's file dialogs here reject -showhidden, so hide dotfiles via the
        # dialog's own showHiddenVar/btn switches instead.
        try:
            tklib = str(self.tk.call("set", "tk_library"))
        except tk.TclError:
            return
        for f in ("tkfbox.tcl", "choosedir.tcl"):
            try:
                self.tk.call("source", tklib + "/" + f)
            except tk.TclError:
                pass
        for var, val in (("showHiddenVar", 0), ("showHiddenBtn", 1)):
            self.tk.call("set", "::tk::dialog::file::" + var, val)

    def _build_layout(self):
        pane = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        pane.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
        self.options = ttk.Frame(pane, padding=6)
        self.preview = ttk.Frame(pane, padding=6)
        pane.add(self.options, weight=1)
        pane.add(self.preview, weight=2)

    def _build_options(self):
        f = self.options
        f.columnconfigure(1, weight=1)
        row = 0

        ttk.Label(f, text="Mode").grid(row=row, column=0, sticky="w", pady=2)
        self.var_mode = tk.StringVar(value="strip")
        self.combo_mode = ttk.Combobox(
            f, textvariable=self.var_mode,
            values=("strip", "grid", "antimosaic"), state="readonly")
        self.combo_mode.grid(row=row, column=1, columnspan=2, sticky="ew", pady=2)
        row += 1

        self.var_f = tk.StringVar()
        self._add_field(f, row, "Input file", self.var_f,
                        lambda: self._browse_file(self.var_f))
        row += 1

        self.var_d = tk.StringVar()
        self._add_field(f, row, "Source folder", self.var_d,
                        lambda: self._browse_dir(self.var_d))
        row += 1

        self.var_recursive = tk.BooleanVar(value=False)
        ttk.Checkbutton(f, text="Recursive (include subfolders)",
                        variable=self.var_recursive).grid(
            row=row, column=1, sticky="w", padx=4)
        row += 1

        self.var_o = tk.StringVar()
        self._add_field(f, row, "Output file", self.var_o,
                        lambda: self._browse_save(self.var_o))
        row += 1

        self.var_n = tk.StringVar(value="16")
        self.frame_n = ttk.Frame(f)
        self.frame_n.grid(row=row, column=0, columnspan=3, sticky="ew", pady=2)
        ttk.Label(self.frame_n, text="Rows").grid(row=0, column=0, sticky="w")
        sp_n = ttk.Spinbox(self.frame_n, from_=1, to=2000,
                           textvariable=self.var_n, width=8)
        sp_n.grid(row=0, column=1, sticky="ew", padx=4)
        btn_suggest = ttk.Button(self.frame_n, text="Suggest",
                                 command=self._open_suggest)
        btn_suggest.grid(row=0, column=2, padx=(0, 4))
        self.inputs += [sp_n, btn_suggest]
        row += 1

        self.var_p = tk.DoubleVar(value=0.5)
        self._add_scale(f, row, "Center prop", self.var_p, 0.0, 1.0, 0.01)
        row += 1

        self.var_c = tk.DoubleVar(value=0.0)
        self._add_scale(f, row, "Consume", self.var_c, 0.0, 1.0, 0.01)
        row += 1

        self.var_cache = tk.BooleanVar(value=True)
        # keep full-res tiles in memory between placements to speed up rebuilds
        ttk.Checkbutton(f, text="Cache images (faster rebuilds)",
                        variable=self.var_cache).grid(
            row=row, column=1, sticky="w", padx=4)
        row += 1

        self.var_autotune = tk.BooleanVar(value=False)
        # scale each tile's brightness to match the target region it fills
        ttk.Checkbutton(f, text="Auto-tune brightness",
                        variable=self.var_autotune).grid(
            row=row, column=1, sticky="w", padx=4)
        row += 1

        self.var_multicore = tk.BooleanVar(value=True)
        # build rows/cells in parallel worker threads (consume must stay 0)
        ttk.Checkbutton(f, text="Multi-core build",
                        variable=self.var_multicore).grid(
            row=row, column=1, sticky="w", padx=4)
        row += 1

        self.var_resmode = tk.StringVar(value="rescale")
        self.frame_resmode = ttk.Frame(f)
        self.frame_resmode.grid(row=row, column=0, columnspan=3, sticky="ew", pady=2)
        ttk.Label(self.frame_resmode, text="Output size").grid(row=0, column=0, sticky="w")
        combo_resmode = ttk.Combobox(self.frame_resmode, state="readonly", width=10,
                                     textvariable=self.var_resmode,
                                     values=("rescale", "pixels"))
        combo_resmode.grid(row=0, column=1, sticky="ew", padx=4)
        self.inputs.append(combo_resmode)
        row += 1

        self.var_s = tk.StringVar(value="4")
        self.frame_rescale = ttk.Frame(f)
        self.frame_rescale.grid(row=row, column=0, columnspan=3, sticky="ew", pady=2)
        ttk.Label(self.frame_rescale, text="Rescale").grid(row=0, column=0, sticky="w")
        sp_s = ttk.Spinbox(self.frame_rescale, from_=1, to=32,
                           textvariable=self.var_s, width=8)
        sp_s.grid(row=0, column=1, sticky="ew", padx=4)
        self.inputs.append(sp_s)
        row += 1

        self.var_out_w = tk.StringVar(value="")
        self.var_out_h = tk.StringVar(value="")
        self.frame_outpx = ttk.Frame(f)
        self.frame_outpx.grid(row=row, column=0, columnspan=3, sticky="ew", pady=2)
        ttk.Label(self.frame_outpx, text="Output px").grid(row=0, column=0, sticky="w")
        ent_ow = ttk.Entry(self.frame_outpx, textvariable=self.var_out_w, width=8)
        ent_ow.grid(row=0, column=1, sticky="ew", padx=4)
        ttk.Label(self.frame_outpx, text="x").grid(row=0, column=2)
        ent_oh = ttk.Entry(self.frame_outpx, textvariable=self.var_out_h, width=8)
        ent_oh.grid(row=0, column=3, sticky="ew", padx=4)
        ttk.Label(self.frame_outpx, text="(blank = auto)").grid(row=0, column=4, sticky="w", padx=4)
        self.inputs += [ent_ow, ent_oh]
        row += 1

        self.var_t = tk.StringVar(value="16")
        self._add_spin(f, row, "Thumb h", self.var_t, 4, 128)
        row += 1

        self.var_x = tk.StringVar(value="tmp")
        self._add_field(f, row, "Tmp folder", self.var_x,
                        lambda: self._browse_dir(self.var_x))
        row += 1

        self.var_grid = tk.StringVar(value="")
        self.frame_grid = ttk.Frame(f)
        self.frame_grid.grid(row=row, column=0, columnspan=3, sticky="ew", pady=2)
        ttk.Label(self.frame_grid, text="Grid cols").grid(row=0, column=0, sticky="w")
        sp_grid = ttk.Spinbox(self.frame_grid, from_=1, to=2000,
                              textvariable=self.var_grid, width=8)
        sp_grid.grid(row=0, column=1, sticky="ew", padx=4)
        self.inputs.append(sp_grid)
        row += 1

        self.var_cheat = tk.IntVar(value=0)
        self._add_scale(f, row, "Cheat %", self.var_cheat, 0, 100, 1)
        row += 1

        self.var_a = tk.StringVar()
        self.frame_a = ttk.Frame(f)
        self.frame_a.grid(row=row, column=0, columnspan=3, sticky="ew", pady=2)
        ttk.Label(self.frame_a, text="Antimosaic file").grid(row=0, column=0, sticky="w")
        ent_a = ttk.Entry(self.frame_a, textvariable=self.var_a)
        ent_a.grid(row=0, column=1, sticky="ew", padx=4)
        btn_a = ttk.Button(self.frame_a, text="Browse",
                           command=lambda: self._browse_file(self.var_a))
        btn_a.grid(row=0, column=2, padx=(0, 4))
        self.inputs += [ent_a, btn_a]
        row += 1

        self.var_forbid = tk.StringVar(value="0")
        self.frame_forbid = ttk.Frame(f)
        self.frame_forbid.grid(row=row, column=0, columnspan=3, sticky="ew", pady=2)
        ttk.Label(self.frame_forbid, text="Forbid recon").grid(row=0, column=0, sticky="w")
        sp_forbid = ttk.Spinbox(self.frame_forbid, from_=0, to=50,
                                textvariable=self.var_forbid, width=8)
        sp_forbid.grid(row=0, column=1, sticky="ew", padx=4)
        self.inputs.append(sp_forbid)
        row += 1

        self.var_astyle = tk.StringVar(value="strip")
        # antimosaic tile shape: strip (full-width rows) or grid (cell matrix)
        self.frame_astyle = ttk.Frame(f)
        self.frame_astyle.grid(row=row, column=0, columnspan=3, sticky="ew", pady=2)
        ttk.Label(self.frame_astyle, text="Anti style").grid(row=0, column=0, sticky="w")
        combo_astyle = ttk.Combobox(self.frame_astyle, state="readonly",
                                    textvariable=self.var_astyle,
                                    values=("strip", "grid"), width=8)
        combo_astyle.grid(row=0, column=1, sticky="ew", padx=4)
        self.inputs.append(combo_astyle)
        row += 1

        self.var_scramble = tk.BooleanVar(value=False)
        # force forbid-reconstruction in antimosaic mode for a visible scramble
        self.frame_scramble = ttk.Frame(f)
        self.frame_scramble.grid(row=row, column=0, columnspan=3, sticky="ew", pady=2)
        ttk.Checkbutton(self.frame_scramble, text="Scramble",
                        variable=self.var_scramble).grid(
            row=0, column=1, sticky="w", padx=4)
        row += 1

        row += 1
        btns = ttk.Frame(f)
        btns.grid(row=row, column=0, columnspan=3, sticky="ew", pady=8)
        self.btn_run = ttk.Button(btns, text="Run", command=self._run)
        self.btn_run.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 4))
        self.btn_stop = ttk.Button(btns, text="Stop", command=self._stop,
                                   state=tk.DISABLED)
        self.btn_stop.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(4, 0))
        row += 1

        ttk.Label(f, text="Progress").grid(row=row, column=0, sticky="w", pady=(8, 2))
        row += 1
        self.log = scrolledtext.ScrolledText(f, state="disabled", height=10,
                                             wrap="word")
        self.log.grid(row=row, column=0, columnspan=3, sticky="nsew", pady=2)
        f.rowconfigure(row, weight=1)

    def _add_field(self, parent, row, label, var, browse_cmd=None):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=2)
        entry = ttk.Entry(parent, textvariable=var)
        entry.grid(row=row, column=1, sticky="ew", padx=4)
        self.inputs.append(entry)
        if browse_cmd is not None:
            btn = ttk.Button(parent, text="Browse", command=browse_cmd)
            btn.grid(row=row, column=2, padx=(0, 4))
            self.inputs.append(btn)

    def _add_spin(self, parent, row, label, var, lo, hi):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=2)
        sp = ttk.Spinbox(parent, from_=lo, to=hi, textvariable=var, width=8)
        sp.grid(row=row, column=1, sticky="ew", padx=4)
        self.inputs.append(sp)

    def _add_scale(self, parent, row, label, var, lo, hi, res):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=2)
        sc = tk.Scale(parent, from_=lo, to=hi, resolution=res, variable=var,
                      orient=tk.HORIZONTAL, showvalue=False)
        sc.grid(row=row, column=1, columnspan=2, sticky="ew", padx=4)
        self.inputs.append(sc)

    def _build_preview(self):
        f = self.preview
        ttk.Label(f, text="Preview").grid(row=0, column=0, sticky="w", pady=(0, 4))
        self.preview_label = ttk.Label(f, anchor="center",
                                       text="Run the mosaic to see a preview here.")
        self.preview_label.grid(row=1, column=0, sticky="nsew")
        f.rowconfigure(1, weight=1)
        f.columnconfigure(0, weight=1)

    def _browse_file(self, var):
        path = filedialog.askopenfilename()
        if path:
            var.set(path)

    def _browse_dir(self, var):
        path = filedialog.askdirectory()
        if path:
            var.set(path)

    def _browse_save(self, var):
        path = filedialog.asksaveasfilename(defaultextension=".png")
        if path:
            var.set(path)

    def _open_suggest(self):
        # Popup that recommends a seamless row/column count for a large-format
        # print, from viewing distance, print size and visual acuity (20/20
        # resolves about 1 arcmin, so tile seams vanish once tiles are smaller
        # than D * tan(1/60 deg) at the viewing distance).
        if getattr(self, "suggest_win", None) is not None:
            return
        win = tk.Toplevel(self)
        self.suggest_win = win
        win.title("Mosaic resolution suggester")
        win.transient(self)
        win.resizable(False, False)

        def close():
            self.suggest_win = None
            win.destroy()

        win.protocol("WM_DELETE_WINDOW", close)

        acuity_map = {"20/15 (sharper)": 0.75, "20/20": 1.0, "relaxed (2')": 2.0}
        var_d = tk.StringVar()
        var_w = tk.StringVar()
        var_h = tk.StringVar()
        var_acuity = tk.StringVar(value="20/20")
        var_res = tk.StringVar(value="")

        pad = dict(padx=6, pady=3, sticky="w")
        ttk.Label(win, text="Viewing distance (feet)").grid(
            row=0, column=0, padx=6, pady=3, sticky="w")
        ttk.Entry(win, textvariable=var_d, width=10).grid(
            row=0, column=1, padx=6, pady=3, sticky="w")
        ttk.Label(win, text="Print width (inches)").grid(
            row=1, column=0, padx=6, pady=3, sticky="w")
        ttk.Entry(win, textvariable=var_w, width=10).grid(
            row=1, column=1, padx=6, pady=3, sticky="w")
        ttk.Label(win, text="Print height (inches)").grid(
            row=2, column=0, padx=6, pady=3, sticky="w")
        ttk.Entry(win, textvariable=var_h, width=10).grid(
            row=2, column=1, padx=6, pady=3, sticky="w")
        ttk.Label(win, text="Viewing quality").grid(
            row=3, column=0, padx=6, pady=3, sticky="w")
        ttk.Combobox(win, state="readonly", textvariable=var_acuity,
                     values=tuple(acuity_map), width=10).grid(
            row=3, column=1, padx=6, pady=3, sticky="w")

        ttk.Label(win, text="Target megapixels").grid(
            row=4, column=0, padx=6, pady=3, sticky="w")
        frame_mp = ttk.Frame(win)
        frame_mp.grid(row=4, column=1, padx=6, pady=3, sticky="w")
        var_mp = tk.StringVar()
        ttk.Entry(frame_mp, textvariable=var_mp, width=8).grid(
            row=0, column=0, sticky="w")
        var_aspect = tk.StringVar(value="3:2")
        ttk.Combobox(frame_mp, textvariable=var_aspect,
                     values=("1:1", "4:3", "3:2", "16:9"),
                     width=6).grid(row=0, column=1, sticky="w", padx=4)
        ttk.Button(frame_mp, text="Calculate MP",
                   command=lambda: calc_mp()).grid(
            row=0, column=2, sticky="w", padx=4)
        ttk.Button(frame_mp, text="Apply MP",
                   command=lambda: apply_mp()).grid(
            row=0, column=3, sticky="w", padx=4)

        ttk.Label(win, text="Native tile height (px)").grid(
            row=5, column=0, padx=6, pady=3, sticky="w")
        var_tileh = tk.StringVar()
        ttk.Entry(win, textvariable=var_tileh, width=10).grid(
            row=5, column=1, padx=6, pady=3, sticky="w")

        def _read_vals():
            try:
                d = float(var_d.get())
                w = float(var_w.get())
                h = float(var_h.get())
                a = acuity_map[var_acuity.get()]
            except (ValueError, KeyError):
                messagebox.showerror(
                    "Polyfoto",
                    "Enter numeric values for distance and print size.",
                    parent=win)
                return None
            if d <= 0 or w <= 0 or h <= 0:
                messagebox.showerror(
                    "Polyfoto", "Distance and print size must be positive.",
                    parent=win)
                return None
            return d, w, h, a

        def use_aspect():
            path = self.var_f.get().strip()
            if not path:
                messagebox.showinfo("Polyfoto", "No input file set.", parent=win)
                return
            try:
                im = polyfoto.imread_s(path)
            except Exception:
                messagebox.showerror("Polyfoto", "Could not read input file.",
                                     parent=win)
                return
            wpx, hpx = im.shape[1], im.shape[0]
            try:
                w = float(var_w.get()) if var_w.get().strip() else None
                h = float(var_h.get()) if var_h.get().strip() else None
            except ValueError:
                messagebox.showerror("Polyfoto", "Print size must be numeric.",
                                     parent=win)
                return
            if w and h:
                return
            if w:
                var_h.set("{:.1f}".format(w * hpx / wpx))
            elif h:
                var_w.set("{:.1f}".format(h * wpx / hpx))
            else:
                var_w.set(str(wpx))
                var_h.set(str(hpx))

        def seam_dist_ft(unit_in, acuity):
            return unit_in / math.tan(math.radians(acuity / 60.0)) / 12.0

        def calculate():
            vals = _read_vals()
            if vals is None:
                return
            d, w, h, a = vals
            s, rows, cols = polyfoto.recommend_resolution(d, w, h, a)
            lines = ["min seamless tile: {:.3f} in".format(s),
                     "strip mode rows:   {}".format(rows),
                     "grid mode:         {} x {} ({:,} tiles)".format(
                         rows, cols, rows * cols)]
            try:
                if self.var_n.get().strip():
                    nr = int(self.var_n.get())
                    lines.append("")
                    lines.append("with current Rows={}: seams vanish at "
                                 ">= {:.0f} ft".format(
                                     nr, seam_dist_ft(h / nr, a)))
                    out_h = _effective_out_h()
                    if var_tileh.get().strip():
                        try:
                            nh = int(var_tileh.get())
                            lines.append("")
                            if out_h:
                                lines.extend(polyfoto.tile_detail(
                                    nr, out_h, nh, h, d, a))
                            else:
                                lines.append(
                                    "set the input file to report tile detail")
                            lines.append(
                                "full detail needs output height >= {}".format(
                                    nr * nh))
                        except ValueError:
                            pass
            except ValueError:
                pass
            try:
                if self.var_grid.get().strip():
                    nc = int(self.var_grid.get())
                    lines.append("with current Grid cols={}: seams vanish at "
                                 ">= {:.0f} ft".format(
                                     nc, seam_dist_ft(w / nc, a)))
            except ValueError:
                pass
            try:
                if var_mp.get().strip() and var_aspect.get().strip():
                    aspect = polyfoto.parse_aspect(var_aspect.get())
                    if aspect and aspect > 0:
                        mw, mh = polyfoto.megapixel_size(
                            float(var_mp.get()), aspect)
                        lines.append("")
                        lines.append("target MP: {} x {} ({:.1f} MP)".format(
                            mw, mh, mw * mh / 1e6))
                        lines.append("print DPI: {:.1f} x {:.1f}".format(
                            mw / w, mh / h))
            except (ValueError, TypeError):
                pass
            var_res.set("\n".join(lines))

        def _effective_out_h():
            try:
                if self.var_resmode.get() == "pixels" and \
                        self.var_out_h.get().strip():
                    return int(self.var_out_h.get())
                if self.var_f.get().strip():
                    im = polyfoto.imread_s(self.var_f.get().strip())
                    return im.shape[0] * int(self.var_s.get() or 4)
            except Exception:
                pass
            return None

        def calc_mp():
            try:
                mp = float(var_mp.get())
                aspect = polyfoto.parse_aspect(var_aspect.get())
            except (ValueError, TypeError):
                messagebox.showerror(
                    "Polyfoto", "Enter a valid MP and aspect (e.g. 3:2).",
                    parent=win)
                return
            if mp <= 0 or aspect is None or aspect <= 0:
                messagebox.showerror(
                    "Polyfoto", "MP and aspect must be positive.", parent=win)
                return
            mw, mh = polyfoto.megapixel_size(mp, aspect)
            lines = ["output size: {} x {} ({:.1f} MP)".format(
                mw, mh, mw * mh / 1e6)]
            try:
                pw = float(var_w.get())
                ph = float(var_h.get())
                lines.append("print DPI:   {:.1f} x {:.1f}".format(
                    mw / pw, mh / ph))
            except (ValueError, ZeroDivisionError):
                pass
            var_res.set("\n".join(lines))

        def apply_mp():
            try:
                mp = float(var_mp.get())
                aspect = polyfoto.parse_aspect(var_aspect.get())
            except (ValueError, TypeError):
                messagebox.showerror(
                    "Polyfoto", "Enter a valid MP and aspect (e.g. 3:2).",
                    parent=win)
                return
            if mp <= 0 or aspect is None or aspect <= 0:
                messagebox.showerror(
                    "Polyfoto", "MP and aspect must be positive.", parent=win)
                return
            mw, mh = polyfoto.megapixel_size(mp, aspect)
            self.var_out_w.set(str(mw))
            self.var_out_h.set(str(mh))
            self.var_resmode.set("pixels")
            self._on_resmode_change()
            var_res.set("Output size set to {} x {} px.".format(mw, mh))

        def apply_vals():
            vals = _read_vals()
            if vals is None:
                return
            d, w, h, a = vals
            _, rows, cols = polyfoto.recommend_resolution(d, w, h, a)
            self.var_n.set(str(rows))
            self.var_grid.set(str(cols))

        btns = ttk.Frame(win)
        btns.grid(row=6, column=0, columnspan=2, sticky="ew", padx=6, pady=6)
        ttk.Button(btns, text="Use input aspect",
                   command=use_aspect).pack(side=tk.LEFT, padx=2)
        ttk.Button(btns, text="Calculate",
                   command=calculate).pack(side=tk.LEFT, padx=2)
        ttk.Button(btns, text="Apply to form",
                   command=apply_vals).pack(side=tk.LEFT, padx=2)
        ttk.Button(btns, text="Close", command=close).pack(
            side=tk.LEFT, padx=2)

        ttk.Label(win, textvariable=var_res, justify="left").grid(
            row=7, column=0, columnspan=2, sticky="w", padx=6, pady=(0, 8))

    def _on_mode_change(self, *_):
        mode = self.var_mode.get()
        if mode == "grid":
            self.frame_grid.grid()
            self.frame_a.grid_remove()
            self.frame_forbid.grid_remove()
        elif mode == "antimosaic":
            self.frame_grid.grid_remove()
            self.frame_a.grid()
            self.frame_forbid.grid()
            self.frame_astyle.grid()
            self.frame_scramble.grid()
        else:
            self.frame_grid.grid_remove()
            self.frame_a.grid_remove()
            self.frame_forbid.grid_remove()
            self.frame_astyle.grid_remove()
            self.frame_scramble.grid_remove()

    def _on_resmode_change(self, *_):
        if self.var_resmode.get() == "pixels":
            self.frame_rescale.grid_remove()
            self.frame_outpx.grid()
        else:
            self.frame_outpx.grid_remove()
            self.frame_rescale.grid()

    def _set_running(self, running):
        state = tk.DISABLED if running else tk.NORMAL
        for w in self.inputs:
            w.configure(state=state)
        if running:
            self.combo_mode.configure(state=tk.DISABLED)
            self.btn_run.configure(state=tk.DISABLED)
            self.btn_stop.configure(state=tk.NORMAL)
        else:
            self.combo_mode.configure(state="readonly")
            self.btn_run.configure(state=tk.NORMAL)
            self.btn_stop.configure(state=tk.DISABLED)

    def _run(self):
        mode = self.var_mode.get() or "strip"
        f = self.var_f.get().strip()
        d = self.var_d.get().strip()
        o = self.var_o.get().strip()
        n = self.var_n.get().strip()

        missing = list()
        if not f:
            missing.append("Input file")
        if mode != "antimosaic" and not d:
            missing.append("Source folder")
        if not o:
            missing.append("Output file")
        if not n:
            missing.append("Number of rows")
        if missing:
            messagebox.showerror(
                "Polyfoto",
                "Missing required fields:\n  - " + "\n  - ".join(missing))
            return

        try:
            n = int(n)
            if not (1 <= n <= 2000):
                raise ValueError()
        except ValueError:
            messagebox.showerror("Polyfoto",
                                 "Number of rows must be an integer (1-2000).")
            return

        grid_cols = self.var_grid.get().strip()
        grid_cols = int(grid_cols) if grid_cols else None

        out_w = self.var_out_w.get().strip()
        out_h = self.var_out_h.get().strip()
        try:
            out_w = int(out_w) if out_w else None
            out_h = int(out_h) if out_h else None
            if (out_w is not None and out_w <= 0) or \
                    (out_h is not None and out_h <= 0):
                raise ValueError()
        except ValueError:
            messagebox.showerror(
                "Polyfoto", "Output width/height must be positive integers.")
            return

        params = {
            "mode": mode,
            "f": f,
            "d": d,
            "o": o,
            "n": n,
            "p": float(self.var_p.get()),
            "c": float(self.var_c.get()),
            "s": int(self.var_s.get() or 4),
            "t": int(self.var_t.get() or 16),
            "x": self.var_x.get().strip() or "tmp",
            "recursive": bool(self.var_recursive.get()),
            "cache": bool(self.var_cache.get()),
            "autotune": bool(self.var_autotune.get()),
            "grid_cols": grid_cols,
            "cheat": int(self.var_cheat.get()),
            "antimosaic": self.var_a.get().strip(),
            "forbid": int(self.var_forbid.get() or 0),
            "astyle": self.var_astyle.get(),
            "scramble": bool(self.var_scramble.get()),
            "workers": 0 if self.var_multicore.get() else 1,
            "out_w": out_w,
            "out_h": out_h,
        }

        self.cancel_event = threading.Event()
        self._set_running(True)
        self._append_log("Starting: mode={} rows={}".format(mode, n))
        self.worker = threading.Thread(target=self._worker, args=(params,),
                                       daemon=True)
        self.worker.start()

    def _stop(self):
        if self.worker is not None and self.worker.is_alive():
            self.cancel_event.set()
            self._append_log("CANCELLING...")

    def _worker(self, params):
        old_stdout = sys.stdout
        sys.stdout = StdoutRedirect(self.queue)
        try:
            x = params["x"]
            if not os.path.exists(x):
                os.makedirs(x)

            mode = params["mode"]
            forbid = params["forbid"]
            if mode == "antimosaic":
                # scramble: use a default forbid distance when none is set
                if params["scramble"] and not forbid:
                    forbid = 4
                thumbs = polyfoto.antimosaic_tiles(
                    params["antimosaic"] or params["f"], x,
                    params["t"], params["n"], style=params["astyle"])
                folder_src = x
            else:
                thumbs = polyfoto.convert_or_load(
                    params["d"], x, params["t"], params["recursive"],
                    on_progress=self._on_progress, cancel=self.cancel_event)
                folder_src = params["d"]

            if self.cancel_event.is_set():
                self.queue.put(("done", None))
                return

            tr = polyfoto.tonal_range(params["f"], thumbs, params["t"],
                                      params["n"])
            # autotune compensates for tonal mismatch, so skip the warning then
            if tr is not None and not params["autotune"]:
                lib_min, lib_max, tgt_min, tgt_max = tr
                msgs = list()
                if tgt_min < lib_min - 12:
                    msgs.append(
                        "the target has areas darker than every source image "
                        "({:.0f} vs darkest source {:.0f})".format(
                            tgt_min, lib_min))
                if tgt_max > lib_max + 12:
                    msgs.append(
                        "the target has areas brighter than every source "
                        "image ({:.0f} vs brightest source {:.0f})".format(
                            tgt_max, lib_max))
                if lib_max - lib_min < 50:
                    msgs.append(
                        "all source images are similar in brightness "
                        "(range only {:.0f}-{:.0f})".format(lib_min, lib_max))
                if msgs:
                    text = ("Source library tonal range may be too low "
                            "for this target:\n\n  - " + "\n  - ".join(msgs) +
                            "\n\nThe result may look flat or washed out. "
                            "Try adding darker or brighter source images.")
                    self.queue.put(("warn", text))

            if mode == "grid":
                cnv = polyfoto.build_grid(
                    params["f"], folder_src, thumbs, params["t"], params["s"],
                    params["n"], params["grid_cols"], params["c"], forbid,
                    on_progress=self._on_progress,
                    cancel=self.cancel_event, cache=params["cache"],
                    autotune=params["autotune"],
                    workers=params["workers"] or None,
                    out_w=params["out_w"], out_h=params["out_h"])
            else:
                cnv = polyfoto.build(
                    params["f"], folder_src, thumbs, params["t"], params["s"],
                    params["n"], params["p"], params["c"], forbid,
                    on_progress=self._on_progress,
                    cancel=self.cancel_event, cache=params["cache"],
                    autotune=params["autotune"],
                    workers=params["workers"] or None,
                    out_w=params["out_w"], out_h=params["out_h"])

            if params["cheat"] > 0:
                cnv = polyfoto.overlay_cheat(cnv, params["f"], params["cheat"])

            if self.cancel_event.is_set():
                self.queue.put(("done", None))
                return

            cv2.imwrite(params["o"], cnv)
            self.queue.put(("done", params["o"]))
        except Exception:
            self.queue.put(("error", traceback.format_exc()))
        finally:
            sys.stdout = old_stdout

    def _on_progress(self, status):
        self.queue.put(("log", status))

    def _poll_queue(self):
        try:
            while True:
                kind, payload = self.queue.get_nowait()
                if kind == "log":
                    self._append_log(payload)
                elif kind == "done":
                    self._set_running(False)
                    if payload:
                        self._append_log("DONE :)")
                        self._show_preview(payload)
                    else:
                        self._append_log("Stopped")
                elif kind == "error":
                    self._set_running(False)
                    self._append_log(payload)
                elif kind == "warn":
                    messagebox.showwarning("Polyfoto", payload)
        except queue.Empty:
            pass
        self.after(100, self._poll_queue)

    def _append_log(self, text):
        self.log.configure(state="normal")
        self.log.insert(tk.END, str(text).rstrip() + "\n")
        self.log.see(tk.END)
        self.log.configure(state="disabled")

    def _show_preview(self, path):
        im = cv2.imread(path)
        if im is None:
            self.preview_label.configure(text="Preview unavailable")
            return
        h, w = im.shape[:2]
        maxw = 420
        if w > maxw:
            scale = maxw / float(w)
            im = cv2.resize(im, (maxw, max(1, int(h * scale))))
        ok, buf = cv2.imencode(".png", im)
        if not ok:
            self.preview_label.configure(text="Preview unavailable")
            return
        data = base64.b64encode(buf.tobytes()).decode("ascii")
        photo = tk.PhotoImage(data=data)
        self.preview_label.configure(image=photo, text="")
        self.preview_image = photo


def main():
    app = MosaicApp()
    app.mainloop()


if __name__ == "__main__":
    main()
