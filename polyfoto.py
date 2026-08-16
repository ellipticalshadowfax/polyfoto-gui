__author__ = "Shane Drabing"
__license__ = "MIT"
__version__ = "0.4.0"
__email__ = "shane.drabing@gmail.com"

import os
import random
import sys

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

        path_src = os.path.realpath(os.path.join(folder_src, name))
        path_tmp = os.path.realpath(os.path.join(folder_tmp, name))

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


def build(file_in, folder_src, thumbs, thumbsize,
          rescale, row_num, row_prop, consume,
          forbid_reconstruction=0, on_progress=None, cancel=None,
          cache=True, autotune=False):
    cnv = to_bgr(imread_s(file_in))
    cnv = cv2.resize(cnv, (cnv.shape[1] * rescale, cnv.shape[0] * rescale))
    cnvh, cnvw, *_ = cnv.shape

    rowh = cnvh / row_num
    u = np.arange(0, cnvh, rowh)
    v = u + rowh
    slices = enumerate(zip(map(rint, u), map(rint, v)))

    len_slices = len(u)
    len_thumbs = len(thumbs)
    thumbs_copy = thumbs.copy()
    resized = dict()

    f = sort_closure(row_prop, row_num)
    for rowi, (orig_row, (ha, hb)) in enumerate(sorted(slices, key=f)):
        if cancel is not None and cancel.is_set():
            msg = "CANCELLED"
            if on_progress is not None:
                on_progress(msg)
            else:
                print(msg.ljust(30))
            return cnv

        xa = 0
        row = cnv[ha:hb, :]
        tmp = resize_landscape(row, thumbsize)
        ratio = tmp.shape[1] / row.shape[1]
        placed = 0
        widths = list()

        while xa < row.shape[1]:
            xx = rint(xa * ratio)
            if xx >= tmp.shape[1]:
                break

            compare = list()
            for key in thumbs:
                name, im, *rest = key
                origin = rest[0] if rest else None
                # sanity checking
                if len(im.shape) != 3 or im.shape[2] != 3:
                    continue
                prt = tmp[:, xx:xx + im.shape[1]]
                if prt.shape[1] == 0:
                    continue
                diff = abs(prt - im[:, :prt.shape[1]])
                metric = sum(cv2.sumElems(diff)) / prt.size
                if origin is not None and forbid_reconstruction > 0:
                    if abs(origin - orig_row) < forbid_reconstruction:
                        metric += 1e18
                compare.append((metric, key))

            _, key = min(compare)
            name, im, *rest = key
            
            # chance to consume
            if random.random() < consume:
                thumbs.remove(key)

            # cycle thumbnails
            if not thumbs:
                thumbs = thumbs_copy.copy()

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
                scale = float(prt.mean()) / float(im.mean())
                if np.isfinite(scale):
                    im = np.clip(im * scale, 0, 255).astype(np.uint8)
            cnv[ha:hb, xa:xb] = im[:, :prt.shape[1]]
            widths.append(prt.shape[1])
            placed += 1
            xa = xb

            avg = sum(widths) / len(widths)
            n = placed + max(0, rint((row.shape[1] - xa) / avg))
            msg = f"{placed} / {n} images, " + \
                  f"{rowi + 1} / {len_slices} rows".ljust(40)
            if on_progress is not None:
                on_progress(msg)
            else:
                print(msg, end="\r")

    msg = f"{len_slices} / {len_slices} rows".ljust(40)
    if on_progress is not None:
        on_progress(msg)
    else:
        print(msg)
    return cnv


def build_grid(file_in, folder_src, thumbs, thumbsize,
               rescale, row_num, grid_cols, consume,
               forbid_reconstruction=0, on_progress=None, cancel=None,
               cache=True, autotune=False):
    cnv = to_bgr(imread_s(file_in))
    cnv = cv2.resize(cnv, (cnv.shape[1] * rescale, cnv.shape[0] * rescale))
    cnvh, cnvw, *_ = cnv.shape

    if grid_cols is None:
        grid_cols = max(1, rint(cnvw / cnvh * row_num))

    cellh = cnvh / row_num
    cellw = cnvw / grid_cols

    len_thumbs = len(thumbs)
    thumbs_copy = thumbs.copy()
    resized = dict()
    total = row_num * grid_cols
    done = 0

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
            cell = cnv[ha:hb, xa:xb]

            tmp = resize_landscape(cell, thumbsize)
            compare = list()
            for key in thumbs:
                name, im, *rest = key
                origin = rest[0] if rest else None
                # sanity checking
                if len(im.shape) != 3 or im.shape[2] != 3:
                    continue
                prt = tmp[:, :im.shape[1]]
                if prt.shape[1] == 0:
                    continue
                diff = abs(prt - im[:, :prt.shape[1]])
                metric = sum(cv2.sumElems(diff)) / prt.size
                if origin is not None and forbid_reconstruction > 0:
                    if abs(origin - r) < forbid_reconstruction:
                        metric += 1e18
                compare.append((metric, key))

            _, key = min(compare)
            name, im, *rest = key

            # chance to consume
            if random.random() < consume:
                thumbs.remove(key)

            # cycle thumbnails
            if not thumbs:
                thumbs = thumbs_copy.copy()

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

    # make "tmp" folder if it doesn't exist
    if not os.path.exists(args.x):
        os.makedirs(args.x)

    # check to see if file_in can be loaded at all
    imread_s(args.f)

    mode = args.mode or "strip"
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
    if mode == "grid":
        cnv = build_grid(
            args.f, folder_src, thumbs, args.t, args.s, args.n,
            args.grid_cols, args.c, forbid, autotune=args.autotune
        )
    else:
        cnv = build(
            args.f, folder_src, thumbs, args.t, args.s, args.n,
            args.p, args.c, forbid, autotune=args.autotune
        )

    # overlay cheat
    if args.cheat:
        cnv = overlay_cheat(cnv, args.f, args.cheat)

    # save the canvas
    print("SAVING".ljust(30))
    cv2.imwrite(args.o, cnv)

    # all done
    print("DONE :)".ljust(30))
