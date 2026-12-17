__author__ = "Shane Drabing"
__license__ = "MIT"
__version__ = "0.1.0b1"
__email__ = "shane.drabing@gmail.com"

import concurrent.futures
import math
import os
import random
import sys
import threading

import cv2
import numpy as np


# CONSTANTS


IMG_FORMATS = (
    ".bmp", ".dib", ".jp2", ".jpe", ".jpeg", ".jpg", ".pbm",
    ".pgm", ".png", ".ppm", ".ras", ".sr", ".tif", ".tiff",
)


# FUNCTIONS


def prod(itr):
    n = 1
    for x in itr:
        n *= x
    return n


def rint(n):
    return int(round(n))


def sort_closure(prop, row_num):
    def sort_closuref(x):
        return abs(x[0] - row_num * prop)
    return sort_closuref


def endswith_any(string, itr):
    return any(map(string.endswith, itr))


def imread_s(filepath):
    im = cv2.imread(filepath)
    if im is None:
        fmsg = "cannot read from path: '{}'".format
        msg = fmsg(os.path.normpath(filepath))
        raise FileNotFoundError(msg)
    return im


def to_bgr(im):
    if len(im.shape) == 2:
        im = cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
    elif im.shape[2] == 4:
        im = cv2.cvtColor(im, cv2.COLOR_BGRA2BGR)
    return im


def resize_landscape(im, h):
    imh, imw, *_ = im.shape
    ratio = h / imh
    w = round(ratio * imw)
    reim = cv2.resize(im, (w, h))
    reim = to_bgr(reim)
    return reim


def convert_or_load(folder_src, folder_tmp, thumbsize, recursive=False,
                    on_progress=None, cancel=None):
    thumbs = list()
    if recursive:
        folder = list()
        for root, dirs, files in os.walk(folder_src):
            for f in sorted(files):
                if endswith_any(f.lower(), IMG_FORMATS):
                    folder.append(os.path.relpath(
                        os.path.join(root, f), folder_src))
    else:
        folder = list(filter(
            lambda x: endswith_any(x.lower(), IMG_FORMATS),
            os.listdir(folder_src)
        ))
    len_folder = len(folder)

    # raise error if no usable images
    if (len_folder == 0):
        raise ValueError("folder contains no image files")

    for i, name in enumerate(folder):
        if cancel is not None and cancel.is_set():
            msg = "CANCELLED"
            if on_progress is not None:
                on_progress(msg)
            else:
                print(msg.ljust(30))
            return thumbs

        if (i % 100 == 0):
            msg = f"{i} / {len_folder}".ljust(30)
            if on_progress is not None:
                on_progress(msg)
            else:
                print(msg, end="\r")

        path_src = os.path.join(folder_src, name)
        path_tmp = os.path.join(folder_tmp, name)

        try:
            if os.path.exists(path_tmp):
                im = imread_s(path_tmp)
            else:
                im = imread_s(path_src)
                im = resize_landscape(im, thumbsize)
                os.makedirs(os.path.dirname(path_tmp), exist_ok=True)
                try:
                    cv2.imwrite(path_tmp, im)
                except cv2.error:
                    # add argument for strict writing
                    fmsg = "cannot write to {}".format
                    msg = fmsg(os.path.normpath(path_tmp))
                    if False:
                        raise TypeError(msg)
                    print("polyfoto warning: {}".format(msg))
                    continue

            thumbs.append((name, im.astype(np.int16)))
        except FileNotFoundError as msg:
            print("polyfoto warning: {}".format(msg))
        except ValueError as e:
            print("polyfoto warning: {}".format(e))
    return thumbs


def antimosaic_tiles(file_in, folder_tmp, thumbsize, row_num, style="strip"):
    # Slice a source image into the tile pool for antimosaic mode.
    # style="strip": one full-width strip per row.
    # style="grid": a fine matrix of cells so the mosaic gets a visible structure.
    im = to_bgr(imread_s(file_in))
    imh, imw, *_ = im.shape
    rowh = imh / row_num
    u = np.arange(0, imh, rowh)
    v = u + rowh
    thumbs = list()
    if style == "grid":
        col_num = max(1, rint(imw / imh * row_num))
        colw = imw / col_num
        for i, (a, b) in enumerate(zip(map(rint, u), map(rint, v))):
            for j in range(col_num):
                ca = rint(j * colw)
                cb = rint((j + 1) * colw)
                cell = im[a:b, ca:cb]
                name = "tile_{:04d}_{:04d}.png".format(i, j)
                cv2.imwrite(os.path.join(folder_tmp, name), cell)
                small = resize_landscape(cell, thumbsize).astype(np.int16)
                thumbs.append((name, small, i))
    else:
        for i, (a, b) in enumerate(zip(map(rint, u), map(rint, v))):
            strip = im[a:b, :]
            name = "tile_{:04d}.png".format(i)
            cv2.imwrite(os.path.join(folder_tmp, name), strip)
            small = resize_landscape(strip, thumbsize).astype(np.int16)
            thumbs.append((name, small, i))
    return thumbs


