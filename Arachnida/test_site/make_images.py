#!/usr/bin/env python3
"""Generate the test images of the Arachnida test site.

Every image carries known metadata, so the output of ./scorpion can be
checked against the manual (index.html). Run it again at any time to
restore the original files:

    python3 test_site/make_images.py
"""

import os
import struct

from PIL import Image, ImageCms, ImageDraw, ImageFont, PngImagePlugin

ROOT = os.path.dirname(os.path.abspath(__file__))
IMG = os.path.join(ROOT, "images")
SAMPLES = os.path.join(ROOT, "samples")

COLORS = {
    0: ("#1f6feb", "#cfe1ff"),
    1: ("#8250df", "#eadcff"),
    2: ("#bf3989", "#ffdcef"),
    3: ("#cf222e", "#ffdcdc"),
    4: ("#bc4c00", "#ffe4cc"),
    5: ("#4d7c0f", "#e1f5c4"),
    6: ("#57606a", "#e6e8eb"),
}


def font(size):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


def card(title, subtitle, depth, size=(480, 320)):
    """A simple labelled picture, so each file is easy to recognise."""
    fg, bg = COLORS[depth]
    im = Image.new("RGB", size, bg)
    d = ImageDraw.Draw(im)
    w, h = size
    for i in range(0, w + h, 28):  # diagonal stripes
        d.line([(i, 0), (i - h, h)], fill=_mix(bg, fg, 0.12), width=10)
    d.rectangle([0, 0, w - 1, h - 1], outline=fg, width=8)
    d.text((28, 28), f"DEPTH {depth}", fill=fg, font=font(26))
    d.text((28, h // 2 - 30), title, fill=fg, font=font(44))
    d.text((28, h // 2 + 28), subtitle, fill=_mix(fg, "#000000", 0.3), font=font(22))
    return im


def _mix(a, b, t):
    a = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def to_rational(deg):
    d = int(deg)
    m = int((deg - d) * 60)
    s = round(((deg - d) * 60 - m) * 60, 2)
    return (float(d), float(m), float(s))


def camera_exif(make, model, date, artist=None, gps=None, software=None):
    ex = Image.Exif()
    ex[0x010F] = make                    # Make
    ex[0x0110] = model                   # Model
    ex[0x0132] = date                    # DateTime
    ex[0x0112] = 1                       # Orientation
    if artist:
        ex[0x013B] = artist              # Artist
        ex[0x8298] = f"(c) 2026 {artist}"  # Copyright
    if software:
        ex[0x0131] = software            # Software
    sub = ex.get_ifd(0x8769)
    sub[0x9003] = date                   # DateTimeOriginal
    sub[0x9004] = date                   # DateTimeDigitized
    sub[0x829A] = 1 / 250                # ExposureTime
    sub[0x829D] = 2.8                    # FNumber
    sub[0x8827] = 200                    # ISOSpeedRatings
    sub[0x920A] = 35.0                   # FocalLength
    sub[0xA434] = f"{make} 35mm f/1.4"   # LensModel
    if gps:
        lat, lon = gps
        g = ex.get_ifd(0x8825)
        g[0x0001] = "N" if lat >= 0 else "S"
        g[0x0002] = to_rational(abs(lat))
        g[0x0003] = "E" if lon >= 0 else "W"
        g[0x0004] = to_rational(abs(lon))
        g[0x0006] = 35.0                 # GPSAltitude
    return ex


def add_xmp_jpeg(path, text):
    """Insert an XMP (APP1) segment right after the JPEG SOI marker."""
    payload = (b"http://ns.adobe.com/xap/1.0/\x00"
               b"<x:xmpmeta xmlns:x='adobe:ns:meta/'><rdf:RDF><rdf:Description "
               + text.encode() + b"/></rdf:RDF></x:xmpmeta>")
    with open(path, "rb") as f:
        data = f.read()
    seg = b"\xFF\xE1" + struct.pack(">H", len(payload) + 2) + payload
    with open(path, "wb") as f:
        f.write(data[:2] + seg + data[2:])


def add_xmp_gif(path, text):
    """Insert an 'XMP DataXMP' application extension before the GIF trailer."""
    with open(path, "rb") as f:
        data = f.read()
    body = text.encode()
    blocks = b"".join(bytes([len(body[i:i + 255])]) + body[i:i + 255]
                      for i in range(0, len(body), 255))
    ext = b"\x21\xFF\x0BXMP DataXMP" + blocks + b"\x00"
    end = data.rfind(b"\x3B")
    with open(path, "wb") as f:
        f.write(data[:end] + ext + data[end:])


def animated(name, depth, path, comment=None):
    frames = []
    for i, label in enumerate(("1 / 3", "2 / 3", "3 / 3")):
        fr = card(name, f"animated GIF - frame {label}", depth, (360, 240))
        frames.append(fr.convert("P", palette=Image.Palette.ADAPTIVE, colors=64))
    kw = {"comment": comment} if comment else {}
    frames[0].save(path, save_all=True, append_images=frames[1:],
                   duration=600, loop=0, **kw)


def main():
    os.makedirs(os.path.join(IMG, "other"), exist_ok=True)
    os.makedirs(SAMPLES, exist_ok=True)
    srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()

    # ---- depth 0 (index.html) -------------------------------------------
    p = os.path.join(IMG, "camera.jpg")
    card("camera.jpg", "EXIF + GPS + XMP + ICC + comment", 0).save(
        p, quality=90, icc_profile=srgb, comment=b"Holiday trip - do not share",
        exif=camera_exif("Canon", "Canon EOS R6", "2026:07:14 18:32:05",
                         artist="Jane Doe", gps=(48.85837, 2.29448),
                         software="Adobe Lightroom 7.2"))
    add_xmp_jpeg(p, "xmlns:dc='http://purl.org/dc/elements/1.1/' "
                    "dc:creator='Jane Doe' dc:rights='All rights reserved'")

    info = PngImagePlugin.PngInfo()
    info.add_text("Author", "John Smith")
    info.add_text("Software", "GIMP 2.10")
    info.add_text("Description", "Company logo - internal draft")
    info.add_itxt("Comment", "Secret project codename: ARACHNE", lang="en")
    card("logo.png", "PNG text chunks + eXIf + DPI", 0).save(
        os.path.join(IMG, "logo.png"), pnginfo=info, dpi=(300, 300),
        exif=camera_exif("Apple", "iPhone 15 Pro", "2026:03:02 09:15:44",
                         gps=(40.41678, -3.70379)))

    animated("banner.gif", 0, os.path.join(IMG, "banner.gif"),
             comment=b"Made by Jane Doe for the marketing team")
    add_xmp_gif(os.path.join(IMG, "banner.gif"), "<xmp>creator=Jane Doe</xmp>")

    card("photo.jpg", "found through srcset", 0).save(
        os.path.join(IMG, "photo.jpg"), quality=88,
        exif=camera_exif("Nikon", "Nikon Z6 II", "2025:12:24 21:03:11"))

    # Ignored formats (spider must NOT download them)
    card("ignored.webp", "not a spider extension", 0, (240, 160)).save(
        os.path.join(IMG, "ignored.webp"))
    with open(os.path.join(IMG, "icon.svg"), "w") as f:
        f.write('<svg xmlns="http://www.w3.org/2000/svg" width="240" height="160">'
                '<rect width="100%" height="100%" rx="12" fill="#e6e8eb"/>'
                '<text x="50%" y="50%" text-anchor="middle" dominant-baseline="middle" '
                'font-family="sans-serif" font-size="20" fill="#57606a">icon.svg (ignored)'
                '</text></svg>')

    # ---- depth 1 ---------------------------------------------------------
    card("level1.bmp", "BMP - no EXIF possible", 1).save(os.path.join(IMG, "level1.bmp"))
    card("other/photo.jpg", "same name, other folder", 1).save(
        os.path.join(IMG, "other", "photo.jpg"), quality=88,
        exif=camera_exif("Sony", "ILCE-7M4", "2026:01:05 11:47:30", artist="Alex Roe"))

    # ---- depth 2..6 --------------------------------------------------------
    card("level2.jpg", "EXIF + GPS (Tokyo)", 2).save(
        os.path.join(IMG, "level2.jpg"), quality=88,
        exif=camera_exif("Fujifilm", "X-T5", "2026:04:01 07:20:00",
                         gps=(35.65858, 139.74543)))
    info = PngImagePlugin.PngInfo()
    info.add_text("Author", "Alex Roe")
    info.add_text("Creation Time", "2026-05-10T16:00:00")
    card("level3.png", "PNG text chunks", 3).save(os.path.join(IMG, "level3.png"),
                                                    pnginfo=info)
    animated("level4.gif", 4, os.path.join(IMG, "level4.gif"),
             comment=b"Depth 4 animation")
    card("level5.jpg", "last level with default -l 5", 5).save(
        os.path.join(IMG, "level5.jpg"), quality=88,
        exif=camera_exif("Google", "Pixel 9", "2026:08:20 13:13:13",
                         gps=(-33.85678, 151.21530)))
    card("level6.png", "only with -l 6 or more", 6).save(os.path.join(IMG, "level6.png"))

    # ---- scorpion samples (not linked from the site) ---------------------
    with open(os.path.join(SAMPLES, "fake.jpg"), "w") as f:
        f.write("This is a text file with a .jpg extension.\n")
    with open(os.path.join(SAMPLES, "notes.txt"), "w") as f:
        f.write("Unsupported extension for scorpion.\n")
    card("clean.png", "no metadata at all", 6, (240, 160)).save(
        os.path.join(SAMPLES, "clean.png"))

    print(f"Test images written to {IMG} and {SAMPLES}")


if __name__ == "__main__":
    main()
