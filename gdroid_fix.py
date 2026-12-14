#!/usr/bin/env python3
"""
gdroid_fix.py - Parchea addons de Garry's Mod (descomprimidos) para GDroid.

Hace dos cosas:
  1) .vmt: quita lineas $bumpmap (null-bumpmap y similares) y asegura $model 1
  2) .vtf pequenos (<= --max-size) sin compresion: los reescala sin
     interpolar (cada pixel -> bloque NxN). Asi el filtrado bilineal de
     GDroid ya no los emborrona.

Uso:
    python3 gdroid_fix.py CARPETA_DEL_ADDON [--scale 4] [--max-size 128]

Hace copia .bak de cada archivo que modifica. Sin dependencias externas.
Limitaciones: no toca VTF comprimidos (DXT), con mipmaps, animados ni de
volumen; los lista al final para revisarlos a mano.
"""
import argparse
import os
import re
import shutil
import struct

# formato VTF -> bytes por pixel (solo formatos sin compresion)
BPP = {0: 4, 1: 4, 2: 3, 3: 3, 5: 1, 6: 2, 11: 4, 12: 4, 15: 4}


def backup(path):
    if not os.path.exists(path + ".bak"):
        shutil.copy2(path, path + ".bak")


def fix_vmt(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        txt = f.read()
    new = re.sub(r'^[ \t]*"?\$bumpmap"?[ \t]+"[^"]*"[ \t]*\r?\n', "", txt,
                 flags=re.M | re.I)
    if '"$model"' not in new.lower() and "$model " not in new.lower():
        new = re.sub(r"\{", '{\n\t"$model" "1"', new, count=1)
    if new != txt:
        backup(path)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(new)
        return True
    return False


def fix_vtf(path, scale, max_size):
    with open(path, "rb") as f:
        d = f.read()
    if d[:4] != b"VTF\0":
        return "no es VTF"
    vmaj, vmin, hsize, w, h, flags, frames, first = struct.unpack("<IIIHHIHH", d[4:28])
    fmt = struct.unpack("<I", d[52:56])[0]
    mips = d[56]
    low_fmt = struct.unpack("<i", d[57:61])[0]
    lw, lh = d[61], d[62]
    depth = struct.unpack("<H", d[63:65])[0] if vmin >= 2 else 1
    if w > max_size or h > max_size:
        return None  # ya es grande, no hace falta
    if fmt not in BPP:
        return "formato comprimido/no soportado (%d)" % fmt
    if mips != 1 or frames != 1 or depth != 1:
        return "tiene mipmaps/frames/profundidad"
    if low_fmt == -1 or lw == 0 or lh == 0:
        low_size = 0
    elif low_fmt == 13:  # DXT1
        low_size = max(1, (lw + 3) // 4) * max(1, (lh + 3) // 4) * 8
    else:
        return "miniatura en formato no soportado"
    bpp = BPP[fmt]
    start = hsize + low_size
    img = d[start:start + w * h * bpp]
    if len(img) != w * h * bpp:
        return "tamano de datos inesperado"
    nw, nh = w * scale, h * scale
    if nw > 4096 or nh > 4096:
        return "resultado demasiado grande"
    rows = []
    for y in range(h):
        row = b"".join(img[(y * w + x) * bpp:(y * w + x + 1) * bpp] * scale
                       for x in range(w))
        rows.extend([row] * scale)
    hdr = bytearray(d[:hsize])
    struct.pack_into("<HH", hdr, 16, nw, nh)
    backup(path)
    with open(path, "wb") as f:
        f.write(bytes(hdr) + d[hsize:start] + b"".join(rows))
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--scale", type=int, default=4)
    ap.add_argument("--max-size", type=int, default=128)
    a = ap.parse_args()

    vmts = vtfs = 0
    skipped = []
    for root, _, files in os.walk(a.folder):
        for name in files:
            p = os.path.join(root, name)
            low = name.lower()
            if low.endswith(".vmt"):
                if fix_vmt(p):
                    vmts += 1
            elif low.endswith(".vtf"):
                r = fix_vtf(p, a.scale, a.max_size)
                if r is True:
                    vtfs += 1
                elif r:
                    skipped.append((p, r))
    print("VMT modificados:", vmts)
    print("VTF reescalados:", vtfs)
    if skipped:
        print("Omitidos (revisar a mano):")
        for p, r in skipped:
            print("  ", p, "->", r)


if __name__ == "__main__":
    main()