def recommend_resolution(view_dist_ft, size_w_in, size_h_in,
                         acuity_arcmin=1.0):
    # Recommend a seamless mosaic resolution for a large-format print.
    # The eye resolves about 1 arcminute (20/20), so a feature smaller than
    # s = D * tan(1/60 deg) at viewing distance D is indistinguishable.
    # Make every printed tile that size or smaller so seams stay invisible
    # until the viewer gets closer than the given distance.
    d_in = view_dist_ft * 12.0
    s = d_in * math.tan(math.radians(acuity_arcmin / 60.0))
    rows = max(1, math.ceil(size_h_in / s))
    cols = max(1, math.ceil(size_w_in / s))
    return s, rows, cols


def fit_canvas(cnv, out_w, out_h, bg=(0, 0, 0)):
    # Resize cnv to exactly out_w x out_h, preserving its aspect by scaling to
    # fit inside and centering on a solid background canvas when the aspects
    # differ (no distortion).
    imh, imw, *_ = cnv.shape
    scale = min(out_w / imw, out_h / imh)
    nw = max(1, rint(imw * scale))
    nh = max(1, rint(imh * scale))
    small = cv2.resize(cnv, (nw, nh))
    canvas = np.full((out_h, out_w, 3), bg, dtype=np.uint8)
    y0 = (out_h - nh) // 2
    x0 = (out_w - nw) // 2
    canvas[y0:y0 + nh, x0:x0 + nw] = small
    return canvas


def _sized_canvas(cnv, rescale, out_w, out_h):
    # Build the canvas from an absolute output size when out_w/out_h is given
    # (a blank axis auto-derives from the source aspect), else use rescale.
    if out_w or out_h:
        imh, imw = cnv.shape[:2]
        if out_w and out_h:
            return fit_canvas(cnv, out_w, out_h)
        if out_w:
            return fit_canvas(cnv, out_w, rint(out_w * imh / imw))
        return fit_canvas(cnv, rint(out_h * imw / imh), out_h)
    return cv2.resize(cnv, (cnv.shape[1] * rescale, cnv.shape[0] * rescale))


def parse_aspect(s):
    # Parse a W:H aspect string ("3:2", "16:9") or a plain float into W/H.
    s = (s or "").strip()
    if not s:
        return None
    if ":" in s:
        a, b = s.split(":", 1)
        try:
            return float(a) / float(b)
        except (ValueError, ZeroDivisionError):
            raise ValueError("bad aspect ratio: '{}'".format(s))
    try:
        return float(s)
    except ValueError:
        raise ValueError("bad aspect ratio: '{}'".format(s))


def megapixel_size(mp, aspect):
    # Pixel width/height for a target megapixel count at a given W/H aspect.
    h = math.sqrt(mp * 1e6 / aspect)
    return rint(aspect * h), rint(h)


def tile_detail(rows, out_h, native_h, print_h=None,
                view_dist_ft=None, acuity=1.0):
    # Report how each tile is rendered at the given output size: output pixels
    # per tile, up/downscale vs native, and the minimum viewing distance at
    # which individual tile pixels fall below the eye's resolving power.
    out_px = out_h / rows if rows else 0.0
    ratio = out_px / native_h if native_h else None
    eff = min(out_px, native_h) if native_h else out_px
    lines = [
        "output px per tile:  {:.1f}".format(out_px),
        "native tile height:  {} px".format(native_h),
    ]
    if ratio is not None:
        if ratio < 1:
            kind = "downscaled"
        elif ratio > 1:
            kind = "upscaled"
        else:
            kind = "native res"
        lines.append("tiles are {} ({:.2f}x native)".format(kind, ratio))
        lines.append("effective px per tile: {:.1f}".format(eff))
    if print_h and view_dist_ft and eff > 0:
        s = print_h / rows
        d_in = s / (eff * math.tan(math.radians(acuity / 60.0)))
        lines.append("min sharp viewing dist: {:.1f} ft".format(d_in / 12.0))
    return lines


