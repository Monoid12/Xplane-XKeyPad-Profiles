"""Programmsymbol des Installers (.icns für macOS, .ico für Windows; Aufruf: bau_symbol.py ZIEL): dunkle Kachel mit „P_“ in Pfirsich, wie die Tasten der P_-Profile."""
import os
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont


def kachel(gr):
    b = Image.new("RGBA", (gr, gr), (0, 0, 0, 0))
    z = ImageDraw.Draw(b)
    r = int(gr * 0.22)
    z.rounded_rectangle((int(gr * 0.06), int(gr * 0.06), int(gr * 0.94), int(gr * 0.94)), r, fill=(31, 33, 38, 255))
    try:
        schrift = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", int(gr * 0.42))
    except OSError:
        schrift = ImageFont.load_default()
    z.text((gr / 2, gr / 2), "P_", font=schrift, fill=(255, 200, 170, 255), anchor="mm")
    return b


ziel = sys.argv[1]
os.makedirs(os.path.dirname(os.path.abspath(ziel)), exist_ok=True)
if ziel.endswith(".ico"):                                   # Windows: eine .ico-Datei mit allen Größen
    kachel(256).save(ziel, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    sys.exit(0)
with tempfile.TemporaryDirectory() as t:
    satz = os.path.join(t, "symbol.iconset")
    os.makedirs(satz)
    for gr in (16, 32, 128, 256, 512):
        kachel(gr).save(os.path.join(satz, f"icon_{gr}x{gr}.png"))
        kachel(gr * 2).save(os.path.join(satz, f"icon_{gr}x{gr}@2x.png"))
    subprocess.run(["iconutil", "-c", "icns", satz, "-o", ziel], check=True)
