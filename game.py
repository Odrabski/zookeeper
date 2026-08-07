"""
Zoo Keeper's Rescue & Feast
A single-button side-scrolling platformer.

Install: pip install pygame numpy
Run:     python game.py

Controls:
  SPACE / Click / Tap — Jump (when running) or Feed (when near a hungry animal)
"""

import sys, math, random, asyncio
import os, re, json, datetime
import pygame

try:
    import threading
    _HAS_THREADING = True
except Exception:
    _HAS_THREADING = False

try:
    import numpy as np
    _HAS_NUMPY = True
except Exception:
    _HAS_NUMPY = False

_IS_WEB = sys.platform == "emscripten"

# ─── Constants ────────────────────────────────────────────────────────────────
VERSION      = "1.00.00"
SCREEN_W, SCREEN_H = 480, 854
FPS          = 60
GRAVITY      = 0.55
JUMP_VEL       = -13.5
SUPER_JUMP_VEL = -20.25
PLAYER_SPEED = 3.2
FEEDER_DIST  = 52
FEED_FRAMES  = 84      # frames to complete one feeding (1.4 s at 60 fps)
DEATH_FRAMES = 75
INVINC_FRAMES= 120
GROUND_H     = 134     # height of ground block drawn at bottom

# ─── Colours ──────────────────────────────────────────────────────────────────
C = dict(
    sky_sav   = (255, 200, 100),
    sky_jun   = (60,  140,  50),
    sky_saf   = (140, 200, 230),
    horizon   = (230, 160,  60),
    ground    = (110,  70,  30),
    grass     = ( 80, 160,  50),
    dirt      = (139,  90,  43),
    rock      = (110, 100,  90),
    log_c     = (140,  90,  50),
    ice_c     = (180, 220, 240),
    water     = ( 64, 128, 200),
    pit       = ( 20,  14,   8),
    heart_on  = (220,  50,  50),
    heart_off = ( 80,  30,  30),
    score_txt = (255, 240, 100),
    hud_bg    = ( 20,  18,  28),
    fed_grn   = ( 60, 200,  80),
    pend_grey = ( 90,  90,  90),
    curr_gold = (255, 200,   0),
    white     = (255, 255, 255),
    black     = (  0,   0,   0),
    skin      = (230, 190, 150),
    khaki     = (180, 160,  80),
    hair      = (220, 180,  60),
    olive     = (100, 140,  60),
    boot      = ( 80,  60,  40),
)

# ─── Sound Generation ─────────────────────────────────────────────────────────

def _make_tone(freq, ms, vol=0.28, shape="sine"):
    sr = 22050
    n  = int(sr * ms / 1000)
    t  = np.linspace(0, ms / 1000, n, endpoint=False)
    if shape == "sine":
        w = np.sin(2 * np.pi * freq * t)
    elif shape == "square":
        w = np.sign(np.sin(2 * np.pi * freq * t))
    elif shape == "saw":
        w = 2 * (t * freq - np.floor(t * freq + 0.5))
    else:  # noise
        w = np.random.uniform(-1, 1, n)
    fade = np.ones(n)
    fs = int(n * 0.75)
    fade[fs:] = np.linspace(1, 0, n - fs)
    w = np.clip(w * fade * vol, -1, 1)
    s = (w * 32767).astype(np.int16)
    stereo = np.column_stack([s, s])
    return pygame.sndarray.make_sound(np.ascontiguousarray(stereo))

def _make_arp(freqs, ms_each, vol=0.28, shape="sine"):
    """Short multi-tone arpeggio — used for eat and coin SFX."""
    sr = 22050
    parts = []
    for freq in freqs:
        n = max(1, int(sr * ms_each / 1000))
        t = np.linspace(0, ms_each / 1000, n, endpoint=False)
        if shape == "sine":
            w = np.sin(2 * np.pi * freq * t)
        else:
            w = np.sign(np.sin(2 * np.pi * freq * t))
        fade = np.ones(n)
        fs = int(n * 0.55)
        fade[fs:] = np.linspace(1, 0, n - fs)
        parts.append(w * fade)
    audio = np.clip(np.concatenate(parts) * vol, -1, 1)
    s16 = (audio * 32767).astype(np.int16)
    return pygame.sndarray.make_sound(np.ascontiguousarray(np.column_stack([s16, s16])))

def _synth(notes, bpm, sr=22050):
    """
    Build a chiptune audio buffer from a note sequence.
    notes: list of (lead_hz, bass_hz, beats)  -- 0 = rest
    Returns stereo int16 contiguous numpy array.
    """
    bps = bpm / 60.0
    segments = []
    for lead, bass, beats in notes:
        n = max(1, int(sr * beats / bps))
        t = np.linspace(0, beats / bps, n, endpoint=False)
        sig = np.zeros(n)
        if lead > 0:
            sq  = np.sign(np.sin(2 * np.pi * lead * t))
            env = np.clip(np.exp(-t * 2.5), 0.28, 1.0)
            sig += sq * env * 0.17
        if bass > 0:
            ph  = (t * bass) % 1.0
            tri = 2 * np.abs(2 * ph - 1) - 1
            env = np.clip(np.exp(-t * 5.0), 0.08, 1.0)
            sig += tri * env * 0.09
        segments.append(sig)
    audio = np.clip(np.concatenate(segments), -1, 1)
    s16   = (audio * 32767).astype(np.int16)
    return np.ascontiguousarray(np.column_stack([s16, s16]))

def _silent_sound():
    if not _HAS_NUMPY:
        return pygame.mixer.Sound(buffer=bytes(1024))
    import numpy as _np
    return pygame.sndarray.make_sound(_np.zeros((512, 2), dtype=_np.int16))

def _build_menu_music():
    """1-minute cheerful jungle theme (C major pentatonic, 120 BPM)."""
    if not _HAS_NUMPY:
        return _silent_sound()
    C3,G3,A3      = 131, 196, 220
    C5,D5,E5,G5,A5,C6 = 523, 587, 659, 784, 880, 1047

    # 4-beat phrases (2 sec each at 120 BPM)
    A = [(C5,C3,.5),(E5,G3,.5),(G5,C3,.5),(A5,G3,.5),(C6,C3,1),(A5,G3,.5),(G5,C3,.5)]
    B = [(G5,C3,.5),(E5,G3,.5),(C5,C3,.5),(D5,G3,.5),(E5,C3,1),(C5,G3,1)]
    C = [(A5,A3,.5),(G5,A3,.5),(E5,A3,.5),(G5,G3,.5),(A5,A3,1),(G5,G3,.5),(E5,C3,.5)]
    D = [(C6,C3,1),(A5,G3,.5),(G5,C3,.5),(E5,G3,1),(C5,C3,1)]
    # ~60 phrases × ~2s each ≈ 1 min
    seq = A*8 + B*4 + A*4 + C*4 + D*4 + A*4 + B*2 + A*4   # ~34 s
    seq = seq + seq                                          # × 2 → ~68 s
    return pygame.sndarray.make_sound(_synth(seq, 120))

def _build_level_music():
    """3 distinct tracks, one per level. Returns list of pygame.Sound."""
    if not _HAS_NUMPY:
        return [_silent_sound(), _silent_sound(), _silent_sound()]
    # ── Level 1: Savannah — warm, bouncy (100 BPM, F major pentatonic) ────────
    F3,C4,F4 = 175, 261, 349
    F5,G5,A5,C6,D6 = 698, 784, 880, 1047, 1175
    lv1_A = [(F5,F3,.5),(A5,C4,.5),(C6,F3,.5),(A5,C4,.5),(F5,F3,1),(G5,C4,.5),(A5,F3,.5)]
    lv1_B = [(C6,F3,.5),(A5,C4,.5),(G5,F3,.5),(F5,C4,.5),(A5,F3,1),(F5,C4,1)]
    lv1 = lv1_A*4 + lv1_B*2 + lv1_A*4 + lv1_B*2 + lv1_A*2   # ~26 phrases × 2.4s = 62s
    snd1 = pygame.sndarray.make_sound(_synth(lv1, 100))

    # ── Level 2: Jungle — mysterious, syncopated (115 BPM, E minor) ──────────
    E3,B3,A3 = 165, 247, 220
    E5,G5_,A5_,B5,D6_ = 659, 784, 880, 988, 1175
    lv2_A = [(E5,E3,.5),(G5_,B3,.5),(B5,E3,.5),(A5_,B3,.5),(G5_,E3,1),(E5,B3,.5),(G5_,A3,.5)]
    lv2_B = [(B5,E3,.5),(A5_,B3,.5),(G5_,E3,.5),(E5,A3,.5),(A5_,E3,1),(G5_,B3,1)]
    lv2_C = [(D6_,E3,.5),(B5,B3,.5),(A5_,A3,.5),(G5_,E3,.5),(E5,E3,1.5),(0,0,.5)]
    lv2 = lv2_A*4 + lv2_B*2 + lv2_C*2 + lv2_A*4 + lv2_B*2 + lv2_C*2 + lv2_A*2
    snd2 = pygame.sndarray.make_sound(_synth(lv2, 115))

    # ── Level 3: Safari — intense, fast (138 BPM, A minor pentatonic) ─────────
    A2,E3_,A3_ = 110, 165, 220
    A5__,C6_,D6__,E6,G6 = 880, 1047, 1175, 1319, 1568
    lv3_A = [(A5__,A2,.5),(C6_,E3_,.5),(E6,A2,.5),(D6__,E3_,.5),(C6_,A2,1),(A5__,A3_,.5),(C6_,E3_,.5)]
    lv3_B = [(E6,A2,.5),(D6__,E3_,.5),(C6_,A2,.5),(A5__,A3_,.5),(D6__,A2,1),(C6_,E3_,1)]
    lv3_C = [(G6,A2,.5),(E6,E3_,.5),(D6__,A2,.5),(C6_,A3_,.5),(A5__,A2,1.5),(0,0,.5)]
    lv3 = lv3_A*4 + lv3_B*2 + lv3_C*2 + lv3_A*4 + lv3_B*2 + lv3_C*2 + lv3_A*4
    snd3 = pygame.sndarray.make_sound(_synth(lv3, 138))

    return [snd1, snd2, snd3]

def _build_sounds():
    if not _HAS_NUMPY:
        return {}
    try:
        return dict(
            jump      = _make_tone(440,  80,  shape="square"),
            land      = _make_tone(120,  50,  shape="square"),
            coin      = _make_arp([1047, 1319, 1760], 55, vol=0.26),
            eat       = _make_arp([784, 523], 70, vol=0.32, shape="square"),
            die       = _make_tone(150,  420, shape="saw"),
            click     = _make_tone(660,  40,  shape="square"),
            roar      = _make_tone( 80,  280, shape="saw"),
            trumpet   = _make_tone(440,  200, shape="saw"),
            bleat     = _make_tone(320,  160, shape="saw"),
            neigh     = _make_tone(300,  200, shape="saw"),
            squawk    = _make_tone(900,  100, shape="square"),
            growl     = _make_tone( 60,  250, shape="saw"),
            crow      = _make_tone(600,  150, shape="square"),
            chirp     = _make_tone(1200,  80, shape="sine"),
            squeak    = _make_tone(800,   80, shape="sine"),
            screech   = _make_tone(700,  200, shape="saw"),
            wail      = _make_tone(500,  200, shape="sine"),
            grunt     = _make_tone(100,  200, shape="square"),
            snuffle   = _make_tone(400,  100, shape="sine"),
            # two-tone alarm, looped while the player is stuck in a hazard
            danger    = _make_arp([620, 466], 240, vol=0.16, shape="square"),
        )
    except Exception:
        return {}

# ─── Pixel-art drawing helpers ────────────────────────────────────────────────
def _s(scale): return max(1, int(4 * scale))

# When not None, animal draw functions show this fixed frame index instead of
# animating — used by the HUD legend. (Set/reset in _render_hud.)
_ANIMAL_FRAME_OVERRIDE = None

def _normalize_horizontal(frames):
    # Shift each frame so its content x-center aligns with the average — eliminates horizontal jitter between frames.
    if len(frames) < 2:
        return frames
    if not _HAS_NUMPY:
        return frames
    try:
        import numpy as np
        cx_list = []
        for surf in frames:
            w, h = surf.get_size()
            arr = pygame.surfarray.array_alpha(surf)  # shape (w, h)
            col_has = (arr > 10).any(axis=1)          # True for each column that has visible pixels
            if col_has.any():
                l = int(col_has.argmax())
                r = w - int(col_has[::-1].argmax())
                cx_list.append((l + r) / 2.0)
            else:
                cx_list.append(w / 2.0)
        avg_cx = sum(cx_list) / len(cx_list)
        dxs = [int(round(avg_cx - cx)) for cx in cx_list]
        pad = max(abs(d) for d in dxs)
        if pad == 0:
            return frames
        # Pad the canvas before shifting so alignment never crops real content
        # off the edge of an already-tightly-autocropped frame.
        result = []
        for surf, dx in zip(frames, dxs):
            w, h = surf.get_size()
            norm = pygame.Surface((w + 2 * pad, h), pygame.SRCALPHA)
            norm.blit(surf, (pad + dx, 0))
            result.append(norm)
        return result
    except Exception:
        return frames

def _autocrop(surf):
    if not _HAS_NUMPY:
        return surf
    try:
        import numpy as np
        arr = pygame.surfarray.array_alpha(surf)  # (w, h)
        cols = (arr > 10).any(axis=1)
        rows = (arr > 10).any(axis=0)
        if not cols.any() or not rows.any():
            return surf
        x0, x1 = int(cols.argmax()), int(surf.get_width()  - cols[::-1].argmax())
        y0, y1 = int(rows.argmax()), int(surf.get_height() - rows[::-1].argmax())
        return surf.subsurface((x0, y0, x1 - x0, y1 - y0)).copy()
    except Exception:
        return surf

# ─── Generic animal sprite factory ────────────────────────────────────────────
# Almost every animal follows the same recipe: load walk frames (from files or
# a sprite sheet), colour-key / autocrop / normalize as needed, scale to a base
# height, and append a fed frame.  _make_frame_getter builds the cached frame
# loader and _make_animal_draw builds the draw function on top of it.

def _make_frame_getter(base_h, files=None, fed_file=None, sheet=None, n_cells=0,
                       sheet_crop=None, key=None, autocrop=False, normalize=False,
                       flip=False, fed_h=None, fed_with_walk=False):
    """Build a cached ``get_frames(scale) -> list[Surface]`` loader.

    key: None | "white" | "black" — near-colour to knock out.
    fed_with_walk: process the fed frame in the same loop as the walk frames
                   (fed frames added separately are never normalized/flipped).
    fed_h: fed frame display height when it differs from base_h.
    """
    cache = {}

    def _key_img(img):
        if key == "white":
            _key_white(img)
        elif key == "black":
            _key_black(img)

    def _prep(img, target_h):
        _key_img(img)
        if autocrop:
            img = _autocrop(img)
        h = img.get_height()
        if h > 0:
            tw = max(1, int(img.get_width() * target_h / h))
            img = pygame.transform.smoothscale(img, (tw, target_h))
        if flip:
            img = pygame.transform.flip(img, True, False)
        return img

    def get_frames(scale):
        target_h = max(8, int(base_h * scale))
        if target_h in cache:
            return cache[target_h]
        try:
            if sheet is not None:
                raw = pygame.image.load(sheet)
                sh_img = raw.convert_alpha() if pygame.display.get_surface() else raw
                fw = sh_img.get_width() // n_cells
                y0, ch = sheet_crop if sheet_crop else (0, sh_img.get_height())
                cells = [sh_img.subsurface((i * fw, y0, fw, ch)).copy()
                         for i in range(n_cells)]
            else:
                srcs = list(files) + ([fed_file] if fed_file and fed_with_walk else [])
                cells = [pygame.image.load(f).convert_alpha() for f in srcs]
            frames = [_prep(img, target_h) for img in cells]
            if normalize:
                frames = _normalize_horizontal(frames)
            if fed_file and not fed_with_walk:
                img = pygame.image.load(fed_file).convert_alpha()
                _key_img(img)
                fh = max(8, int((fed_h if fed_h else base_h) * scale))
                tw = max(1, int(img.get_width() * fh / img.get_height()))
                frames.append(pygame.transform.smoothscale(img, (tw, fh)))
            cache[target_h] = frames
            return frames
        except Exception:
            cache[target_h] = []
            return []

    return get_frames