def tonal_range(file_in, thumbs, thumbsize, row_num):
    widths = [im.shape[1] for _, im, *rest in thumbs
              if len(im.shape) == 3 and im.shape[2] == 3]
    if not widths:
        return None
    w = max(1, int(np.median(widths)))
    cnv = to_bgr(imread_s(file_in))
    h, *_ = cnv.shape
    rowh = h / row_num
    u = np.arange(0, h, rowh)
    v = u + rowh
    means = list()
    for a, b in zip(map(rint, u), map(rint, v)):
        strip = resize_landscape(cnv[a:b, :], thumbsize)
        for x in range(0, strip.shape[1], w):
            block = strip[:, x:x + w]
            if block.size:
                means.append(float(block.mean()))
    if not means:
        return None
    lib = [float(im.mean()) for _, im, *rest in thumbs
           if len(im.shape) == 3]
    if not lib:
        return None
    return min(lib), max(lib), min(means), max(means)


class _ThumbPack:
    def __init__(self, thumbs):
        self.rebuild(thumbs)

    def rebuild(self, thumbs):
        groups = {}
        for key in thumbs:
            name, im, *rest = key
            if len(im.shape) != 3 or im.shape[2] != 3:
                continue
            w = im.shape[1]
            groups.setdefault(w, []).append((key, rest[0] if rest else None))
        self.keys = list()
        self.origins = list()
        self.groups = list()
        for w in sorted(groups):
            kws = [k for k, o in groups[w]]
            ors = [o for k, o in groups[w]]
            self.keys += kws
            self.origins += ors
            self.groups.append(
                (w, np.stack([k[1] for k in kws]).astype(np.int16)))

    def metrics(self, win, forbid, ref):
        out = np.empty(len(self.keys))
        i = 0
        for w, tw in self.groups:
            n = tw.shape[0]
            winw = win[:, :w]
            cw = winw.shape[1]
            d = np.abs(winw.astype(np.int16)[None] - tw[:, :, :cw, :])
            out[i:i + n] = d.mean(axis=(1, 2, 3))
            i += n
        if forbid > 0 and self.origins:
            origins = np.array([o if o is not None else -1
                                for o in self.origins])
            close = (origins >= 0) & (np.abs(origins - ref) < forbid)
            out = out + close * 1e18
        return out


def _best_key(tmp, xx, thumbs, forbid, ref, pack):
    if pack is not None and pack.keys:
        win = tmp[:, xx:]
        metrics = pack.metrics(win, forbid, ref)
        return pack.keys[int(np.argmin(metrics))]
    compare = list()
    for key in thumbs:
        name, im, *rest = key
        origin = rest[0] if rest else None
        if len(im.shape) != 3 or im.shape[2] != 3:
            continue
        prt = tmp[:, xx:xx + im.shape[1]]
        if prt.shape[1] == 0:
            continue
        diff = abs(prt - im[:, :prt.shape[1]])
        metric = sum(cv2.sumElems(diff)) / prt.size
        if origin is not None and forbid > 0:
            if abs(origin - ref) < forbid:
                metric += 1e18
        compare.append((metric, key))
    _, key = min(compare)
    return key


