#!/usr/bin/env python3
"""
Zookeeper Character – Pixel Art Sprite Generator
Generates a PNG for every object in the character sheet.

Usage:
    pip install Pillow
    python sprites.py

Output: ./sprites/<name>.png  (each pixel upscaled by SCALE)
"""

from PIL import Image
import os

SCALE = 8
OUT   = "sprites"

# ── Colour palette ────────────────────────────────────────────────────────────
P = {
    ".": (  0,   0,   0,   0),   # transparent
    "O": ( 20,  12,   4, 255),   # dark outline
    # Skin tones
    "S": (245, 192, 133, 255),   # skin mid
    "d": (200, 145,  90, 255),   # skin shadow
    "r": (218, 120,  90, 255),   # cheek blush
    "f": (252, 215, 165, 255),   # face highlight
    "m": (155,  72,  62, 255),   # mouth / lip shadow
    # Eyes
    "W": (255, 255, 255, 255),   # eye white
    "o": ( 50,  28,  10, 255),   # eye pupil / dark
    "u": ( 80,  55,  25, 255),   # eyebrow
    # Hair
    "H": (242, 212,  68, 255),   # blonde
    "h": (198, 165,  38, 255),   # hair shadow
    # Pith helmet
    "P": (200, 184, 110, 255),   # helmet main
    "p": (164, 150,  78, 255),   # helmet shadow
    "q": (130, 116,  52, 255),   # helmet dark
    # Uniform khaki
    "K": (196, 158,  94, 255),   # khaki light
    "k": (154, 118,  58, 255),   # khaki mid-shadow
    "j": (116,  88,  34, 255),   # khaki dark crease
    # Belt / olive green
    "G": ( 76, 116,  48, 255),   # olive belt
    # Patches
    "g": ( 46, 170,  56, 255),   # bright green (save patch)
    "L": ( 56, 126, 192, 255),   # blue patch bg
    "l": (100, 168, 228, 255),   # blue patch highlight
    "Z": (218, 200, 128, 255),   # tan patch bg
    "z": (170, 148,  78, 255),   # tan patch shadow
    "w": (238, 236, 228, 255),   # off-white
    # Boots / leather
    "B": (108,  58,  38, 255),   # brown leather
    "b": ( 70,  36,  16, 255),   # dark brown
    "x": ( 46,  22,   8, 255),   # sole
    # Binoculars
    "N": ( 28,  28,  28, 255),   # body near-black
    "n": ( 42,  58,  90, 255),   # lens dark blue
    # Elephant patch
    "E": ( 96,  96, 126, 255),   # elephant grey
    "e": ( 62,  62,  92, 255),   # elephant dark
    # Tap-button gold ring
    "C": (192, 148,  60, 255),   # gold mid
    "c": (148, 106,  36, 255),   # gold shadow
    "Y": (252, 220,  48, 255),   # gold highlight
    # Button inner bg
    "I": ( 38,  32,  22, 255),
    "i": ( 58,  48,  32, 255),
}

SPRITES = {}

# ┌─────────────────────────────────────────────────────────────┐
# │  PITH HELMET  (16 × 10)                                     │
# └─────────────────────────────────────────────────────────────┘
SPRITES["helmet"] = """\
....PPPPPPPP....
...PPPPppPPPP...
..PPppppppppPP..
..PPGGGGGGGGPP..
.PPGGGGGGGGPPP..
.PPPpPpPpPpPPP..
PPPPppppppppPPP.
PPppppppppppppPP
OppppppppppppppO
.OOOOOOOOOOOOOO.
"""

# ┌─────────────────────────────────────────────────────────────┐
# │  BINOCULARS  (12 × 8)                                       │
# └─────────────────────────────────────────────────────────────┘
SPRITES["binoculars"] = """\
.ONNNkONNNk.
ONNNNNONNNNk
ONnnNNONnnNk
ONnnNNONnnNk
ONNNNNONNNNk
.ONNNkONNNk.
..OkNOONkO..
...OkOOkO...
"""

# ┌─────────────────────────────────────────────────────────────┐
# │  BOOTS PAIR  (18 × 11)                                      │
# └─────────────────────────────────────────────────────────────┘
SPRITES["boots"] = """\
...OBBo...OBBo..
..OBBBo...OBBBo.
.OBBBBo...OBBBBo
OBBBBBo...OBBBBo
OBBBBbbOObbBBBBo
OBBBBBBOOBBBBBBo
ObBBBBBOOBBBBBbo
ObbBBBBOOBBBBbbo
OxxxxxBOOBxxxxxO
OxxxxxOOOOxxxxxO
.OOOOOOOOOOOOOO.
"""