def _make_animal_draw(get_frames, ms=200, dy=0, fed_dy=None, fed_mode="last",
                      fallback=None):
    """Build a ``draw(surf, cx, cy, scale, fed)`` function.

    fed_mode: "last"   — fed shows the last frame, walk cycles the rest;
              "cycle"  — walk cycles ALL frames, fed still shows the last;
              "ignore" — no dedicated fed frame, always cycle;
              "check"  — always cycle + green check overlay when fed.
    dy/fed_dy: extra y offset so visual feet touch the surface.
    """
    def draw(surf, cx, cy, scale=1.0, fed=False):
        frames = get_frames(scale)
        if not frames:
            if fallback:
                fallback(surf, cx, cy, scale, fed)
            return
        n = len(frames)
        n_walk = n - 1 if (fed_mode == "last" and n > 1) else n
        if fed and fed_mode in ("last", "cycle"):
            img = frames[-1]
        else:
            idx = (_ANIMAL_FRAME_OVERRIDE if _ANIMAL_FRAME_OVERRIDE is not None
                   else pygame.time.get_ticks() // ms)
            img = frames[idx % n_walk]
        w, h = img.get_size()
        off = fed_dy if (fed and fed_dy is not None) else dy
        surf.blit(img, (cx - w // 2, cy - h + off))
        if fed and fed_mode == "check":
            s = _s(scale)
            pygame.draw.lines(surf, (60, 220, 60), False,
                              [(cx - 2 * s, cy - h - 4 * s), (cx, cy - h - 2 * s),
                               (cx + 4 * s, cy - h - 6 * s)], 2)
    return draw

_get_lion_frames = _make_frame_getter(
    117,
    files=["animals/lion/leo-w1.png", "animals/lion/leo-w2.png", "animals/lion/leo-w1.png",
           "animals/lion/leo-w2.png", "animals/lion/leo-w3.png", "animals/lion/leo-w1.png",
           "animals/lion/leo-w2.png"],
    fed_file="animals/lion/leo-fed.png", key="white", normalize=True)
draw_lion = _make_animal_draw(_get_lion_frames, ms=200)

def _fb_elephant(surf, cx, cy, scale, fed):
    s = _s(scale)
    G = (160,160,160)
    pygame.draw.rect(surf, G, (cx-8*s, cy-16*s, 16*s, 14*s), border_radius=3*s)
    pygame.draw.circle(surf, G, (cx-2*s, cy-20*s), 7*s)
    if fed:
        pygame.draw.lines(surf,(60,220,60),False,[(cx-2*s,cy-34*s),(cx,cy-31*s),(cx+4*s,cy-37*s)],2)

_get_elephant_frames = _make_frame_getter(
    156,
    files=["animals/elephant/elo01.png", "animals/elephant/elo02.png",
           "animals/elephant/elo03.png", "animals/elephant/elo04.png"],
    fed_file="animals/elephant/elo-fed.png", key="white", autocrop=True, fed_with_walk=True)
draw_elephant = _make_animal_draw(_get_elephant_frames, ms=220, fallback=_fb_elephant)

def _fb_giraffe(surf, cx, cy, scale, fed):
    s = _s(scale)
    COL = (230,190,60)
    pygame.draw.rect(surf, COL, (cx-2*s, cy-34*s, 4*s, 20*s))
    pygame.draw.ellipse(surf, COL, (cx-3*s, cy-40*s, 6*s, 7*s))
    pygame.draw.rect(surf, COL,(cx-5*s,cy-16*s,10*s,14*s),border_radius=2*s)
    for lx in [cx-4*s,cx-s,cx+s,cx+3*s]:
        pygame.draw.rect(surf,COL,(lx,cy-3*s,2*s,3*s))

_get_giraffe_frames = _make_frame_getter(
    138, files=["animals/giraffe/gir001.png", "animals/giraffe/gir002.png"],
    fed_file="animals/giraffe/gir003.png", key="white", normalize=True)
draw_giraffe = _make_animal_draw(_get_giraffe_frames, ms=280, fallback=_fb_giraffe)

_get_horse_frames = _make_frame_getter(
    156,
    files=["animals/horse/horsey0001.png", "animals/horse/horsey0002.png",
           "animals/horse/horsey0003.png"],
    fed_file="animals/horse/horse-fed.png", key="white")

def draw_horse(surf, cx, cy, scale=1.0, fed=False):
    # Custom gait timing (100/100/700 ms) — doesn't fit the generic draw factory.
    frames = _get_horse_frames(scale)
    if frames:
        if fed:
            img = frames[-1]
        elif _ANIMAL_FRAME_OVERRIDE is not None:
            img = frames[_ANIMAL_FRAME_OVERRIDE % 3]
        else:
            # 0001(100ms) → 0002(100ms) → 0003(700ms)
            t = pygame.time.get_ticks() % 900
            if t < 100:
                idx = 0
            elif t < 200:
                idx = 1
            else:
                idx = 2
            img = frames[idx]
        w, h = img.get_size()
        surf.blit(img, (cx - w // 2, cy - h))
        return
    s = _s(scale)
    COL,DARK,MANE=(140,90,40),(100,60,20),(80,50,20)
    pygame.draw.rect(surf,COL,(cx-5*s,cy-14*s,10*s,12*s),border_radius=2*s)
    pygame.draw.ellipse(surf,COL,(cx-4*s,cy-20*s,7*s,7*s))
    for i in range(4):
        pygame.draw.rect(surf,MANE,(cx-2*s+i*s,cy-23*s,s,4*s))
    pygame.draw.circle(surf,(30,20,10),(cx+s,cy-18*s),s)
    pygame.draw.circle(surf,DARK,(cx+2*s,cy-15*s),s)
    pygame.draw.line(surf,MANE,(cx+5*s,cy-12*s),(cx+9*s,cy-8*s),max(1,s))
    for i in range(3):
        pygame.draw.line(surf,MANE,(cx+9*s,cy-8*s),(cx+9*s+i*s,cy-3*s),max(1,s))
    for lx in [cx-4*s,cx-s,cx+2*s,cx+4*s]:
        pygame.draw.rect(surf,DARK,(lx,cy-3*s,2*s,3*s))
    if fed:
        pygame.draw.lines(surf,(60,220,60),False,[(cx-2*s,cy-28*s),(cx,cy-25*s),(cx+4*s,cy-31*s)],2)

def _fb_parrot(surf, cx, cy, scale, fed):
    s = _s(scale)
    pygame.draw.ellipse(surf,(40,180,50),(cx-3*s,cy-14*s,6*s,10*s))
    pygame.draw.circle(surf,(40,180,50),(cx,cy-16*s),4*s)

_get_parrot_frames = _make_frame_getter(
    190, sheet="animals/parrot/parrot_sheet.png", n_cells=4,   # +20% over previous 158
    key="white", normalize=True)
draw_parrot = _make_animal_draw(_get_parrot_frames, ms=200, fed_mode="ignore",
                                fallback=_fb_parrot)

def _fb_rooster(surf, cx, cy, scale, fed):
    s = _s(scale)
    pygame.draw.ellipse(surf,(200,160,80),(cx-4*s,cy-12*s,8*s,10*s))
    pygame.draw.circle(surf,(200,160,80),(cx-s,cy-15*s),3*s)

_get_duck_frames = _make_frame_getter(
    120, sheet="animals/duck/duck_sheet.png", n_cells=4,
    key="white", autocrop=True, normalize=True)
draw_rooster = _make_animal_draw(_get_duck_frames, ms=200, fed_mode="ignore",
                                 fallback=_fb_rooster)

# ─── Player sprite sheet ──────────────────────────────────────────────────────
_PLAYER_FRAMES: list = []          # run frames (6)
_PLAYER_JUMP_FRAMES: list = []     # 3 jump animation frames
_PLAYER_FEED_FRAMES: list = []     # 3 feeding animation frames
_PLAYER_DUCK_FRAME = None          # squished run frame for post-feed duck (50ms)
_PLAYER_MS      = 110              # ms per run frame
_PLAYER_JUMP_MS = 120              # ms per jump frame
_PLAYER_H       = 160              # display height for all player sprites

def _scale_to_h(img, target_h):
    rw, rh = img.get_size()
    return pygame.transform.smoothscale(img, (max(1, rw * target_h // rh), target_h))

def _load_player_frames():
    global _PLAYER_FRAMES, _PLAYER_JUMP_FRAMES, _PLAYER_FEED_FRAMES, _PLAYER_DUCK_FRAME
    if _PLAYER_FRAMES:
        return
    for fname in ("animals/zookeeper/run0.png", "animals/zookeeper/run6.png", "animals/zookeeper/run0002.png", "animals/zookeeper/run5.png", "animals/zookeeper/run0001.png", "animals/zookeeper/run0000.png"):
        try:
            img = _scale_to_h(pygame.image.load(fname).convert_alpha(), _PLAYER_H)
            _PLAYER_FRAMES.append(img)
        except Exception:
            pass
    for fname in ("animals/zookeeper/jumpo1.png", "animals/zookeeper/jumpo2.png", "animals/zookeeper/jumpo3.png"):
        try:
            img = _scale_to_h(pygame.image.load(fname).convert_alpha(), _PLAYER_H)
            _PLAYER_JUMP_FRAMES.append(img)
        except Exception:
            pass
    if not _PLAYER_FEED_FRAMES:
        for fname in ("animals/zookeeper/feedme0.png", "animals/zookeeper/feedme1.png"):
            try:
                # Feed art reads taller than the run frames — display 10px shorter
                img = _scale_to_h(pygame.image.load(fname).convert_alpha(), _PLAYER_H - 10)
                _PLAYER_FEED_FRAMES.append(img)
            except Exception:
                pass
    if _PLAYER_DUCK_FRAME is None:
        try:
            _PLAYER_DUCK_FRAME = _scale_to_h(
                pygame.image.load("animals/zookeeper/jumpo3.png").convert_alpha(), _PLAYER_H)
        except Exception:
            if _PLAYER_FRAMES:
                src = _PLAYER_FRAMES[0]
                duck_h = max(1, int(src.get_height() * 0.58))
                _PLAYER_DUCK_FRAME = pygame.transform.smoothscale(src, (src.get_width(), duck_h))

def draw_player(surf, cx, cy, state, invinc, feed_timer=0, jump_launch=0, land_timer=0, duck_timer=0):
    """Draw the image-based player. cy = feet y. Flickers when invincible."""
    _load_player_frames()
    if state == "dead":
        return
    # Landing dust puff — first few frames after touching down
    if state == "run" and land_timer >= 10:
        t = 14 - land_timer          # 0..4 since landing
        for dx, dy in ((-10, -2), (10, -2), (-16, -6), (16, -6)):
            r = max(1, 2 + t - abs(dx) // 12)
            pygame.draw.circle(surf, (214, 196, 158), (cx + dx * (1 + t) // 2, cy + dy), r)
    if invinc > 0 and invinc % 6 < 3:
        return
    if duck_timer > 0 and _PLAYER_DUCK_FRAME:
        dw, dh = _PLAYER_DUCK_FRAME.get_size()
        surf.blit(_PLAYER_DUCK_FRAME, (cx - dw // 2, cy - dh))
        return
    if state == "feed" and _PLAYER_FEED_FRAMES:
        # feedme0 = start (first ~20 frames), feedme1 = during feed
        if feed_timer > FEED_FRAMES - 20 and len(_PLAYER_FEED_FRAMES) > 0:
            frame = _PLAYER_FEED_FRAMES[0]
        else:
            frame = _PLAYER_FEED_FRAMES[min(1, len(_PLAYER_FEED_FRAMES) - 1)]
    elif state == "jump" and _PLAYER_JUMP_FRAMES:
        if jump_launch > 0:
            frame = _PLAYER_JUMP_FRAMES[0]   # jumpo1 — launch
        else:
            frame = _PLAYER_JUMP_FRAMES[1]   # jumpo3 — mid-air
    elif state == "run" and land_timer > 0 and len(_PLAYER_JUMP_FRAMES) > 2:
        frame = _PLAYER_JUMP_FRAMES[2]       # jumpo2 — landing, shown once
    elif _PLAYER_FRAMES:
        idx   = (pygame.time.get_ticks() // _PLAYER_MS) % len(_PLAYER_FRAMES)
        frame = _PLAYER_FRAMES[idx]
    else:
        return
    w, h = frame.get_width(), frame.get_height()
    # Feed art sits slightly higher than the run frames — nudge it down to match.
    # The 2nd feed frame's art is ~3px left of the 1st (measured by content
    # centroid) — nudge right so the player doesn't twitch mid-feed.
    dy = 5 if state == "feed" else 0
    dx = 3 if (state == "feed" and len(_PLAYER_FEED_FRAMES) > 1
               and frame is _PLAYER_FEED_FRAMES[1]) else 0
    surf.blit(frame, (cx - w // 2 + dx, cy - h + dy))

_PENGUIN_FRAMES_CACHE: dict = {}   # target_h → list[Surface]  (rebuilt on scale change)
_PENGUIN_SHEET_PATH = "animals/penguins/penguins_sheet.png"
_PENGUIN_N_FRAMES   = 5
_PENGUIN_FRAME_W    = 175   # each cell width in the 875-wide sheet
_PENGUIN_BASE_H     = 180   # display height at scale=1.0 (scales proportionally)

def _get_penguin_frames(scale):
    target_h = max(8, int(_PENGUIN_BASE_H * scale))
    if target_h in _PENGUIN_FRAMES_CACHE:
        return _PENGUIN_FRAMES_CACHE[target_h]
    try:
        raw = pygame.image.load(_PENGUIN_SHEET_PATH)
        sheet = raw.convert_alpha() if pygame.display.get_surface() else raw
        sh, sw = sheet.get_height(), sheet.get_width()
        frames = []
        for i in range(_PENGUIN_N_FRAMES):
            cell = sheet.subsurface((i * _PENGUIN_FRAME_W, 0,
                                     _PENGUIN_FRAME_W, sh))
            target_w = max(1, int(_PENGUIN_FRAME_W * target_h / sh))
            scaled = pygame.transform.smoothscale(cell, (target_w, target_h))
            frames.append(pygame.transform.flip(scaled, True, False))
        _PENGUIN_FRAMES_CACHE[target_h] = frames
        return frames
    except Exception:
        _PENGUIN_FRAMES_CACHE[target_h] = []
        return []

def draw_penguins(surf, cx, cy, scale=1.0, fed=False):
    frames = _get_penguin_frames(scale)
    if frames:
        if fed:
            idx = 2
        elif _ANIMAL_FRAME_OVERRIDE is not None:
            idx = _ANIMAL_FRAME_OVERRIDE % _PENGUIN_N_FRAMES
        else:
            idx = (pygame.time.get_ticks() // 140) % _PENGUIN_N_FRAMES
        img = frames[idx]
        w, h = img.get_width(), img.get_height()
        surf.blit(img, (cx - w // 2, cy - h))
        if fed:
            s = _s(scale)
            pygame.draw.lines(surf, (60,220,60), False,
                              [(cx-2*s, cy-h-4*s), (cx, cy-h-2*s),
                               (cx+4*s, cy-h-6*s)], 2)
    else:
        # Fallback: simple procedural two-penguin shape
        s = _s(scale)
        for ox in [-3*s, 3*s]:
            pygame.draw.ellipse(surf,(30,30,60),(cx+ox-2*s,cy-12*s,4*s,10*s))
            pygame.draw.ellipse(surf,(240,240,240),(cx+ox-s,cy-10*s,2*s,6*s))
            pygame.draw.circle(surf,(30,30,60),(cx+ox,cy-13*s),2*s)
        if fed:
            pygame.draw.lines(surf,(60,220,60),False,
                              [(cx-2*s,cy-22*s),(cx,cy-19*s),(cx+4*s,cy-25*s)],2)

def _fb_rabbit(surf, cx, cy, scale, fed):
    s = _s(scale)
    W,P=(220,210,200),(200,150,160)
    pygame.draw.ellipse(surf,W,(cx-4*s,cy-26*s,3*s,10*s))
    pygame.draw.ellipse(surf,P,(cx-3*s,cy-25*s,s,8*s))
    pygame.draw.ellipse(surf,W,(cx+s,cy-26*s,3*s,10*s))
    pygame.draw.ellipse(surf,P,(cx+s+1,cy-25*s,s,8*s))
    pygame.draw.ellipse(surf,W,(cx-4*s,cy-12*s,8*s,10*s))
    pygame.draw.circle(surf,W,(cx,cy-15*s),4*s)
    pygame.draw.circle(surf,(30,20,20),(cx-2*s,cy-16*s),s)
    pygame.draw.circle(surf,(30,20,20),(cx+2*s,cy-16*s),s)
    pygame.draw.circle(surf,P,(cx,cy-14*s),s)
    pygame.draw.circle(surf,W,(cx+4*s,cy-6*s),2*s)
    pygame.draw.ellipse(surf,W,(cx-4*s,cy-4*s,3*s,3*s))
    pygame.draw.ellipse(surf,W,(cx+s,cy-4*s,3*s,3*s))
    if fed:
        pygame.draw.lines(surf,(60,220,60),False,[(cx-2*s,cy-34*s),(cx,cy-31*s),(cx+4*s,cy-37*s)],2)

_get_rabbit_frames = _make_frame_getter(
    179, files=["animals/rabbit/rab22.png", "animals/rabbit/rab33.png"],   # +30% over previous 138
    fed_file="animals/rabbit/rab44fed.png", normalize=True)
draw_rabbit = _make_animal_draw(_get_rabbit_frames, ms=300, fallback=_fb_rabbit)

def _fb_bear(surf, cx, cy, scale, fed):
    s = _s(scale)
    COL,D=(80,55,35),(55,35,20)
    pygame.draw.ellipse(surf,COL,(cx-5*s,cy-14*s,10*s,12*s))
    pygame.draw.circle(surf,COL,(cx,cy-18*s),5*s)
    pygame.draw.circle(surf,COL,(cx-5*s,cy-20*s),2*s)
    pygame.draw.circle(surf,COL,(cx+5*s,cy-20*s),2*s)
    pygame.draw.circle(surf,(20,10,5),(cx-2*s,cy-19*s),s)
    pygame.draw.circle(surf,(20,10,5),(cx+2*s,cy-19*s),s)
    pygame.draw.ellipse(surf,D,(cx-2*s,cy-16*s,4*s,3*s))
    for lx in [cx-4*s,cx-s,cx+s,cx+3*s]:
        pygame.draw.rect(surf,D,(lx,cy-3*s,2*s,3*s),border_radius=s)
    if fed:
        pygame.draw.lines(surf,(60,220,60),False,[(cx-2*s,cy-30*s),(cx,cy-27*s),(cx+4*s,cy-33*s)],2)

_get_bear_frames = _make_frame_getter(
    144,
    files=["animals/bear/bearc2.png", "animals/bear/bearc4.png", "animals/bear/bearc3.png"],
    fed_file="animals/bear/bearc1.png", key="white", normalize=True)
draw_bear = _make_animal_draw(_get_bear_frames, ms=300, dy=7, fallback=_fb_bear)

_get_panda_frames = _make_frame_getter(
    144, files=["animals/panda/panda1.png"],
    fed_file="animals/panda/pandafed.png", fed_with_walk=True)
draw_panda = _make_animal_draw(_get_panda_frames, dy=5, fed_dy=15)

def _fb_peacock(surf, cx, cy, scale, fed):
    s = _s(scale)
    fan_cols = [(30,100,180),(20,160,120),(100,60,160),(180,140,20)]
    for i,ang in enumerate(range(-70,80,20)):
        r = math.radians(ang - 90)
        ex = int(cx + 14*s*math.cos(r)); ey = int(cy - 14*s + 14*s*math.sin(r))
        pygame.draw.line(surf,fan_cols[i%4],(cx,cy-14*s),(ex,ey),max(1,s))
        pygame.draw.circle(surf,(20,200,180),(ex,ey),s+1)
    pygame.draw.ellipse(surf,(30,120,80),(cx-3*s,cy-14*s,6*s,12*s))
    pygame.draw.circle(surf,(20,100,160),(cx,cy-17*s),3*s)

_get_peacock_frames = _make_frame_getter(
    102,
    files=["animals/peacock/peacock100.png", "animals/peacock/peacock101.png",
           "animals/peacock/peacock102.png", "animals/peacock/peacock103.png"],
    key="white", normalize=True)
draw_peacock = _make_animal_draw(_get_peacock_frames, ms=280, fed_mode="cycle",
                                 fallback=_fb_peacock)

def _fb_hippo(surf, cx, cy, scale, fed):
    s = _s(scale)
    COL,D=(120,100,140),(90,75,110)
    pygame.draw.ellipse(surf,COL,(cx-8*s,cy-12*s,16*s,10*s))
    pygame.draw.ellipse(surf,COL,(cx-6*s,cy-18*s,12*s,8*s))
    pygame.draw.circle(surf,D,(cx-2*s,cy-14*s),s+1)
    pygame.draw.circle(surf,D,(cx+2*s,cy-14*s),s+1)
    pygame.draw.circle(surf,(240,200,60),(cx-3*s,cy-20*s),s+1)
    pygame.draw.circle(surf,(240,200,60),(cx+3*s,cy-20*s),s+1)
    pygame.draw.circle(surf,(20,10,0),(cx-3*s,cy-20*s),s)
    pygame.draw.circle(surf,(20,10,0),(cx+3*s,cy-20*s),s)
    pygame.draw.circle(surf,COL,(cx-6*s,cy-19*s),2*s)
    pygame.draw.circle(surf,COL,(cx+6*s,cy-19*s),2*s)
    for lx in [cx-6*s,cx-2*s,cx+2*s,cx+5*s]:
        pygame.draw.rect(surf,D,(lx,cy-3*s,3*s,3*s),border_radius=s)
    pygame.draw.arc(surf,D,(cx-5*s,cy-16*s,10*s,4*s),math.pi,2*math.pi,max(1,s))
    if fed:
        pygame.draw.lines(surf,(60,220,60),False,[(cx-2*s,cy-30*s),(cx,cy-27*s),(cx+4*s,cy-33*s)],2)

_get_hippo_frames = _make_frame_getter(
    120, files=["animals/hippo/e1.png", "animals/hippo/hh2.png", "animals/hippo/hh3.png"],
    fed_file="animals/hippo/hipfed.png", key="white", autocrop=True, fed_with_walk=True)
draw_hippo = _make_animal_draw(_get_hippo_frames, ms=200, fallback=_fb_hippo)

def _fb_kangaroo(surf, cx, cy, scale, fed):
    s = _s(scale)
    pygame.draw.ellipse(surf,(160,100,50),(cx-4*s,cy-14*s,8*s,10*s))
    pygame.draw.circle(surf,(160,100,50),(cx,cy-18*s),4*s)

_get_kang_frames = _make_frame_getter(
    150, files=["animals/kangaroo/kanga001.png", "animals/kangaroo/kanga002.png"],
    fed_file="animals/kangaroo/kanga-fed.png", normalize=True)
draw_kangaroo = _make_animal_draw(_get_kang_frames, ms=300, fallback=_fb_kangaroo)

def _fb_flamingo(surf, cx, cy, scale, fed):
    s = _s(scale)
    pygame.draw.ellipse(surf,(240,100,150),(cx-3*s,cy-14*s,6*s,10*s))
    pygame.draw.circle(surf,(240,100,150),(cx,cy-18*s),3*s)

_get_flam_frames = _make_frame_getter(
    240,
    files=["animals/flamingo/flam3.png", "animals/flamingo/flam4.png",
           "animals/flamingo/flam2.png"],
    fed_file="animals/flamingo/flam.png", normalize=True)
draw_flamingo = _make_animal_draw(_get_flam_frames, ms=280, fallback=_fb_flamingo)

def _fb_tortoise(surf, cx, cy, scale, fed):
    s = _s(scale)
    pygame.draw.ellipse(surf,(80,100,50),(cx-6*s,cy-8*s,12*s,6*s))
    pygame.draw.circle(surf,(60,90,40),(cx-5*s,cy-5*s),2*s)

_get_tort_frames = _make_frame_getter(
    179, files=["animals/tortoise/tortoise002.png", "animals/tortoise/tortoise001.png"],   # +30% over previous 138
    fed_file="animals/tortoise/tortoise003.png", key="white", normalize=True,
    flip=True, fed_h=187)
draw_tortoise = _make_animal_draw(_get_tort_frames, ms=400, fallback=_fb_tortoise)

_BOWL_IMGS: dict = {}   # "empty" / "full_0".."full_4" → Surface 33×33
_BOWL_FULL_FILES = ["animals/bowls/bowl-1.png", "animals/bowls/bowl-2.png", "animals/bowls/Bowl-3.png", "animals/bowls/bowl-4.png", "animals/bowls/bowl-5.png"]

def _get_bowl_imgs():
    if "empty" not in _BOWL_IMGS and pygame.display.get_surface():
        try:
            raw = pygame.image.load("animals/bowls/bowl-empty.png").convert_alpha()
            _BOWL_IMGS["empty"] = pygame.transform.smoothscale(raw, (40, 40))
        except Exception:
            pass
        for i, fname in enumerate(_BOWL_FULL_FILES):
            try:
                raw = pygame.image.load(fname).convert_alpha()
                _BOWL_IMGS[f"full_{i}"] = pygame.transform.smoothscale(raw, (40, 40))
            except Exception:
                pass

def _key_black(surf):
    if not _HAS_NUMPY:
        surf.set_colorkey((0, 0, 0), pygame.RLEACCEL)
        return
    try:
        import numpy as np
        arr3 = pygame.surfarray.array3d(surf)
        arr_a = pygame.surfarray.array_alpha(surf)
        near_black = ((arr3[:,:,0].astype(np.int16) < 15) &
                      (arr3[:,:,1].astype(np.int16) < 15) &
                      (arr3[:,:,2].astype(np.int16) < 15))
        arr_a[near_black] = 0
        pa = pygame.surfarray.pixels_alpha(surf)
        pa[:] = arr_a
        del pa
    except Exception:
        surf.set_colorkey((0, 0, 0), pygame.RLEACCEL)

def _key_white(surf):
    if not _HAS_NUMPY:
        surf.set_colorkey((255, 255, 255), pygame.RLEACCEL)
        return
    try:
        import numpy as np
        arr3 = pygame.surfarray.array3d(surf)
        arr_a = pygame.surfarray.array_alpha(surf)
        near_white = ((arr3[:,:,0].astype(np.int16) > 240) &
                      (arr3[:,:,1].astype(np.int16) > 240) &
                      (arr3[:,:,2].astype(np.int16) > 240))
        arr_a[near_white] = 0
        pa = pygame.surfarray.pixels_alpha(surf)
        pa[:] = arr_a
        del pa
    except Exception:
        surf.set_colorkey((255, 255, 255), pygame.RLEACCEL)

def _fb_hedgehog(surf, cx, cy, scale, fed):
    s = _s(scale)
    SPINE,FUR,FACE=(80,60,30),(160,120,80),(220,180,140)
    for ang in range(0,200,18):
        r = math.radians(ang)
        pygame.draw.line(surf,SPINE,(cx,cy-8*s),(int(cx+8*s*math.cos(r)),int(cy-8*s+8*s*math.sin(r))),max(1,s))
    pygame.draw.ellipse(surf,FUR,(cx-5*s,cy-10*s,10*s,8*s))
    pygame.draw.ellipse(surf,FACE,(cx-2*s,cy-12*s,6*s,5*s))
    pygame.draw.circle(surf,(80,40,20),(cx+3*s,cy-11*s),s)
    pygame.draw.circle(surf,(20,10,0),(cx+s,cy-13*s),s)

_get_hedgehog_frames = _make_frame_getter(
    114, files=["animals/hedgehog/hed1.png", "animals/hedgehog/hed2.png",
                "animals/hedgehog/hed3.png"],
    normalize=True)
draw_hedgehog = _make_animal_draw(_get_hedgehog_frames, ms=250, fed_mode="cycle",
                                  fallback=_fb_hedgehog)

def _fb_monkey(surf, cx, cy, scale, fed):
    s = _s(scale)
    DK = (40, 30, 25)
    pygame.draw.ellipse(surf, DK, (cx-7*s, cy-18*s, 14*s, 12*s))
    pygame.draw.circle(surf, DK, (cx, cy-22*s), 5*s)
    if fed:
        pygame.draw.lines(surf,(60,220,60),False,[(cx-2*s,cy-32*s),(cx,cy-29*s),(cx+4*s,cy-35*s)],2)

_get_monkey_frames = _make_frame_getter(
    120, sheet="animals/monkey/monkey_sheet.png", n_cells=5,
    sheet_crop=(285, 382), normalize=True)
draw_monkey = _make_animal_draw(_get_monkey_frames, ms=200, fed_mode="check",
                                fallback=_fb_monkey)

def _fb_leopard(surf, cx, cy, scale, fed):
    s = _s(scale)
    OR, SP = (200, 130, 30), (80, 50, 10)
    pygame.draw.ellipse(surf, OR, (cx-6*s, cy-12*s, 12*s, 8*s))
    for i in range(4): pygame.draw.circle(surf, SP, (cx-4*s+i*3*s, cy-10*s), s)
    pygame.draw.circle(surf, OR, (cx+4*s, cy-16*s), 4*s)
    if fed:
        pygame.draw.lines(surf,(60,220,60),False,[(cx-2*s,cy-26*s),(cx,cy-23*s),(cx+4*s,cy-29*s)],2)

_get_leopard_frames = _make_frame_getter(
    120, sheet="animals/leopard/leopard_sheet.png", n_cells=3,
    sheet_crop=(247, 482), fed_file="animals/leopard/leopard-fed.png")
draw_leopard = _make_animal_draw(_get_leopard_frames, ms=250, dy=4,
                                 fallback=_fb_leopard)

_get_gorilla_frames = _make_frame_getter(
    120,
    files=["animals/gorilla/gori01.png", "animals/gorilla/gori04.png",
           "animals/gorilla/gori02.png"],
    fed_file="animals/gorilla/gori03.png", key="white", normalize=True)
draw_gorilla = _make_animal_draw(_get_gorilla_frames, ms=280, dy=5)

_get_zebra_frames = _make_frame_getter(
    124, files=["animals/zebra/zebra001.png", "animals/zebra/zebra2.png"],
    fed_file="animals/zebra/zerba-fed.png", key="white", autocrop=True,
    fed_with_walk=True)
draw_zebra = _make_animal_draw(_get_zebra_frames, ms=250)

_get_boar_frames = _make_frame_getter(
    180,
    files=["animals/boar/boar1.png", "animals/boar/boar2.png",
           "animals/boar/boar3.png", "animals/boar/boar4.png"],
    fed_file="animals/boar/boar-fed.png", key="white", autocrop=True,
    fed_with_walk=True)
draw_boar = _make_animal_draw(_get_boar_frames, ms=220)

_get_ostrich_frames = _make_frame_getter(
    156, files=["animals/ostrich/ost3.png", "animals/ostrich/ost2.png",
                "animals/ostrich/ost1.png"],
    fed_file="animals/ostrich/ostrich-fed.png", key="white", autocrop=True,
    fed_with_walk=True)
draw_ostrich = _make_animal_draw(_get_ostrich_frames, ms=200)

_get_goat_frames = _make_frame_getter(
    138, files=["animals/goat/goat001.png", "animals/goat/goat002.png"],
    fed_file="animals/goat/goatfed.png", key="white", autocrop=True,
    fed_with_walk=True)
draw_goat = _make_animal_draw(_get_goat_frames, ms=250)

# ── New animals (transparent 320×343 frames: X1/X2 walk, X-fed fed) ──────────
def _new_animal(name, base_h, walk=("1", "2"), ms=250):
    getter = _make_frame_getter(
        base_h,
        files=[f"animals/{name}/{name}{n}.png" for n in walk],
        fed_file=f"animals/{name}/{name}-fed.png",
        autocrop=True, normalize=True, fed_with_walk=True)
    return getter, _make_animal_draw(getter, ms=ms)

_get_babboon_frames, draw_babboon = _new_animal("babboon", 150)
_get_cow_frames,     draw_cow     = _new_animal("cow",     150)
_get_deer_frames,    draw_deer    = _new_animal("deer",    155)
_get_eagle_frames,   draw_eagle   = _new_animal("eagle",   95)   # 70% of original 135
_get_fox_frames,     draw_fox     = _new_animal("fox",     104, walk=("1", "2", "3"))   # 20% smaller than original 130
_get_hamster_frames, draw_hamster = _new_animal("hamster", 112)
_get_panther_frames, draw_panther = _new_animal("panther", 135, walk=("1", "2", "3"))
_get_owl_frames,     draw_owl     = _new_animal("owl",     84, walk=("1",))   # 70% of original 120
_get_koala_frames,   draw_koala   = _new_animal("koala",   128)

# Map animal_id → (draw_fn, sound_key, display_name, body_color)
ANIMAL_INFO = {
    "lion":     (draw_lion,     "roar",    "Lion",         (220,160, 40)),
    "elephant": (draw_elephant, "trumpet", "Elephant",     (160,160,160)),
    "giraffe":  (draw_giraffe,  "bleat",   "Giraffe",      (230,190, 60)),
    "horse":    (draw_horse,    "neigh",   "Horse",        (140, 90, 40)),
    "parrot":   (draw_parrot,   "squawk",  "Parrot",       ( 40,180, 50)),
    "rooster":  (draw_rooster,  "crow",    "Rooster",      (200, 50, 50)),
    "penguins": (draw_penguins, "chirp",   "Penguins",     ( 40, 40, 80)),
    "rabbit":   (draw_rabbit,   "squeak",  "Rabbit",       (220,200,180)),
    "bear":     (draw_bear,     "growl",   "Bear",         ( 80, 55, 35)),
    "peacock":  (draw_peacock,  "wail",    "Peacock",      ( 30,100,180)),
    "hippo":    (draw_hippo,    "grunt",   "Hippo",        (120,100,140)),
    "hedgehog":  (draw_hedgehog,  "snuffle", "Hedgehog",    (100, 80, 60)),
    "kangaroo":  (draw_kangaroo, "squeak",  "Kangaroo",    (160,100, 50)),
    "flamingo":  (draw_flamingo, "squawk",  "Flamingo",    (240,100,150)),
    "tortoise":  (draw_tortoise, "snuffle", "Tortoise",    ( 80,100, 50)),
    "leopard":  (draw_leopard, "roar",    "Leopard",       (200,130, 30)),
    "gorilla":  (draw_gorilla, "grunt",   "Gorilla",       ( 40, 35, 30)),
    "zebra":    (draw_zebra,  "neigh",   "Zebra",         (180,180,180)),
    "boar":     (draw_boar,   "grunt",   "Boar",          (100, 65, 35)),
    "ostrich":  (draw_ostrich,"squawk",  "Ostrich",       ( 80, 60, 40)),
    "panda":    (draw_panda,  "growl",   "Panda",         (220,220,220)),
    "goat":     (draw_goat,  "bleat",   "Goat",          (220,200,170)),
    "babboon":  (draw_babboon, "grunt", "Baboon",        (110, 80, 55)),
    "cow":      (draw_cow,    "grunt",  "Cow",           (230,230,230)),
    "deer":     (draw_deer,   "bleat",  "Deer",          (150,100, 55)),
    "eagle":    (draw_eagle,  "squawk", "Eagle",         ( 90, 70, 40)),
    "fox":      (draw_fox,    "growl",  "Fox",           (215,120, 50)),
    "hamster":  (draw_hamster,"squeak", "Hamster",       (200,160,110)),
    "panther":  (draw_panther,"roar",   "Panther",       ( 30, 30, 35)),
    "owl":      (draw_owl,    "squawk", "Owl",           (150,120, 80)),
    "koala":    (draw_koala,  "snuffle","Koala",         (150,150,155)),
}
ALL_ANIMALS = ["lion","elephant","giraffe","horse","parrot","rooster",
               "penguins","rabbit","bear","peacock","hippo","hedgehog","leopard","kangaroo","flamingo","tortoise","gorilla",
               "zebra","boar","ostrich","panda","goat",
               "babboon","cow","deer","eagle","fox","hamster",
               "panther","owl","koala"]

_BIG_ANIMALS = frozenset({"elephant", "leopard", "lion", "giraffe", "peacock", "bear", "hippo", "horse", "kangaroo", "gorilla", "zebra", "ostrich", "panda",
                          "babboon", "cow", "deer", "eagle", "fox", "hamster",
                          "panther", "owl", "koala"})  # drawn 2× larger at feeders

# Measured pixel half-widths (cx to rightmost pixel) at each animal's draw scale
_ANIMAL_HALF_W = {
    "bear": 121, "ostrich": 85, "horse": 38, "panda": 55, "gorilla": 49,
    "lion": 47, "kangaroo": 48, "peacock": 41, "hippo": 41, "elephant": 63,
    "zebra": 58, "leopard": 61, "giraffe": 32, "penguins": 42, "boar": 40,
    "parrot": 32, "goat": 34, "rooster": 36, "hedgehog": 31, "rabbit": 36,
    "tortoise": 42, "flamingo": 31, "monkey": 34,
    "babboon": 69, "cow": 55, "deer": 52, "eagle": 28, "fox": 48, "hamster": 41,
    "panther": 48, "owl": 43, "koala": 57,
}

# Per-animal extra y offset so visual feet land on the surface (positive = push down)
_ANIMAL_FOOT_OFFSET = {
    "rabbit": 4, "hedgehog": 3,
    "bear": -1, "panda": -4, "gorilla": -3, "leopard": -3,
}

# ─── Background drawing ───────────────────────────────────────────────────────
def _draw_bg_savannah(surf, off_x, tick):
    surf.fill(C['sky_sav'])
    pygame.draw.rect(surf,(230,170,70),(0,SCREEN_H//2,SCREEN_W,SCREEN_H//2))
    # sun
    pygame.draw.circle(surf,(255,240,100),(SCREEN_W-80,60),30)
    # hills
    for hx,hy,hr,col in [(-40+off_x%500,SCREEN_H//2+20,120,(200,150,60)),
                          (200+off_x%500,SCREEN_H//2+10,80,(180,130,50))]:
        pygame.draw.ellipse(surf,col,(hx-hr,hy-hr//2,hr*2,hr))
    # acacia trees
    for tx in range(off_x%200, SCREEN_W+200, 200):
        pygame.draw.rect(surf,(120,80,30),(tx-4,SCREEN_H//2-30,8,30))
        pygame.draw.circle(surf,(100,160,40),(tx,SCREEN_H//2-30),22)

def _draw_bg_jungle(surf, off_x, tick):
    surf.fill(C['sky_jun'])
    pygame.draw.rect(surf,(40,100,30),(0,SCREEN_H//2,SCREEN_W,SCREEN_H//2))
    # foliage layers
    for tx in range(off_x%160, SCREEN_W+160, 160):
        pygame.draw.polygon(surf,(30,120,40),[(tx,SCREEN_H//2-80),(tx-40,SCREEN_H//2),(tx+40,SCREEN_H//2)])
        pygame.draw.polygon(surf,(50,140,50),[(tx+20,SCREEN_H//2-60),(tx-20,SCREEN_H//2),(tx+60,SCREEN_H//2)])
    # vines
    for vx in range(off_x%80, SCREEN_W+80, 80):
        for vy in range(80,SCREEN_H//2,20):
            pygame.draw.circle(surf,(20,80,20),(vx+int(6*math.sin(tick*0.04+vy*0.1)),vy),3)

def _draw_bg_safari(surf, off_x, tick):
    surf.fill(C['sky_saf'])
    pygame.draw.rect(surf,(170,210,100),(0,SCREEN_H//2,SCREEN_W,SCREEN_H//2))
    # distant mountains
    for mx,mh in [(off_x%600-50,120),(off_x%600+150,90),(off_x%600+350,110)]:
        pygame.draw.polygon(surf,(120,160,190),[(mx,SCREEN_H//2),(mx+80,SCREEN_H//2-mh),(mx+160,SCREEN_H//2)])
    # clouds
    for cx2 in range(off_x%250, SCREEN_W+250, 250):
        pygame.draw.ellipse(surf,(240,245,255),(cx2,40,90,28))
        pygame.draw.ellipse(surf,(240,245,255),(cx2+20,30,60,28))

def _draw_bg_desert(surf, off_x, tick):
    """Procedural desert fallback — dunes, sun, cacti silhouettes."""
    surf.fill((250, 214, 130))
    pygame.draw.rect(surf, (236, 190, 105), (0, SCREEN_H//2, SCREEN_W, SCREEN_H//2))
    pygame.draw.circle(surf, (255, 245, 170), (SCREEN_W-80, 70), 34)
    for dx, dy, dr, col in [(-60+off_x % 520, SCREEN_H//2+26, 150, (226, 176, 92)),
                            (240+off_x % 520, SCREEN_H//2+14, 100, (214, 164, 84))]:
        pygame.draw.ellipse(surf, col, (dx-dr, dy-dr//2, dr*2, dr))
    for tx in range(off_x % 260, SCREEN_W+260, 260):
        pygame.draw.rect(surf, (120, 150, 90), (tx-4, SCREEN_H//2-36, 8, 36), border_radius=3)
        pygame.draw.rect(surf, (120, 150, 90), (tx-14, SCREEN_H//2-26, 6, 14), border_radius=3)

BG_FNS = {"savannah": _draw_bg_savannah, "jungle": _draw_bg_jungle,
          "safari": _draw_bg_safari, "desert": _draw_bg_desert}

# ─── Level 1 image background ─────────────────────────────────────────────────
_BG_L1_IMG = None
_BG_L1_SKY = (135, 195, 240)  # fallback sky color, replaced at load time

_BG_L2_IMG = None
_BG_L2_SKY = (80, 140, 100)

# Scale bg images to 68 % of screen height — this downscales the 724 px source
# rather than upscaling it, eliminating pixel blur while showing more scene.
_BG_SCALE_H = int(SCREEN_H * 0.68)   # ~580 px


_SKY_IMG_CACHE: dict = {}

def _draw_bg_level1(surf, parallax_x: int, ground_y: int = SCREEN_H):
    key = (SCREEN_W, ground_y)
    if key not in _SKY_IMG_CACHE:
        try:
            raw = pygame.image.load("animals/misc/sky.png").convert()
            _SKY_IMG_CACHE[key] = pygame.transform.smoothscale(raw, (SCREEN_W, max(1, ground_y)))
        except Exception:
            _SKY_IMG_CACHE[key] = None
    img = _SKY_IMG_CACHE[key]
    if img:
        surf.blit(img, (0, 0))
    else:
        surf.fill((135, 206, 235), (0, 0, SCREEN_W, ground_y))


def _draw_bg_level2(surf, parallax_x: int, ground_y: int = SCREEN_H):
    global _BG_L2_IMG, _BG_L2_SKY
    if _BG_L2_IMG is None:
        try:
            raw = pygame.image.load("animals/misc/bg2.png").convert()
            rw, rh = raw.get_size()
            th = _BG_SCALE_H
            _BG_L2_IMG = pygame.transform.smoothscale(raw, (max(1, int(rw * th / rh)), th))
            px = raw.get_at((rw // 2, 4))
            _BG_L2_SKY = (px.r, px.g, px.b)
        except Exception:
            _BG_L2_IMG = False
    if not _BG_L2_IMG:
        _draw_bg_jungle(surf, parallax_x % SCREEN_W, 0)
        return
    iw = _BG_L2_IMG.get_width()
    ih = _BG_L2_IMG.get_height()
    blit_y = ground_y - ih
    if blit_y > 0:
        surf.fill(_BG_L2_SKY, (0, 0, SCREEN_W, blit_y))
    x = -(parallax_x % iw)
    surf.blit(_BG_L2_IMG, (x, blit_y))
    if x + iw < SCREEN_W:
        surf.blit(_BG_L2_IMG, (x + iw, blit_y))

_BG_DESERT_IMG = None
_BG_DESERT_SKY = (250, 214, 130)

def _draw_bg_desert_img(surf, parallax_x: int, ground_y: int = SCREEN_H):
    global _BG_DESERT_IMG, _BG_DESERT_SKY
    if _BG_DESERT_IMG is None:
        try:
            raw = pygame.image.load("animals/misc/desert.png").convert()
            rw, rh = raw.get_size()
            th = _BG_SCALE_H
            _BG_DESERT_IMG = pygame.transform.smoothscale(raw, (max(1, int(rw * th / rh)), th))
            px = raw.get_at((rw // 2, 4))
            _BG_DESERT_SKY = (px.r, px.g, px.b)
        except Exception:
            _BG_DESERT_IMG = False
    if not _BG_DESERT_IMG:
        _draw_bg_desert(surf, parallax_x % SCREEN_W, 0)
        return
    iw = _BG_DESERT_IMG.get_width()
    ih = _BG_DESERT_IMG.get_height()
    blit_y = ground_y - ih
    if blit_y > 0:
        surf.fill(_BG_DESERT_SKY, (0, 0, SCREEN_W, blit_y))
    x = -(parallax_x % iw)
    surf.blit(_BG_DESERT_IMG, (x, blit_y))
    if x + iw < SCREEN_W:
        surf.blit(_BG_DESERT_IMG, (x + iw, blit_y))

_GROUND_IMG = None
_GROUND_IMG_GRASS_Y = 0  # grass row in the scaled image

def _draw_ground_image(surf, scroll_x: int, ground_y: int):
    global _GROUND_IMG, _GROUND_IMG_GRASS_Y
    if _GROUND_IMG is None:
        try:
            raw = pygame.image.load("animals/misc/ground.png").convert_alpha()
            orig_w, orig_h = raw.get_size()
            grass_start = 612   # first non-transparent row (pre-measured)
            visible_h = orig_h - grass_start
            scale = (SCREEN_H - ground_y) / max(1, visible_h)
            _GROUND_IMG = pygame.transform.smoothscale(
                raw, (max(1, int(orig_w * scale)), max(1, int(orig_h * scale))))
            _GROUND_IMG_GRASS_Y = int(grass_start * scale)
        except Exception:
            _GROUND_IMG = False
    if not _GROUND_IMG:
        return
    iw = _GROUND_IMG.get_width()
    blit_y = ground_y - _GROUND_IMG_GRASS_Y - 2  # 2px overlap to prevent gap
    # ground.png's edges fade to transparent over ~10px (anti-aliasing baked into
    # the art) — tiling flush-edge leaves a faint seam every tile, so overlap by
    # 12px like _draw_ground_l2 does for the same reason.
    step = iw - 12
    x = -(scroll_x % step) - step
    while x < SCREEN_W:
        surf.blit(_GROUND_IMG, (x, blit_y))
        x += step

_QS_GROUND_CACHE: dict = {}   # region width → (slab Surface, surface offset, wall strip)

def _draw_quicksand_ground(surf, screen_x, region_w, ground_y):
    """Draw quicksand as an integral piece of the road: qs-2.png scaled to the
    region width, sand surface on the walk line, wall stretched to the bottom
    of the screen (same fill-to-bottom idea as _draw_ground_image)."""
    key = int(region_w)
    if key not in _QS_GROUND_CACHE:
        try:
            raw = pygame.image.load("animals/platforms/qs-2.png").convert_alpha()
            SURF_ROW, BODY_BOTTOM = 337, 645   # measured in the 2172×724 source
            s = (region_w + 6) / raw.get_width()
            sw = max(1, int(raw.get_width() * s))
            slab = pygame.transform.smoothscale(
                raw.subsurface((0, 0, raw.get_width(), BODY_BOTTOM)).copy(),
                (sw, max(1, int(BODY_BOTTOM * s))))
            wall = pygame.transform.smoothscale(
                raw.subsurface((0, BODY_BOTTOM - 34, raw.get_width(), 30)).copy(),
                (sw, 30))
            _QS_GROUND_CACHE[key] = (slab, int(SURF_ROW * s), wall)
        except Exception:
            _QS_GROUND_CACHE[key] = None
    entry = _QS_GROUND_CACHE[key]
    if not entry:
        return
    slab, surf_off, wall = entry
    # sand surface flush with the grass top (grass renders ~4px below ground_y)
    top_y = ground_y + 4 - surf_off
    body_bottom = top_y + slab.get_height()
    # wall fill first (behind the slab), stretched to the screen bottom
    if body_bottom < SCREEN_H:
        fill = pygame.transform.scale(wall, (slab.get_width(), SCREEN_H - body_bottom + 6))
        surf.blit(fill, (screen_x, body_bottom - 4))
    surf.blit(slab, (screen_x, top_y))

_TREETOPS_IMG = None
_TREETOPS_FLIP = None
_HUD_H = 182  # bottom of HUD panel

_DIM_SURF = None
_BOOST_DARK_SURF = None

def _get_dim_surf():
    global _DIM_SURF
    if _DIM_SURF is None:
        _DIM_SURF = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        _DIM_SURF.fill((0, 0, 0, 102))  # 40 % black
    return _DIM_SURF

def _get_boost_dark():
    global _BOOST_DARK_SURF
    if _BOOST_DARK_SURF is None:
        _BOOST_DARK_SURF = pygame.Surface((SCREEN_W, SCREEN_H))
        _BOOST_DARK_SURF.fill((15, 10, 40))
    return _BOOST_DARK_SURF

_FAST_FOOD_SURF = None

def _get_fast_food_pink():
    global _FAST_FOOD_SURF
    if _FAST_FOOD_SURF is None or _FAST_FOOD_SURF.get_size() != (SCREEN_W, SCREEN_H):
        _FAST_FOOD_SURF = pygame.Surface((SCREEN_W, SCREEN_H))
        _FAST_FOOD_SURF.fill((255, 80, 160))
    return _FAST_FOOD_SURF

_TREETOPS_OVERLAP = 60  # px each tile overlaps the previous, hiding the seam

def _draw_treetops(surf, parallax_x: int):
    global _TREETOPS_IMG, _TREETOPS_FLIP
    if _TREETOPS_IMG is None:
        try:
            raw = pygame.image.load("animals/misc/treetops.png").convert_alpha()
            rw, rh = raw.get_size()
            th = 320
            scaled = pygame.transform.smoothscale(raw, (max(1, int(rw * th / rh)), th))
            _TREETOPS_IMG = scaled
            _TREETOPS_FLIP = pygame.transform.flip(scaled, True, False)
        except Exception:
            _TREETOPS_IMG = False
    if not _TREETOPS_IMG:
        return
    iw = _TREETOPS_IMG.get_width()
    step = iw - _TREETOPS_OVERLAP          # advance by less than full width → overlap
    y = -5
    world_tile = parallax_x // step        # tile index at world position (consistent parity)
    x = -(parallax_x % step) - step       # start one tile before screen
    tile = world_tile - 1
    while x < SCREEN_W:
        img = _TREETOPS_IMG if tile % 2 == 0 else _TREETOPS_FLIP
        surf.blit(img, (x, y))
        x += step
        tile += 1

_CLOUDS_L1_IMG = None

def _draw_clouds_l1(surf, parallax_x: int):
    global _CLOUDS_L1_IMG
    if _CLOUDS_L1_IMG is None:
        try:
            raw = pygame.image.load("animals/misc/clouds.png").convert_alpha()
            rw, rh = raw.get_size()
            th = 460
            _CLOUDS_L1_IMG = pygame.transform.smoothscale(raw, (max(1, int(rw * th / rh)), th))
        except Exception:
            _CLOUDS_L1_IMG = False
    if not _CLOUDS_L1_IMG:
        return
    iw = _CLOUDS_L1_IMG.get_width()
    x = -(parallax_x % iw)
    while x < SCREEN_W:
        surf.blit(_CLOUDS_L1_IMG, (x, 60))
        x += iw

_GROUND_L2_IMG = None
_GROUND_L2_GRASS_Y = 0

def _draw_ground_l2(surf, scroll_x: int, ground_y: int):
    global _GROUND_L2_IMG, _GROUND_L2_GRASS_Y
    if _GROUND_L2_IMG is None:
        try:
            raw = pygame.image.load("animals/misc/groundlvl.png").convert_alpha()
            orig_w, orig_h = raw.get_size()
            grass_start = 324   # first non-transparent row (pre-measured)
            visible_h = orig_h - grass_start
            scale = (SCREEN_H - ground_y) / max(1, visible_h)
            _GROUND_L2_IMG = pygame.transform.smoothscale(
                raw, (max(1, int(orig_w * scale)), max(1, int(orig_h * scale))))
            _GROUND_L2_GRASS_Y = int(grass_start * scale)
        except Exception:
            _GROUND_L2_IMG = False
    if not _GROUND_L2_IMG:
        return
    iw = _GROUND_L2_IMG.get_width()
    blit_y = ground_y - _GROUND_L2_GRASS_Y - 2
    step = iw - 12  # 12px overlap hides transparent edge gap between tiles
    x = -(scroll_x % step) - step
    while x < SCREEN_W:
        surf.blit(_GROUND_L2_IMG, (x, blit_y))
        x += step

_STAR_POS = [(hash((i * 2654435761) & 0xFFFFFFFF) % SCREEN_W,
              hash((i * 2246822519) & 0xFFFFFFFF) % (SCREEN_H // 2))
             for i in range(48)]

def _draw_boost_stars(surf, tick):
    twinkle_frame = tick // 8
    for idx, (sx, sy) in enumerate(_STAR_POS):
        bright = 180 + 75 * math.sin(twinkle_frame * 0.7 + idx * 1.3)
        col = (int(bright), int(bright), min(255, int(bright + 40)))
        r = 1 + (idx % 2)
        pygame.draw.circle(surf, col, (sx, sy), r)

# ─── Platform / hazard drawing ────────────────────────────────────────────────
_PLAT_SPRITES: list = []    # loaded on first draw call
_PLAT_SCALED:  dict = {}    # (idx, w, h) → Surface

_PLAT_FILES = [
    ("animals/platforms/plat1.png",  None),
    ("animals/platforms/plat2.png",  None),
    ("animals/platforms/plat3.png",  None),
    ("animals/platforms/plat4.png",  "black"),
    ("animals/platforms/plat41.png", "black"),
    ("animals/platforms/plat42.png", "black"),
    ("animals/platforms/plat43.png", "black"),
]

def _load_plat_sprites():
    if _PLAT_SPRITES or not pygame.display.get_surface():
        return
    for fname, bg in _PLAT_FILES:
        try:
            img = pygame.image.load(fname).convert_alpha()
            if bg == "black":
                _key_black(img)
            _PLAT_SPRITES.append(img)
        except Exception:
            pass

def draw_platform(surf, rect, style, cam_x):
    sx = rect.x - int(cam_x)
    if sx + rect.w < 0 or sx > SCREEN_W:
        return
    _load_plat_sprites()
    if _PLAT_SPRITES:
        idx = 0   # always use plat1.png
        key = (idx, rect.w, rect.h)
        if key not in _PLAT_SCALED:
            _PLAT_SCALED[key] = pygame.transform.smoothscale(_PLAT_SPRITES[idx], (rect.w, rect.h))
        surf.blit(_PLAT_SCALED[key], (sx, rect.y))
        return
    # fallback procedural
    r = pygame.Rect(sx, rect.y, rect.w, rect.h)
    if style == "dirt":
        pygame.draw.rect(surf, C['dirt'], r, border_radius=3)
        pygame.draw.rect(surf, C['grass'], (r.x, r.y, r.w, 5))
    elif style == "rock":
        pygame.draw.rect(surf, C['rock'], r, border_radius=4)
        pygame.draw.line(surf,(180,170,160),r.topleft,r.topright,2)
    elif style == "log":
        pygame.draw.rect(surf, C['log_c'], r, border_radius=3)
    elif style == "ice":
        pygame.draw.rect(surf, C['ice_c'], r, border_radius=3)

_QUICKSAND_IMG_CACHE: dict = {}   # rect width → (scaled Surface, pool-surface y offset)

def _get_quicksand_img(w):
    """Quicksand pool art scaled so the pool matches a w-wide hazard rect.
    Returns (surface, offset of the pool-surface line inside the image)."""
    if w not in _QUICKSAND_IMG_CACHE:
        try:
            raw = pygame.image.load("animals/platforms/qs-1.png").convert_alpha()
            # scale so the ~1671px-wide pool body matches the hazard rect width
            s = (w + 20) / 1671
            img = pygame.transform.smoothscale(
                raw, (max(1, int(raw.get_width() * s)), max(1, int(raw.get_height() * s))))
            _QUICKSAND_IMG_CACHE[w] = (img, int(205 * s))   # pool surface at y≈205 in source
        except Exception:
            _QUICKSAND_IMG_CACHE[w] = None
    return _QUICKSAND_IMG_CACHE[w]

_LAVA_IMG_CACHE: dict = {}   # rect width → (scaled Surface, top-surface y offset)

def _get_lava_img(w):
    """Lava block art scaled so its top surface matches a w-wide hazard rect.
    Returns (surface, offset of the lava-surface line inside the image)."""
    if w not in _LAVA_IMG_CACHE:
        try:
            raw = pygame.image.load("animals/platforms/lava.png").convert_alpha()
            # scale so the ~1773px-wide block matches the hazard rect width
            s = (w + 20) / 1773
            img = pygame.transform.smoothscale(
                raw, (max(1, int(raw.get_width() * s)), max(1, int(raw.get_height() * s))))
            _LAVA_IMG_CACHE[w] = (img, int(267 * s))   # lava surface at y≈267 in source
        except Exception:
            _LAVA_IMG_CACHE[w] = None
    return _LAVA_IMG_CACHE[w]

def draw_hazard(surf, rect, htype, cam_x, tick):
    sx = rect.x - int(cam_x)
    if sx + rect.w < 0 or sx > SCREEN_W:
        return
    r = pygame.Rect(sx, rect.y, rect.w, rect.h)
    if htype == "river":
        blue = (50+int(20*math.sin(tick*0.05)), 120, 200)
        pygame.draw.rect(surf, blue, r)
        for wy in range(r.y+4, r.y+r.h, 8):
            ox = int(5*math.sin(tick*0.07+wy*0.15))
            pygame.draw.line(surf,(120,180,240),(r.x+ox,wy),(r.x+r.w//2+ox,wy),2)
    elif htype == "pit":
        pygame.draw.rect(surf, C['pit'], r)
        pygame.draw.rect(surf,(60,40,20),(r.x,r.y,r.w,4))
    elif htype == "quicksand":
        art = _get_quicksand_img(rect.w)
        if art:
            img, pool_off = art
            # +8 drops the visible pool surface flush with the ground line
            # (the collision rect stays 8px higher so feet still trigger it)
            surf.blit(img, (r.centerx - img.get_width() // 2, r.y - pool_off + 8))
            return
        # procedural fallback if the art is missing
        sand, dark = (172, 138, 82), (128, 98, 56)
        pygame.draw.rect(surf, sand, r, border_radius=8)
        pygame.draw.rect(surf, dark, r, 2, border_radius=8)
        for i in range(3):
            wy = r.y + 8 + i * 9
            ox = int(5 * math.sin(tick * 0.03 + i * 2.1))
            pygame.draw.line(surf, dark, (r.x + 14 + ox, wy), (r.x + r.w - 14 + ox, wy), 2)
    elif htype == "lava":
        art = _get_lava_img(rect.w)
        if art:
            img, surf_off = art
            top_y = r.y - surf_off + 8
            # Solid fill below the art so nothing shows through on tall screens
            # where the block's own transparent margin would otherwise leave a gap.
            fill_y = top_y + img.get_height() - 12
            if fill_y < SCREEN_H:
                pygame.draw.rect(surf, (40, 12, 8),
                                 (r.centerx - img.get_width() // 2, fill_y,
                                  img.get_width(), SCREEN_H - fill_y + 4))
            surf.blit(img, (r.centerx - img.get_width() // 2, top_y))
            return
        # procedural fallback if the art is missing
        pygame.draw.rect(surf, (200, 60, 20), r, border_radius=4)
        pygame.draw.rect(surf, (255, 170, 40), (r.x, r.y, r.w, 4))
        for i in range(3):
            fx = r.x + 20 + i * (r.w - 40) // 2
            pulse = 4 + int(2 * math.sin(tick * 0.1 + i * 2))
            pygame.draw.circle(surf, (255, 200, 60), (fx, r.y + 2), pulse)

_GRASS_STRIP_CACHE = {}   # key "img" → Surface, "bottom_y" → int

def _get_grass_strip():
    if "img" not in _GRASS_STRIP_CACHE:
        try:
            raw = pygame.image.load("animals/platforms/grass.png").convert_alpha()
            if _HAS_NUMPY:
                import numpy as np
                arr3 = pygame.surfarray.array3d(raw)
                arr_a = pygame.surfarray.array_alpha(raw)
                dark = (arr3[:,:,0].astype(np.int16) + arr3[:,:,1].astype(np.int16) + arr3[:,:,2].astype(np.int16)) < 30
                arr_a[dark] = 0
                pygame.surfarray.blit_array(raw, arr3)
                pa = pygame.surfarray.pixels_alpha(raw)
                pa[:] = arr_a
                del pa
            else:
                raw.set_colorkey((0, 0, 0), pygame.RLEACCEL)
            _GRASS_STRIP_CACHE["img"] = raw
        except Exception:
            _GRASS_STRIP_CACHE["img"] = None
    return _GRASS_STRIP_CACHE.get("img")

def draw_ground_strip(surf, cam_x, ground_y, world_w, theme):
    if theme == "desert":
        # sand fill with a sun-baked crust line on top
        pygame.draw.rect(surf, (222, 188, 122), (0, ground_y, SCREEN_W, SCREEN_H - ground_y))
        pygame.draw.rect(surf, (198, 162, 96), (0, ground_y, SCREEN_W, 8))
        # scattered pebbles, anchored to world coords so they scroll
        for px in range(int(cam_x) // 90 * 90, int(cam_x) + SCREEN_W + 90, 90):
            sx = px - int(cam_x)
            pygame.draw.circle(surf, (200, 168, 104), (sx + (px // 90 * 37) % 60, ground_y + 30 + (px // 90 * 23) % 70), 3)
        return
    # dirt fill below grass (grass bottom = ground_y + 10)
    grass_bottom = ground_y + 10
    pygame.draw.rect(surf, C['dirt'], (0, grass_bottom, SCREEN_W, SCREEN_H - grass_bottom))

def draw_grass_top_layer(surf, cam_x, ground_y):
    img = _get_grass_strip()
    if img is None:
        return
    raw_iw, raw_ih = img.get_size()
    # scale to 1/3 size
    target_h = max(1, raw_ih // 3)
    target_w = max(1, raw_iw // 3)
    cache_key = "scaled"
    if cache_key not in _GRASS_STRIP_CACHE:
        _GRASS_STRIP_CACHE[cache_key] = pygame.transform.smoothscale(img, (target_w, target_h))
    scaled = _GRASS_STRIP_CACHE[cache_key]
    iw, ih = scaled.get_size()
    # player feet at ground_y; grass bottom offset
    grass_bottom = ground_y + 15
    grass_y = grass_bottom - ih
    tile_offset = int(cam_x) % iw
    x = -tile_offset
    while x < SCREEN_W:
        surf.blit(scaled, (x, grass_y))
        x += iw

# ─── FeedingStation ───────────────────────────────────────────────────────────
class FeedingStation:
    PENDING, ACTIVE, FED, MISSED = "pending", "active", "fed", "missed"

    def __init__(self, x, y, animal_id):
        import random as _r
        self.x = float(x)
        self.y = float(y)
        self.animal_id = animal_id
        self.state = self.PENDING
        self.progress = 0.0
        self.particles = []   # (x,y,vx,vy,life,color)
        self._full_bowl_key = f"full_{_r.randint(0, len(_BOWL_FULL_FILES)-1)}"

    def is_near(self, px, py, on_ground):
        return (abs(px - self.x) < FEEDER_DIST
                and on_ground
                and self.state == self.PENDING)

    def bowl_rect(self):
        # collision zone: just above platform surface so it doesn't coincide with adjacent platforms
        return pygame.Rect(int(self.x - 66), int(self.y - 30), 40, 15)

    def tick_feed(self, speed=1):
        if self.state != self.ACTIVE:
            return False
        self.progress = min(1.0, self.progress + speed / FEED_FRAMES)
        if self.progress >= 1.0:
            self.state = self.FED
            self._burst()
            return True
        return False

    def _burst(self):
        cols = [(255,220,50),(100,220,100),(255,100,100),(100,200,255)]
        for _ in range(28):
            ang = random.uniform(0, math.tau)
            spd = random.uniform(1.5, 4.5)
            self.particles.append([self.x, self.y-20, math.cos(ang)*spd, math.sin(ang)*spd,
                                   random.randint(30,55), random.choice(cols)])

    def update_particles(self):
        alive = []
        for p in self.particles:
            p[0] += p[2]; p[1] += p[3]; p[3] += 0.15; p[4] -= 1
            if p[4] > 0:
                alive.append(p)
        self.particles = alive

    def draw(self, surf, cam_x, tick):
        sx = int(self.x - cam_x)
        sy = int(self.y)
        if sx < -200 or sx > SCREEN_W + 200:
            return
        # draw the animal
        draw_fn, _, _, _ = ANIMAL_INFO[self.animal_id]
        sc = 1.1 if self.animal_id in _BIG_ANIMALS else 0.55
        if self.animal_id == "monkey":
            sc *= 1.3
        if self.animal_id == "kangaroo":
            sc *= 1.25
        foot_y = sy + 7 + _ANIMAL_FOOT_OFFSET.get(self.animal_id, 0)
        draw_fn(surf, sx, foot_y, scale=sc, fed=(self.state==self.FED))
        # particles
        for p in self.particles:
            px2, py2 = int(p[0]-cam_x), int(p[1])
            if 0 <= px2 < SCREEN_W:
                pygame.draw.circle(surf, p[5],(px2,py2), 3)

    def draw_bowl(self, surf, cam_x):
        sx = int(self.x - cam_x)
        sy = int(self.y)
        if sx < -200 or sx > SCREEN_W + 200:
            return
        _get_bowl_imgs()
        bowl_img = _BOWL_IMGS.get(self._full_bowl_key if self.state == self.FED else "empty")
        if bowl_img:
            surf.blit(bowl_img, (sx - 66, sy - 30))

# ─── Coin ─────────────────────────────────────────────────────────────────────
_COIN_IMG = None   # 60×60 coin sprite
_ROCKET_COIN_IMG = None   # 60×60 rocket coin sprite
_BURGER_COIN_IMG = None   # 60×60 burger coin sprite
_TIME_COIN_IMG   = None   # 60×60 time coin sprite

def _get_coin_imgs():
    global _COIN_IMG, _ROCKET_COIN_IMG, _BURGER_COIN_IMG, _TIME_COIN_IMG
    if _COIN_IMG is None and pygame.display.get_surface():
        try:
            _COIN_IMG = pygame.transform.smoothscale(
                pygame.image.load("animals/ui/coin.png").convert_alpha(), (60, 60))
        except Exception:
            pass
    if _ROCKET_COIN_IMG is None and pygame.display.get_surface():
        try:
            _ROCKET_COIN_IMG = pygame.transform.smoothscale(
                pygame.image.load("animals/ui/rocketcoin.png").convert_alpha(), (60, 60))
        except Exception:
            pass
    if _BURGER_COIN_IMG is None and pygame.display.get_surface():
        try:
            _BURGER_COIN_IMG = pygame.transform.smoothscale(
                pygame.image.load("animals/ui/burgercoin.png").convert_alpha(), (60, 60))
        except Exception:
            pass
    if _TIME_COIN_IMG is None and pygame.display.get_surface():
        try:
            _TIME_COIN_IMG = pygame.transform.smoothscale(
                pygame.image.load("animals/ui/cointime.png").convert_alpha(), (60, 60))
        except Exception:
            pass

# ─── Nickname sign + emoji assets ────────────────────────────────────────────
_NICKNAME_SIGN_IMG: "pygame.Surface | None" = None
_EMOJI_CELLS: list = []   # 10 × 90×90 surfaces (5 cols × 2 rows from emojis.png)
# Per-emoji pixel nudge (dx, dy) applied when centring into the 90×90 cell.
# idx 4 = deer: shifted 10px left.
_EMOJI_NUDGE = {4: (-10, 0)}

def _load_nick_assets():
    global _NICKNAME_SIGN_IMG, _EMOJI_CELLS
    if not pygame.display.get_surface():
        return
    if _NICKNAME_SIGN_IMG is None:
        try:
            raw = pygame.image.load("animals/misc/nickname.png").convert_alpha()
            # Crop the large transparent margins (content bbox of the 1536×1024 art)
            _NICKNAME_SIGN_IMG = raw.subsurface((59, 261, 1391, 474)).copy()
        except Exception:
            pass
    if not _EMOJI_CELLS:
        try:
            raw = pygame.image.load("animals/misc/emojis.png").convert_alpha()
            rw, rh = raw.get_size()
            cw, ch = rw // 5, rh // 2
            # Remove white background ONLY if the sheet has no real transparency —
            # otherwise we'd punch holes in white fur (panda, wolf, koala).
            has_alpha = pygame.mask.from_surface(raw, 10).count() < rw * rh
            if not has_alpha:
                if _HAS_NUMPY:
                    try:
                        arr = pygame.surfarray.pixels3d(raw)
                        alp = pygame.surfarray.pixels_alpha(raw)
                        white = (arr[:,:,0] > 230) & (arr[:,:,1] > 230) & (arr[:,:,2] > 230)
                        alp[white] = 0
                        del arr, alp
                    except Exception:
                        raw.set_colorkey((255, 255, 255))
                else:
                    raw.set_colorkey((255, 255, 255))
            # Slice by CONTENT, not by grid: the faces aren't grid-aligned, so a
            # fixed 5-column slice clips some of them. Find the 5 content runs
            # (columns with visible pixels) per row instead.
            def _row_runs(row):
                if not _HAS_NUMPY:
                    return [(col * cw, (col + 1) * cw) for col in range(5)]
                try:
                    import numpy as np
                    band = pygame.surfarray.array_alpha(
                        raw.subsurface((0, row * ch, rw, ch)))
                    occ = (band > 10).any(axis=1)
                    runs, start = [], None
                    for x in range(rw):
                        if occ[x] and start is None:
                            start = x
                        elif not occ[x] and start is not None:
                            runs.append((start, x)); start = None
                    if start is not None:
                        runs.append((start, rw))
                    runs = sorted(runs, key=lambda r: r[1] - r[0], reverse=True)[:5]
                    runs.sort()
                    if len(runs) == 5:
                        return runs
                except Exception:
                    pass
                return [(col * cw, (col + 1) * cw) for col in range(5)]

            for row in range(2):
                for x0, x1 in _row_runs(row):
                    cell = raw.subsurface(
                        pygame.Rect(x0, row * ch, x1 - x0, ch)).copy()
                    cell = _autocrop(cell)   # trim vertical padding too
                    # Fit into a 90×90 square, centred, aspect preserved
                    bw, bh = cell.get_size()
                    f = 90 / max(bw, bh, 1)
                    scaled = pygame.transform.smoothscale(
                        cell, (max(1, int(bw * f)), max(1, int(bh * f))))
                    final = pygame.Surface((90, 90), pygame.SRCALPHA)
                    ndx, ndy = _EMOJI_NUDGE.get(len(_EMOJI_CELLS), (0, 0))
                    final.blit(scaled, ((90 - scaled.get_width()) // 2 + ndx,
                                        (90 - scaled.get_height()) // 2 + ndy))
                    _EMOJI_CELLS.append(final)
        except Exception:
            pass

class Coin:
    RADIUS = 30   # half of 60px display size

    def __init__(self, x, y):
        self.x = float(x)
        self.y = float(y)
        self.collected = False
        self.shining = False
        self.shine_end_tick = 0

    def rect(self):
        r = self.RADIUS
        return pygame.Rect(int(self.x) - r, int(self.y) - r, r * 2, r * 2)

    def draw(self, surf, cam_x, tick):
        if self.collected:
            return
        _get_coin_imgs()
        sx = int(self.x - cam_x)
        if sx < -80 or sx > SCREEN_W + 80:
            return
        bob = int(math.sin(tick * 0.09 + self.x * 0.01) * 3)
        sy = int(self.y) + bob
        if _COIN_IMG:
            surf.blit(_COIN_IMG, (sx - 30, sy - 30))
        else:
            pygame.draw.circle(surf, (180, 130, 0), (sx, sy), 28)
            pygame.draw.circle(surf, (255, 215, 40), (sx, sy), 24)
        # Programmatic shine: 8 pulsing rays drawn on top
        if self.shining:
            progress = 1.0 - max(0.0, self.shine_end_tick - tick) / 45.0
            pulse = math.sin(progress * math.pi)
            ray_len = int(20 * pulse)
            if ray_len > 1:
                for i, angle in enumerate([0, 45, 90, 135, 180, 225, 270, 315]):
                    rad = math.radians(angle)
                    is_main = (i % 2 == 0)
                    base   = 33 if is_main else 30
                    length = ray_len if is_main else ray_len * 2 // 3
                    width  = 3 if is_main else 2
                    col    = (255, 255, 200) if is_main else (255, 235, 130)
                    x1 = sx + int(math.cos(rad) * base)
                    y1 = sy + int(math.sin(rad) * base)
                    x2 = sx + int(math.cos(rad) * (base + length))
                    y2 = sy + int(math.sin(rad) * (base + length))
                    pygame.draw.line(surf, col, (x1, y1), (x2, y2), width)

# ─── Player ───────────────────────────────────────────────────────────────────
class Player:
    RUNNING, JUMPING, FEEDING, DEAD = "run","jump","feed","dead"

    def __init__(self, x, y):
        self.x = float(x)
        self.y = float(y)
        self.vel_y = 0.0
        self.state = self.RUNNING
        self.on_ground = False
        self.anim_frame = 0
        self.anim_timer = 0
        self.feed_timer = 0
        self.death_timer = 0
        self.invinc = 0
        self.current_feeder = None
        self._needs_respawn = False
        self.speed_boost_timer = 0
        self.hazard_slow = 1.0     # <1.0 while wading through a river/quicksand
        self._hop_from_hazard = False   # current jump is a tiny in-hazard hop
        self._super_jumped = False
        self.w, self.h = 28, 42
        self._jump_launch_timer = 0
        self._land_timer = 0
        self._duck_timer = 0

    def rect(self):
        return pygame.Rect(int(self.x)-self.w//2, int(self.y)-self.h, self.w, self.h)

    def vel_x(self, base_speed=PLAYER_SPEED):
        spd = base_speed * (2.0 if self.speed_boost_timer > 0 else 1.0) * self.hazard_slow
        return spd if self.state in (self.RUNNING, self.JUMPING) else 0.0

    def jump(self):
        if self.on_ground and self.state not in (self.FEEDING, self.DEAD):
            if self.hazard_slow < 1.0:
                # struggling hop inside water/quicksand — 5% of normal jump
                # height, and it can't be boosted into a super jump
                self.vel_y = JUMP_VEL * 0.05 ** 0.5
                self._hop_from_hazard = True
            else:
                self.vel_y = JUMP_VEL
                self._hop_from_hazard = False
            self.state = self.JUMPING
            self.on_ground = False
            self._jump_launch_timer = 8
            self._land_timer = 0

    def start_feed(self, feeder):
        self.state = self.FEEDING
        self.feed_timer = FEED_FRAMES
        self.current_feeder = feeder
        feeder.state = FeedingStation.ACTIVE

    def finish_feed(self):
        self.state = self.RUNNING
        self.feed_timer = 0
        self.current_feeder = None

    def die(self):
        if self.invinc > 0:
            return
        self.state = self.DEAD
        self.vel_y = -9
        self.death_timer = DEATH_FRAMES

    def respawn(self, x, y):
        self.x = float(x); self.y = float(y)
        self.vel_y = 0; self.on_ground = False
        self.state = self.RUNNING
        self.invinc = INVINC_FRAMES
        self._needs_respawn = False

    def update(self, platforms, platform_styles, ground_y, feeders=()):
        if self.state == self.DEAD:
            self.death_timer -= 1
            self.y += self.vel_y
            self.vel_y += 0.3
            if self.death_timer <= 0:
                self._needs_respawn = True
            return

        if self.invinc > 0:
            self.invinc -= 1

        # Feeding update
        if self.state == self.FEEDING:
            self.feed_timer -= 1
            self.anim_timer = 0
            return

        # Gravity
        self.vel_y = min(self.vel_y + GRAVITY, 20)

        # Vertical move + collide
        self.y += self.vel_y
        self.on_ground = False

        pr = self.rect()
        for i, plat in enumerate(platforms):
            if pr.colliderect(plat):
                if self.vel_y >= 0 and pr.bottom - self.vel_y - 4 <= plat.top:
                    self.y = plat.top + 3
                    self.vel_y = 0
                    self.on_ground = True
                    if self.state == self.JUMPING:
                        self.state = self.RUNNING
                        self._land_timer = 14

        if self.y >= ground_y:
            self.y = ground_y
            self.vel_y = 0
            self.on_ground = True
            if self.state == self.JUMPING:
                self.state = self.RUNNING
                self._land_timer = 14

        # Horizontal move — stall briefly on landing
        if self._land_timer == 0:
            self.x += self.vel_x(getattr(self, '_level_speed', PLAYER_SPEED))

        # Decrement jump timers
        if self._jump_launch_timer > 0:
            self._jump_launch_timer -= 1
        if self._land_timer > 0:
            self._land_timer -= 1
        if self._duck_timer > 0:
            self._duck_timer -= 1

        # Walk animation
        self.anim_timer += 1
        if self.on_ground and self.anim_timer >= 8:
            self.anim_timer = 0
            self.anim_frame = (self.anim_frame + 1) % 4

    def draw(self, surf, cam_x, extra_dy=0):
        sx = int(self.x - cam_x)
        sy = int(self.y) + extra_dy
        draw_player(surf, sx, sy, self.state, self.invinc, self.feed_timer,
                    self._jump_launch_timer, self._land_timer, self._duck_timer)

# ─── Level Data ───────────────────────────────────────────────────────────────
def _p(x, y, w, h, style): return (x, y, w * 2, h, style)   # platform tuple (width ×2)
def _h(*args): return args   # hazard tuple shorthand
def _f(*args): return args   # feeder tuple shorthand
def _c(*args): return args   # coin tuple shorthand

GROUND_Y = 670

LEVELS = [
    # ── Level 1: Savannah ──────────────────────────────────────────────────
    {
        "name": "סוואנה", "theme": "savannah",
        "world_w": 18000, "ground_y": 700, "spawn_x": 60,
        "platforms": [
            # Feeder platforms — varied heights (y) and widths (w×2 after _p).
            # Width 60 → 120px raw (expanded to 160 for small animals, 260 for big).
            # Width 130 → 260px (standard, won't be expanded further).
            _p(2200, 615, 130, 18, "dirt"),   # low
            _p(3050, 555, 130, 18, "rock"),   # medium
            _p(3900, 498, 130, 18, "dirt"),   # high
            _p(5000, 630, 130, 18, "rock"),   # low,  big gap
            _p(5900, 568, 130, 18, "dirt"),   # medium
            _p(6700, 508, 130, 18, "rock"),   # high
            _p(7800, 625, 130, 18, "dirt"),   # low,  big gap
            _p(8650, 552, 130, 18, "rock"),   # medium
            _p(9450, 493, 130, 18, "dirt"),   # high
            _p(10600,615, 130, 18, "rock"),   # low,  big gap
            _p(11400,558, 130, 18, "dirt"),   # medium
            _p(12350,503, 130, 18, "rock"),   # high
            _p(13050,632,  60, 18, "dirt"),   # low,  short platform
            _p(13950,568, 130, 18, "rock"),   # medium
            _p(15000,513, 130, 18, "dirt"),   # high,  big gap
            _p(15850,596,  60, 18, "rock"),   # low,  short platform
            _p(16750,543, 130, 18, "dirt"),   # medium
        ],
        "hazards": [],
        "feeders": [
            _f(2000,  700, "bear"),
            _f(2330,  615, "lion"),
            _f(3180,  555, "elephant"),
            _f(4030,  498, "giraffe"),
            _f(5130,  630, "horse"),
            _f(6030,  568, "parrot"),
            _f(6830,  508, "rooster"),
            _f(7930,  625, "gorilla"),
            _f(8780,  552, "penguins"),
            _f(9580,  493, "rabbit"),
            _f(10730, 615, "peacock"),
            _f(11530, 558, "hippo"),
            _f(12480, 503, "hedgehog"),
            _f(13110, 632, "leopard"),
            _f(14080, 568, "kangaroo"),
            _f(15130, 513, "flamingo"),
            _f(15910, 596, "tortoise"),
            _f(16880, 543, "panda"),
        ],
        "coins": [
            _c(400,  580), _c(700,  580), _c(1000, 580), _c(1400, 580), _c(1700, 580),
            _c(2000, 500), _c(2300, 440), _c(2750, 400),
            _c(3200, 440), _c(3650, 400), _c(4100, 440),
            _c(4550, 400), _c(5000, 440), _c(5450, 400),
            _c(5900, 440), _c(6350, 400), _c(6800, 440),
            _c(7250, 400), _c(7700, 440), _c(8150, 400),
            _c(8600, 440), _c(9050, 400), _c(9500, 440),
            _c(9950, 400), _c(10400,440), _c(10850,400),
            _c(11300,440), _c(11750,400), _c(12200,440),
            _c(12650,400), _c(13100,440), _c(13550,400),
            _c(14000,440), _c(14500,400), _c(15000,440),
        ],
        "exit_x": 17500,
    },
    # ── Level 2: Jungle ────────────────────────────────────────────────────
    {
        "name": "ג'ונגל", "theme": "jungle",
        "world_w": 4200, "ground_y": GROUND_Y, "spawn_x": 60,
        "platforms": [
            _p(300,  620, 110, 18, "log"),
            _p(500,  580, 100, 18, "log"),
            _p(680,  540, 100, 18, "log"),
            _p(880,  590, 130, 18, "rock"),
            _p(1100, 620, 140, 18, "dirt"),
            _p(1330, 570, 110, 18, "log"),
            _p(1530, 520, 100, 18, "log"),
            _p(1740, 580, 130, 18, "rock"),
            _p(1980, 620, 140, 18, "dirt"),
            _p(2220, 560, 110, 18, "log"),
            _p(2420, 610, 130, 18, "rock"),
            _p(2640, 570, 120, 18, "log"),
            _p(2860, 600, 140, 18, "dirt"),
            _p(3100, 560, 120, 18, "log"),
            _p(3320, 600, 130, 18, "rock"),
            _p(3550, 580, 140, 18, "dirt"),
            _p(3790, 610, 140, 18, "rock"),
        ],
        "hazards": [],
        "feeders": [
            _f(350,  620, "horse"),
            _f(940,  590, "parrot"),
            _f(1590, 520, "gorilla"),
            _f(3160, 560, "rooster"),
        ],
        "coins": [
            _c(150,  490),
            _c(380,  430),
            _c(560,  390),
            _c(740,  350),
            _c(970,  490),
            _c(1390, 380),
            _c(1590, 340),
            _c(2050, 490),
            _c(2280, 360),
            _c(3200, 490),
            _c(3860, 490),
        ],
        "exit_x": 4100,
    },
    # ── Level 3: Safari Grand Tour ─────────────────────────────────────────
    {
        "name": "ספארי", "theme": "safari",
        "world_w": 5800, "ground_y": GROUND_Y, "spawn_x": 60,
        "platforms": [
            _p(280,  620, 100, 18, "ice"),
            _p(480,  560, 90,  18, "rock"),
            _p(700,  510, 90,  18, "ice"),
            _p(920,  560, 110, 18, "rock"),
            _p(1160, 520, 100, 18, "ice"),
            _p(1640, 520, 90,  18, "ice"),
            _p(1880, 570, 110, 18, "rock"),
            _p(2150, 520, 100, 18, "ice"),
            _p(2400, 570, 110, 18, "dirt"),
            _p(2660, 520, 100, 18, "rock"),
            _p(2920, 560, 110, 18, "ice"),
            _p(3200, 520, 100, 18, "rock"),
            _p(3460, 560, 110, 18, "dirt"),
            _p(3740, 510, 100, 18, "ice"),
            _p(4020, 560, 110, 18, "rock"),
            _p(4310, 520, 100, 18, "ice"),
            _p(4590, 560, 110, 18, "dirt"),
            _p(4880, 510, 100, 18, "ice"),
            _p(5160, 560, 110, 18, "rock"),
            _p(5430, 580, 130, 18, "dirt"),
        ],
        "hazards": [],
        "feeders": [
            _f(330,  620, "lion"),
            _f(1460, GROUND_Y, "bear"),
            _f(2210, 520, "peacock"),
            _f(3800, 510, "leopard"),
            _f(5220, 560, "hedgehog"),
        ],
        "coins": [
            _c(120,  490),
            _c(530,  370),
            _c(750,  320),
            _c(1000, 490),
            _c(1210, 330),
            _c(1700, 330),
            _c(2200, 330),
            _c(2700, 380),
            _c(3000, 490),
            _c(3260, 330),
            _c(4000, 490),
            _c(4400, 330),
            _c(5000, 490),
        ],
        "exit_x": 5700,
    },
    # ── Level 4: Desert Dunes ──────────────────────────────────────────────
    {
        "name": "דיונות המדבר", "theme": "desert",
        "world_w": 6200, "ground_y": GROUND_Y, "spawn_x": 60,
        "platforms": [
            _p(300,  620, 100, 18, "rock"),
            _p(560,  570, 100, 18, "dirt"),
            _p(830,  520, 100, 18, "rock"),
            _p(1120, 570, 110, 18, "dirt"),
            _p(1420, 620, 110, 18, "rock"),
            _p(1900, 570, 110, 18, "dirt"),
            _p(2200, 520, 100, 18, "rock"),
            _p(2500, 570, 110, 18, "dirt"),
            _p(2820, 620, 110, 18, "rock"),
            _p(3150, 570, 100, 18, "dirt"),
            _p(3480, 520, 110, 18, "rock"),
            _p(3820, 570, 110, 18, "dirt"),
            _p(4160, 620, 110, 18, "rock"),
            _p(4500, 570, 100, 18, "dirt"),
            _p(4840, 520, 110, 18, "rock"),
            _p(5180, 570, 110, 18, "dirt"),
            _p(5520, 620, 110, 18, "rock"),
        ],
        "hazards": [],
        "feeders": [
            _f(360,  620, "lion"),
            _f(1180, 570, "goat"),
            _f(1700, GROUND_Y, "tortoise"),
            _f(2560, 570, "ostrich"),
            _f(3540, 520, "hedgehog"),
            _f(4560, 570, "zebra"),
            _f(5580, 620, "boar"),
        ],
        "coins": [
            _c(150,  490), _c(430,  430), _c(700,  380), _c(980,  430),
            _c(1280, 380), _c(1650, 490), _c(2060, 380), _c(2360, 330),
            _c(2680, 380), _c(3000, 490), _c(3320, 380), _c(3660, 330),
            _c(4000, 380), _c(4330, 490), _c(4670, 330), _c(5020, 380),
            _c(5360, 490),
        ],
        "exit_x": 6100,
    },
]

# ─── Difficulty stages ────────────────────────────────────────────────────────
# The game is a single 99-second stage chosen by difficulty. Each difficulty
# reuses one themed world (LEVELS index) for its art/layout, scaled by run speed
# and hazard density. Harder = faster + more/wider hazards.
DIFFICULTIES = [
    {"key": "easy",       "name": "קל",          "level_idx": 0, "subtitle": "הסוואנה",
     "speed": 3.4, "hz_density": 0.20, "hz_wide": 0,  "color": ( 90, 200, 90)},
    {"key": "medium",     "name": "בינוני",      "level_idx": 1, "subtitle": "הג'ונגל",
     "speed": 4.6, "hz_density": 0.42, "hz_wide": 0,  "color": (240, 200, 60)},
    {"key": "hard",       "name": "קשה",         "level_idx": 2, "subtitle": "הספארי",
     "speed": 6.0, "hz_density": 0.64, "hz_wide": 24, "color": (240, 130, 50)},
    {"key": "impossible", "name": "בלתי אפשרי",  "level_idx": 3, "subtitle": "המדבר",
     "speed": 7.4, "hz_density": 0.88, "hz_wide": 50, "color": (198, 92, 255)},
]
DIFF_BY_KEY = {d["key"]: d for d in DIFFICULTIES}

# ─── HUD font wrapper ──────────────────────────────────────────────────────────
_LTR_RUN = re.compile(r'([0-9A-Za-z+.,:%]+)')

def _rtl(text):
    """Prepare a Hebrew string for a left-to-right renderer (pygame has no
    BiDi): reverse the string, but keep numbers/Latin runs reading LTR so
    'ניקוד: 12,345' doesn't come out as 543,21."""
    parts = _LTR_RUN.split(text)
    return ''.join(p if _LTR_RUN.fullmatch(p) else p[::-1] for p in reversed(parts))

_HEB_FONT_PATH = "fonts/MiriamMonoCLM-Bold.ttf"   # bundled — works on web too

def _is_heb(text):
    return any('֐' <= ch <= 'ת' for ch in text)

def _get_font(heb, size, cache={}):
    key = ("heb" if heb else "mono", size)
    if key not in cache:
        if heb:
            try:
                cache[key] = pygame.font.Font(_HEB_FONT_PATH, size)
            except Exception:
                cache[key] = pygame.font.SysFont(
                    "arialhebrew,arial,dejavusans", size, bold=True)
        else:
            cache[key] = pygame.font.SysFont("monospace", size, bold=True)
    return cache[key]

def _text_width(text, size):
    return _get_font(_is_heb(text), size).size(text)[0]

def _pixel_text(surf, text, x, y, size, color, font_cache=None, right=False, center=False):
    """Central text renderer. Hebrew text is detected automatically and drawn
    with a Hebrew-capable font in proper RTL order."""
    heb = _is_heb(text)
    img = _get_font(heb, size).render(_rtl(text) if heb else text, True, color)
    if right:
        x -= img.get_width()
    elif center:
        x -= img.get_width() // 2
    surf.blit(img, (x, y))

# Player names go through the same renderer (kept as an alias for old call sites)
_name_text = _pixel_text

# ─── Leaderboard (per-difficulty, all-time + today, local file) ───────────────
# Each difficulty keeps an all-time top-10 and a "today" top-10 that resets at
# midnight GMT+2. Schema v3:
#   {version:3, boards:{ <diff>: {"alltime":[…], "daily":{ "<date>":[…] }} }}
_SCORES_PATH = os.path.expanduser("~/.jungle_game/scores.json")
_SCORES_VERSION = 3   # bump → older schema is migrated (v2 list) or reset
_GMT_PLUS_2 = datetime.timezone(datetime.timedelta(hours=2))
_WEB_SCORES: dict = {}   # in-memory board cache for the browser build, filled by background fetches
_SCORES_API_URL = "https://jungle-scores.vercel.app/api/scores"
_WEB_FETCH_LAST: dict = {}     # (difficulty, scope, date) → last-fetch tick (ms), throttles refetching
_WEB_FETCH_COOLDOWN_MS = 4000

async def _web_fetch_board(difficulty_key: str, scope: str, date: str = ""):
    """Background refresh of one online board into the _WEB_SCORES cache.
    Best-effort: on any failure (offline, API down) the cache is left as-is,
    so the UI just keeps showing whatever it last had."""
    try:
        import aiohttp
        params = {"difficulty": difficulty_key, "scope": scope}
        if scope == "today":
            params["date"] = date
        async with aiohttp.ClientSession() as session:
            async with session.get(_SCORES_API_URL, params=params) as resp:
                entries = await resp.json()
        if isinstance(entries, list):
            global _WEB_SCORES
            if not isinstance(_WEB_SCORES.get("boards"), dict):
                _WEB_SCORES = _empty_scores()
            board = _WEB_SCORES["boards"][difficulty_key]
            if scope == "today":
                board["daily"][date] = entries
            else:
                board["alltime"] = entries
    except Exception:
        pass

def _web_kick_fetch(difficulty_key: str, scope: str, date: str = ""):
    """Fire a background board refresh if one isn't already in flight or
    cooling down. Never blocks — a pure read-triggered side effect."""
    key = (difficulty_key, scope, date)
    now = pygame.time.get_ticks()
    if now - _WEB_FETCH_LAST.get(key, -_WEB_FETCH_COOLDOWN_MS) < _WEB_FETCH_COOLDOWN_MS:
        return
    _WEB_FETCH_LAST[key] = now
    asyncio.ensure_future(_web_fetch_board(difficulty_key, scope, date))

async def _web_post_score(difficulty_key: str, name: str, emoji_idx: int, score: int, date: str):
    try:
        import aiohttp
        payload = {"difficulty": difficulty_key, "name": name, "emoji": emoji_idx,
                   "score": score, "date": date}
        async with aiohttp.ClientSession() as session:
            await session.post(_SCORES_API_URL, json=payload)
    except Exception:
        pass   # best-effort — the optimistic local entry still shows this session

def _today_str() -> str:
    """Current calendar date in GMT+2 (the daily-reset boundary)."""
    return datetime.datetime.now(_GMT_PLUS_2).date().isoformat()

def _empty_scores() -> dict:
    return {"version": _SCORES_VERSION,
            "boards": {d["key"]: {"alltime": [], "daily": {}} for d in DIFFICULTIES}}

def _load_scores() -> dict:
    """Return the v3 scores dict, migrating older schemas where possible."""
    if _IS_WEB:
        data = _WEB_SCORES if _WEB_SCORES else {}
    else:
        try:
            with open(_SCORES_PATH) as f:
                data = json.load(f)
        except Exception:
            data = {}
    if not isinstance(data, dict) or "boards" not in data:
        return _empty_scores()
    out = _empty_scores()
    for d in DIFFICULTIES:
        b = data["boards"].get(d["key"])
        if isinstance(b, list):                      # v2: flat all-time list
            out["boards"][d["key"]] = {"alltime": b, "daily": {}}
        elif isinstance(b, dict):
            out["boards"][d["key"]] = {
                "alltime": b.get("alltime", []),
                "daily": b.get("daily", {}) if isinstance(b.get("daily"), dict) else {},
            }
    return out

def _board_alltime(difficulty_key: str) -> list:
    if _IS_WEB:
        _web_kick_fetch(difficulty_key, "alltime")
    return _load_scores()["boards"][difficulty_key]["alltime"]

def _board_today(difficulty_key: str) -> list:
    if _IS_WEB:
        _web_kick_fetch(difficulty_key, "today", _today_str())
    daily = _load_scores()["boards"][difficulty_key]["daily"]
    return daily.get(_today_str(), [])

def _qualifies_for_board(entries: list, score: int, limit: int = 10) -> bool:
    """True if ``score`` would land in the top ``limit`` of ``entries``
    (sorted descending) — i.e. it's an open slot or beats the lowest entry."""
    return len(entries) < limit or score > entries[-1]["score"]

def _save_score(difficulty_key: str, name: str, emoji_idx: int, score: int):
    """Record a score into both the all-time and today boards (top 10 each).
    Only today's daily bucket is kept — older days are pruned on save, which is
    what makes the today board 'reset' at the GMT+2 date boundary."""
    today = _today_str()
    entry = {"name": name, "emoji": emoji_idx, "score": score, "date": today}
    data = _load_scores()
    board = data["boards"][difficulty_key]
    board["alltime"] = sorted(board["alltime"] + [entry],
                              key=lambda e: e["score"], reverse=True)[:10]
    board["daily"] = {today: sorted(board["daily"].get(today, []) + [entry],
                                    key=lambda e: e["score"], reverse=True)[:10]}
    if _IS_WEB:
        global _WEB_SCORES
        _WEB_SCORES = data   # optimistic local update — shows instantly, no network wait
        asyncio.ensure_future(_web_post_score(difficulty_key, name, emoji_idx, score, today))
        return
    try:
        os.makedirs(os.path.dirname(_SCORES_PATH), exist_ok=True)
        with open(_SCORES_PATH, "w") as f:
            json.dump(data, f)
    except Exception:
        pass

# ─── Game ─────────────────────────────────────────────────────────────────────
class Game:
    MENU, DIFFSELECT, PLAYING, SETTINGS, INTRO, RESULTS, HIGHSCORES = \
        "menu","diffselect","play","settings","intro","results","highscores"

    def __init__(self):
        # Fullscreen with black letterbox: the game renders at its native
        # 480×854 portrait resolution on an offscreen surface, which is then
        # scaled to fit the display and centred. (Web keeps a plain canvas.)
        if _IS_WEB:
            self.display = pygame.display.set_mode((SCREEN_W, SCREEN_H))
            self.screen = self.display
            self._scale = 1.0
            self._off = (0, 0)
            self._target_size = (SCREEN_W, SCREEN_H)
        else:
            # Ask for the desktop's native resolution explicitly — (0,0) can
            # pick a non-native mode that the OS then stretches.
            try:
                dw, dh = pygame.display.get_desktop_sizes()[0]
            except Exception:
                _inf = pygame.display.Info()
                dw, dh = _inf.current_w, _inf.current_h
            self.display = pygame.display.set_mode((dw, dh), pygame.FULLSCREEN)
            dw, dh = self.display.get_size()   # trust what we actually got
            self._scale = min(dw / SCREEN_W, dh / SCREEN_H)
            self._target_size = (int(SCREEN_W * self._scale), int(SCREEN_H * self._scale))
            self._off = ((dw - self._target_size[0]) // 2,
                         (dh - self._target_size[1]) // 2)
            self.screen = pygame.Surface((SCREEN_W, SCREEN_H))
        pygame.display.set_caption("שומר גן החיות")
        # Present a frame IMMEDIATELY — sound synthesis below takes seconds and
        # an unpainted fullscreen window shows as a white blank screen.
        self._present_loading()
        self.clock = pygame.time.Clock()
        self.sounds = _build_sounds()
        self.menu_music   = _build_menu_music()
        self.level_music  = _build_level_music()   # [snd_lv1, snd_lv2, snd_lv3]
        self._active_lvl_music = None
        self._hud_panel = pygame.Surface((SCREEN_W, 182), pygame.SRCALPHA)
        self._hud_panel.fill((18, 16, 28, 210))
        self.tick = 0
        self._next_shine_tick = 180
        self.lives = 3
        self.shake = 0
        self.score = 0
        self.level_idx = 0
        self.fed_total = 0
        self._used_animals: set = set()
        self.transition_timer = 0
        self._menu_music_playing = False
        self.music_muted = True    # start muted; player can unmute in settings
        self.sfx_muted   = False
        self._intro_timer = 0
        self._ready_img   = None   # loaded lazily
        self._last_space_ms = 0

        self._zk_menu_img    = None   # zookeeper_menu.png, lazy loaded

        # Results / leaderboard state
        self._result_name    = ""          # typed name for highscore submission
        self._result_emoji   = random.randint(0, 9)
        self._result_submitted = False
        self._result_score   = 0
        self._result_diff    = DIFFICULTIES[0]["key"]   # which board to save into
        self._result_rank    = None                     # index of saved entry
        self._hs_tab         = 0                         # selected difficulty in highscores view
        self._hs_scope       = "today"                   # "today" | "alltime" toggle

        # Current difficulty stage (default until the player picks one)
        self.difficulty = DIFFICULTIES[0]

        # Always start at MENU
        self._menu_enter_tick = 0
        self.state = self.MENU
        self._prev_state = self.MENU

        self._load_level(self.difficulty["level_idx"])

        # Preload the heavy art up-front (behind the loading frame) so
        # switching modes never stalls with an unpainted screen.
        self._get_menu_bg()
        for _d in DIFFICULTIES:
            self._get_cover(_d["key"])

    def _play_level_music(self, idx):
        if self.music_muted:
            return
        if self._menu_music_playing:
            self.menu_music.stop()
            self._menu_music_playing = False
        if self._active_lvl_music is not None:
            self._active_lvl_music.stop()
        snd = self.level_music[idx % len(self.level_music)]
        snd.play(loops=-1)
        self._active_lvl_music = snd

    def _stop_level_music(self):
        if self._active_lvl_music is not None:
            self._active_lvl_music.stop()
            self._active_lvl_music = None

    def _play_sfx(self, key):
        if not self.sfx_muted and key in self.sounds:
            self.sounds[key].play()

    def _set_music_mute(self, muted):
        self.music_muted = muted
        if muted:
            self.menu_music.stop()
            self._menu_music_playing = False
            if self._active_lvl_music:
                self._active_lvl_music.stop()
        else:
            # Resume whatever is appropriate
            if self.state == self.MENU or self.state == self.SETTINGS and self._prev_state == self.MENU:
                pass  # menu render loop will restart it
            elif self._active_lvl_music:
                self._active_lvl_music.play(loops=-1)

    def _open_settings(self):
        self._prev_state = self.state if self.state != self.SETTINGS else self._prev_state
        self.state = self.SETTINGS

    def _close_settings(self):
        self.state = self._prev_state

    def _load_level(self, idx):
        ld = dict(LEVELS[idx])   # shallow copy so we can extend world_w/exit_x
        self.ld = ld
        self.ground_y = ld["ground_y"]
        self.cam_x = 0.0
        self.player = Player(ld["spawn_x"], ld["ground_y"])
        self.platforms = [pygame.Rect(p[0],p[1],p[2],p[3]) for p in ld["platforms"]]
        self.pstyles   = [p[4] for p in ld["platforms"]]
        self.hazards   = [pygame.Rect(h[0],h[1],h[2],h[3]) for h in ld["hazards"]]
        self.htypes    = [h[4] for h in ld["hazards"]]
        self.feeders   = [FeedingStation(f[0],f[1],f[2]) for f in ld["feeders"]]
        self._seg_count = 0   # generated-segment counter (drives easy's quicksand cadence)

        # Ensure at least 20 feeder slots, generating extras if needed
        _TARGET_N = 20
        _STEP = 900
        if len(self.feeders) < _TARGET_N:
            _extra = _TARGET_N - len(self.feeders)
            _last_x = max((f.x for f in self.feeders), default=200.0)
            _hz_chance = self.difficulty["hz_density"]
            for _i in range(_extra):
                _x = _last_x + _STEP * (_i + 1)
                _y = 610.0 if _i % 2 == 0 else 570.0
                self.platforms.append(pygame.Rect(int(_x) - 130, int(_y), 260, 18))
                self.pstyles.append(["dirt", "rock", "log"][_i % 3])
                self.feeders.append(FeedingStation(_x, _y, "?"))
                self._seg_count += 1
                if self.difficulty["key"] == "easy" and self._seg_count % 4 == 2:
                    self._add_hazard(_x + 450, "quicksand")   # ~every 20s on easy
                elif random.random() < _hz_chance:
                    self._add_hazard(_x + 450, self._hazard_type())
            _new_ww = max(ld["world_w"], int(_last_x + _STEP * _extra) + 700)
            ld["world_w"] = _new_ww
            ld["exit_x"] = _new_ww - 400


        # Sort feeders by x → canonical feeding order
        self.feeder_order = sorted(self.feeders, key=lambda f: f.x)
        self.current_target_idx = 0
        self.legend_offset_f = 0.0

        # Greedy gap-3 queue: no same animal at positions i, i+1, or i+2
        import random as _rnd
        _all = list(ANIMAL_INFO.keys())

        def _pick(queue, pool):
            forbidden = set()
            if len(queue) >= 1: forbidden.add(queue[-1])
            if len(queue) >= 2: forbidden.add(queue[-2])
            opts = [a for a in pool if a not in forbidden]
            return _rnd.choice(opts if opts else pool)

        if idx == 0:
            # Level 1: all 17 animals appear at least once, fill remaining with gap-3 repeats
            _base = list(_all)
            _rnd.shuffle(_base)
            for _ in range(_TARGET_N - len(_base)):
                _base.append(_pick(_base, _all))
            _queue = _base
        else:
            _queue = []
            for _ in range(_TARGET_N):
                _queue.append(_pick(_queue, _all))

        for i, f in enumerate(self.feeder_order):
            f.animal_id = _queue[i % len(_queue)]

        # Consolidated platform-fitting pass:
        # 1. Find each feeder's platform using original feeder positions (in self.platforms)
        # 2. Expand to min-width if needed
        # 3. For double-animals, add a run-up platform to the LEFT (no gap)
        # 4. Place feeder at the right edge of its (original) platform
        _n_orig = len(self.platforms)  # only search original platforms, ignore newly appended ones
        _MIN_PLAT_W = 260
        _SHORT_PLAT_W = 160   # smaller animals get narrower platforms
        _SHORT_ANIMALS = frozenset({"tortoise", "flamingo", "rabbit", "hedgehog",
                                    "rooster", "parrot", "boar", "goat"})
        _DOUBLE_ANIMALS = {"bear", "gorilla", "ostrich"}

        for feeder in self.feeders:
            ox = feeder.x  # original x before any repositioning
            best_i = -1; best_dist = 999999
            for i in range(_n_orig):
                plat = self.platforms[i]
                if abs(plat.top - feeder.y) < 5:
                    d = abs(plat.centerx - ox)
                    if d < best_dist and d < plat.width + 50:
                        best_dist = d
                        best_i = i
            if best_i < 0:
                continue  # ground-level feeder — leave as-is

            # Expand platform to minimum width (smaller for small animals)
            plat = self.platforms[best_i]
            _min_w = _SHORT_PLAT_W if feeder.animal_id in _SHORT_ANIMALS else _MIN_PLAT_W
            if plat.width < _min_w:
                cx = plat.centerx
                self.platforms[best_i] = pygame.Rect(cx - _min_w // 2, plat.top, _min_w, plat.height)
                plat = self.platforms[best_i]

            # For double-animals: add a run-up platform immediately to the LEFT
            if feeder.animal_id in _DOUBLE_ANIMALS:
                runup = pygame.Rect(plat.left - plat.width, plat.top, plat.width, plat.height)
                self.platforms.append(runup)
                self.pstyles.append(self.pstyles[best_i])

            # Place feeder so animal right edge aligns with platform right edge
            half_w = _ANIMAL_HALF_W.get(feeder.animal_id, 60)
            feeder.x = float(plat.right - half_w)

        # Decorative fake platforms for level 1 — added after the feeder-matching loop
        # so they are never matched to any feeder. Their y-values are intentionally
        # 8+ px away from all feeder y-values to avoid accidental matching in future passes.
        if idx == 0:
            for _fpx, _fpy, _fpw, _fph, _fps in [
                (2750,  580, 200, 18, "log"),
                (4500,  578, 180, 18, "rock"),
                (6420,  535, 180, 18, "dirt"),
                (7430,  605, 180, 18, "log"),
                (9000,  522, 200, 18, "rock"),
                (10000, 590, 180, 18, "dirt"),
                (11000, 535, 180, 18, "log"),
                (12000, 578, 180, 18, "rock"),
                (13620, 608, 180, 18, "dirt"),
                (14650, 535, 200, 18, "log"),
            ]:
                self.platforms.append(pygame.Rect(_fpx, _fpy, _fpw, _fph))
                self.pstyles.append(_fps)

        self._place_ground_hazards()
        if self.difficulty["key"] == "easy":
            # Easy promise: a quicksand roughly every 20 seconds of running
            self._ensure_quicksand_interval(int(self.difficulty["speed"] * 60 * 20))

        self.coins     = [Coin(c[0], c[1]) for c in ld["coins"]]
        self._next_shine_tick = self.tick + random.randint(180, 420)
        self.fed_here  = 0
        self.consecutive_feeds = 0
        self.max_streak = 0
        self.bonus_messages = []      # [(text, frames_left, color), ...]
        self.popups = []              # world-space floats: [x, y, text, frames, color]
        self.level_timer = 99 * 60    # 99 seconds at 60 fps
        self.rocket_coins = []        # list of [x, y, collected]
        self._rc_spawn_times = [75 * 60, 50 * 60, 25 * 60]  # level_timer values at which to spawn
        self._rc_spawned = [False, False, False]
        self._boost_t = 0.0       # 0 = normal, 1 = full boost (drives smooth transition)
        self._boost_prev = False  # boost state last frame
        self.fast_food_timer = 0
        self._ff_t = 0.0          # smooth pink fade 0→1
        self.burger_coins = []    # [x, y, collected]
        self._bc_spawn_times = [25 * 60, random.randint(45, 65) * 60]
        self._bc_spawned = [False, False]
        self.time_coins = []      # [x, y, collected]
        self._tc_spawn_time = random.randint(12, 40) * 60
        self._tc_spawned = False
        self._time_up_exit_set = False
        self.lives = 3            # hearts refill at the start of every level
        self.shake = 0
        self._wade_type = None    # hazard the player is currently standing in
        if getattr(self, '_danger_on', False) and self.sounds.get("danger"):
            self.sounds["danger"].stop()
        self._danger_on = False
        self.level_speed = self.difficulty["speed"]
        self.last_safe_x = float(ld["spawn_x"])
        self.last_safe_y = float(ld["ground_y"])
        self.exit_sign_x = ld["exit_x"] - 60
        # Note: callers set state (INTRO) and start music — _load_level only builds
        # the stage so it can also be used to preview level 0 behind the menu.

    def _hazard_type(self):
        # Deserts are mostly quicksand (oasis rivers do happen); elsewhere mostly rivers.
        # Lava pools are a rarer, harsher hazard sprinkled into either theme, taking
        # a fixed slice out of what would otherwise be water/quicksand.
        if random.random() < 0.15:
            return "lava"
        q = 0.7 if self.ld["theme"] == "desert" else 0.35
        return "quicksand" if random.random() < q else "river"

    def _add_hazard(self, cx, htype):
        """Add a hazard centred on world-x ``cx`` (wider on harder difficulties)."""
        wide = self.difficulty.get("hz_wide", 0)
        if htype == "quicksand":
            w = 285 + wide
            self.hazards.append(pygame.Rect(int(cx) - w // 2, self.ground_y - 8, w, 32))
        elif htype == "lava":
            w = 260 + wide
            self.hazards.append(pygame.Rect(int(cx) - w // 2, self.ground_y - 8, w, 30))
        else:
            w = 255 + wide
            self.hazards.append(pygame.Rect(int(cx) - w // 2, self.ground_y - 10, w, 34))
        self.htypes.append(htype)

    def _place_ground_hazards(self):
        """Scatter jumpable hazards on open ground, keeping clear margins around
        the spawn area, platform run-ups/landings and every feeder."""
        MIN_OPEN = 300
        zones = [[0.0, 750.0]]
        for plat in self.platforms:
            zones.append([plat.left - 200.0, plat.right + 320.0])
        for f in self.feeders:
            zones.append([f.x - 400.0, f.x + 380.0])
        zones.sort()
        merged = []
        for z in zones:
            if merged and z[0] <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], z[1])
            else:
                merged.append(z)
        htype = self._hazard_type()
        limit = self.ld["world_w"] - 600
        for i, z in enumerate(merged):
            a = z[1]
            b = merged[i + 1][0] if i + 1 < len(merged) else limit
            b = min(b, limit)
            if b - a < MIN_OPEN:
                continue
            x = a + 60
            while x + 345 <= b:
                if random.random() < self.difficulty["hz_density"]:
                    self._add_hazard(x + 145, htype)
                x += random.uniform(900, 1400)

    def _ensure_quicksand_interval(self, spacing):
        """Guarantee a quicksand pool roughly every `spacing` px of the
        pre-built world, at spots clear of platforms/feeders."""
        w = 285 + self.difficulty.get("hz_wide", 0)
        zones = [(0.0, 900.0)]
        # Only feeder-hosting platforms need run-up/landing clearance —
        # decorative platforms can float above a pool (it just slows anyway).
        for plat in self.platforms:
            hosts = any(abs(f.y - plat.top) < 8 and
                        plat.left - 60 <= f.x <= plat.right + 60
                        for f in self.feeders)
            if hosts:
                # tight margins: landing in a pool only slows, never hurts
                zones.append((plat.left - 130.0, plat.right + 150.0))
        for f in self.feeders:
            zones.append((f.x - 200.0, f.x + 200.0))

        def clear(cx):
            a, b = cx - w / 2 - 10, cx + w / 2 + 10
            return all(b <= z0 or a >= z1 for z0, z1 in zones)

        qs_xs = [hr.centerx for hr, ht in zip(self.hazards, self.htypes)
                 if ht == "quicksand"]
        limit = self.ld["world_w"] - 800
        x = spacing * 0.7
        while x < limit:
            if not any(abs(q - x) < spacing * 0.5 for q in qs_xs):
                for dx in range(0, 1300, 60):
                    placed = False
                    for cand in (x + dx, x - dx):
                        if 900 < cand < limit and clear(cand):
                            self._add_hazard(cand, "quicksand")
                            qs_xs.append(cand)
                            placed = True
                            break
                    if placed:
                        break
            x += spacing

    def _extend_level(self, n=5):
        import random as _rnd
        _STEP = 900
        _last_x = max((f.x for f in self.feeders), default=200.0)
        _all = list(ANIMAL_INFO.keys())
        _tail = [f.animal_id for f in self.feeder_order[-2:]]
        _hz_chance = self.difficulty["hz_density"]
        new_feeders = []
        for i in range(n):
            _x = _last_x + _STEP * (i + 1)
            _y = 610.0 if i % 2 == 0 else 570.0
            self.platforms.append(pygame.Rect(int(_x) - 130, int(_y), 260, 18))
            self.pstyles.append(["dirt", "rock", "log"][i % 3])
            # Jumpable hazard midway to the next platform (ground route only)
            self._seg_count += 1
            if self.difficulty["key"] == "easy" and self._seg_count % 4 == 2:
                self._add_hazard(_x + 450, "quicksand")   # ~every 20s on easy
            elif _rnd.random() < _hz_chance:
                self._add_hazard(_x + 450, self._hazard_type())
            forbidden = set(_tail[-2:])
            opts = [a for a in _all if a not in forbidden]
            animal = _rnd.choice(opts if opts else _all)
            _tail.append(animal)
            f = FeedingStation(_x, _y, animal)
            self.feeders.append(f)
            new_feeders.append(f)
        self.feeder_order.extend(sorted(new_feeders, key=lambda f: f.x))
        _new_ww = max(self.ld["world_w"], int(_last_x + _STEP * n) + 700)
        self.ld["world_w"] = _new_ww

    def _start_game(self, difficulty_key):
        """Begin a fresh single-stage game at the chosen difficulty."""
        self._present_loading()   # instant feedback while the stage builds
        self.difficulty = DIFF_BY_KEY[difficulty_key]
        self.level_idx = self.difficulty["level_idx"]
        self.score = 0
        self.fed_total = 0
        self._used_animals = set()
        self.menu_music.stop()
        self._menu_music_playing = False
        self._load_level(self.level_idx)
        self._play_level_music(self.level_idx)
        self.state = self.INTRO
        self._intro_timer = 180   # 3 seconds at 60 fps

    def _to_menu(self):
        self._stop_level_music()
        self._menu_enter_tick = self.tick   # restarts the button fly-in delay
        self.state = self.MENU

    def _handle_tap(self):
        p = self.player
        if self.state != self.PLAYING:
            return
        if getattr(self, '_time_up_exit_set', False):
            return  # no input after time expires — player auto-walks to exit
        if p.state == p.DEAD or p.state == p.FEEDING:
            return
        now = pygame.time.get_ticks()
        if (p.state == p.JUMPING and not p._super_jumped and not p._hop_from_hazard
                and (now - self._last_space_ms) < 300):
            p.vel_y = SUPER_JUMP_VEL
            p._super_jumped = True
            self._play_sfx("jump")
        elif p.on_ground:
            p._super_jumped = False
            self._last_space_ms = now
            p.jump()
            self._play_sfx("jump")

    def _pick_coin_spawn_x(self, base_x):
        """Nudge a power-up coin's spawn x away from any other uncollected
        coin so rocket/burger/time coins never land stacked on each other."""
        existing = [c[0] for c in
                    self.rocket_coins + self.burger_coins + self.time_coins
                    if not c[2]]
        x = base_x
        while any(abs(x - ex) < 90 for ex in existing):
            x += 90
        return x

    def _update_playing(self):
        p = self.player
        ld = self.ld
        # Player update
        p._level_speed = self.level_speed
        p.update(self.platforms, self.pstyles, self.ground_y, self.feeders)

        # Feeding completion
        if p.state == p.FEEDING and p.current_feeder:
            _ff_speed = 4 if self.fast_food_timer > 0 else 1
            done = p.current_feeder.tick_feed(speed=_ff_speed)
            if done:
                self._play_sfx("eat")
                p._duck_timer = 6  # ~100 ms duck pose
                self.fed_here += 1
                self.fed_total += 1
                self.score += 500
                _fdr = p.current_feeder
                self.popups.append([_fdr.x, _fdr.y - 130, "+500", 55, (120, 255, 140)])
                self.consecutive_feeds += 1
                if self.consecutive_feeds > self.max_streak:
                    self.max_streak = self.consecutive_feeds
                if self.consecutive_feeds == 10:
                    self.score += 2000
                    self.bonus_messages.append(["10 ברצף! +2000", 180, (255, 220, 50)])
                elif self.consecutive_feeds == 3:
                    self.score += 500
                    self.bonus_messages.append(["3 ברצף! +500", 150, (100, 255, 120)])
                p.finish_feed()

        # Bowl touch: player collides with a pending feeder's bowl → start feeding
        if p.state not in (p.DEAD, p.FEEDING):
            pr = p.rect()
            for f in self.feeders:
                if f.state == FeedingStation.PENDING and p.on_ground and abs(f.x - p.x) < 200 and pr.colliderect(f.bowl_rect()):
                    p.start_feed(f)
                    break

        # Missed feeder: player walked past current target without feeding it
        _fo = self.feeder_order
        if self.current_target_idx < len(_fo):
            _tf = _fo[self.current_target_idx]
            if _tf.state == FeedingStation.PENDING and p.x > _tf.x + 600:
                _tf.state = FeedingStation.MISSED
                self.consecutive_feeds = 0
        # Advance past resolved feeders (FED or MISSED)
        while (self.current_target_idx < len(_fo) and
               _fo[self.current_target_idx].state in (FeedingStation.FED, FeedingStation.MISSED)):
            self.current_target_idx += 1

        # Respawn (defensive — the player can no longer die, so this is unused)
        if p._needs_respawn:
            p.respawn(self.last_safe_x, self.ground_y)
            self.cam_x = max(0.0, self.last_safe_x - SCREEN_W * 0.28)

        # Hazard wading — rivers and quicksand trap the player: heavy slowdown,
        # alarm + warning text, and only a tiny struggle-hop until they wade
        # out. The slow persists through the hop so hopping doesn't escape
        # faster; a real jump that clears the hazard is unaffected.
        slow_type = None
        if p.on_ground or p._hop_from_hazard:
            pr = p.rect()
            for hr, ht in zip(self.hazards, self.htypes):
                if pr.colliderect(hr):
                    slow_type = ht
                    break
        p.hazard_slow = {None: 1.0, "river": 0.4, "quicksand": 0.25, "lava": 0.2}[slow_type]
        self._wade_type = slow_type
        danger_snd = self.sounds.get("danger")
        if slow_type and not self.sfx_muted and danger_snd:
            if not self._danger_on:
                danger_snd.play(loops=-1)
                self._danger_on = True
        elif self._danger_on:
            if danger_snd:
                danger_snd.stop()
            self._danger_on = False

        # Track last safe position
        if p.on_ground and p.state != p.DEAD:
            self.last_safe_x = p.x
            self.last_safe_y = p.y

        # Camera smooth follow — freeze during feeding so player doesn't slide back
        if p.state != p.FEEDING:
            target = p.x - SCREEN_W * 0.28
            target = max(0.0, min(target, ld["world_w"] - SCREEN_W))
            self.cam_x += (target - self.cam_x) * 0.10

        # Update feeder particles (only nearby ones)
        for f in self.feeders:
            if abs(f.x - p.x) < 600:
                f.update_particles()

        # Coin shine — one coin at a time, every 3-7 seconds
        if self.tick >= self._next_shine_tick:
            for c in self.coins:
                c.shining = False
            available = [c for c in self.coins if not c.collected]
            if available:
                chosen = random.choice(available)
                chosen.shining = True
                chosen.shine_end_tick = self.tick + 45
            self._next_shine_tick = self.tick + random.randint(180, 420)
        else:
            for c in self.coins:
                if c.shining and self.tick >= c.shine_end_tick:
                    c.shining = False

        # Coin collection
        pr = p.rect()
        for coin in self.coins:
            if not coin.collected and pr.colliderect(coin.rect()):
                coin.collected = True
                self.score += 100
                self.popups.append([coin.x, coin.y - 24, "+100", 40, (255, 230, 100)])
                self._play_sfx("coin")

        # Countdown timer
        self.level_timer -= 1
        if self.level_timer <= 0:
            self.level_timer = 0
            # First frame time-up: remove pending feeders ahead, place exit sign just off screen
            if not self._time_up_exit_set:
                self._time_up_exit_set = True
                # Remove all pending feeders the player hasn't reached yet
                for f in self.feeders:
                    if f.state == FeedingStation.PENDING and f.x > p.x:
                        f.state = FeedingStation.MISSED
                # Obstacles ahead stay put — hazards only ever slow the player,
                # never block or hurt them, so the no-input auto-walk is safe.
                # (A blinking "הזמן עבר" banner renders in the sky for the rest
                # of the auto-walk — see _render_hud.)
                # Exit sign just off the right edge of the screen
                self.exit_sign_x = p.x + 768   # 4 seconds of running ahead
                ld["exit_x"] = self.exit_sign_x + 60

        # Stage over — timer expired and the player reached the exit sign
        if self.level_timer == 0 and self._time_up_exit_set and p.x >= ld["exit_x"]:
            if self._danger_on and self.sounds.get("danger"):
                self.sounds["danger"].stop()
            self._danger_on = False
            self._stop_level_music()
            self._result_score = self.score
            self._result_diff = self.difficulty["key"]
            self._go_to_results()

        # Fast food countdown + transition
        if self.fast_food_timer > 0:
            self.fast_food_timer -= 1
        ff_now = self.fast_food_timer > 0
        self._ff_t = min(1.0, self._ff_t + 0.07) if ff_now else max(0.0, self._ff_t - 0.055)

        # Speed boost countdown + transition (no white flash — the smooth
        # dark-sky fade is transition enough, especially in fullscreen)
        if p.speed_boost_timer > 0:
            p.speed_boost_timer -= 1
        boost_now = p.speed_boost_timer > 0
        self._boost_prev = boost_now
        self._boost_t = min(1.0, self._boost_t + 0.07) if boost_now else max(0.0, self._boost_t - 0.055)

        # Rocket coins: spawn 3 coins at 90s, 60s, 30s remaining
        for _i, _spawn_t in enumerate(self._rc_spawn_times):
            if not self._rc_spawned[_i] and self.level_timer <= _spawn_t and p.speed_boost_timer == 0:
                self.rocket_coins.append([self._pick_coin_spawn_x(p.x + 320), self.ground_y - 180, False])
                self._rc_spawned[_i] = True
        for _rc in self.rocket_coins:
            if not _rc[2]:
                _rr = pygame.Rect(int(_rc[0]) - 30, int(_rc[1]) - 30, 60, 60)
                if p.rect().colliderect(_rr):
                    _rc[2] = True
                    p.speed_boost_timer = 10 * 60
                    self.popups.append([_rc[0], _rc[1] - 36, "מהירות x2!", 60, (255, 180, 60)])
                    self.bonus_messages.append(["מצב טיל! רצים מהר x2", 200, (255, 190, 70)])
                    self._play_sfx("coin")

        # Burger coins: spawn 2 coins (Fast Food Mode)
        for _i, _spawn_t in enumerate(self._bc_spawn_times):
            if not self._bc_spawned[_i] and self.level_timer <= _spawn_t and self.fast_food_timer == 0:
                self.burger_coins.append([self._pick_coin_spawn_x(p.x + 320), self.ground_y - 180, False])
                self._bc_spawned[_i] = True
        for _bc in self.burger_coins:
            if not _bc[2]:
                if p.rect().colliderect(pygame.Rect(int(_bc[0]) - 30, int(_bc[1]) - 30, 60, 60)):
                    _bc[2] = True
                    self.fast_food_timer = 25 * 60
                    self.popups.append([_bc[0], _bc[1] - 36, "מזון מהיר!", 60, (255, 120, 210)])
                    self.bonus_messages.append(["מזון מהיר! מאכילים מהר x4", 200, (255, 140, 220)])
                    self._play_sfx("coin")

        # Time coin: spawn once, adds 25s
        if not self._tc_spawned and self.level_timer <= self._tc_spawn_time:
            self.time_coins.append([self._pick_coin_spawn_x(p.x + 320), self.ground_y - 180, False])
            self._tc_spawned = True
        for _tc in self.time_coins:
            if not _tc[2]:
                if p.rect().colliderect(pygame.Rect(int(_tc[0]) - 30, int(_tc[1]) - 30, 60, 60)):
                    _tc[2] = True
                    self.level_timer += 25 * 60
                    self.popups.append([_tc[0], _tc[1] - 36, "+25s", 60, (140, 255, 160)])
                    self.bonus_messages.append(["בונוס זמן! +25 שניות", 200, (150, 255, 170)])
                    self._play_sfx("coin")

        # Extend level ahead of player so feeders never run out
        if self.feeder_order and p.x + 2500 > self.feeder_order[-1].x:
            self._extend_level(5)

    def _render_world(self):
        surf = self.screen
        # Death screen shake: jitter the camera for this frame only
        _cam_restore = None
        if getattr(self, 'shake', 0) > 0:
            self.shake -= 1
            _cam_restore = self.cam_x
            self.cam_x += random.uniform(-1.0, 1.0) * self.shake * 0.7
        bg_fn = BG_FNS[self.ld["theme"]]
        _parallax = int(self.cam_x * 0.3)
        # Normal background — always drawn first
        if self.level_idx == 0:
            _draw_bg_level1(surf, _parallax, self.ground_y)
            _draw_clouds_l1(surf, int(self.cam_x * 0.12))
        elif self.level_idx == 1:
            _draw_bg_level2(surf, _parallax, self.ground_y)
        elif self.ld["theme"] == "desert":
            _draw_bg_desert_img(surf, _parallax, self.ground_y)
        else:
            bg_fn(surf, _parallax % SCREEN_W, self.tick)
        # Smooth boost transition: fade dark sky + stars in/out
        if self._boost_t > 0:
            _bd = _get_boost_dark()
            _bd.set_alpha(int(230 * self._boost_t))
            surf.blit(_bd, (0, 0))
            if self._boost_t > 0.4:
                _draw_boost_stars(surf, self.tick)
        # Fast food pink overlay
        if self._ff_t > 0:
            _fp = _get_fast_food_pink()
            _fp.set_alpha(int(150 * self._ff_t))
            surf.blit(_fp, (0, 0))
        if self.level_idx == 0:
            _draw_ground_image(surf, int(self.cam_x), self.ground_y)
            # Quicksand is part of the road on level 1 — draw it into the ground
            for hr, ht in zip(self.hazards, self.htypes):
                if ht == "quicksand":
                    _sx = hr.x - int(self.cam_x)
                    if _sx + hr.w > -40 and _sx < SCREEN_W + 40:
                        _draw_quicksand_ground(surf, _sx, hr.w, self.ground_y)
        elif self.level_idx == 1:
            _draw_ground_l2(surf, int(self.cam_x), self.ground_y)
        else:
            draw_ground_strip(surf, self.cam_x, self.ground_y, self.ld["world_w"], self.ld["theme"])
        surf.blit(_get_dim_surf(), (0, 0))
        if self.level_idx == 1 and self._boost_t < 0.9:
            _draw_treetops(surf, int(self.cam_x * 0.45))
        for i,p in enumerate(self.platforms):
            draw_platform(surf, p, self.pstyles[i], self.cam_x)
        for coin in self.coins:
            if not coin.collected:
                coin.draw(surf, self.cam_x, self.tick)
        # Rocket coins
        _get_coin_imgs()
        for _rc in self.rocket_coins:
            if not _rc[2]:
                _rx = int(_rc[0] - self.cam_x)
                _bob = int(math.sin(self.tick * 0.09 + _rc[0] * 0.01) * 3)
                _ry = int(_rc[1]) + _bob
                if _ROCKET_COIN_IMG:
                    surf.blit(_ROCKET_COIN_IMG, (_rx - 30, _ry - 30))
                else:
                    pygame.draw.circle(surf, (200, 140, 0), (_rx, _ry), 30)
                    pygame.draw.circle(surf, (255, 200, 0), (_rx, _ry), 28, 3)
        for _bc in self.burger_coins:
            if not _bc[2]:
                _bx = int(_bc[0] - self.cam_x)
                _bob = int(math.sin(self.tick * 0.09 + _bc[0] * 0.01) * 3)
                _by = int(_bc[1]) + _bob
                if _BURGER_COIN_IMG:
                    surf.blit(_BURGER_COIN_IMG, (_bx - 30, _by - 30))
                else:
                    pygame.draw.circle(surf, (255, 150, 50), (_bx, _by), 30)
        for _tc in self.time_coins:
            if not _tc[2]:
                _tx = int(_tc[0] - self.cam_x)
                _bob = int(math.sin(self.tick * 0.09 + _tc[0] * 0.01) * 3)
                _ty = int(_tc[1]) + _bob
                if _TIME_COIN_IMG:
                    surf.blit(_TIME_COIN_IMG, (_tx - 30, _ty - 30))
                else:
                    pygame.draw.circle(surf, (100, 200, 100), (_tx, _ty), 30)
        for f in self.feeders:
            sx = f.x - self.cam_x
            if -200 < sx < SCREEN_W + 200:
                f.draw(surf, self.cam_x, self.tick)
        # Bowls below player when on a different platform
        _py = int(self.player.y)
        for f in self.feeders:
            if abs(int(f.y) - _py) >= 10:
                f.draw_bowl(surf, self.cam_x)
        # Player sits 4px lower when standing at ground level (feet in the grass)
        _gdy = 4 if self.player.y >= self.ground_y - 0.5 else 0
        self.player.draw(surf, self.cam_x, _gdy)
        # Grass strip over the player/animals — but hazards go on top of it
        if self.level_idx not in (0, 1) and self.ld["theme"] != "desert":
            draw_grass_top_layer(surf, self.cam_x, self.ground_y)
        # Hazards — above player and grass, so rivers/quicksand always read
        # clearly (the keeper visually wades *in* the water). On level 1 the
        # quicksand is drawn into the ground instead, so skip it here.
        for i, h in enumerate(self.hazards):
            if self.level_idx == 0 and self.htypes[i] == "quicksand":
                continue
            draw_hazard(surf, h, self.htypes[i], self.cam_x, self.tick)
        # Bowls above player only when on the same platform
        for f in self.feeders:
            if abs(int(f.y) - _py) < 10:
                f.draw_bowl(surf, self.cam_x)
        # Floating score popups — drift up and fade out
        self.popups = [[x, y - 0.9, t, fr - 1, c] for x, y, t, fr, c in self.popups if fr > 1]
        for x, y, text, frames, col in self.popups:
            sx = int(x - self.cam_x)
            if -60 < sx < SCREEN_W + 60:
                fade = min(1.0, frames / 20.0)
                fc = (int(col[0] * fade), int(col[1] * fade), int(col[2] * fade))
                _pixel_text(surf, text, sx, int(y), 15, fc, center=True)
        # Exit sign — drawn last so it's always on top
        if not hasattr(self, '_exit_sign_img'):
            try:
                raw = pygame.image.load('animals/ui/exit_sign.png').convert_alpha()
                cropped = raw.subsurface((248, 40, 1110, 942))
                dh = 130
                dw = max(1, int(1110 * dh / 942))
                self._exit_sign_img = pygame.transform.smoothscale(cropped, (dw, dh))
            except Exception:
                self._exit_sign_img = None
        ex = int(self.exit_sign_x - self.cam_x)
        if self._exit_sign_img and self._time_up_exit_set:
            img = self._exit_sign_img
            iw, ih = img.get_size()
            if -iw < ex < SCREEN_W + iw:
                surf.blit(img, (ex - iw // 2, self.ground_y - ih + 10))
        elif self._time_up_exit_set:
            if -20 < ex < SCREEN_W:
                pygame.draw.rect(surf,(60,180,60),(ex-20,self.ground_y-80,40,60),border_radius=4)
                pygame.draw.rect(surf,(240,240,240),(ex-18,self.ground_y-78,36,56),border_radius=3)
                _pixel_text(surf,"EXIT",ex,self.ground_y-68,13,(40,120,40),center=True)
                _pixel_text(surf,">>>",ex,self.ground_y-52,13,(40,120,40),center=True)
        if _cam_restore is not None:
            self.cam_x = _cam_restore

    def _draw_mode_badge(self, surf, cx, cy, icon, timer, total, accent):
        """Radial power-up timer centred on (cx, cy): the coin icon inside a
        ring that sweeps away clockwise as the mode runs out, seconds below."""
        r = 25
        secs = timer // 60 + 1
        frac = max(0.0, min(1.0, timer / total))
        low = secs <= 3
        # flash the whole thing in the final seconds
        if low and (self.tick // 6) % 2 == 0:
            accent = (255, 255, 255)

        # dark disc backing so the icon pops over the busy world
        pygame.draw.circle(surf, (16, 14, 24), (cx, cy), r + 3)
        pygame.draw.circle(surf, (16, 14, 24, 0), (cx, cy), r + 3)

        # icon
        if icon:
            d = 2 * r - 8
            ic = pygame.transform.smoothscale(icon, (d, d))
            surf.blit(ic, (cx - d // 2, cy - d // 2))
        else:
            pygame.draw.circle(surf, accent, (cx, cy), r - 4)

        # dim full ring + bright remaining arc (top, clockwise)
        pygame.draw.circle(surf, (46, 42, 58), (cx, cy), r, 5)
        steps = max(2, int(72 * frac))
        pts = [(cx + r * math.cos(-math.pi / 2 + 2 * math.pi * frac * (i / steps)),
                cy + r * math.sin(-math.pi / 2 + 2 * math.pi * frac * (i / steps)))
               for i in range(steps + 1)]
        if len(pts) >= 2:
            pygame.draw.lines(surf, accent, False, pts, 5)
        # bright cap dot at the leading edge of the arc
        pygame.draw.circle(surf, (255, 255, 255), (int(pts[0][0]), int(pts[0][1])), 3)

        # seconds readout below
        _pixel_text(surf, f"{secs}", cx, cy + r + 5, 15, accent, center=True)

    def _render_hud(self):
        surf = self.screen
        # semi-transparent HUD panel
        surf.blit(self._hud_panel, (0,0))
        pygame.draw.line(surf,(80,70,100),(0,182),(SCREEN_W,182),2)
        _pixel_text(surf, f"v{VERSION}", SCREEN_W - 4, 175, 10, (80,80,110), right=True)

        # Score
        _pixel_text(surf,"ניקוד",SCREEN_W-8,6,14,C['white'],right=True)
        _pixel_text(surf,f"{self.score:05d}",SCREEN_W-8,22,18,C['score_txt'],right=True)

        # Level name centred
        _pixel_text(surf,self.ld["name"],SCREEN_W//2,6,14,(200,200,255),center=True)

        # Bonus streak messages (tick down each render frame).
        # Start below the hazard-warning line so the two never overlap.
        self.bonus_messages = [[t, f-1, c] for t, f, c in self.bonus_messages if f > 1]
        _msg_y = 244 if getattr(self, '_wade_type', None) else 208
        for i, (text, frames, col) in enumerate(self.bonus_messages):
            alpha = min(255, frames * 4)
            scale_up = 1.0 + 0.3 * min(1.0, frames / 30.0)
            size = int(22 * scale_up)
            _pixel_text(surf, text, SCREEN_W // 2, _msg_y + i * 30, size, col, center=True)

        # Active special-mode indicators — radial ring around the power-up coin,
        # sweeping away as time runs out. Sit at top-left of the play area.
        p = self.player
        _get_coin_imgs()
        _badges = []
        if p.speed_boost_timer > 0:
            _badges.append((_ROCKET_COIN_IMG, p.speed_boost_timer, 10 * 60, (255, 150, 30)))
        if self.fast_food_timer > 0:
            _badges.append((_BURGER_COIN_IMG, self.fast_food_timer, 25 * 60, (255, 70, 190)))
        # Bottom-left corner — clear of the centered messages, tap button and gear
        _bx = 40
        for _icon, _t, _total, _accent in _badges:
            self._draw_mode_badge(surf, _bx, SCREEN_H - 96, _icon, _t, _total, _accent)
            _bx += 68

        # Countdown timer — plain seconds
        _secs = self.level_timer // 60
        _tcol = (255, 80, 80) if _secs <= 10 else (255, 220, 60) if _secs <= 30 else C['white']
        _pixel_text(surf, f"{_secs}", SCREEN_W//2, 27, 26, _tcol, center=True)

        # Fed count + streak
        streak = self.consecutive_feeds
        streak_col = (255, 220, 50) if streak >= 3 else C['white']
        _pixel_text(surf, f"האכלת: {self.fed_here}   רצף: {streak}", SCREEN_W // 2, 52, 13,
                    streak_col, center=True)

        # Hazard warning — flashes while the player is stuck in water/quicksand/lava
        if getattr(self, '_wade_type', None) and self.state == self.PLAYING:
            txt = {"quicksand": "חול טובעני!!!", "lava": "הרצפה היא לבה!!!"}.get(
                self._wade_type, "נהר!!!")
            col = (255, 60, 40) if (self.tick // 8) % 2 == 0 else (255, 210, 40)
            size = 24 + int(3 * math.sin(self.tick * 0.3))
            _pixel_text(surf, txt, SCREEN_W // 2, 208, size, col, center=True)

        # Time's up — blinking banner high in the sky during the no-input
        # auto-walk to the exit sign.
        if getattr(self, '_time_up_exit_set', False) and self.state == self.PLAYING:
            if (self.tick // 20) % 2 == 0:
                _pixel_text(surf, "הזמן עבר", SCREEN_W // 2, 260, 34,
                            (255, 210, 40), center=True)

        # Animal legend — sliding window of 5 cells
        global _ANIMAL_FRAME_OVERRIDE
        _ANIMAL_FRAME_OVERRIDE = 0
        _fo   = self.feeder_order
        _n_fo = len(_fo)
        _cti  = self.current_target_idx
        _target_off = float(max(0, _cti - 1))
        self.legend_offset_f += (_target_off - self.legend_offset_f) * 0.15
        _int_off  = int(self.legend_offset_f)
        _slide_px = int((self.legend_offset_f - _int_off) * 80)
        CELL_H = 80
        CELL_W = 80
        N_CELLS = 5
        start_x = (SCREEN_W - N_CELLS * CELL_W) // 2
        y0 = 88
        _LM = {
            "flamingo": 240, "penguins": _PENGUIN_BASE_H,
            "lion": 117, "parrot": 190,
            "elephant": 156, "horse": 156,
            "kangaroo": 150, "rabbit": 179,
            "bear": 144, "tortoise": 179,
            "zebra": 124, "ostrich": 156, "boar": 180, "panda": 144, "goat": 138,
            "babboon": 150, "cow": 150, "deer": 155, "eagle": 95, "fox": 104, "hamster": 112,
            "panther": 135, "owl": 84, "koala": 128,
        }
        legend_area = pygame.Rect(start_x, y0, N_CELLS * CELL_W, CELL_H)
        old_clip = surf.get_clip()
        surf.set_clip(legend_area)
        for col_i in range(N_CELLS + 1):   # +1 so sliding-in cell is visible
            fi = _int_off + col_i
            if fi >= _n_fo:
                break
            f = _fo[fi]
            x_left = start_x + col_i * CELL_W - _slide_px
            cx2 = x_left + CELL_W // 2
            cell_r = pygame.Rect(x_left + 1, y0, CELL_W - 2, CELL_H)
            if f.state == FeedingStation.FED:
                bcol, bord = (30, 60, 30), C['fed_grn']
            elif f.state == FeedingStation.MISSED:
                bcol, bord = (80, 20, 20), (220, 50, 50)
            elif fi == _cti:
                pulse = abs(math.sin(self.tick * 0.08))
                rv = int(180 + 75 * pulse); gv = int(140 + 60 * pulse)
                bcol, bord = (50, 40, 10), (rv, gv, 0)
            else:
                bcol, bord = (30, 30, 45), (70, 70, 100)
            pygame.draw.rect(surf, bcol, cell_r, border_radius=5)
            pygame.draw.rect(surf, bord, cell_r, 2, border_radius=5)
            draw_fn = ANIMAL_INFO[f.animal_id][0]
            base_h = _LM.get(f.animal_id, 120)
            legend_scale = (CELL_H - 6) / base_h
            draw_fn(surf, cx2, y0 + CELL_H - 6, scale=legend_scale, fed=(f.state == FeedingStation.FED))
            if f.state == FeedingStation.FED:
                pygame.draw.lines(surf, (80, 255, 100), False,
                                  [(cx2-10, y0+CELL_H-22), (cx2-4, y0+CELL_H-15), (cx2+10, y0+CELL_H-28)], 3)
        surf.set_clip(old_clip)
        _ANIMAL_FRAME_OVERRIDE = None

        # Feeding progress bar — shown below legend while player is feeding
        p = self.player
        if p.state == p.FEEDING and p.feed_timer > 0:
            progress = 1.0 - p.feed_timer / FEED_FRAMES
            bx, by, bw, bh = 8, 186, SCREEN_W - 16, 10
            pygame.draw.rect(surf, (40, 30, 10), (bx, by, bw, bh), border_radius=4)
            fill = int(bw * progress)
            if fill > 0:
                col = (int(60 + 195 * progress), int(220 - 120 * progress), 40)
                pygame.draw.rect(surf, col, (bx, by, fill, bh), border_radius=4)
            pygame.draw.rect(surf, (180, 140, 60), (bx, by, bw, bh), 2, border_radius=4)

    def _render_tap_button(self):
        surf = self.screen
        p = self.player
        feed_avail = any(f.is_near(p.x, p.y, p.on_ground) for f in self.feeders if abs(f.x - p.x) < 300)
        cx2, cy2, r = SCREEN_W//2, SCREEN_H-50, 36
        if feed_avail:
            # Glow orange-gold when feeding is available
            pulse = int(30 * math.sin(self.tick * 0.18))
            pygame.draw.circle(surf, (140+pulse, 90, 20), (cx2, cy2), r+3)   # outer glow
            pygame.draw.circle(surf, (160+pulse, 110, 30), (cx2, cy2), r)
            pygame.draw.circle(surf, (255, 220, 80), (cx2, cy2), r, 3)
            _pixel_text(surf, "האכל!", cx2, cy2-8, 15, (255,240,180), center=True)
        else:
            pygame.draw.circle(surf, (80, 60, 30),  (cx2, cy2), r)
            pygame.draw.circle(surf, (160, 130, 70), (cx2, cy2), r, 3)
            _pixel_text(surf, "קפוץ", cx2, cy2-8, 15, C['white'], center=True)

    # ── Level-loading covers ────────────────────────────────────────────────
    # GTA-style pixel-art cover per difficulty, shown during the INTRO countdown
    # with a loading bar. The bar's y-position is computed per cover by scanning
    # for the "quietest" horizontal band (least visual detail = empty sky).
    _COVER_FILES = {
        "easy":       "animals/cover/cover1.png",
        "medium":     "animals/cover/cover2.png",
        "hard":       "animals/cover/cover3.png",
        "impossible": "animals/cover/cover4.png",
    }
    _cover_cache: dict = {}   # key → (Surface scaled to screen, bar_center_y) | None

    def _get_cover(self, key):
        if key in self._cover_cache:
            return self._cover_cache[key]
        result = None
        try:
            raw = pygame.image.load(self._COVER_FILES[key]).convert()
            rw, rh = raw.get_size()
            # scale to FILL the screen, center-crop the overflow
            f = max(SCREEN_W / rw, SCREEN_H / rh)
            img = pygame.transform.smoothscale(raw, (int(rw * f), int(rh * f)))
            x0 = (img.get_width() - SCREEN_W) // 2
            y0 = (img.get_height() - SCREEN_H) // 2
            img = img.subsurface((x0, y0, SCREEN_W, SCREEN_H)).copy()
            result = (img, self._find_quiet_band(img))
        except Exception:
            result = None
        self._cover_cache[key] = result
        return result

    @staticmethod
    def _find_quiet_band(img, band_h=110):
        """Return the center-y of the least-detailed horizontal band in the
        upper 55% of the cover — the best spot for the title + loading bar."""
        default = 150
        if not _HAS_NUMPY:
            return default
        try:
            import numpy as np
            arr = pygame.surfarray.array3d(img).astype(np.int16)  # (w, h, 3)
            gray = arr.mean(axis=2)                               # (w, h)
            # detail per row: horizontal + vertical gradient magnitude
            gx = np.abs(np.diff(gray, axis=0)).mean(axis=0)       # (h-?,) per row
            gy = np.abs(np.diff(gray, axis=1)).mean(axis=0)
            n = min(len(gx), len(gy))
            detail = gx[:n] + gy[:n]
            top, bottom = 40, int(SCREEN_H * 0.55)
            best_y, best_v = default, None
            for y in range(top, bottom - band_h, 4):
                v = detail[y:y + band_h].sum()
                if best_v is None or v < best_v:
                    best_v, best_y = v, y
            return best_y + band_h // 2
        except Exception:
            return default

    def _render_intro(self):
        surf = self.screen
        cover = self._get_cover(self.difficulty["key"])
        if cover:
            img, band_cy = cover
            surf.blit(img, (0, 0))
            progress = 1.0 - max(0, self._intro_timer) / 180.0
            c = self.difficulty["color"]
            # small difficulty (plain white) above the BIG world name (colored,
            # bold) — with shadows for readability on same-hue skies
            _pixel_text(surf, self.difficulty["name"], SCREEN_W // 2 + 1, band_cy - 73, 17,
                        (25, 20, 15), center=True)
            _pixel_text(surf, self.difficulty["name"], SCREEN_W // 2, band_cy - 74, 17,
                        (250, 244, 225), center=True)
            sub = self.difficulty.get("subtitle", self.ld["name"])
            _pixel_text(surf, sub, SCREEN_W // 2 + 2, band_cy - 46, 30,
                        (25, 20, 15), center=True)
            # double-strike for extra weight
            _pixel_text(surf, sub, SCREEN_W // 2, band_cy - 48, 30, c, center=True)
            _pixel_text(surf, sub, SCREEN_W // 2 + 1, band_cy - 48, 30, c, center=True)
            # loading bar (nudged down so the world name has breathing room)
            bw, bh = 300, 18
            bx, by = (SCREEN_W - bw) // 2, band_cy + 24 - bh // 2
            pygame.draw.rect(surf, (20, 16, 26), (bx - 3, by - 3, bw + 6, bh + 6), border_radius=10)
            pygame.draw.rect(surf, (70, 62, 80), (bx, by, bw, bh), border_radius=8)
            fill = int(bw * progress)
            if fill > 6:
                pygame.draw.rect(surf, c, (bx, by, fill, bh), border_radius=8)
                pygame.draw.rect(surf, (255, 255, 255), (bx + fill - 5, by + 2, 3, bh - 4))
            _pixel_text(surf, "טוען...", SCREEN_W // 2, band_cy + 42, 13,
                        (245, 240, 225), center=True)
            return
        # Fallback: procedural intro (no cover file present)
        # Draw level background
        if self.level_idx == 0:
            _draw_bg_level1(surf, 0, self.ground_y)
            _draw_clouds_l1(surf, 0)
            _draw_ground_image(surf, 0, self.ground_y)
        elif self.level_idx == 1:
            _draw_bg_level2(surf, 0, self.ground_y)
            _draw_treetops(surf, 0)
            _draw_ground_l2(surf, 0, self.ground_y)
        elif self.ld["theme"] == "desert":
            _draw_bg_desert_img(surf, 0, self.ground_y)
            draw_ground_strip(surf, 0, self.ground_y, self.ld["world_w"], self.ld["theme"])
        else:
            bg_fn = BG_FNS[self.ld["theme"]]
            bg_fn(surf, 0, self.tick)
            draw_ground_strip(surf, 0, self.ground_y, self.ld["world_w"], self.ld["theme"])
        # Dark vignette overlay
        vig = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        vig.fill((0,0,0,120))
        surf.blit(vig, (0,0))
        # Load ready image once
        if self._ready_img is None:
            try:
                self._ready_img = pygame.image.load('animals/zookeeper/zookeeper_ready.png').convert_alpha()
            except Exception:
                self._ready_img = False
        if self._ready_img:
            img = self._ready_img
            x = SCREEN_W // 2 - img.get_width() // 2
            y = SCREEN_H // 2 - img.get_height() // 2 + 40
            surf.blit(img, (x, y))
        # Difficulty name + world subtitle
        _pixel_text(surf, self.difficulty["name"], SCREEN_W//2, SCREEN_H//2 - 160, 30,
                    self.difficulty["color"], center=True)
        _pixel_text(surf, self.ld["name"], SCREEN_W//2, SCREEN_H//2 - 124, 16,
                    (200,220,255), center=True)
        # Pulsing GET READY
        pulse = int(200 + 55 * math.sin(self.tick * 0.12))
        _pixel_text(surf, "היכונו!", SCREEN_W//2, SCREEN_H//2 - 88, 22,
                    (pulse, 240, pulse), center=True)
        # Countdown dots
        secs_left = max(0, self._intro_timer // 60) + 1
        for i in range(3):
            col = (255,200,60) if i < secs_left else (60,60,60)
            pygame.draw.circle(surf, col, (SCREEN_W//2 - 24 + i*24, SCREEN_H//2 - 56), 8)

    # ── Login screen ──────────────────────────────────────────────────────────
    # ── Results / Highscore screen ────────────────────────────────────────────

    # Sign image (cropped to 1391×474 content) scaled to fit screen width nicely.
    # Field/circle offsets are measured on the cropped art and scaled by 430/1391.
    _SIGN_W = 430
    _SIGN_H = int(474 * 430 / 1391)   # 146
    _SIGN_X = (SCREEN_W - _SIGN_W) // 2
    _SIGN_Y = 84
    _FIELD_X1 = 62        # name text left edge, relative to sign
    _FIELD_CY = 84        # beige field vertical centre, relative to sign
    _CIRC_X   = 369       # emoji circle centre, relative to sign (measured from art)
    _CIRC_Y   = 73
    _CIRC_R   = 66
    _ENTRY_SIGN_Y = 560                            # nickname plank near the bottom
    _SAVE_RECT    = (52, 722, 180, 48)             # "Save" below the plank
    _CANCEL_RECT  = (248, 722, 180, 48)            # "Cancel" below the plank
    _RES_PLAY_RECT = (52, SCREEN_H - 70, 180, 48)    # "Play Again" (after saving)
    _RES_MENU_RECT = (248, SCREEN_H - 70, 180, 48)   # "Main Menu"  (after saving)

    def _go_to_results(self):
        self._result_name = ""
        self._result_submitted = False
        self._result_rank = None
        self._res_scope = "today"   # highscore boards always open on the daily list
        self._result_emoji = random.randint(0, 9)   # fresh random avatar each game
        # A player only gets to submit a name if this run is a new daily record;
        # whether it's ALSO an all-time record is checked (and flagged) on save.
        self._result_qualifies_daily = _qualifies_for_board(
            _board_today(self._result_diff), self._result_score)
        self._result_qualifies_alltime = _qualifies_for_board(
            _board_alltime(self._result_diff), self._result_score)
        self.state = self.RESULTS

    def _submit_result(self):
        name = self._result_name.strip()
        if not name:
            return
        _save_score(self._result_diff, name, self._result_emoji, self._result_score)
        self._result_submitted = True

        def _rank_in(lst):
            return next((i for i, e in enumerate(lst)
                         if e["name"] == name and e["score"] == self._result_score
                         and e.get("emoji") == self._result_emoji), None)
        self._result_rank = _rank_in(_board_alltime(self._result_diff))
        self._result_today_rank = _rank_in(_board_today(self._result_diff))

    def _handle_results_key(self, ev):
        if self._result_submitted:
            if ev.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER):
                self._start_game(self._result_diff)
            return
        if not getattr(self, '_result_qualifies_daily', True):
            if ev.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER):
                self._start_game(self._result_diff)
            return
        if ev.key == pygame.K_BACKSPACE:
            self._result_name = self._result_name[:-1]
        elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self._submit_result()
        elif ev.unicode and len(self._result_name) < 12 and ev.unicode.isprintable():
            self._result_name += ev.unicode

    def _res_pill_rects(self):
        """TODAY / ALL-TIME toggle pills on the saved-results screen."""
        pw, ph = 140, 34
        y = self._SIGN_Y + 34
        return (pygame.Rect(SCREEN_W // 2 - pw - 6, y, pw, ph),
                pygame.Rect(SCREEN_W // 2 + 6, y, pw, ph))

    def _handle_results_click(self, pos):
        x, y = pos
        if self._result_submitted:
            today_pill, all_pill = self._res_pill_rects()
            if today_pill.collidepoint(pos):
                self._res_scope = "today"; return
            if all_pill.collidepoint(pos):
                self._res_scope = "alltime"; return
            px, py, pw, ph = self._RES_PLAY_RECT
            mx, my, mw, mh = self._RES_MENU_RECT
            if px <= x <= px + pw and py <= y <= py + ph:
                self._start_game(self._result_diff)
            elif mx <= x <= mx + mw and my <= y <= my + mh:
                self._to_menu()
            return
        if not getattr(self, '_result_qualifies_daily', True):
            px, py, pw, ph = self._RES_PLAY_RECT
            mx, my, mw, mh = self._RES_MENU_RECT
            if px <= x <= px + pw and py <= y <= py + ph:
                self._start_game(self._result_diff)
            elif mx <= x <= mx + mw and my <= y <= my + mh:
                self._to_menu()
            return
        # Emoji circle click → cycle
        ecx = self._SIGN_X + self._CIRC_X
        ecy = self._ENTRY_SIGN_Y + self._CIRC_Y
        if math.hypot(x - ecx, y - ecy) < self._CIRC_R + 10:
            self._result_emoji = (self._result_emoji + 1) % 10
            return
        # Save button
        bx, by, bw, bh = self._SAVE_RECT
        if bx <= x <= bx + bw and by <= y <= by + bh and self._result_name.strip():
            self._submit_result()
            return
        # Cancel → main menu (no save)
        cx_, cy_, cw_, ch_ = self._CANCEL_RECT
        if cx_ <= x <= cx_ + cw_ and cy_ <= y <= cy_ + ch_:
            self._to_menu()

    def _draw_board(self, surf, entries, x, y, w, highlight_idx=None, rows=10):
        """Render a highscore list (a list of entry dicts). Highlights one row."""
        if not entries:
            _pixel_text(surf, "אין שיאים עדיין - היו הראשונים!", x + w // 2, y + 16, 14,
                        (175, 175, 190), center=True)
            return
        for i, e in enumerate(entries[:rows]):
            ry = y + i * 30
            if i == highlight_idx:
                pygame.draw.rect(surf, (46, 84, 40), (x, ry - 3, w, 28), border_radius=6)
                pygame.draw.rect(surf, (120, 220, 120), (x, ry - 3, w, 28), 2, border_radius=6)
            col = (255, 240, 170) if i == highlight_idx else (222, 222, 210)
            # RTL row: rank at the right, then avatar and name; score at the left
            _pixel_text(surf, f".{i+1}", x + w - 8, ry, 15, (255, 200, 80), right=True)
            eidx = e.get("emoji", 0)
            if _EMOJI_CELLS and 0 <= eidx < len(_EMOJI_CELLS):
                es = pygame.transform.smoothscale(_EMOJI_CELLS[eidx], (22, 22))
                surf.blit(es, (x + w - 64, ry - 2))
            _name_text(surf, str(e["name"])[:12], x + w - 74, ry, 15, col, right=True)
            _pixel_text(surf, f"{e['score']:,}", x + 8, ry, 15, col)

    def _render_results(self):
        _load_nick_assets()
        surf = self.screen
        diff = DIFF_BY_KEY.get(self._result_diff, DIFFICULTIES[0])

        # On web, boards start from whatever's cached (maybe stale/empty) and
        # fill in from background fetches — keep the qualification check live
        # until the player has actually submitted, so it self-corrects once
        # real online data lands instead of freezing a possibly-wrong verdict.
        if not self._result_submitted:
            self._result_qualifies_daily = _qualifies_for_board(
                _board_today(self._result_diff), self._result_score)
            self._result_qualifies_alltime = _qualifies_for_board(
                _board_alltime(self._result_diff), self._result_score)

        bg = self._get_menu_bg()
        if bg:
            surf.blit(bg, (0, 0))
        else:
            _draw_bg_savannah(surf, 0, self.tick)
        dim = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 165))
        surf.blit(dim, (0, 0))

        _pixel_text(surf, "נגמר הזמן!", SCREEN_W//2, 16, 26, (255, 220, 50), center=True)
        _pixel_text(surf, diff["name"], SCREEN_W//2, 47, 16, diff["color"], center=True)
        _pixel_text(surf, f"ניקוד: {self._result_score:,}", SCREEN_W//2, 67, 20,
                    (255, 240, 160), center=True)

        sign_y = self._SIGN_Y

        if not self._result_submitted and not getattr(self, '_result_qualifies_daily', True):
            # Score didn't make today's top 10 — no name entry, just try again.
            _pixel_text(surf, "תוצאה נמוכה מדי. נסה שוב?", SCREEN_W//2, 100, 20,
                        (255, 150, 150), center=True)
            _pixel_text(surf, f"{diff['name']} - היום", SCREEN_W//2, 132, 14,
                        (255, 200, 80), center=True)
            self._draw_board(surf, _board_today(self._result_diff), 60, 158,
                             SCREEN_W - 120, rows=10)
            px, py, pw, ph = self._RES_PLAY_RECT
            pygame.draw.rect(surf, (40, 110, 40), (px, py, pw, ph), border_radius=10)
            pygame.draw.rect(surf, (120, 210, 120), (px, py, pw, ph), 2, border_radius=10)
            _pixel_text(surf, "שחקו שוב", px + pw//2, py + 15, 15, (210, 255, 210), center=True)
            mx, my, mw, mh = self._RES_MENU_RECT
            pygame.draw.rect(surf, (60, 60, 90), (mx, my, mw, mh), border_radius=10)
            pygame.draw.rect(surf, (150, 150, 200), (mx, my, mw, mh), 2, border_radius=10)
            _pixel_text(surf, "תפריט ראשי", mx + mw//2, my + 15, 15, (210, 210, 245), center=True)
        elif not self._result_submitted:
            # Top: "Great run!" with the score, then today's highscore list
            _pixel_text(surf, "שיא יומי חדש!", SCREEN_W//2, 92, 16, (255, 240, 160), center=True)
            _pixel_text(surf, f"{diff['name']} - היום", SCREEN_W//2, 124, 14,
                        (255, 200, 80), center=True)
            self._draw_board(surf, _board_today(self._result_diff), 60, 150,
                             SCREEN_W - 120, rows=10)

            # Bottom: the nickname plank, with Save / Cancel below it
            sign_y = self._ENTRY_SIGN_Y
            if _NICKNAME_SIGN_IMG:
                scaled = pygame.transform.smoothscale(_NICKNAME_SIGN_IMG, (self._SIGN_W, self._SIGN_H))
                surf.blit(scaled, (self._SIGN_X, sign_y))
            else:
                pygame.draw.rect(surf, (100,70,30), (self._SIGN_X, sign_y, self._SIGN_W, self._SIGN_H), border_radius=10)
            if _EMOJI_CELLS and 0 <= self._result_emoji < len(_EMOJI_CELLS):
                ecx = self._SIGN_X + self._CIRC_X - 13
                ecy = sign_y + self._CIRC_Y
                ew = int((self._CIRC_R * 2 - 24) * 0.85 * 0.95)   # fit inside the wooden ring
                emoji_sc = pygame.transform.smoothscale(_EMOJI_CELLS[self._result_emoji], (ew, ew))
                surf.blit(emoji_sc, (ecx - ew // 2, ecy - ew // 2))
            # (clicking the emoji still cycles it — no hint text needed)
            # Typed name — centred in the beige field, nice and big
            field_cx = self._SIGN_X + 146   # centre of the beige field
            field_y = sign_y + self._FIELD_CY - 14
            cursor = "|" if (self.tick // 30) % 2 == 0 else ""
            _name_text(surf, self._result_name + cursor, field_cx, field_y, 26,
                       (55, 35, 10), center=True)

            can = bool(self._result_name.strip())
            bx, by, bw, bh = self._SAVE_RECT
            bcol = (40, 120, 40) if can else (50, 50, 60)
            bcol2 = (120, 200, 120) if can else (80, 80, 90)
            pygame.draw.rect(surf, bcol, (bx, by, bw, bh), border_radius=10)
            pygame.draw.rect(surf, bcol2, (bx, by, bw, bh), 2, border_radius=10)
            _pixel_text(surf, "שמור", bx + bw//2, by + 15, 16,
                        (200, 255, 200) if can else (100, 100, 110), center=True)
            cx_, cy_, cw_, ch_ = self._CANCEL_RECT
            pygame.draw.rect(surf, (70, 55, 55), (cx_, cy_, cw_, ch_), border_radius=10)
            pygame.draw.rect(surf, (190, 150, 150), (cx_, cy_, cw_, ch_), 2, border_radius=10)
            _pixel_text(surf, "ביטול", cx_ + cw_//2, cy_ + 15, 16, (235, 205, 205), center=True)
        else:
            if getattr(self, '_result_qualifies_alltime', False):
                _pixel_text(surf, "נשמר! שברת שיא כל הזמנים!", SCREEN_W//2, sign_y + 4, 18,
                            (255, 215, 60), center=True)
            else:
                _pixel_text(surf, "נשמר!", SCREEN_W//2, sign_y + 4, 22, (120, 255, 120), center=True)
            # TODAY | ALL-TIME toggle for the board below
            scope = getattr(self, '_res_scope', 'today')
            for pill, key, label in zip(self._res_pill_rects(), ("today", "alltime"),
                                        ("היום", "כל הזמנים")):
                on = (scope == key)
                pygame.draw.rect(surf, (235, 200, 70) if on else (44, 42, 58), pill, border_radius=17)
                pygame.draw.rect(surf, (255, 235, 130) if on else (110, 110, 130), pill, 2, border_radius=17)
                _pixel_text(surf, label, pill.centerx, pill.y + 10, 13,
                            (30, 25, 10) if on else (200, 200, 215), center=True)
            if scope == "today":
                entries = _board_today(self._result_diff)
                hi = getattr(self, '_result_today_rank', None)
                title = f"{diff['name']} - היום"
            else:
                entries = _board_alltime(self._result_diff)
                hi = self._result_rank
                title = f"{diff['name']} - כל הזמנים"
            _pixel_text(surf, title, SCREEN_W//2, sign_y + 76, 14, (255, 200, 80), center=True)
            self._draw_board(surf, entries, 50, sign_y + 100, SCREEN_W - 100, highlight_idx=hi)
            px, py, pw, ph = self._RES_PLAY_RECT
            pygame.draw.rect(surf, (40, 110, 40), (px, py, pw, ph), border_radius=10)
            pygame.draw.rect(surf, (120, 210, 120), (px, py, pw, ph), 2, border_radius=10)
            _pixel_text(surf, "שחקו שוב", px + pw//2, py + 15, 15, (210, 255, 210), center=True)
            mx, my, mw, mh = self._RES_MENU_RECT
            pygame.draw.rect(surf, (60, 60, 90), (mx, my, mw, mh), border_radius=10)
            pygame.draw.rect(surf, (150, 150, 200), (mx, my, mw, mh), 2, border_radius=10)
            _pixel_text(surf, "תפריט ראשי", mx + mw//2, my + 15, 15, (210, 210, 245), center=True)

    def _get_menu_bg(self):
        """Home-screen background (the safari cover art), scaled to fill and
        centre-cropped to the screen. Falls back to the old jungle art."""
        if not hasattr(self, '_menu_bg'):
            self._menu_bg = None
            for path in ('animals/ui/home_bg.png', 'animals/ui/menu_bg.jpg'):
                try:
                    raw = pygame.image.load(path).convert()
                    rw, rh = raw.get_size()
                    f = max(SCREEN_W / rw, SCREEN_H / rh)
                    img = pygame.transform.smoothscale(raw, (int(rw * f), int(rh * f)))
                    x0 = (img.get_width() - SCREEN_W) // 2
                    y0 = (img.get_height() - SCREEN_H) // 2
                    self._menu_bg = img.subsurface((x0, y0, SCREEN_W, SCREEN_H)).copy()
                    break
                except Exception:
                    continue
        return self._menu_bg

    def _render_menu(self):
        surf = self.screen

        # ── Start looping menu music once ─────────────────────────────────────
        if not self._menu_music_playing and not self.music_muted:
            if self._active_lvl_music is not None:
                self._stop_level_music()
            self.menu_music.play(loops=-1)
            self._menu_music_playing = True

        # ── Background ────────────────────────────────────────────────────────
        bg = self._get_menu_bg()
        if bg:
            surf.blit(bg, (0, 0))
        else:
            _draw_bg_savannah(surf, 0, self.tick)

        # ── Floating title logo (Hebrew) ───────────────────────────────────────
        if not hasattr(self, '_title_logo'):
            try:
                raw = pygame.image.load('animals/ui/logo-h.png').convert_alpha()
                raw = _autocrop(raw)   # strip the large transparent margins
                lw = 391               # old logo footprint (460) reduced 15%
                lh = max(1, int(raw.get_height() * lw / raw.get_width()))
                self._title_logo = pygame.transform.smoothscale(raw, (lw, lh))
            except Exception:
                try:
                    self._title_logo = pygame.image.load('animals/ui/title_logo.png').convert_alpha()
                except Exception:
                    self._title_logo = None
        if self._title_logo:
            logo = self._title_logo
            float_y = int(8 * math.sin(self.tick * 0.04))
            x = (SCREEN_W - logo.get_width()) // 2
            surf.blit(logo, (x, 40 + float_y))

        # ── Two main buttons: fly in from the bottom 2s after entering ────────
        start_r, hs_r = self._menu_button_rects()
        _t = self.tick - self._menu_enter_tick
        FLY_DELAY, FLY_DUR, STAGGER = 120, 30, 10

        def _fly_off(delay):
            p = (_t - delay) / FLY_DUR
            if p <= 0:
                return None                       # not launched yet
            p = min(1.0, p)
            ease = 1 - (1 - p) ** 3               # ease-out cubic
            return int((SCREEN_H - start_r.y + 60) * (1 - ease))

        off1 = _fly_off(FLY_DELAY)
        if off1 is not None:
            r = start_r.move(0, off1)
            pygame.draw.rect(surf, (40, 120, 45), r, border_radius=14)
            pygame.draw.rect(surf, (130, 230, 130), r, 3, border_radius=14)
            _pixel_text(surf, "התחלה", SCREEN_W//2, r.y + r.h // 2 - 14, 30,
                        (220, 255, 220), center=True)
        off2 = _fly_off(FLY_DELAY + STAGGER)
        if off2 is not None:
            r = hs_r.move(0, off2)
            pygame.draw.rect(surf, (34, 34, 60), r, border_radius=14)
            pygame.draw.rect(surf, (150, 150, 215), r, 3, border_radius=14)
            _pixel_text(surf, "שיאים", SCREEN_W//2, r.y + r.h // 2 - 11, 22,
                        (205, 215, 255), center=True)

        _pixel_text(surf, f"v{VERSION}", SCREEN_W - 6, SCREEN_H - 8, 11, (100,100,130), right=True)

    def _menu_button_rects(self):
        """The two main-menu buttons: (START, HIGH SCORES)."""
        bw, bh, gap = 300, 66, 26
        bx = (SCREEN_W - bw) // 2
        y0 = 560
        return (pygame.Rect(bx, y0, bw, bh),
                pygame.Rect(bx, y0 + bh + gap, bw, bh))

    def _handle_menu_click(self, pos):
        if self.tick - self._menu_enter_tick < 120:
            return   # buttons haven't flown in yet
        start_r, hs_r = self._menu_button_rects()
        if start_r.collidepoint(pos):
            self.state = self.DIFFSELECT
        elif hs_r.collidepoint(pos):
            self._hs_tab = 0
            self._hs_scope = "today"   # highscore boards always open on the daily list
            self.state = self.HIGHSCORES

    # ── Difficulty select screen ────────────────────────────────────────────
    def _diff_button_rects(self):
        """4 difficulty buttons + a Back button."""
        bw, bh, gap = 330, 74, 20
        bx = (SCREEN_W - bw) // 2
        y0 = 200
        rects = [(pygame.Rect(bx, y0 + i * (bh + gap), bw, bh), d)
                 for i, d in enumerate(DIFFICULTIES)]
        back = pygame.Rect(bx, y0 + 4 * (bh + gap) + 6, bw, 48)
        return rects, back

    def _handle_diffselect_click(self, pos):
        rects, back = self._diff_button_rects()
        for rect, d in rects:
            if rect.collidepoint(pos):
                self._start_game(d["key"])
                return
        if back.collidepoint(pos):
            self._to_menu()

    def _render_diffselect(self):
        surf = self.screen
        bg = self._get_menu_bg()
        if bg:
            surf.blit(bg, (0, 0))
        else:
            _draw_bg_savannah(surf, 0, self.tick)
        dim = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 170))
        surf.blit(dim, (0, 0))
        _pixel_text(surf, "בחרו רמת קושי", SCREEN_W//2, 120, 26, (255, 235, 150), center=True)
        rects, back = self._diff_button_rects()
        for rect, d in rects:
            board = _board_alltime(d["key"])
            top = board[0]["score"] if board else None
            c = d["color"]
            pygame.draw.rect(surf, (c[0]//4 + 16, c[1]//4 + 14, c[2]//4 + 18), rect, border_radius=14)
            pygame.draw.rect(surf, c, rect, 3, border_radius=14)
            _pixel_text(surf, d["name"], rect.centerx, rect.y + 12, 24, c, center=True)
            btxt = f"שיא: {top:,}" if top is not None else "שיא: --"
            _pixel_text(surf, btxt, rect.centerx, rect.y + 46, 14, (220, 220, 210), center=True)
        pygame.draw.rect(surf, (50, 50, 80), back, border_radius=12)
        pygame.draw.rect(surf, (160, 160, 210), back, 2, border_radius=12)
        _pixel_text(surf, "חזרה", back.centerx, back.y + back.h // 2 - 8, 16,
                    (210, 210, 245), center=True)

    def _hs_layout(self):
        tw = SCREEN_W // 4
        # RTL tab order: easy at the right, impossible at the left
        tabs = [(pygame.Rect((3 - i) * tw, 64, tw, 46), i) for i in range(4)]
        # Today | All-Time scope toggle (two pills)
        pw = 150
        today_pill = pygame.Rect(SCREEN_W // 2 - pw - 6, 118, pw, 38)
        all_pill = pygame.Rect(SCREEN_W // 2 + 6, 118, pw, 38)
        back = pygame.Rect((SCREEN_W - 200) // 2, SCREEN_H - 66, 200, 44)
        return tabs, today_pill, all_pill, back

    def _handle_highscores_click(self, pos):
        tabs, today_pill, all_pill, back = self._hs_layout()
        for rect, i in tabs:
            if rect.collidepoint(pos):
                self._hs_tab = i
                return
        if today_pill.collidepoint(pos):
            self._hs_scope = "today"; return
        if all_pill.collidepoint(pos):
            self._hs_scope = "alltime"; return
        if back.collidepoint(pos):
            self._to_menu()

    def _render_highscores(self):
        _load_nick_assets()
        surf = self.screen
        bg = self._get_menu_bg()
        if bg:
            surf.blit(bg, (0, 0))
        else:
            _draw_bg_savannah(surf, 0, self.tick)
        dim = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 178))
        surf.blit(dim, (0, 0))
        _pixel_text(surf, "שיאים", SCREEN_W//2, 18, 26, (255, 220, 60), center=True)
        tabs, today_pill, all_pill, back = self._hs_layout()
        for rect, i in tabs:
            d = DIFFICULTIES[i]
            sel = (i == self._hs_tab)
            pygame.draw.rect(surf, d["color"] if sel else (40, 38, 52), rect)
            if sel:
                pygame.draw.rect(surf, (255, 255, 255), rect, 2)
            # 2× bigger label, auto-shrunk only if it overflows its tab
            _ts = 22
            while _ts > 12 and _text_width(d["name"], _ts) > rect.w - 8:
                _ts -= 2
            _pixel_text(surf, d["name"], rect.centerx, rect.centery - _ts // 2 - 2, _ts,
                        (20, 20, 20) if sel else (205, 205, 215), center=True)
        # scope toggle
        scope = getattr(self, '_hs_scope', 'today')
        for pill, key, label in ((today_pill, "today", "היום"), (all_pill, "alltime", "כל הזמנים")):
            on = (scope == key)
            pygame.draw.rect(surf, (235, 200, 70) if on else (44, 42, 58), pill, border_radius=19)
            pygame.draw.rect(surf, (255, 235, 130) if on else (110, 110, 130), pill, 2, border_radius=19)
            _pixel_text(surf, label, pill.centerx, pill.y + 11, 14,
                        (30, 25, 10) if on else (200, 200, 215), center=True)
        cur = DIFFICULTIES[self._hs_tab]
        entries = _board_today(cur["key"]) if scope == "today" else _board_alltime(cur["key"])
        subtitle = f"{cur['name']} - היום" if scope == "today" else f"{cur['name']} - כל הזמנים"
        _pixel_text(surf, subtitle, SCREEN_W//2, 172, 15, cur["color"], center=True)
        self._draw_board(surf, entries, 40, 202, SCREEN_W - 80)
        pygame.draw.rect(surf, (50, 50, 80), back, border_radius=10)
        pygame.draw.rect(surf, (160, 160, 210), back, 2, border_radius=10)
        _pixel_text(surf, "חזרה", back.centerx, back.y + 14, 16, (210, 210, 245), center=True)

    def _render_settings_btn(self, surf):
        """Small gear button — always visible bottom-right."""
        bx, by = SCREEN_W - 38, SCREEN_H - 50
        col = (180,140,60) if self.state == self.SETTINGS else (80,70,50)
        pygame.draw.circle(surf, col, (bx,by), 20)
        pygame.draw.circle(surf, (200,180,100),(bx,by), 20, 2)
        # gear teeth (8 small rects rotated)
        for ang in range(0, 360, 45):
            r = math.radians(ang)
            tx = int(bx + 14*math.cos(r)); ty = int(by + 14*math.sin(r))
            pygame.draw.circle(surf,(200,180,100),(tx,ty),4)
        pygame.draw.circle(surf,(30,25,15),(bx,by),8)    # hub
        _pixel_text(surf,"⚙",bx,by-8,14,(220,200,120),center=True)

    def _render_settings(self):
        surf = self.screen
        # dim overlay
        dim = pygame.Surface((SCREEN_W,SCREEN_H),pygame.SRCALPHA)
        dim.fill((0,0,0,170))
        surf.blit(dim,(0,0))
        # panel — taller to fit Change Name button
        PW,PH = 340,380
        px,py = (SCREEN_W-PW)//2, (SCREEN_H-PH)//2
        pygame.draw.rect(surf,(28,22,14),(px,py,PW,PH),border_radius=12)
        pygame.draw.rect(surf,(180,150,60),(px,py,PW,PH),3,border_radius=12)
        _pixel_text(surf,"הגדרות",SCREEN_W//2,py+16,22,(255,220,80),center=True)
        pygame.draw.line(surf,(100,80,40),(px+16,py+46),(px+PW-16,py+46),2)

        def _toggle_btn(label, val, y):
            bw,bh = 260,50
            bx2 = (SCREEN_W-bw)//2
            bcol = (40,100,40) if val else (90,40,40)
            pygame.draw.rect(surf,bcol,(bx2,y,bw,bh),border_radius=8)
            pygame.draw.rect(surf,(160,140,60),(bx2,y,bw,bh),2,border_radius=8)
            state_txt = "פועל" if val else "כבוי"
            state_col = (120,240,120) if val else (240,100,100)
            _pixel_text(surf,f"{label}:  {state_txt}",SCREEN_W//2,y+15,16,state_col,center=True)

        _toggle_btn("מוזיקה",  not self.music_muted, py+68)
        _toggle_btn("אפקטים",not self.sfx_muted,   py+132)

        # restart button
        ry = py+200
        pygame.draw.rect(surf,(100,30,30),(px+PW//2-70,ry,140,44),border_radius=8)
        pygame.draw.rect(surf,(220,80,80),(px+PW//2-70,ry,140,44),2,border_radius=8)
        _pixel_text(surf,"התחל מחדש",SCREEN_W//2,ry+13,15,(255,160,160),center=True)

        # main-menu button
        my2 = py+254
        pygame.draw.rect(surf,(35,55,95),(px+PW//2-70,my2,140,44),border_radius=8)
        pygame.draw.rect(surf,(120,160,230),(px+PW//2-70,my2,140,44),2,border_radius=8)
        _pixel_text(surf,"ראשי",SCREEN_W//2,my2+13,16,(190,215,255),center=True)

        # close button
        cy3=py+PH-60
        pygame.draw.rect(surf,(60,50,30),(px+PW//2-60,cy3,120,40),border_radius=8)
        pygame.draw.rect(surf,(180,150,60),(px+PW//2-60,cy3,120,40),2,border_radius=8)
        _pixel_text(surf,"סגור",SCREEN_W//2,cy3+12,16,(200,200,200),center=True)

    def _handle_settings_click(self, pos):
        PW,PH = 340,380
        px,py = (SCREEN_W-PW)//2, (SCREEN_H-PH)//2
        x,y = pos
        bw = 260; bx2 = (SCREEN_W-bw)//2
        # Music toggle
        if bx2 <= x <= bx2+bw and py+68 <= y <= py+118:
            self._set_music_mute(not self.music_muted)
        # SFX toggle
        elif bx2 <= x <= bx2+bw and py+132 <= y <= py+182:
            self.sfx_muted = not self.sfx_muted
        # Restart current difficulty stage
        elif px+PW//2-70 <= x <= px+PW//2+70 and py+200 <= y <= py+244:
            self._start_game(self.difficulty["key"])
        # Back to main page
        elif px+PW//2-70 <= x <= px+PW//2+70 and py+254 <= y <= py+298:
            self._to_menu()
        # Close
        elif px+PW//2-60 <= x <= px+PW//2+60 and py+PH-60 <= y <= py+PH-20:
            self._close_settings()

    def _render_overlay(self, title, subtitle, hint):
        panel = pygame.Surface((SCREEN_W,SCREEN_H), pygame.SRCALPHA)
        panel.fill((10,8,20,190))
        self.screen.blit(panel,(0,0))
        _pixel_text(self.screen,title,SCREEN_W//2,278,30,(255,220,60),center=True)
        _pixel_text(self.screen,subtitle,SCREEN_W//2,320,18,C['white'],center=True)
        _pixel_text(self.screen,f"Score: {self.score:05d}",SCREEN_W//2,352,20,C['score_txt'],center=True)
        _pixel_text(self.screen,hint,SCREEN_W//2,516,15,(180,220,255),center=True)

    def _to_game(self, pos):
        """Map a display/window position into 480×854 game coordinates
        (accounts for the fullscreen letterbox scale + offset)."""
        return (int((pos[0] - self._off[0]) / self._scale),
                int((pos[1] - self._off[1]) / self._scale))

    def _present(self):
        """Push the game surface to the (letterboxed) display."""
        if self.screen is not self.display:
            self.display.fill((0, 0, 0))
            frame = pygame.transform.smoothscale(self.screen, self._target_size)
            self.display.blit(frame, self._off)
        pygame.display.flip()

    def _present_loading(self):
        """Instantly show a dark 'loading' frame — called before any work long
        enough to leave the window unpainted (startup synth, level builds)."""
        try:
            self.screen.fill((10, 10, 14))
            _pixel_text(self.screen, "טוען...", SCREEN_W // 2, SCREEN_H // 2 - 12, 20,
                        (225, 220, 205), center=True)
            self._present()
        except Exception:
            pass

    async def run(self):
        while True:
            self.tick += 1
            dt = self.clock.tick(FPS)

            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    pygame.quit(); raise SystemExit
                if ev.type == pygame.KEYDOWN:
                    if ev.key == pygame.K_ESCAPE:
                        if self.state == self.SETTINGS:
                            self._close_settings()
                        elif self.state in (self.DIFFSELECT, self.HIGHSCORES, self.RESULTS):
                            self._to_menu()
                        else:
                            pygame.quit(); raise SystemExit
                    elif self.state == self.RESULTS:
                        self._handle_results_key(ev)
                    elif self.state == self.MENU and ev.key == pygame.K_SPACE:
                        self.state = self.DIFFSELECT
                    elif self.state == self.DIFFSELECT and ev.key in (
                            pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4):
                        _i = {pygame.K_1: 0, pygame.K_2: 1, pygame.K_3: 2, pygame.K_4: 3}[ev.key]
                        self._start_game(DIFFICULTIES[_i]["key"])
                    elif self.state == self.HIGHSCORES and ev.key == pygame.K_SPACE:
                        self._to_menu()
                    elif ev.key == pygame.K_SPACE:
                        if self.state not in (self.SETTINGS, self.MENU, self.DIFFSELECT):
                            self._handle_tap()
                if ev.type == pygame.MOUSEBUTTONDOWN:
                    pos = self._to_game(ev.pos)
                    if self.state == self.RESULTS:
                        self._handle_results_click(pos)
                    else:
                        bx,by = SCREEN_W-38, SCREEN_H-50
                        if math.hypot(pos[0]-bx, pos[1]-by) < 22:
                            if self.state == self.SETTINGS:
                                self._close_settings()
                            else:
                                self._open_settings()
                        elif self.state == self.SETTINGS:
                            self._handle_settings_click(pos)
                        elif self.state == self.MENU:
                            self._handle_menu_click(pos)
                        elif self.state == self.DIFFSELECT:
                            self._handle_diffselect_click(pos)
                        elif self.state == self.HIGHSCORES:
                            self._handle_highscores_click(pos)
                        else:
                            self._handle_tap()
                if ev.type == pygame.FINGERDOWN:
                    _dw, _dh = self.display.get_size()
                    _fp = self._to_game((ev.x * _dw, ev.y * _dh))
                    if self.state == self.RESULTS:
                        self._handle_results_click(_fp)
                    elif self.state == self.MENU:
                        self._handle_menu_click(_fp)
                    elif self.state == self.DIFFSELECT:
                        self._handle_diffselect_click(_fp)
                    elif self.state == self.HIGHSCORES:
                        self._handle_highscores_click(_fp)
                    elif self.state not in (self.SETTINGS,):
                        self._handle_tap()

            # Update
            if self.state == self.PLAYING:
                self._update_playing()
            elif self.state == self.INTRO:
                self._intro_timer -= 1
                if self._intro_timer <= 0:
                    self.state = self.PLAYING

            # Render
            base = self._prev_state if self.state == self.SETTINGS else self.state
            if self.state == self.RESULTS:
                self._render_results()
            elif base == self.HIGHSCORES or self.state == self.HIGHSCORES:
                self._render_highscores()
            elif base == self.DIFFSELECT or self.state == self.DIFFSELECT:
                self._render_diffselect()
            elif base == self.MENU or self.state == self.MENU:
                self._render_menu()
            elif base == self.INTRO or self.state == self.INTRO:
                self._render_intro()
            elif base == self.PLAYING:
                self._render_world()
                self._render_hud()
                self._render_tap_button()

            # Settings overlay + gear button
            if self.state not in (self.RESULTS,):
                if self.state == self.SETTINGS:
                    self._render_settings()
                self._render_settings_btn(self.screen)

            # Present: scale the game surface into the letterboxed display
            self._present()
            await asyncio.sleep(0)

# ─── Entry Point ──────────────────────────────────────────────────────────────
async def _start():
    try:
        pygame.mixer.pre_init(22050, -16, 2, 512)
    except Exception:
        pass
    pygame.init()
    try:
        await Game().run()
    except Exception as _e:
        # Show crash reason on screen so we can debug in browser
        _s = pygame.display.get_surface() or pygame.display.set_mode((SCREEN_W, SCREEN_H))
        _s.fill((10, 0, 0))
        _lines = str(_e).split("\n")
        for _li, _ln in enumerate(_lines[:20]):
            try:
                _f = pygame.font.SysFont(None, 22)
                _s.blit(_f.render(_ln[:60], True, (255, 80, 80)), (10, 10 + _li * 24))
            except Exception:
                pass
        pygame.display.flip()
        while True:
            await asyncio.sleep(1)

if __name__ == "__main__":
    asyncio.run(_start())