def _place_row(cnv, ha, hb, orig_row, thumbs, thumbs_copy, folder_src,
               thumbsize, forbid_reconstruction, autotune, cache, consume,
               cancel, resized, pack=None, on_placement=None):
    xa = 0
    row = cnv[ha:hb, :]
    tmp = resize_landscape(row, thumbsize)
    ratio = tmp.shape[1] / row.shape[1]
    placed = 0
    widths = list()

    while xa < row.shape[1]:
        if cancel is not None and cancel.is_set():
            return None
        xx = rint(xa * ratio)
        if xx >= tmp.shape[1]:
            break

        key = _best_key(tmp, xx, thumbs, forbid_reconstruction, orig_row, pack)
        name, im, *rest = key

        # chance to consume
        removed = False
        if consume and random.random() < consume:
            thumbs.remove(key)
            removed = True

        # cycle thumbnails
        if not thumbs:
            thumbs[:] = thumbs_copy
            if pack is not None:
                pack.rebuild(thumbs)
        elif removed and pack is not None:
            pack.rebuild(thumbs)

        path_src = os.path.join(folder_src, name)

        # cache full-res tiles at the current row height so rebuilds avoid re-decoding
        im = resized.get((path_src, row.shape[0])) if cache else None
        if im is None:
            im = resize_landscape(imread_s(path_src), row.shape[0])
            if cache:
                resized[(path_src, row.shape[0])] = im

        xb = int(xa + im.shape[1])
        prt = cnv[ha:hb, xa:xb]
        # autotune: scale the tile's brightness to match the region it fills
        if autotune and prt.size and im.size:
            denom = float(im.mean())
            if denom:
                scale = float(prt.mean()) / denom
                if np.isfinite(scale):
                    im = np.clip(im * scale, 0, 255).astype(np.uint8)
        cnv[ha:hb, xa:xb] = im[:, :prt.shape[1]]
        widths.append(prt.shape[1])
        placed += 1
        xa = xb

        if on_placement is not None:
            avg = sum(widths) / len(widths)
            n = placed + max(0, rint((row.shape[1] - xa) / avg))
            on_placement(placed, n)
    return placed