# ┌─────────────────────────────────────────────────────────────┐
# │  ZOO KEEPER PATCH  (20 × 8)                                 │
# └─────────────────────────────────────────────────────────────┘
SPRITES["patch_zookeeper"] = """\
OOOOOOOOOOOOOOOOOOOo
OZZZZZZZZZZZZZZZZZzo
OZOOOOOOOOOOOOOOOzzo
OZOwwwwwwwwwwwwwzzzo
OZOwwwwwwwwwwwwwzzzo
OZOOOOOOOOOOOOOOzzo.
OZZZZZZZZZZZZZZZzzo.
OOOOOOOOOOOOOOOOooo.
"""

# ┌─────────────────────────────────────────────────────────────┐
# │  ELEPHANT BADGE  (14 × 14)                                  │
# └─────────────────────────────────────────────────────────────┘
SPRITES["patch_elephant"] = """\
OOOOOOOOOOOOOo
OLLLLLLLLLLLLo
OLllLLLLLLLLLo
OLLLLLEEEELLLo
OLLLEEEEEELLLo
OLLLEeEeEELLLo
OLLLEEEEEELLLo
OLLlEEEEEELLLo
OLLLLLEELLLLLo
OLLLLLEEELLLLo
OLLLLllLLLlLLo
OLLLLLLLLLLLLo
OLLLLLLLLLLLLo
OOOOOOOOOOOOoo
"""

# ┌─────────────────────────────────────────────────────────────┐
# │  SAVE THE ANIMALS PATCH  (12 × 14)                          │
# └─────────────────────────────────────────────────────────────┘
SPRITES["patch_save"] = """\
OOOOOOOOOOOo
OggggggggggO
OgwwwwwwwwgO
OgwwwwwwwwgO
OgwwwwwwwwgO
OgwwwwwwwwgO
OgwwwwwwwwgO
OgwwwwwwwwgO
OgwwwwwwwwgO
OgwwwwwwwwgO
OgwwwwwwwwgO
OgwwwwwwwwgO
OggggggggggO
OOOOOOOOOOoo
"""

# ┌─────────────────────────────────────────────────────────────┐
# │  DETAILED CHARACTER – FRONT VIEW  (24 × 50)                 │
# │  Larger grid for more facial + clothing detail.             │
# └─────────────────────────────────────────────────────────────┘
SPRITES["character_front"] = """\
.......PPPPPPPPPP.......
......PPPPPppPPPPPP.....
.....PPPPpppppPPPPPP....
....PPPGGGGGGGGpPPPPP...
....PPGGGGGGGGGGpPPPPP..
....PPPpppppppppPPPPPP..
...PPPPpppppppppPPPPPP..
..PPPPPpppppppppPPPPPPP.
.OppppppppppppppppppppO.
.OOOOOOOOOOOOOOOOOOOOOO.
........OHHHHHHHHO......
.......OHHhHHHHhHHO.....
......OSSSSSSSSSSSSSO...
.....OSSSSSSSSSSSSSSSSo.
.....OSSSSSoWSSSWSoSSSSo
.....OSSSSWooSSoOoWSSSSo
.....OSSSSSuuSSuuSSSSSo.
.....OSSSSSSSSSSSSSSSSo.
.....OSSSSSSSrSSrSSSSSSo
.....OSSSSSSSSSSSSSSSSo.
.....OSSSSSSmSSmSSSSSSSo
......OSSSSSSSSSSSSSSo..
......OOKKKKKKKKKKKOo...
.....OKkKKKKKKKKKkKKO...
....OKKKKKKKKKKKKKKKKo..
...OKKKKKKKKKKKKKKKKKKo.
...OKKZZKKKKKKKKKKZZKKo.
...OKKZzKKKKKKKKKKZzKKo.
...OKKKKKKKKKKKKKKKKKKo.
...OKKKNNNNNNNNNNNKKKKo.
...OKKKNnnNNNNNnnNKKKKo.
...OKKKNNNNNNNNNNNKKKKo.
...OKKKKKKKKKKKKKKKKKKo.
....OKkKKKKKKKKKKKkKKo..
...OGGGGGGGGGGGGGGGGGGО.
...OGGGGcCCKKKCCcGGGGGo.
....OKKKKKKKKKKKKKKKKo..
....OKKkKKKKKKKKKkKKKo..
....OKKkKKKKKKKKKkKKKo..
....OKKkKKKKKKKKKkKKKo..
....OjKKkKKKKKKKkKKKjo..
....OjKKkKKKKKKKkKKKjo..
....OjKKkKOOOOKkKKKjo...
.....OjKKOOOOOOKKjo.....
.....OBBBBOOOOBBBBo.....
.....OBBBBOOOOBBBBo.....
.....OBBBBOOOOBBBBo.....
.....OBBBbOOOObBBBo.....
.....ObBBbOOOObbBbo.....
.....ObbbxOOOOxbbbo.....
......OxbOOOOObxO.......
......OxxOOOOOxxO.......
.......OOOOOOOOO........
"""

