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


def convert_or_load(folder_src, folder_tmp, thumbsize,
                    on_progress=None, cancel=None):
    thumbs = list()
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


def antimosaic_tiles(file_in, folder_tmp, thumbsize, row_num):
    im = to_bgr(imread_s(file_in))
    imh, imw, *_ = im.shape
    rowh = imh / row_num
    u = np.arange(0, imh, rowh)
    v = u + rowh
    thumbs = list()
    for i, (a, b) in enumerate(zip(map(rint, u), map(rint, v))):
        strip = im[a:b, :]
        name = "tile_{:04d}.png".format(i)
        cv2.imwrite(os.path.join(folder_tmp, name), strip)
        small = resize_landscape(strip, thumbsize).astype(np.int16)
        thumbs.append((name, small, i))
    return thumbs


def build(file_in, folder_src, thumbs, thumbsize,
          rescale, row_num, row_prop, consume,
          forbid_reconstruction=0, on_progress=None, cancel=None):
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

        while xa < row.shape[1]:
            xx = rint(xa * ratio)

            compare = list()
            for key in thumbs:
                name, im, *rest = key
                origin = rest[0] if rest else None
                # sanity checking
                if len(im.shape) != 3 or im.shape[2] != 3:
                    continue
                prt = tmp[:, xx:xx + im.shape[1]]
                metric = sum(cv2.sumElems(abs(prt - im[:, :prt.shape[1]])))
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

            im = imread_s(path_src)
            im = resize_landscape(im, row.shape[0])

            xb = int(xa + im.shape[1])
            prt = cnv[ha:hb, xa:xb]
            cnv[ha:hb, xa:xb] = im[:, :prt.shape[1]]
            xa = xb

            msg = f"{len(thumbs)} / {len_thumbs} images, " + \
                  f"{rowi} / {len_slices} rows".ljust(40)
            if on_progress is not None:
                on_progress(msg)
            else:
                print(msg, end="\r")

    msg = f"{len(thumbs)} / {len_thumbs} images".ljust(40)
    if on_progress is not None:
        on_progress(msg)
    else:
        print(msg)
    return cnv


def build_grid(file_in, folder_src, thumbs, thumbsize,
               rescale, row_num, col_num, consume,
               forbid_reconstruction=0, on_progress=None, cancel=None):
    cnv = to_bgr(imread_s(file_in))
    cnv = cv2.resize(cnv, (cnv.shape[1] * rescale, cnv.shape[0] * rescale))
    cnvh, cnvw, *_ = cnv.shape

    if col_num is None:
        col_num = max(1, rint(cnvw / cnvh * row_num))

    cellh = cnvh / row_num
    cellw = cnvw / col_num

    len_thumbs = len(thumbs)
    thumbs_copy = thumbs.copy()
    total = row_num * col_num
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
        for c in range(col_num):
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
                metric = sum(cv2.sumElems(abs(prt - im[:, :prt.shape[1]])))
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

            full = imread_s(os.path.join(folder_src, name))
            full = resize_landscape(full, hb - ha)
            cw = xb - xa
            if full.shape[1] > cw:
                xoff = (full.shape[1] - cw) // 2
                full = full[:, xoff:xoff + cw]
            elif full.shape[1] < cw:
                full = cv2.resize(full, (cw, hb - ha))
            cnv[ha:hb, xa:xb] = full
            done += 1

            msg = f"{done} / {total} cells".ljust(40)
            if on_progress is not None:
                on_progress(msg)
            elif done % 10 == 0 or done == total:
                print(msg, end="\r")

    if on_progress is None:
        print(f"{done} / {total} cells".ljust(40))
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
        ("-c", "?", 1.0, float, "Proportional chance of consumption"),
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
        thumbs = antimosaic_tiles(
            args.antimosaic or args.f, args.x, args.t, args.n
        )
        folder_src = args.x
    else:
        thumbs = convert_or_load(args.d, args.x, args.t)
        folder_src = args.d

    # make mosaic
    print("BUILDING".ljust(30))
    if mode == "grid":
        cnv = build_grid(
            args.f, folder_src, thumbs, args.t, args.s, args.n,
            args.grid_cols, args.c, forbid
        )
    else:
        cnv = build(
            args.f, folder_src, thumbs, args.t, args.s, args.n,
            args.p, args.c, forbid
        )

    # overlay cheat
    if args.cheat:
        cnv = overlay_cheat(cnv, args.f, args.cheat)

    # save the canvas
    print("SAVING".ljust(30))
    cv2.imwrite(args.o, cnv)

    # all done
    print("DONE :)".ljust(30))