def build(file_in, folder_src, thumbs, thumbsize,
          rescale, row_num, row_prop, consume,
          forbid_reconstruction=0, on_progress=None, cancel=None,
          cache=True, autotune=False, workers=None, out_w=None, out_h=None):
    cnv = _sized_canvas(to_bgr(imread_s(file_in)), rescale, out_w, out_h)
    cnvh, cnvw, *_ = cnv.shape

    rowh = cnvh / row_num
    u = np.arange(0, cnvh, rowh)
    v = u + rowh
    slices = enumerate(zip(map(rint, u), map(rint, v)))

    len_slices = len(u)
    thumbs_copy = thumbs.copy()
    resized = dict()
    pack = _ThumbPack(thumbs) if thumbs else None

    f = sort_closure(row_prop, row_num)
    ordered = sorted(slices, key=f)

    if workers is None:
        workers = max(1, min(row_num, os.cpu_count() or 1)) if not consume else 1

    if workers > 1 and not consume:
        rows = [(orig_row, ha, hb) for _, (orig_row, (ha, hb)) in enumerate(ordered)]
        total = len(rows)
        done = 0
        step = max(1, total // 20)
        lock = threading.Lock()

        def report_row(placed):
            nonlocal done
            with lock:
                done += 1
                d = done
            if d % step == 0 or d == total:
                msg = f"{d} / {total} rows".ljust(40)
                if on_progress is not None:
                    on_progress(msg)
                else:
                    print(msg, end="\r")

        def work_row(row):
            if cancel is not None and cancel.is_set():
                return
            orig_row, ha, hb = row
            placed = _place_row(cnv, ha, hb, orig_row, thumbs, thumbs_copy,
                                folder_src, thumbsize, forbid_reconstruction,
                                autotune, cache, consume, cancel, resized,
                                pack=pack)
            if placed is None:
                return
            report_row(placed)

        with concurrent.futures.ThreadPoolExecutor(
                max_workers=workers) as ex:
            list(ex.map(work_row, rows))
        if cancel is not None and cancel.is_set():
            msg = "CANCELLED"
            if on_progress is not None:
                on_progress(msg)
            else:
                print(msg.ljust(30))
            return cnv
    else:
        for rowi, (orig_row, (ha, hb)) in enumerate(ordered):
            if cancel is not None and cancel.is_set():
                msg = "CANCELLED"
                if on_progress is not None:
                    on_progress(msg)
                else:
                    print(msg.ljust(30))
                return cnv

            def on_placement(placed, n):
                msg = f"{placed} / {n} images, " + \
                      f"{rowi + 1} / {len_slices} rows".ljust(40)
                if on_progress is not None:
                    on_progress(msg)
                else:
                    print(msg, end="\r")

            _place_row(cnv, ha, hb, orig_row, thumbs, thumbs_copy,
                       folder_src, thumbsize, forbid_reconstruction,
                       autotune, cache, consume, cancel, resized,
                       pack=pack, on_placement=on_placement)

    msg = f"{len_slices} / {len_slices} rows".ljust(40)
    if on_progress is not None:
        on_progress(msg)
    else:
        print(msg)
    return cnv


def _place_grid_cell(cnv, ha, hb, xa, xb, r, c, thumbs, thumbs_copy,
                     folder_src, thumbsize, forbid_reconstruction, autotune,
                     cache, consume, cancel, resized, pack=None):
    cell = cnv[ha:hb, xa:xb]

    tmp = resize_landscape(cell, thumbsize)
    key = _best_key(tmp, 0, thumbs, forbid_reconstruction, r, pack)
    name, im, *rest = key

    # chance to consume
    removed = False
    if consume and random.random() < consume:
        thumbs.remove(key)
        removed = True

    # cycle thumbnails
    if not thumbs:
        thumbs[:] = thumbs_copy
        if pack is not None:
            pack.rebuild(thumbs)
    elif removed and pack is not None:
        pack.rebuild(thumbs)

    path_src = os.path.join(folder_src, name)
    # cache full-res tiles at the current cell height to speed up rebuilds
    full = resized.get((path_src, hb - ha)) if cache else None
    if full is None:
        full = resize_landscape(imread_s(path_src), hb - ha)
        if cache:
            resized[(path_src, hb - ha)] = full
    cw = xb - xa
    if full.shape[1] > cw:
        xoff = (full.shape[1] - cw) // 2
        full = full[:, xoff:xoff + cw]
    elif full.shape[1] < cw:
        full = cv2.resize(full, (cw, hb - ha))
    # autotune: scale the tile's brightness to match the cell it fills
    if autotune and full.size and cell.size:
        scale = float(cell.mean()) / float(full.mean())
        if np.isfinite(scale):
            full = np.clip(full * scale, 0, 255).astype(np.uint8)
    cnv[ha:hb, xa:xb] = full
    return True


def build_grid(file_in, folder_src, thumbs, thumbsize,
               rescale, row_num, grid_cols, consume,
               forbid_reconstruction=0, on_progress=None, cancel=None,
               cache=True, autotune=False, workers=None, parallel=None,
               out_w=None, out_h=None):
    cnv = _sized_canvas(to_bgr(imread_s(file_in)), rescale, out_w, out_h)
    cnvh, cnvw, *_ = cnv.shape

    if grid_cols is None:
        grid_cols = max(1, rint(cnvw / cnvh * row_num))

    cellh = cnvh / row_num
    cellw = cnvw / grid_cols

    thumbs_copy = thumbs.copy()
    resized = dict()
    pack = _ThumbPack(thumbs) if thumbs else None
    total = row_num * grid_cols
    done = 0
    if workers is None:
        workers = max(1, os.cpu_count() or 1) if not consume else 1
    if parallel is None:
        parallel = "cell" if total <= 50000 else "row"

    if workers > 1 and not consume:
        step = max(1, total // 20)
        lock = threading.Lock()

        def report_cell():
            nonlocal done
            with lock:
                done += 1
                d = done
            if d % step == 0 or d == total:
                msg = f"{d} / {total} cells".ljust(40)
                if on_progress is not None:
                    on_progress(msg)
                else:
                    print(msg, end="\r")

        def work_cell(task):
            if cancel is not None and cancel.is_set():
                return
            r, ha, hb, c, xa, xb = task
            _place_grid_cell(cnv, ha, hb, xa, xb, r, c, thumbs, thumbs_copy,
                             folder_src, thumbsize, forbid_reconstruction,
                             autotune, cache, consume, cancel, resized,
                             pack=pack)
            report_cell()

        def work_row(r):
            ha = rint(r * cellh)
            hb = rint((r + 1) * cellh)
            for c in range(grid_cols):
                if cancel is not None and cancel.is_set():
                    return
                xa = rint(c * cellw)
                xb = rint((c + 1) * cellw)
                _place_grid_cell(cnv, ha, hb, xa, xb, r, c, thumbs,
                                 thumbs_copy, folder_src, thumbsize,
                                 forbid_reconstruction, autotune, cache,
                                 consume, cancel, resized, pack=pack)
                report_cell()

        if parallel == "cell":
            tasks = [(r, rint(r * cellh), rint((r + 1) * cellh), c,
                      rint(c * cellw), rint((c + 1) * cellw))
                     for r in range(row_num) for c in range(grid_cols)]
            with concurrent.futures.ThreadPoolExecutor(
                    max_workers=min(workers, len(tasks))) as ex:
                list(ex.map(work_cell, tasks))
        else:
            with concurrent.futures.ThreadPoolExecutor(
                    max_workers=min(workers, row_num)) as ex:
                list(ex.map(work_row, range(row_num)))
        if cancel is not None and cancel.is_set():
            msg = "CANCELLED"
            if on_progress is not None:
                on_progress(msg)
            else:
                print(msg.ljust(30))
            return cnv
    else:
        for r in range(row_num):
            if cancel is not None and cancel.is_set():
                msg = "CANCELLED"
                if on_progress is not None:
                    on_progress(msg)
                else:
                    print(msg.ljust(30))
                return cnv

            ha = rint(r * cellh)
            hb = rint((r + 1) * cellh)
            for c in range(grid_cols):
                xa = rint(c * cellw)
                xb = rint((c + 1) * cellw)
                _place_grid_cell(cnv, ha, hb, xa, xb, r, c, thumbs,
                                 thumbs_copy, folder_src, thumbsize,
                                 forbid_reconstruction, autotune, cache,
                                 consume, cancel, resized, pack=pack)
                done += 1

                msg = f"{c + 1} / {grid_cols} cells, " + \
                      f"{r + 1} / {row_num} rows".ljust(40)
                if on_progress is not None:
                    on_progress(msg)
                elif done % 10 == 0 or done == total:
                    print(msg, end="\r")

    if on_progress is None:
        print(f"{row_num} / {row_num} rows".ljust(40))
    return cnv


def overlay_cheat(cnv, file_in, amount):
    target = to_bgr(imread_s(file_in))
    target = cv2.resize(target, (cnv.shape[1], cnv.shape[0]))
    alpha = amount / 100.0
    return cv2.addWeighted(cnv, 1.0 - alpha, target, alpha, 0)


# SCRIPT


if __name__ == "__main__":
    import argparse

    # setup the parser
    parser = argparse.ArgumentParser()

    # define arguments
    details = (
        ("-f", None, None, str, "Input file name"),
        ("-d", None, None, str, "Input folder name"),
        ("-o", None, None, str, "Output file name"),
        ("-n", None, None, int, "Number of rows"),
        ("-p", "?", 0.5, float, "Proportional center of construction"),
        ("-c", "?", 0.0, float, "Proportional chance of consumption"),
        ("-s", "?", 4, int, "Rescaling factor"),
        ("-t", "?", 16, int, "Pixel height of thumbnails"),
        ("-x", "?", "tmp", str, "Output folder name for thumbnails"),
        ("--mode", "?", "strip", str, "Mosaic mode: strip, grid, antimosaic"),
        (("-a", "--antimosaic"), None, None, str,
         "Antimosaic source image file"),
        ("--forbid-reconstruction", "?", 0, int,
         "Min distance for forbid-reconstruction"),
        ("--cheat", "?", 0, int, "Cheat overlay percentage (0-100)"),
        ("--grid-cols", "?", None, int, "Grid columns (auto if omitted)"),
        ("--antimosaic-style", "?", "strip", str,
         "Antimosaic tile style: strip or grid"),
        ("--scramble", None, None, None,
         "Scramble antimosaic output by forbidding reconstruction",
         "store_true"),
        ("--autotune", None, None, None,
         "Auto-tune tile brightness to match the target", "store_true"),
        ("--recursive", None, None, None,
         "Include subfolders of the source folder", "store_true"),
        ("--suggest", None, None, None,
         "Suggest a seamless mosaic resolution and exit", "store_true"),
        (("-D", "--view-distance"), None, None, float,
         "Viewing distance in feet (for --suggest)"),
        ("--print-w", None, None, float,
         "Print width in inches (for --suggest)"),
        ("--print-h", None, None, float,
         "Print height in inches (for --suggest)"),
        ("--acuity", "?", 1.0, float,
         "Visual acuity in arcminutes, 1.0 = 20/20 (for --suggest)"),
        ("--workers", "?", 0, int,
         "Worker threads for building (0 = auto, 1 = serial)"),
        ("--out-w", "?", None, int,
         "Output width in pixels (overrides -s)"),
        ("--out-h", "?", None, int,
         "Output height in pixels (overrides -s)"),
        ("--mp", "?", None, float,
         "Target megapixels (for --suggest)"),
        ("--aspect", "?", None, str,
         "Aspect ratio W:H or float (for --suggest --mp)"),
        ("--tile-h", "?", None, int,
         "Native tile pixel height (for --suggest)"),
        ("--version", None, None, None, "Show version and exit", "store_true"),
        ("--gui", None, None, None, "Launch GUI", "store_true"),
    )

    # add arguments
    keys = ("nargs", "default", "type", "help", "action")
    for name, *values in details:
        kwargs = dict(zip(keys, values))
        if kwargs.get("action") == "store_true":
            kwargs.pop("nargs", None)
            kwargs.pop("type", None)
        if isinstance(name, tuple):
            parser.add_argument(*name, **kwargs)
        else:
            parser.add_argument(name, **kwargs)

    # parse arguments
    args = parser.parse_args()

    # show version and exit
    if args.version:
        print("polyfoto {}".format(__version__))
        sys.exit(0)

    # launch GUI and exit
    if args.gui:
        import polyfoto_gui
        polyfoto_gui.main()
        sys.exit(0)

    # suggest a seamless mosaic resolution and exit
    if args.suggest:
        if not (args.view_distance and args.print_w and args.print_h):
            parser.error(
                "--suggest needs --view-distance, --print-w and --print-h")
        s, rows, cols = recommend_resolution(
            args.view_distance, args.print_w, args.print_h, args.acuity)
        print("seamless tile size: {:.3f} in".format(s))
        print("strip mode rows:    {}".format(rows))
        print("grid mode:          {} x {} ({:,} tiles)".format(
            rows, cols, rows * cols))
        if args.tile_h:
            for line in tile_detail(
                    rows, rows * args.tile_h, args.tile_h, args.print_h,
                    args.view_distance, args.acuity):
                print(line)
        if args.mp:
            if not args.aspect:
                parser.error("--suggest --mp needs --aspect")
            try:
                aspect = parse_aspect(args.aspect)
            except ValueError as e:
                parser.error(str(e))
            w, h = megapixel_size(args.mp, aspect)
            print("target megapixels:  {:.1f}".format(args.mp))
            print("output size:        {} x {} ({:.1f} MP)".format(
                w, h, w * h / 1e6))
            print("print DPI:          {:.1f} x {:.1f}".format(
                w / args.print_w, h / args.print_h))
        sys.exit(0)

    mode = args.mode or "strip"

    # validate required arguments for the selected mode
    missing = [
        flag for flag, value in (("-f", args.f), ("-o", args.o), ("-n", args.n))
        if value is None
    ]
    if mode != "antimosaic" and args.d is None:
        missing.append("-d")
    if missing:
        parser.error("missing required arguments: " + ", ".join(missing))

    # make "tmp" folder if it doesn't exist
    if not os.path.exists(args.x):
        os.makedirs(args.x)

    # check to see if file_in can be loaded at all
    imread_s(args.f)

    forbid = args.forbid_reconstruction or 0

    # make thumbnails
    print("CONVERTING / LOADING")
    if mode == "antimosaic":
        # scramble: force forbid-reconstruction so tiles are visibly rearranged
        forbid = forbid or 4 if args.scramble else forbid
        thumbs = antimosaic_tiles(
            args.antimosaic or args.f, args.x, args.t, args.n,
            style=args.antimosaic_style
        )
        folder_src = args.x
    else:
        thumbs = convert_or_load(args.d, args.x, args.t,
                                 recursive=args.recursive)
        folder_src = args.d

    # make mosaic
    print("BUILDING".ljust(30))
    workers = args.workers if args.workers > 0 else None
    if mode == "grid":
        cnv = build_grid(
            args.f, folder_src, thumbs, args.t, args.s, args.n,
            args.grid_cols, args.c, forbid, autotune=args.autotune,
            workers=workers, out_w=args.out_w, out_h=args.out_h
        )
    else:
        cnv = build(
            args.f, folder_src, thumbs, args.t, args.s, args.n,
            args.p, args.c, forbid, autotune=args.autotune, workers=workers,
            out_w=args.out_w, out_h=args.out_h
        )

    # overlay cheat
    if args.cheat:
        cnv = overlay_cheat(cnv, args.f, args.cheat)

    # save the canvas
    print("SAVING".ljust(30))
    cv2.imwrite(args.o, cnv)

    # all done
    print("DONE :)".ljust(30))