# ┌─────────────────────────────────────────────────────────────┐
# │  LEFT PROFILE  (14 × 30)                                    │
# └─────────────────────────────────────────────────────────────┘
SPRITES["character_left"] = """\
...PPPPPP...
..PPPPppPP..
.PPGGGGGpPP.
.PPpppppPPP.
PPppppppppP.
OppppppppO..
.OOOOOOOOO..
..OHHHHHO...
.OSSSSSSO...
.OSSoSSSo...
.OSSSSSSo...
.OSSSSSO....
..OKKKKO....
.OKKKKKKO...
.OKLnNKKO...
.OKnNNKKO...
.OKKKKKKO...
.OGGGGGO....
..OKKKKO....
..OKKkKO....
..OKKkKO....
..OBBBKo....
..OBBBbo....
..OBBBbo....
..OBbbbo....
...OxOO.....
...OxO......
....OO......
"""

# ┌─────────────────────────────────────────────────────────────┐
# │  RIGHT PROFILE  (14 × 28)                                   │
# └─────────────────────────────────────────────────────────────┘
SPRITES["character_right"] = """\
...PPPPPP...
..PPPPppPP..
.PPGGGGGpPP.
.PPpppppPPP.
PPppppppppP.
OppppppppO..
.OOOOOOOOO..
...OHHHHO...
..OSSSSSO...
..OSSoSSo...
..OSSSSS....
..OSSSSO....
...OKKKO....
..OKKKKKKO..
..OKKKKgKO..
..OKKKKgKO..
..OGGGGGGO..
..OKKKKKO...
...OKKkO....
...OKKkO....
...OBBBo....
...OBBbo....
...Obbbo....
...OxOO.....
....OO......
"""

# ┌─────────────────────────────────────────────────────────────┐
# │  RUNNING ACTION SPRITE  (18 × 24)                           │
# │  Slightly wider / taller than original for extra detail.    │
# └─────────────────────────────────────────────────────────────┘
SPRITES["action_run"] = """\
.....PPPPPPPPPP.....
....PPPPppPPPPPP....
...PPGGGGGGpPPPP....
...PPpppppppPPPPP...
..OppppppppppppO....
..OOOOOOOOOOOOO.....
.....OHHHHHHHHO.....
....OSSSSSSSSSO.....
....OSoSSSSrSSo.....
....OSSSSSSSSO......
.....OKKKKKKKKO.....
....OKKKKKKKKKKKO...
....OKKKNNNNNKKKo...
....OKKKNnnNKKKKo...
....OKKKNNNNKKKKo...
....OGGGGGGGGGGGO...
....OKKKKKKKKKKKo...
....OKKkKKKKKkKKo...
...OKkKOOOOOkKKKo...
...OBBBOOOOOBBBo....
...OBBBOOOOOBBBo....
...OBBbOOOOOBBbo....
...Obbbx.OOxbbbo....
....OxO...OxOoo.....
"""

# ┌─────────────────────────────────────────────────────────────┐
# │  JUMP ACTION SPRITE  (22 × 30)                              │
# │  Arms spread wide, legs kicked out – star-jump pose.        │
# └─────────────────────────────────────────────────────────────┘
SPRITES["action_jump"] = """\
......PPPPPPPPPP......
.....PPPPppPPPPPP.....
....PPGGGGGGpPPPPP....
....PPpppppppPPPPP....
...OppppppppppppO.....
...OOOOOOOOOOOOO......
......OHHHHHHHHO......
.....OSSSSSSSSSO......
.....OSoSSSSrSSo......
.....OSSSSSSSSO.......
......OKKKKKKKKO......
.....OKKKKKKKKKKKO....
KKKo..OKKNNNNNKKO.oKK.
KKKo..OKNNNNNNKKO.oKK.
KKko..OKNNNNNKKO..okK.
.Kko..OKKNNNKKO...okk.
......OGGGGGGGGО......
......OKKKKKKKKKKO....
......OKKkKKKkKKO.....
....OKkKKOOOOKkKKO....
...OKkKKO....OKkKKO...
..OBBBBBo....oBBBBBo..
..OBBBBBo....oBBBBBo..
..OBBBBbo....obBBBBo..
..ObbbBBO....OBBbbbO..
...OxbbO......ObbxO...
...OxxO........OxxO...
....OO..........OO....
"""

# ┌─────────────────────────────────────────────────────────────┐
# │  TAP BUTTON  (33 × 34) – gold ring containing run sprite   │
# └─────────────────────────────────────────────────────────────┘
SPRITES["tap_button"] = """\
........CCCCCCCCCCCCCCCc........
.....CCCCCCCCCCCCCCCCCCCCCc.....
...CCCCCCCCCCCCCCCCCCCCCCCCCcc..
..CCCCCYYYYYYYYYYYYYYYYYCCCCCcc.
.CCCCYYYYYYYYYYYYYYYYYYYYCCCCcc.
.CCCYYYYYcccccccccccccccYYYCCcc.
CCCYYcccccIIIIIIIIIIIIcccccYCcc.
CCCYcccIIIIIIIIIIIIIIIIIccccYcc.
CCCYccIIIIIIIIIIIIIIIIIIIcccYcc.
CCCYcIIIII..PPPPPPPP..IIIIIcYcc.
CCCcIIIII..PPPPppPPPP..IIIIIccc.
CCCcIIIII.PPGGGGGGpPPP.IIIIIccc
CCCcIIIII.PPpppppppPPP.IIIIIccc
CCCcIIIIIOppppppppppPO.IIIIIccc
CCCcIIIII.OOOOOOOOOOO..IIIIIccc
CCCcIIIII.OHHHHHHHHO...IIIIIccc
CCCcIIIII.OSSSSSSSSSo..IIIIIccc
CCCcIIIII.OSoSSrSSSo...IIIIIccc
CCCcIIIII..OSSSSSSSO...IIIIIccc
CCCcIIIII..OKKKKKKO....IIIIIccc
CCCcIIIII.OKKKNNNKKKO..IIIIIccc
CCCcIIIII.OKKNNNNNKKO..IIIIIccc
CCCcIIIII..OGGGGGGGO...IIIIIccc
CCCcIIIII..OKKkKKKKO...IIIIIccc
CCCcIIIIII.OBBKOKBBo.IIIIIIccc.
CCCYcIIIII.OBBbOoBBo.IIIIIcYcc.
CCCYcccIIIIIIIIIIIIIIIIIcccYcc.
CCCYYcccccIIIIIIIIIIIIcccccYCcc
.CCCYYYYYcccccccccccccccYYYCCcc.
.CCCCYYYYYYYYYYYYYYYYYYYYCCCcc.
..CCCCCCCYYYYYYYYYYYYYYCCCCCcc.
...CCCCCCCCCCCCCCCCCCCCCCCCccc..
.....CCCCCCCCCCCCCCCCCCCCccc.....
........ccccccccccccccccc........
"""

# ── Renderer ──────────────────────────────────────────────────────────────────

def render(name: str, pixel_data: str, scale: int = SCALE) -> None:
    rows   = [r for r in pixel_data.split("\n") if r]
    height = len(rows)
    width  = max(len(r) for r in rows)

    img    = Image.new("RGBA", (width * scale, height * scale), (0, 0, 0, 0))
    pixels = img.load()

    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            color = P.get(ch, (255, 0, 255, 255))   # magenta = unmapped char
            for py in range(scale):
                for px in range(scale):
                    pixels[x * scale + px, y * scale + py] = color

    os.makedirs(OUT, exist_ok=True)
    path = f"{OUT}/{name}.png"
    img.save(path)
    print(f"  {name:30s}  {width:>2} × {height:>2} px  →  {width*scale} × {height*scale}  {path}")


# ── Sprite table ──────────────────────────────────────────────────────────────

SPRITE_TABLE = [
    ("helmet",           SPRITES["helmet"]),
    ("binoculars",       SPRITES["binoculars"]),
    ("boots",            SPRITES["boots"]),
    ("patch_zookeeper",  SPRITES["patch_zookeeper"]),
    ("patch_elephant",   SPRITES["patch_elephant"]),
    ("patch_save",       SPRITES["patch_save"]),
    ("character_front",  SPRITES["character_front"]),
    ("character_left",   SPRITES["character_left"]),
    ("character_right",  SPRITES["character_right"]),
    ("action_run",       SPRITES["action_run"]),
    ("action_jump",      SPRITES["action_jump"]),
    ("tap_button",       SPRITES["tap_button"]),
]

if __name__ == "__main__":
    print(f"Generating {len(SPRITE_TABLE)} sprites  (scale = {SCALE}×)\n")
    for name, data in SPRITE_TABLE:
        render(name, data)
    print(f"\nAll sprites saved to ./{OUT}/")
