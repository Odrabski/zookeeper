"""
Zoo Keeper's Rescue & Feast
A single-button side-scrolling platformer.

pygbag-requirements: numpy

Install: pip install pygame numpy
Run:     python game.py

Controls:
  SPACE / Click / Tap — Jump (when running) or Feed (when near a hungry animal)
"""

import sys, math, random, asyncio
import os, json, datetime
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
pygame.mixer.pre_init(22050, -16, 2, 512)
pygame.init()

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
        )
    except Exception:
        return {}

# ─── Pixel-art drawing helpers ────────────────────────────────────────────────
def _s(scale): return max(1, int(4 * scale))

def draw_zookeeper(surf, cx, cy, frame=0, feeding=False, scale=1.0):
    """
    Pixel-art zoo keeper drawn on a 20×52 art-pixel grid (image_5 reference).
    cx, cy = screen centre-x, feet-y.  Each art pixel = p screen pixels.
    """
    p  = max(1, int(3 * scale))   # screen pixels per art pixel
    ox = cx - 10 * p              # canvas left  (20 art-px wide)
    oy = cy - 52 * p              # canvas top   (52 art-px tall, sole at row 51)

    def px(col, row, w, h, color):
        pygame.draw.rect(surf, color,
                         (ox + col * p, oy + row * p, w * p, h * p))

    # ── Full palette (image_5 reference) ──────────────────────────────────────
    HATCR=(196,170,108); HATH=(220,198,140); HATD=(154,128,78)
    BRIM =(70, 86, 50);  BRIMD=(48, 62, 32)
    BAND =(54, 80, 44);  BANDG=(34, 56, 26)
    HAIR =(244,213, 45); HAIRD=(208,176, 26)
    SKN  =(236,196,154); SKND=(200,154,110); SKNL=(250,220,184)
    CHK  =(218,140,124)
    EBR  =(88, 56, 24);  EPP=(16,10,4);      EWH=(250,250,250)
    BROW =(136,96, 26)
    KH   =(198,172,118); KHL=(222,200,150);  KHD=(154,130,80)
    TELB =(48,166,186);  TELD=(26,116,136);  ELPH=(16,36,46)
    NTG  =(212,188,120); NTGD=(56,40,14)
    VGN  =(34,146,54);   VGND=(16,96,32)
    ZIPR =(116,116,126)
    BT   =(106,66,34);   BTD=(68,40,12);     BTL=(134,90,52)
    BINO =(24,24,30);    BINL=(46,76,116);   BINH=(136,166,196)
    BKLE =(178,158,64)
    CLLR =(174,150,96)
    MOUTH=(176,76,56)

    # Walk animation in art-pixels
    arm_sw = [0, 1, 0, -1][frame % 4]
    lo     = [(0,0),(2,-2),(0,0),(-2,2)][frame % 4]

    # ── Row constants (art-pixel rows from top of 52-row canvas) ──────────────
    # Hat crown  rows  1 – 8
    # Hat band   rows  8 – 10
    # Brim       rows 10 – 12
    # Hair+Face  rows 12 – 23   (hy = 12)
    # Neck+Coll  rows 21 – 24
    # Torso      rows 24 – 33   (ty = 24)
    # Belt       rows 34 – 35   (by = 34)
    # Legs       rows 36 – 44   (ly = 36)
    # Boot ank   rows 44 – 47
    # Boot body  rows 47 – 50
    # Sole       row  51
    hy=12; ty=24; by=34; ly=36

    # ── BOOTS ─────────────────────────────────────────────────────────────────
    if feeding:
        # front boot flat on ground
        px(5,47,8,1,BTL); px(5,48,8,3,BT)
        px(4,50,9,1,BT);  px(4,51,9,1,BTD)
        # back boot on toe
        px(0,49,6,2,BT);  px(0,51,6,1,BTD)
    else:
        l0,l1=lo
        # left boot
        px(3,44+l0,6,1,BTL); px(3,45+l0,6,4,BT)
        px(2,48+l0,8,2,BT);  px(2,50+l0,8,1,BT); px(2,51+l0,8,1,BTD)
        if p>=2: px(3,45+l0,1,4,BTL)            # left edge highlight
        # right boot
        px(11,44+l1,6,1,BTL); px(11,45+l1,6,4,BT)
        px(10,48+l1,8,2,BT);  px(10,50+l1,8,1,BT); px(10,51+l1,8,1,BTD)
        if p>=2: px(11,45+l1,1,4,BTL)

    # ── LEGS ──────────────────────────────────────────────────────────────────
    if feeding:
        # front leg bent forward
        px(7,ly,5,10,KH); px(7,ly,5,1,KHL); px(7,ly+5,5,1,KHD)
        # back leg under body
        px(2,ly+1,5,9,KH); px(2,ly+5,5,1,KHD)
    else:
        l0,l1=lo
        px(4,ly+l0,5,9,KH);  px(4,ly+l0,5,1,KHL); px(4,ly+5+l0,5,1,KHD)
        px(11,ly+l1,5,9,KH); px(11,ly+l1,5,1,KHL); px(11,ly+5+l1,5,1,KHD)
        # cargo pocket right thigh
        if p>=2:
            px(12,ly+1+l1,3,4,KH)
            px(12,ly+1+l1,3,1,KHD); px(12,ly+1+l1,1,4,KHD)
            px(14,ly+1+l1,1,4,KHD); px(12,ly+4+l1,3,1,KHD)

    # ── BELT ──────────────────────────────────────────────────────────────────
    px(3,by,14,1,BANDG)
    px(3,by+1,14,2,BAND)
    # buckle
    px(8,by,4,3,BKLE); px(9,by+1,2,1,BANDG)

    # ── LEFT ARM (behind torso) ────────────────────────────────────────────────
    if feeding:
        px(0,ty+1,3,9,KH); px(0,ty+1,3,1,KHL); px(0,ty+9,3,2,SKN)
    else:
        px(0,ty+1+arm_sw,3,9,KH); px(0,ty+1+arm_sw,3,1,KHL)
        px(0,ty+9+arm_sw,3,2,SKN)

    # ── TORSO ─────────────────────────────────────────────────────────────────
    px(3,ty,14,by-ty,KH)            # fill
    px(3,ty,1,by-ty,KHD)            # left shadow edge
    px(16,ty,1,by-ty,KHD)           # right shadow edge
    px(4,ty,3,by-ty,KHL)            # left highlight strip
    # sleeve shoulder line
    px(3,ty,14,1,KHD)
    # zipper seam
    px(9,ty,1,by-ty-1,KHD); px(10,ty,1,by-ty-1,KHD)
    px(9,ty+5,2,1,ZIPR)             # zipper pull
    # chest pockets L
    px(4,ty+2,4,5,KH)
    px(4,ty+2,4,1,KHD); px(4,ty+2,1,5,KHD)
    px(7,ty+2,1,5,KHD); px(4,ty+6,4,1,KHD)
    px(5,ty+2,1,1,BKLE)             # button
    # chest pockets R
    px(11,ty+2,4,5,KH)
    px(11,ty+2,4,1,KHD); px(11,ty+2,1,5,KHD)
    px(14,ty+2,1,5,KHD); px(11,ty+6,4,1,KHD)
    px(13,ty+2,1,1,BKLE)            # button
    # collar V-flaps
    if p>=2:
        px(5,ty-2,4,3,CLLR); px(11,ty-2,4,3,CLLR)
        px(8,ty-3,2,2,KHD); px(10,ty-3,2,2,KHD)   # V-notch

    # ── PATCHES ───────────────────────────────────────────────────────────────
    # Teal elephant patch (left chest, cols 4-8, rows ty+3 to ty+8)
    px(4,ty+3,5,5,TELB)
    px(4,ty+3,5,1,TELD); px(4,ty+3,1,5,TELD)
    px(8,ty+3,1,5,TELD); px(4,ty+7,5,1,TELD)
    # elephant silhouette
    if p>=2:
        px(5,ty+4,4,1,ELPH)          # body top
        px(5,ty+5,3,2,ELPH)          # body
        px(4,ty+5,1,2,ELPH)          # trunk
        px(5,ty+7,1,1,ELPH)          # front leg
        px(7,ty+7,1,1,ELPH)          # back leg

    # ZOO KEEPER nameplate (right chest, cols 9-14)
    px(9,ty+3,6,4,NTG)
    px(9,ty+3,6,1,NTGD); px(9,ty+3,1,4,NTGD)
    px(14,ty+3,1,4,NTGD); px(9,ty+6,6,1,NTGD)

    # SAVE THE ANIMALS patch (right arm, cols 15-18)
    px(15,ty+7,4,5,VGN)
    px(15,ty+7,4,1,VGND); px(15,ty+7,1,5,VGND)
    px(18,ty+7,1,5,VGND); px(15,ty+11,4,1,VGND)

    # ── RIGHT ARM + BINOCULARS ────────────────────────────────────────────────
    if feeding:
        px(14,ty+1,9,3,KH); px(14,ty+1,9,1,KHL)
        px(22,ty+1,3,3,SKN)
        # food scatter
        px(19,ty-2,2,2,(240,140,40))
        px(21,ty-1,2,2,(100,200,70))
        px(18,ty-3,2,2,(220,60,60))
    else:
        px(17,ty+1-arm_sw,3,9,KH); px(17,ty+1-arm_sw,3,1,KHL)
        px(17,ty+9-arm_sw,3,2,SKN)
        # binoculars (two 3×5 barrels, bridge, blue lenses)
        br=ty+10-arm_sw
        px(15,br,3,5,BINO); px(18,br,3,5,BINO)
        px(16,br,2,1,BINO)                    # bridge
        px(15,br+3,3,2,BINL); px(18,br+3,3,2,BINL)   # lenses
        px(15,br+1,1,1,BINH); px(18,br+1,1,1,BINH)   # glints

    # ── NECK ──────────────────────────────────────────────────────────────────
    px(8,ty-4,4,5,SKN); px(11,ty-4,1,5,SKND)

    # ── HAIR (drawn before face so face overlaps) ─────────────────────────────
    # wide bowl-cut hair mass below brim
    px(1,hy,3,10,HAIR)              # left fall
    px(16,hy,3,10,HAIR)             # right fall
    px(3,hy,4,8,HAIRD)              # left inner shadow
    px(13,hy,4,8,HAIRD)             # right inner shadow
    px(4,hy,12,2,HAIR)              # top hair strip (below brim)
    px(5,hy+2,10,2,HAIRD)          # fringe shadow

    # ── FACE ──────────────────────────────────────────────────────────────────
    # forehead + oval
    px(5,hy,10,1,SKNL)
    px(4,hy+1,12,1,SKNL)
    px(4,hy+2,12,9,SKN)
    # side face shadows
    px(4,hy+2,1,9,SKND); px(15,hy+2,1,9,SKND)
    # chin
    px(5,hy+11,10,1,SKN); px(6,hy+12,8,1,SKND)
    # rosy cheeks
    px(5,hy+7,2,2,CHK); px(13,hy+7,2,2,CHK)
    # eyebrows
    px(5,hy+2,4,1,BROW); px(11,hy+2,4,1,BROW)
    # left eye: white 3×3, iris 2×2, pupil 1×1
    px(6,hy+3,3,3,EWH); px(7,hy+4,2,2,EBR); px(7,hy+5,1,1,EPP)
    if p>=2: px(6,hy+3,1,1,EWH)   # glint
    # right eye
    px(11,hy+3,3,3,EWH); px(12,hy+4,2,2,EBR); px(12,hy+5,1,1,EPP)
    if p>=2: px(11,hy+3,1,1,EWH)
    # nose
    px(9,hy+7,2,1,SKND)
    # mouth
    px(7,hy+9,6,1,MOUTH)           # lip line
    px(7,hy+10,1,1,MOUTH); px(12,hy+10,1,1,MOUTH)  # corners
    px(8,hy+9,4,1,SKNL)            # tooth highlight

    # ── PITH HELMET (drawn last — covers top of face & hair) ──────────────────
    hat_top=1   # art-row of crown peak
    # crown dome (10 wide, centred at col 10)
    px(7,hat_top,6,1,HATH)                    # peak highlight
    px(5,hat_top+1,10,1,HATCR)
    px(4,hat_top+2,12,1,HATH)                 # highlight band
    px(4,hat_top+3,12,4,HATCR)                # crown bulk
    # seam cross
    px(9,hat_top,2,8,HATD)                    # vertical seam
    px(4,hat_top+4,12,1,HATD)                 # horizontal seam
    px(4,hat_top+5,12,2,HATCR)
    # green band
    px(3,hat_top+7,14,1,BANDG)
    px(3,hat_top+8,14,2,BAND)
    px(3,hat_top+9,14,1,BANDG)
    # brim (very wide, dark olive-green per image_5)
    px(1,hat_top+9,18,2,BRIM)                 # brim top face (rows 10-11)
    px(0,hat_top+11,20,1,BRIMD)               # brim underside at row 12
    # hair fringe peeking below brim edge (drawn over brim underside)
    px(5,hy,10,1,HAIR)

_ANIMAL_FRAME_OVERRIDE = None   # set to 0 when drawing HUD legend for static icons

def _normalize_horizontal(frames):
    # Shift each frame so its content x-center aligns with the average — eliminates horizontal jitter between frames.
    if len(frames) < 2:
        return frames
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
    result = []
    for i, surf in enumerate(frames):
        dx = int(round(avg_cx - cx_list[i]))
        if dx == 0:
            result.append(surf)
        else:
            w, h = surf.get_size()
            norm = pygame.Surface((w, h), pygame.SRCALPHA)
            norm.blit(surf, (dx, 0))
            result.append(norm)
    return result

def _autocrop(surf):
    import numpy as np
    arr = pygame.surfarray.array_alpha(surf)  # (w, h)
    cols = (arr > 10).any(axis=1)
    rows = (arr > 10).any(axis=0)
    if not cols.any() or not rows.any():
        return surf
    x0, x1 = int(cols.argmax()), int(surf.get_width()  - cols[::-1].argmax())
    y0, y1 = int(rows.argmax()), int(surf.get_height() - rows[::-1].argmax())
    return surf.subsurface((x0, y0, x1 - x0, y1 - y0)).copy()

_LION_CACHE: dict = {}   # target_h → list[Surface]
_LION_WALK_FILES = ["animals/lion/leo-w1.png", "animals/lion/leo-w2.png", "animals/lion/leo-w1.png", "animals/lion/leo-w2.png", "animals/lion/leo-w3.png", "animals/lion/leo-w1.png", "animals/lion/leo-w2.png"]
_LION_FED_FILE   = "animals/lion/leo-fed.png"

def _get_lion_frames(scale):
    target_h = max(8, int(117 * scale))
    if target_h in _LION_CACHE:
        return _LION_CACHE[target_h]
    try:
        frames = []
        for fname in _LION_WALK_FILES:
            img = pygame.image.load(fname).convert_alpha()
            _key_white(img)
            tw = max(1, int(img.get_width() * target_h / img.get_height()))
            frames.append(pygame.transform.smoothscale(img, (tw, target_h)))
        frames = _normalize_horizontal(frames)
        fed_img = pygame.image.load(_LION_FED_FILE).convert_alpha()
        _key_white(fed_img)
        tw = max(1, int(fed_img.get_width() * target_h / fed_img.get_height()))
        frames.append(pygame.transform.smoothscale(fed_img, (tw, target_h)))
        _LION_CACHE[target_h] = frames
        return frames
    except Exception:
        _LION_CACHE[target_h] = []
        return []

def draw_lion(surf, cx, cy, scale=1.0, fed=False):
    frames = _get_lion_frames(scale)
    if frames:
        n_walk = len(frames) - 1
        if fed:
            img = frames[-1]
        else:
            idx = _ANIMAL_FRAME_OVERRIDE if _ANIMAL_FRAME_OVERRIDE is not None else (pygame.time.get_ticks() // 200) % n_walk
            img = frames[idx]
        w, h = img.get_width(), img.get_height()
        surf.blit(img, (cx - w // 2, cy - h))

_ELEPHANT_CACHE: dict = {}

_ELEPH_WALK_FILES = ["animals/elephant/elo01.png", "animals/elephant/elo02.png", "animals/elephant/elo03.png", "animals/elephant/elo04.png"]
_ELEPH_FED_FILE   = "animals/elephant/elo-fed.png"

def _get_elephant_frames(scale):
    target_h = max(8, int(156 * scale))
    if target_h in _ELEPHANT_CACHE:
        return _ELEPHANT_CACHE[target_h]
    try:
        frames = []
        for fname in _ELEPH_WALK_FILES + [_ELEPH_FED_FILE]:
            img = pygame.image.load(fname).convert_alpha()
            _key_white(img)
            img = _autocrop(img)
            tw = max(1, int(img.get_width() * target_h / img.get_height()))
            frames.append(pygame.transform.smoothscale(img, (tw, target_h)))
        _ELEPHANT_CACHE[target_h] = frames
        return frames
    except Exception:
        _ELEPHANT_CACHE[target_h] = []
        return []

def draw_elephant(surf, cx, cy, scale=1.0, fed=False):
    frames = _get_elephant_frames(scale)
    if frames:
        n_walk = len(frames) - 1
        if fed:
            img = frames[-1]
        else:
            idx = _ANIMAL_FRAME_OVERRIDE if _ANIMAL_FRAME_OVERRIDE is not None else (pygame.time.get_ticks() // 220) % n_walk
            img = frames[idx]
        w, h = img.get_size()
        surf.blit(img, (cx - w // 2, cy - h))
    else:
        s = _s(scale)
        G = (160,160,160)
        pygame.draw.rect(surf, G, (cx-8*s, cy-16*s, 16*s, 14*s), border_radius=3*s)
        pygame.draw.circle(surf, G, (cx-2*s, cy-20*s), 7*s)
        if fed:
            pygame.draw.lines(surf,(60,220,60),False,[(cx-2*s,cy-34*s),(cx,cy-31*s),(cx+4*s,cy-37*s)],2)

_GIRAFFE_CACHE: dict = {}  # cleared for resize
_GIRAFFE_WALK_FILES = ["animals/giraffe/gir001.png", "animals/giraffe/gir002.png"]
_GIRAFFE_FED_FILE   = "animals/giraffe/gir003.png"

def _get_giraffe_frames(scale):
    target_h = max(8, int(138 * scale))
    if target_h in _GIRAFFE_CACHE:
        return _GIRAFFE_CACHE[target_h]
    try:
        frames = []
        for fname in _GIRAFFE_WALK_FILES:
            img = pygame.image.load(fname).convert_alpha()
            _key_white(img)
            tw = max(1, int(img.get_width() * target_h / img.get_height()))
            frames.append(pygame.transform.smoothscale(img, (tw, target_h)))
        frames = _normalize_horizontal(frames)
        fed_img = pygame.image.load(_GIRAFFE_FED_FILE).convert_alpha()
        _key_white(fed_img)
        tw = max(1, int(fed_img.get_width() * target_h / fed_img.get_height()))
        frames.append(pygame.transform.smoothscale(fed_img, (tw, target_h)))
        _GIRAFFE_CACHE[target_h] = frames
        return frames
    except Exception:
        _GIRAFFE_CACHE[target_h] = []
        return []

def draw_giraffe(surf, cx, cy, scale=1.0, fed=False):
    frames = _get_giraffe_frames(scale)
    if frames:
        n_walk = len(frames) - 1
        if fed:
            img = frames[-1]
        else:
            idx = _ANIMAL_FRAME_OVERRIDE if _ANIMAL_FRAME_OVERRIDE is not None else (pygame.time.get_ticks() // 280) % n_walk
            img = frames[idx]
        w, h = img.get_size()
        surf.blit(img, (cx - w // 2, cy - h))
        return
    s = _s(scale)
    COL, SPOT = (230,190,60),(180,130,30)
    pygame.draw.rect(surf, COL, (cx-2*s, cy-34*s, 4*s, 20*s))
    pygame.draw.ellipse(surf, COL, (cx-3*s, cy-40*s, 6*s, 7*s))
    pygame.draw.rect(surf, COL,(cx-5*s,cy-16*s,10*s,14*s),border_radius=2*s)
    for lx in [cx-4*s,cx-s,cx+s,cx+3*s]:
        pygame.draw.rect(surf,COL,(lx,cy-3*s,2*s,3*s))

_HORSE_CACHE: dict = {}

_HORSE_WALK_FILES = ["animals/horse/horsey0001.png", "animals/horse/horsey0002.png", "animals/horse/horsey0003.png"]
_HORSE_FED_FILE  = "animals/horse/horse-fed.png"

def _get_horse_frames(scale):
    target_h = max(8, int(156 * scale))
    if target_h in _HORSE_CACHE:
        return _HORSE_CACHE[target_h]
    try:
        frames = []
        for fname in _HORSE_WALK_FILES:
            img = pygame.image.load(fname).convert_alpha()
            _key_white(img)
            tw = max(1, int(img.get_width() * target_h / img.get_height()))
            frames.append(pygame.transform.smoothscale(img, (tw, target_h)))
        fed_img = pygame.image.load(_HORSE_FED_FILE).convert_alpha()
        _key_white(fed_img)
        tw = max(1, int(fed_img.get_width() * target_h / fed_img.get_height()))
        frames.append(pygame.transform.smoothscale(fed_img, (tw, target_h)))
        _HORSE_CACHE[target_h] = frames
        return frames
    except Exception:
        _HORSE_CACHE[target_h] = []
        return []

def draw_horse(surf, cx, cy, scale=1.0, fed=False):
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

_PARROT_CACHE: dict = {}

def _get_parrot_frames(scale):
    target_h = max(8, int(158 * scale))
    if target_h in _PARROT_CACHE:
        return _PARROT_CACHE[target_h]
    try:
        raw = pygame.image.load("animals/parrot/parrot_sheet.png").convert_alpha()
        fw = raw.get_width() // 4
        sh = raw.get_height()
        frames = []
        for i in range(4):
            cell = raw.subsurface((i * fw, 0, fw, sh)).copy()
            _key_white(cell)
            tw = max(1, int(fw * target_h / sh))
            frames.append(pygame.transform.smoothscale(cell, (tw, target_h)))
        frames = _normalize_horizontal(frames)
        _PARROT_CACHE[target_h] = frames
        return frames
    except Exception:
        _PARROT_CACHE[target_h] = []
        return []

def draw_parrot(surf, cx, cy, scale=1.0, fed=False):
    frames = _get_parrot_frames(scale)
    if frames:
        idx = _ANIMAL_FRAME_OVERRIDE if _ANIMAL_FRAME_OVERRIDE is not None else (pygame.time.get_ticks() // 200) % 4
        img = frames[idx]
        w, h = img.get_size()
        surf.blit(img, (cx - w // 2, cy - h))
        return
    s = _s(scale)
    pygame.draw.ellipse(surf,(40,180,50),(cx-3*s,cy-14*s,6*s,10*s))
    pygame.draw.circle(surf,(40,180,50),(cx,cy-16*s),4*s)

def draw_tiger(surf, cx, cy, scale=1.0, fed=False):
    s = _s(scale)
    COL,STR=(220,120,30),(80,50,10)
    pygame.draw.rect(surf,COL,(cx-4*s,cy-14*s,8*s,12*s),border_radius=2*s)
    pygame.draw.circle(surf,COL,(cx,cy-18*s),5*s)
    # stripes on body
    for sx in [cx-2*s,cx,cx+2*s]:
        pygame.draw.line(surf,STR,(sx,cy-13*s),(sx,cy-6*s),max(1,s))
    # stripes on head
    pygame.draw.line(surf,STR,(cx-3*s,cy-20*s),(cx-s,cy-18*s),max(1,s))
    pygame.draw.line(surf,STR,(cx+s,cy-20*s),(cx+3*s,cy-18*s),max(1,s))
    # eye
    pygame.draw.circle(surf,(240,200,30),(cx-2*s,cy-19*s),s)
    pygame.draw.circle(surf,(240,200,30),(cx+2*s,cy-19*s),s)
    pygame.draw.circle(surf,(10,10,10),(cx-2*s,cy-19*s),max(1,s-1))
    pygame.draw.circle(surf,(10,10,10),(cx+2*s,cy-19*s),max(1,s-1))
    # muzzle
    pygame.draw.ellipse(surf,(240,200,180),(cx-2*s,cy-17*s,4*s,3*s))
    # legs
    for lx in [cx-3*s,cx,cx+2*s]:
        pygame.draw.rect(surf,COL,(lx,cy-3*s,2*s,3*s))
    # tail
    pygame.draw.line(surf,COL,(cx+4*s,cy-10*s),(cx+8*s,cy-6*s),max(1,s))
    if fed:
        pygame.draw.lines(surf,(60,220,60),False,[(cx-2*s,cy-30*s),(cx,cy-27*s),(cx+4*s,cy-33*s)],2)

_DUCK_CACHE: dict = {}

def _get_duck_frames(scale):
    target_h = max(8, int(120 * scale))
    if target_h in _DUCK_CACHE:
        return _DUCK_CACHE[target_h]
    try:
        raw = pygame.image.load("animals/monkey/duck_sheet.png").convert_alpha()
        fw = raw.get_width() // 4
        sh = raw.get_height()
        frames = []
        for i in range(4):
            cell = raw.subsurface((i * fw, 0, fw, sh)).copy()
            _key_white(cell)
            cell = _autocrop(cell)
            cw, ch = cell.get_size()
            tw = max(1, int(cw * target_h / ch))
            frames.append(pygame.transform.smoothscale(cell, (tw, target_h)))
        frames = _normalize_horizontal(frames)
        _DUCK_CACHE[target_h] = frames
        return frames
    except Exception:
        _DUCK_CACHE[target_h] = []
        return []

def draw_rooster(surf, cx, cy, scale=1.0, fed=False):
    frames = _get_duck_frames(scale)
    if frames:
        idx = _ANIMAL_FRAME_OVERRIDE if _ANIMAL_FRAME_OVERRIDE is not None else (pygame.time.get_ticks() // 200) % 4
        img = frames[idx]
        w, h = img.get_size()
        surf.blit(img, (cx - w // 2, cy - h))
        return
    s = _s(scale)
    pygame.draw.ellipse(surf,(200,160,80),(cx-4*s,cy-12*s,8*s,10*s))
    pygame.draw.circle(surf,(200,160,80),(cx-s,cy-15*s),3*s)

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
                img = _scale_to_h(pygame.image.load(fname).convert_alpha(), _PLAYER_H)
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
    surf.blit(frame, (cx - w // 2, cy - h))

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

_RABBIT_CACHE: dict = {}

_RABBIT_WALK_FILES = ["animals/rabbit/rab22.png", "animals/rabbit/rab33.png"]
_RABBIT_FED_FILE   = "animals/rabbit/rab44fed.png"

def _get_rabbit_frames(scale):
    target_h = max(8, int(138 * scale))
    if target_h in _RABBIT_CACHE:
        return _RABBIT_CACHE[target_h]
    try:
        frames = []
        for fname in _RABBIT_WALK_FILES:
            img = pygame.image.load(fname).convert_alpha()
            tw = max(1, int(img.get_width() * target_h / img.get_height()))
            frames.append(pygame.transform.smoothscale(img, (tw, target_h)))
        frames = _normalize_horizontal(frames)
        fed_img = pygame.image.load(_RABBIT_FED_FILE).convert_alpha()
        tw = max(1, int(fed_img.get_width() * target_h / fed_img.get_height()))
        frames.append(pygame.transform.smoothscale(fed_img, (tw, target_h)))
        _RABBIT_CACHE[target_h] = frames
        return frames
    except Exception:
        _RABBIT_CACHE[target_h] = []
        return []

def draw_rabbit(surf, cx, cy, scale=1.0, fed=False):
    frames = _get_rabbit_frames(scale)
    if frames:
        if fed and len(frames) >= 3:
            img = frames[2]
        else:
            idx = _ANIMAL_FRAME_OVERRIDE if _ANIMAL_FRAME_OVERRIDE is not None else (pygame.time.get_ticks() // 300) % 2
            img = frames[idx]
        w, h = img.get_size()
        surf.blit(img, (cx - w // 2, cy - h))
        return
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

def draw_eagle(surf, cx, cy, scale=1.0, fed=False):
    s = _s(scale)
    # body
    pygame.draw.ellipse(surf,(80,60,30),(cx-4*s,cy-14*s,8*s,12*s))
    # white head
    pygame.draw.circle(surf,(240,240,230),(cx,cy-18*s),4*s)
    # beak
    pygame.draw.polygon(surf,(220,180,30),[(cx+3*s,cy-18*s),(cx+6*s,cy-17*s),(cx+3*s,cy-16*s)])
    # eye
    pygame.draw.circle(surf,(220,160,30),(cx+s,cy-19*s),s+1)
    pygame.draw.circle(surf,(20,10,0),(cx+s,cy-19*s),s)
    # wings spread
    pygame.draw.polygon(surf,(60,45,20),[(cx-4*s,cy-12*s),(cx-14*s,cy-8*s),(cx-4*s,cy-6*s)])
    pygame.draw.polygon(surf,(60,45,20),[(cx+4*s,cy-12*s),(cx+14*s,cy-8*s),(cx+4*s,cy-6*s)])
    pygame.draw.polygon(surf,(90,70,30),[(cx-4*s,cy-10*s),(cx-12*s,cy-7*s),(cx-4*s,cy-8*s)])
    pygame.draw.polygon(surf,(90,70,30),[(cx+4*s,cy-10*s),(cx+12*s,cy-7*s),(cx+4*s,cy-8*s)])
    # tail
    for i in range(3):
        pygame.draw.line(surf,(70,55,25),(cx-s+i*s,cy-3*s),(cx-s+i*s,cy+2*s),max(1,s))
    # talons
    pygame.draw.line(surf,(200,160,40),(cx-2*s,cy-2*s),(cx-4*s,cy),max(1,s))
    pygame.draw.line(surf,(200,160,40),(cx+2*s,cy-2*s),(cx+4*s,cy),max(1,s))
    if fed:
        pygame.draw.lines(surf,(60,220,60),False,[(cx-2*s,cy-30*s),(cx,cy-27*s),(cx+4*s,cy-33*s)],2)

_BEAR_CACHE: dict = {}

_BEAR_WALK_FILES = ["animals/bear/bearc2.png", "animals/bear/bearc4.png", "animals/bear/bearc3.png"]
_BEAR_FED_FILE   = "animals/bear/bearc1.png"
_BEAR_CAVE_CACHE: dict = {}

def _get_bear_cave(target_h):
    if target_h in _BEAR_CAVE_CACHE:
        return _BEAR_CAVE_CACHE[target_h]
    try:
        raw = pygame.image.load("animals/bear/cavebear.png").convert_alpha()
        cave_w = min(236, raw.get_width())
        cave_h = max(1, int(raw.get_height() * cave_w / raw.get_width()))
        img = pygame.transform.smoothscale(raw, (cave_w, cave_h))
        _BEAR_CAVE_CACHE[target_h] = img
        return img
    except Exception:
        _BEAR_CAVE_CACHE[target_h] = None
        return None

def _get_bear_frames(scale):
    target_h = max(8, int(144 * scale))
    if target_h in _BEAR_CACHE:
        return _BEAR_CACHE[target_h]
    try:
        frames = []
        for fname in _BEAR_WALK_FILES:
            img = pygame.image.load(fname).convert_alpha()
            _key_white(img)
            tw = max(1, int(img.get_width() * target_h / img.get_height()))
            frames.append(pygame.transform.smoothscale(img, (tw, target_h)))
        frames = _normalize_horizontal(frames)
        fed_img = pygame.image.load(_BEAR_FED_FILE).convert_alpha()
        _key_white(fed_img)
        tw = max(1, int(fed_img.get_width() * target_h / fed_img.get_height()))
        frames.append(pygame.transform.smoothscale(fed_img, (tw, target_h)))
        _BEAR_CACHE[target_h] = frames
        return frames
    except Exception:
        _BEAR_CACHE[target_h] = []
        return []

def draw_bear(surf, cx, cy, scale=1.0, fed=False):
    target_h = max(8, int(144 * scale))
    frames = _get_bear_frames(scale)
    if frames:
        n_walk = len(frames) - 1
        if fed and n_walk < len(frames):
            img = frames[-1]
        else:
            idx = _ANIMAL_FRAME_OVERRIDE if _ANIMAL_FRAME_OVERRIDE is not None else (pygame.time.get_ticks() // 300) % n_walk
            img = frames[idx]
        w, h = img.get_size()
        surf.blit(img, (cx - w // 2, cy - h + 7))
        return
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

_PANDA_CACHE: dict = {}
_PANDA_WALK_FILE = "animals/panda/panda1.png"
_PANDA_FED_FILE  = "animals/panda/pandafed.png"

def _get_panda_frames(scale):
    target_h = max(8, int(144 * scale))
    if target_h in _PANDA_CACHE:
        return _PANDA_CACHE[target_h]
    try:
        frames = []
        raw = pygame.image.load(_PANDA_WALK_FILE).convert_alpha()
        tw = max(1, int(raw.get_width() * target_h / raw.get_height()))
        frames.append(pygame.transform.smoothscale(raw, (tw, target_h)))
        fed = pygame.image.load(_PANDA_FED_FILE).convert_alpha()
        tw2 = max(1, int(fed.get_width() * target_h / fed.get_height()))
        frames.append(pygame.transform.smoothscale(fed, (tw2, target_h)))
        _PANDA_CACHE[target_h] = frames
        return frames
    except Exception:
        _PANDA_CACHE[target_h] = []
        return []

def draw_panda(surf, cx, cy, scale=1.0, fed=False):
    frames = _get_panda_frames(scale)
    if frames:
        img = frames[-1] if fed else frames[0]
        w, h = img.get_size()
        offset_y = 15 if fed else 5
        surf.blit(img, (cx - w // 2, cy - h + offset_y))

_PEACOCK_CACHE: dict = {}

_PEACOCK_WALK_FILES = ["animals/peacock/peacock100.png", "animals/peacock/peacock101.png", "animals/peacock/peacock102.png", "animals/peacock/peacock103.png"]
_PEACOCK_FED_FILE   = "animals/peacock/peacock103.png"

def _get_peacock_frames(scale):
    target_h = max(8, int(102 * scale))
    if target_h in _PEACOCK_CACHE:
        return _PEACOCK_CACHE[target_h]
    try:
        frames = []
        for fname in _PEACOCK_WALK_FILES:
            img = pygame.image.load(fname).convert_alpha()
            _key_white(img)
            tw = max(1, int(img.get_width() * target_h / img.get_height()))
            frames.append(pygame.transform.smoothscale(img, (tw, target_h)))
        frames = _normalize_horizontal(frames)
        _PEACOCK_CACHE[target_h] = frames
        return frames
    except Exception:
        _PEACOCK_CACHE[target_h] = []
        return []

def draw_peacock(surf, cx, cy, scale=1.0, fed=False):
    frames = _get_peacock_frames(scale)
    if frames:
        n = len(frames)
        if fed:
            img = frames[-1]
        else:
            idx = _ANIMAL_FRAME_OVERRIDE if _ANIMAL_FRAME_OVERRIDE is not None else (pygame.time.get_ticks() // 280) % n
            img = frames[idx]
        w, h = img.get_size()
        surf.blit(img, (cx - w // 2, cy - h))
        return
    s = _s(scale)
    fan_cols = [(30,100,180),(20,160,120),(100,60,160),(180,140,20)]
    for i,ang in enumerate(range(-70,80,20)):
        r = math.radians(ang - 90)
        ex = int(cx + 14*s*math.cos(r)); ey = int(cy - 14*s + 14*s*math.sin(r))
        pygame.draw.line(surf,fan_cols[i%4],(cx,cy-14*s),(ex,ey),max(1,s))
        pygame.draw.circle(surf,(20,200,180),(ex,ey),s+1)
    pygame.draw.ellipse(surf,(30,120,80),(cx-3*s,cy-14*s,6*s,12*s))
    pygame.draw.circle(surf,(20,100,160),(cx,cy-17*s),3*s)

_HIPPO_WALK_FILES = ["animals/hippo/e1.png", "animals/hippo/hh2.png", "animals/hippo/hh3.png"]
_HIPPO_FED_FILE   = "animals/hippo/hipfed.png"
_HIPPO_CACHE: dict = {}

def _get_hippo_frames(scale):
    target_h = max(8, int(120 * scale))
    if target_h in _HIPPO_CACHE:
        return _HIPPO_CACHE[target_h]
    try:
        frames = []
        for fname in _HIPPO_WALK_FILES + [_HIPPO_FED_FILE]:
            img = pygame.image.load(fname).convert_alpha()
            _key_white(img)
            img = _autocrop(img)
            h = img.get_height()
            if h > 0:
                tw = max(1, int(img.get_width() * target_h / h))
                img = pygame.transform.smoothscale(img, (tw, target_h))
            frames.append(img)
        _HIPPO_CACHE[target_h] = frames
        return frames
    except Exception:
        _HIPPO_CACHE[target_h] = []
        return []

def draw_hippo(surf, cx, cy, scale=1.0, fed=False):
    frames = _get_hippo_frames(scale)
    if frames:
        n_walk = len(frames) - 1
        if fed:
            img = frames[-1]
        else:
            idx = _ANIMAL_FRAME_OVERRIDE if _ANIMAL_FRAME_OVERRIDE is not None else (pygame.time.get_ticks() // 200) % n_walk
            img = frames[idx]
        w, h = img.get_size()
        surf.blit(img, (cx - w // 2, cy - h))
        return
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

_KANG_CACHE: dict = {}
_KANG_WALK_FILES = ["animals/kangaroo/kanga001.png", "animals/kangaroo/kanga002.png"]
_KANG_FED_FILE   = "animals/kangaroo/kanga-fed.png"

def _get_kang_frames(scale):
    target_h = max(8, int(150 * scale))
    if target_h in _KANG_CACHE:
        return _KANG_CACHE[target_h]
    try:
        frames = []
        for fname in _KANG_WALK_FILES:
            img = pygame.image.load(fname).convert_alpha()
            tw = max(1, int(img.get_width() * target_h / img.get_height()))
            frames.append(pygame.transform.smoothscale(img, (tw, target_h)))
        frames = _normalize_horizontal(frames)
        fed_img = pygame.image.load(_KANG_FED_FILE).convert_alpha()
        tw = max(1, int(fed_img.get_width() * target_h / fed_img.get_height()))
        frames.append(pygame.transform.smoothscale(fed_img, (tw, target_h)))
        _KANG_CACHE[target_h] = frames
        return frames
    except Exception:
        _KANG_CACHE[target_h] = []
        return []

def draw_kangaroo(surf, cx, cy, scale=1.0, fed=False):
    frames = _get_kang_frames(scale)
    if frames:
        if fed and len(frames) >= 3:
            img = frames[2]
        else:
            idx = _ANIMAL_FRAME_OVERRIDE if _ANIMAL_FRAME_OVERRIDE is not None else (pygame.time.get_ticks() // 300) % 2
            img = frames[idx]
        w, h = img.get_size()
        surf.blit(img, (cx - w // 2, cy - h))
        return
    s = _s(scale)
    pygame.draw.ellipse(surf,(160,100,50),(cx-4*s,cy-14*s,8*s,10*s))
    pygame.draw.circle(surf,(160,100,50),(cx,cy-18*s),4*s)

_FLAM_CACHE: dict = {}
_FLAM_WALK_FILES = ["animals/flamingo/flam3.png", "animals/flamingo/flam4.png", "animals/flamingo/flam2.png"]
_FLAM_FED_FILE   = "animals/flamingo/flam.png"

def _get_flam_frames(scale):
    target_h = max(8, int(240 * scale))
    if target_h in _FLAM_CACHE:
        return _FLAM_CACHE[target_h]
    try:
        frames = []
        for fname in _FLAM_WALK_FILES:
            img = pygame.image.load(fname).convert_alpha()
            tw = max(1, int(img.get_width() * target_h / img.get_height()))
            frames.append(pygame.transform.smoothscale(img, (tw, target_h)))
        frames = _normalize_horizontal(frames)
        fed_img = pygame.image.load(_FLAM_FED_FILE).convert_alpha()
        tw = max(1, int(fed_img.get_width() * target_h / fed_img.get_height()))
        frames.append(pygame.transform.smoothscale(fed_img, (tw, target_h)))
        _FLAM_CACHE[target_h] = frames
        return frames
    except Exception:
        _FLAM_CACHE[target_h] = []
        return []

def draw_flamingo(surf, cx, cy, scale=1.0, fed=False):
    frames = _get_flam_frames(scale)
    if frames:
        if fed and len(frames) >= 4:
            img = frames[3]
        else:
            idx = _ANIMAL_FRAME_OVERRIDE if _ANIMAL_FRAME_OVERRIDE is not None else (pygame.time.get_ticks() // 280) % 3
            img = frames[idx]
        w, h = img.get_size()
        surf.blit(img, (cx - w // 2, cy - h))
        return
    s = _s(scale)
    pygame.draw.ellipse(surf,(240,100,150),(cx-3*s,cy-14*s,6*s,10*s))
    pygame.draw.circle(surf,(240,100,150),(cx,cy-18*s),3*s)

_TORT_CACHE: dict = {}
_TORT_WALK_FILES = ["animals/tortoise/tortoise002.png", "animals/tortoise/tortoise001.png"]
_TORT_FED_FILE   = "animals/tortoise/tortoise003.png"

def _get_tort_frames(scale):
    target_h     = max(8, int(138 * scale))   # walk: 15% larger
    fed_target_h = max(8, int(144 * scale))   # fed: 20% larger
    if target_h in _TORT_CACHE:
        return _TORT_CACHE[target_h]
    try:
        frames = []
        for fname in _TORT_WALK_FILES:
            img = pygame.image.load(fname).convert_alpha()
            _key_white(img)
            tw = max(1, int(img.get_width() * target_h / img.get_height()))
            scaled = pygame.transform.smoothscale(img, (tw, target_h))
            frames.append(pygame.transform.flip(scaled, True, False))
        frames = _normalize_horizontal(frames)
        fed_img = pygame.image.load(_TORT_FED_FILE).convert_alpha()
        _key_white(fed_img)
        tw = max(1, int(fed_img.get_width() * fed_target_h / fed_img.get_height()))
        frames.append(pygame.transform.smoothscale(fed_img, (tw, fed_target_h)))
        _TORT_CACHE[target_h] = frames
        return frames
    except Exception:
        _TORT_CACHE[target_h] = []
        return []

def draw_tortoise(surf, cx, cy, scale=1.0, fed=False):
    frames = _get_tort_frames(scale)
    if frames:
        n_walk = len(frames) - 1
        if fed:
            img = frames[-1]
        else:
            idx = _ANIMAL_FRAME_OVERRIDE if _ANIMAL_FRAME_OVERRIDE is not None else (pygame.time.get_ticks() // 400) % n_walk
            img = frames[idx]
        w, h = img.get_size()
        surf.blit(img, (cx - w // 2, cy - h))
        return
    s = _s(scale)
    pygame.draw.ellipse(surf,(80,100,50),(cx-6*s,cy-8*s,12*s,6*s))
    pygame.draw.circle(surf,(60,90,40),(cx-5*s,cy-5*s),2*s)

_HEDGEHOG_CACHE: dict = {}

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

def _key_white(surf):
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

_HEDGEHOG_WALK_FILES = ["animals/hedgehog/hed1.png", "animals/hedgehog/hed2.png", "animals/hedgehog/hed3.png"]

def _get_hedgehog_frames(scale):
    target_h = max(8, int(114 * scale))
    if target_h in _HEDGEHOG_CACHE:
        return _HEDGEHOG_CACHE[target_h]
    try:
        frames = []
        for fname in _HEDGEHOG_WALK_FILES:
            img = pygame.image.load(fname).convert_alpha()
            tw = max(1, int(img.get_width() * target_h / img.get_height()))
            frames.append(pygame.transform.smoothscale(img, (tw, target_h)))
        frames = _normalize_horizontal(frames)
        _HEDGEHOG_CACHE[target_h] = frames
        return frames
    except Exception:
        _HEDGEHOG_CACHE[target_h] = []
        return []

def draw_hedgehog(surf, cx, cy, scale=1.0, fed=False):
    frames = _get_hedgehog_frames(scale)
    if frames:
        if fed:
            img = frames[-1]
        else:
            idx = _ANIMAL_FRAME_OVERRIDE if _ANIMAL_FRAME_OVERRIDE is not None else (pygame.time.get_ticks() // 250) % len(frames)
            img = frames[idx]
        w, h = img.get_size()
        surf.blit(img, (cx - w // 2, cy - h))
        return
    # fallback procedural
    s = _s(scale)
    SPINE,FUR,FACE=(80,60,30),(160,120,80),(220,180,140)
    for ang in range(0,200,18):
        r = math.radians(ang)
        pygame.draw.line(surf,SPINE,(cx,cy-8*s),(int(cx+8*s*math.cos(r)),int(cy-8*s+8*s*math.sin(r))),max(1,s))
    pygame.draw.ellipse(surf,FUR,(cx-5*s,cy-10*s,10*s,8*s))
    pygame.draw.ellipse(surf,FACE,(cx-2*s,cy-12*s,6*s,5*s))
    pygame.draw.circle(surf,(80,40,20),(cx+3*s,cy-11*s),s)
    pygame.draw.circle(surf,(20,10,0),(cx+s,cy-13*s),s)

_MONKEY_CACHE: dict = {}

def _get_monkey_frames(scale):
    target_h = max(8, int(120 * scale))
    if target_h in _MONKEY_CACHE:
        return _MONKEY_CACHE[target_h]
    try:
        raw = pygame.image.load("animals/monkey/monkey_sheet.png")
        sheet = raw.convert_alpha() if pygame.display.get_surface() else raw
        full_w = sheet.get_width()
        fw = full_w // 5
        y0, content_h = 285, 382   # crop to actual gorilla content rows
        frames = []
        for i in range(5):
            cell = sheet.subsurface((i * fw, y0, fw, content_h))
            tw = max(1, int(fw * target_h / content_h))
            frames.append(pygame.transform.smoothscale(cell, (tw, target_h)))
        frames = _normalize_horizontal(frames)
        _MONKEY_CACHE[target_h] = frames
        return frames
    except Exception:
        _MONKEY_CACHE[target_h] = []
        return []

def draw_monkey(surf, cx, cy, scale=1.0, fed=False):
    frames = _get_monkey_frames(scale)
    if frames:
        n = len(frames)
        idx = _ANIMAL_FRAME_OVERRIDE if _ANIMAL_FRAME_OVERRIDE is not None else (pygame.time.get_ticks() // 200) % n
        img = frames[idx % n]
        w, h = img.get_width(), img.get_height()
        surf.blit(img, (cx - w // 2, cy - h))
        if fed:
            s = _s(scale)
            pygame.draw.lines(surf, (60,220,60), False,
                              [(cx-2*s, cy-h-4*s), (cx, cy-h-2*s), (cx+4*s, cy-h-6*s)], 2)
    else:
        s = _s(scale)
        DK = (40, 30, 25)
        pygame.draw.ellipse(surf, DK, (cx-7*s, cy-18*s, 14*s, 12*s))
        pygame.draw.circle(surf, DK, (cx, cy-22*s), 5*s)
        if fed:
            pygame.draw.lines(surf,(60,220,60),False,[(cx-2*s,cy-32*s),(cx,cy-29*s),(cx+4*s,cy-35*s)],2)

_LEOPARD_CACHE: dict = {}
_LEOPARD_FED_FILE = "animals/leopard/leopard-fed.png"

def _get_leopard_frames(scale):
    target_h = max(8, int(120 * scale))
    if target_h in _LEOPARD_CACHE:
        return _LEOPARD_CACHE[target_h]
    try:
        raw = pygame.image.load("animals/leopard/leopard_sheet.png")
        sheet = raw.convert_alpha() if pygame.display.get_surface() else raw
        fw = sheet.get_width() // 3
        y0, content_h = 247, 482   # crop to actual leopard content rows
        frames = []
        for i in range(3):
            cell = sheet.subsurface((i * fw, y0, fw, content_h))
            tw = max(1, int(fw * target_h / content_h))
            frames.append(pygame.transform.smoothscale(cell, (tw, target_h)))
        fed_raw = pygame.image.load(_LEOPARD_FED_FILE).convert_alpha()
        fw2, fh2 = fed_raw.get_size()
        tw2 = max(1, int(fw2 * target_h / fh2))
        frames.append(pygame.transform.smoothscale(fed_raw, (tw2, target_h)))
        _LEOPARD_CACHE[target_h] = frames
        return frames
    except Exception:
        _LEOPARD_CACHE[target_h] = []
        return []

def draw_leopard(surf, cx, cy, scale=1.0, fed=False):
    frames = _get_leopard_frames(scale)
    if frames:
        if fed and len(frames) >= 4:
            img = frames[-1]
        else:
            n = len(frames) - 1 if len(frames) >= 4 else len(frames)
            idx = _ANIMAL_FRAME_OVERRIDE if _ANIMAL_FRAME_OVERRIDE is not None else (pygame.time.get_ticks() // 250) % max(1, n)
            img = frames[idx % max(1, n)]
        w, h = img.get_width(), img.get_height()
        surf.blit(img, (cx - w // 2, cy - h + 4))
    else:
        s = _s(scale)
        OR, SP = (200, 130, 30), (80, 50, 10)
        pygame.draw.ellipse(surf, OR, (cx-6*s, cy-12*s, 12*s, 8*s))
        for i in range(4): pygame.draw.circle(surf, SP, (cx-4*s+i*3*s, cy-10*s), s)
        pygame.draw.circle(surf, OR, (cx+4*s, cy-16*s), 4*s)
        if fed:
            pygame.draw.lines(surf,(60,220,60),False,[(cx-2*s,cy-26*s),(cx,cy-23*s),(cx+4*s,cy-29*s)],2)

_GORILLA_CACHE: dict = {}
_GORILLA_WALK_FILES = ["animals/gorilla/gori01.png", "animals/gorilla/gori04.png", "animals/gorilla/gori02.png"]
_GORILLA_FED_FILE   = "animals/gorilla/gori03.png"

def _get_gorilla_frames(scale):
    target_h = max(8, int(120 * scale))
    if target_h in _GORILLA_CACHE:
        return _GORILLA_CACHE[target_h]
    try:
        frames = []
        for fname in _GORILLA_WALK_FILES:
            img = pygame.image.load(fname).convert_alpha()
            _key_white(img)
            tw = max(1, int(img.get_width() * target_h / img.get_height()))
            frames.append(pygame.transform.smoothscale(img, (tw, target_h)))
        frames = _normalize_horizontal(frames)
        fed_img = pygame.image.load(_GORILLA_FED_FILE).convert_alpha()
        _key_white(fed_img)
        tw = max(1, int(fed_img.get_width() * target_h / fed_img.get_height()))
        frames.append(pygame.transform.smoothscale(fed_img, (tw, target_h)))
        _GORILLA_CACHE[target_h] = frames
        return frames
    except Exception:
        _GORILLA_CACHE[target_h] = []
        return []

def draw_gorilla(surf, cx, cy, scale=1.0, fed=False):
    frames = _get_gorilla_frames(scale)
    if frames:
        n_walk = len(frames) - 1
        if fed:
            img = frames[-1]
        else:
            idx = _ANIMAL_FRAME_OVERRIDE if _ANIMAL_FRAME_OVERRIDE is not None else (pygame.time.get_ticks() // 280) % n_walk
            img = frames[idx]
        w, h = img.get_size()
        surf.blit(img, (cx - w // 2, cy - h + 5))

# ── Zebra ──────────────────────────────────────────────────────────────────────
_ZEBRA_CACHE: dict = {}  # cleared for resize
_ZEBRA_WALK_FILES = ["animals/zebra/zebra001.png", "animals/zebra/zebra2.png"]
_ZEBRA_FED_FILE   = "animals/zebra/zerba-fed.png"

def _get_zebra_frames(scale):
    target_h = max(8, int(124 * scale))
    if target_h in _ZEBRA_CACHE:
        return _ZEBRA_CACHE[target_h]
    try:
        frames = []
        for fname in _ZEBRA_WALK_FILES + [_ZEBRA_FED_FILE]:
            img = pygame.image.load(fname).convert_alpha()
            _key_white(img)
            img = _autocrop(img)
            tw = max(1, int(img.get_width() * target_h / img.get_height()))
            frames.append(pygame.transform.smoothscale(img, (tw, target_h)))
        _ZEBRA_CACHE[target_h] = frames
        return frames
    except Exception:
        _ZEBRA_CACHE[target_h] = []
        return []

def draw_zebra(surf, cx, cy, scale=1.0, fed=False):
    frames = _get_zebra_frames(scale)
    if frames:
        n_walk = len(frames) - 1
        if fed:
            img = frames[-1]
        else:
            idx = _ANIMAL_FRAME_OVERRIDE if _ANIMAL_FRAME_OVERRIDE is not None else (pygame.time.get_ticks() // 250) % n_walk
            img = frames[idx]
        w, h = img.get_size()
        surf.blit(img, (cx - w // 2, cy - h))

# ── Boar ───────────────────────────────────────────────────────────────────────
_BOAR_CACHE: dict = {}  # reset when base_h changes
_BOAR_WALK_FILES = ["animals/boar/boar1.png", "animals/boar/boar2.png", "animals/boar/boar3.png", "animals/boar/boar4.png"]
_BOAR_FED_FILE   = "animals/boar/boar-fed.png"

_OSTRICH_CACHE: dict = {}
_OSTRICH_WALK_FILES = ["animals/ostrich/ost3.png", "animals/ostrich/ost2.png", "animals/ostrich/ost1.png"]
_OSTRICH_FED_FILE   = "animals/ostrich/ostrich-fed.png"

def _get_boar_frames(scale):
    target_h = max(8, int(180 * scale))
    if target_h in _BOAR_CACHE:
        return _BOAR_CACHE[target_h]
    try:
        frames = []
        for fname in _BOAR_WALK_FILES + [_BOAR_FED_FILE]:
            img = pygame.image.load(fname).convert_alpha()
            _key_white(img)
            img = _autocrop(img)
            tw = max(1, int(img.get_width() * target_h / img.get_height()))
            frames.append(pygame.transform.smoothscale(img, (tw, target_h)))
        _BOAR_CACHE[target_h] = frames
        return frames
    except Exception:
        _BOAR_CACHE[target_h] = []
        return []

def draw_boar(surf, cx, cy, scale=1.0, fed=False):
    frames = _get_boar_frames(scale)
    if frames:
        n_walk = len(frames) - 1
        if fed:
            img = frames[-1]
        else:
            idx = _ANIMAL_FRAME_OVERRIDE if _ANIMAL_FRAME_OVERRIDE is not None else (pygame.time.get_ticks() // 220) % n_walk
            img = frames[idx]
        w, h = img.get_size()
        surf.blit(img, (cx - w // 2, cy - h))

def _get_ostrich_frames(scale):
    target_h = max(8, int(156 * scale))
    if target_h in _OSTRICH_CACHE:
        return _OSTRICH_CACHE[target_h]
    try:
        frames = []
        for fname in _OSTRICH_WALK_FILES + [_OSTRICH_FED_FILE]:
            img = pygame.image.load(fname).convert_alpha()
            _key_white(img)
            img = _autocrop(img)
            tw = max(1, int(img.get_width() * target_h / img.get_height()))
            frames.append(pygame.transform.smoothscale(img, (tw, target_h)))
        _OSTRICH_CACHE[target_h] = frames
        return frames
    except Exception:
        _OSTRICH_CACHE[target_h] = []
        return []

def draw_ostrich(surf, cx, cy, scale=1.0, fed=False):
    frames = _get_ostrich_frames(scale)
    if frames:
        n_walk = len(frames) - 1
        if fed:
            img = frames[-1]
        else:
            idx = _ANIMAL_FRAME_OVERRIDE if _ANIMAL_FRAME_OVERRIDE is not None else (pygame.time.get_ticks() // 200) % n_walk
            img = frames[idx]
        w, h = img.get_size()
        surf.blit(img, (cx - w // 2, cy - h))

# ── Goat ───────────────────────────────────────────────────────────────────────
_GOAT_CACHE: dict = {}
_GOAT_WALK_FILES = ["animals/goat/goat001.png", "animals/goat/goat002.png", "animals/goat/goat003.png"]
_GOAT_FED_FILE   = "animals/goat/goatfed.png"

def _get_goat_frames(scale):
    target_h = max(8, int(138 * scale))
    if target_h in _GOAT_CACHE:
        return _GOAT_CACHE[target_h]
    try:
        frames = []
        for fname in _GOAT_WALK_FILES + [_GOAT_FED_FILE]:
            img = pygame.image.load(fname).convert_alpha()
            _key_white(img)
            img = _autocrop(img)
            tw = max(1, int(img.get_width() * target_h / img.get_height()))
            frames.append(pygame.transform.smoothscale(img, (tw, target_h)))
        _GOAT_CACHE[target_h] = frames
        return frames
    except Exception:
        _GOAT_CACHE[target_h] = []
        return []

def draw_goat(surf, cx, cy, scale=1.0, fed=False):
    frames = _get_goat_frames(scale)
    if frames:
        n_walk = len(frames) - 1
        if fed:
            img = frames[-1]
        else:
            idx = _ANIMAL_FRAME_OVERRIDE if _ANIMAL_FRAME_OVERRIDE is not None else (pygame.time.get_ticks() // 250) % max(1, n_walk)
            img = frames[idx]
        w, h = img.get_size()
        surf.blit(img, (cx - w // 2, cy - h))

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
}
ALL_ANIMALS = ["lion","elephant","giraffe","horse","parrot","rooster",
               "penguins","rabbit","bear","peacock","hippo","hedgehog","leopard","kangaroo","flamingo","tortoise","gorilla",
               "zebra","boar","ostrich","panda","goat"]

_BIG_ANIMALS = frozenset({"elephant", "leopard", "lion", "giraffe", "peacock", "bear", "hippo", "horse", "kangaroo", "gorilla", "zebra", "ostrich", "panda"})  # drawn 2× larger at feeders

# Measured pixel half-widths (cx to rightmost pixel) at each animal's draw scale
_ANIMAL_HALF_W = {
    "bear": 121, "ostrich": 85, "horse": 38, "panda": 55, "gorilla": 49,
    "lion": 47, "kangaroo": 48, "peacock": 41, "hippo": 41, "elephant": 63,
    "zebra": 58, "leopard": 61, "giraffe": 32, "penguins": 42, "boar": 40,
    "parrot": 27, "goat": 34, "rooster": 36, "hedgehog": 31, "rabbit": 28,
    "tortoise": 32, "flamingo": 31, "monkey": 34,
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

BG_FNS = {"savannah": _draw_bg_savannah, "jungle": _draw_bg_jungle, "safari": _draw_bg_safari}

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
    x = -(scroll_x % iw)
    while x < SCREEN_W:
        surf.blit(_GROUND_IMG, (x, blit_y))
        x += iw

_TREETOPS_IMG = None
_TREETOPS_FLIP = None
_HUD_H = 182  # bottom of HUD panel

_DIM_SURF = None
_BOOST_DARK_SURF = None
_BOOST_FLASH_SURF = None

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

def _get_boost_flash():
    global _BOOST_FLASH_SURF
    if _BOOST_FLASH_SURF is None:
        _BOOST_FLASH_SURF = pygame.Surface((SCREEN_W, SCREEN_H))
        _BOOST_FLASH_SURF.fill((220, 240, 255))
    return _BOOST_FLASH_SURF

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

_GRASS_STRIP_CACHE = {}   # key "img" → Surface, "bottom_y" → int

def _get_grass_strip():
    if "img" not in _GRASS_STRIP_CACHE:
        try:
            raw = pygame.image.load("animals/platforms/grass.png").convert_alpha()
            # key out near-black background
            import numpy as np
            arr3 = pygame.surfarray.array3d(raw)
            arr_a = pygame.surfarray.array_alpha(raw)
            dark = (arr3[:,:,0].astype(np.int16) + arr3[:,:,1].astype(np.int16) + arr3[:,:,2].astype(np.int16)) < 30
            arr_a[dark] = 0
            pygame.surfarray.blit_array(raw, arr3)
            pa = pygame.surfarray.pixels_alpha(raw)
            pa[:] = arr_a
            del pa
            _GRASS_STRIP_CACHE["img"] = raw
        except Exception:
            _GRASS_STRIP_CACHE["img"] = None
    return _GRASS_STRIP_CACHE.get("img")

def draw_ground_strip(surf, cam_x, ground_y, world_w, theme):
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

def _load_nick_assets():
    global _NICKNAME_SIGN_IMG, _EMOJI_CELLS
    if not pygame.display.get_surface():
        return
    if _NICKNAME_SIGN_IMG is None:
        try:
            _NICKNAME_SIGN_IMG = pygame.image.load("animals/misc/nickname.png").convert_alpha()
        except Exception:
            pass
    if not _EMOJI_CELLS:
        try:
            raw = pygame.image.load("animals/misc/emojis.png")
            rw, rh = raw.get_size()
            cw, ch = rw // 5, rh // 2
            for row in range(2):
                for col in range(5):
                    cell = raw.subsurface(pygame.Rect(col * cw, row * ch, cw, ch)).copy()
                    scaled = pygame.transform.smoothscale(cell, (90, 90))
                    final = scaled.convert_alpha()
                    # Remove white background
                    if _HAS_NUMPY:
                        try:
                            arr = pygame.surfarray.pixels3d(final)
                            alp = pygame.surfarray.pixels_alpha(final)
                            white = (arr[:,:,0] > 230) & (arr[:,:,1] > 230) & (arr[:,:,2] > 230)
                            alp[white] = 0
                            del arr, alp
                        except Exception:
                            final.set_colorkey((255, 255, 255))
                    else:
                        final.set_colorkey((255, 255, 255))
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
        self._super_jumped = False
        self.w, self.h = 28, 42
        self._jump_launch_timer = 0
        self._land_timer = 0
        self._duck_timer = 0

    def rect(self):
        return pygame.Rect(int(self.x)-self.w//2, int(self.y)-self.h, self.w, self.h)

    def vel_x(self, base_speed=PLAYER_SPEED):
        spd = base_speed * (2.0 if self.speed_boost_timer > 0 else 1.0)
        return spd if self.state in (self.RUNNING, self.JUMPING) else 0.0

    def jump(self):
        if self.on_ground and self.state not in (self.FEEDING, self.DEAD):
            self.vel_y = JUMP_VEL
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

    def draw(self, surf, cam_x):
        sx = int(self.x - cam_x)
        sy = int(self.y)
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
        "name": "Savannah", "theme": "savannah",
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
        "name": "Jungle", "theme": "jungle",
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
        "name": "Safari Grand Tour", "theme": "safari",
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
]

# ─── HUD font wrapper ──────────────────────────────────────────────────────────
def _pixel_text(surf, text, x, y, size, color, font_cache={}, right=False, center=False):
    key = ("mono", size)
    if key not in font_cache:
        font_cache[key] = pygame.font.SysFont("monospace", size, bold=True)
    f = font_cache[key]
    img = f.render(text, True, color)
    if right:
        x -= img.get_width()
    elif center:
        x -= img.get_width() // 2
    surf.blit(img, (x, y))

def draw_heart(surf, cx, cy, filled):
    col = C['heart_on'] if filled else C['heart_off']
    pygame.draw.circle(surf, col, (cx-5, cy-2), 6)
    pygame.draw.circle(surf, col, (cx+5, cy-2), 6)
    pygame.draw.polygon(surf, col, [(cx-12,cy-2),(cx+12,cy-2),(cx,cy+10)])

# ─── Leaderboard (local file) ─────────────────────────────────────────────────
_SCORES_PATH = os.path.expanduser("~/.jungle_game/scores.json")

def _load_scores() -> dict:
    if _IS_WEB:
        return {"alltime": [], "daily": {}}
    try:
        with open(_SCORES_PATH) as f:
            return json.load(f)
    except Exception:
        return {"alltime": [], "daily": {}}

def _save_score(name: str, emoji_idx: int, score: int):
    """Append to all-time and today's daily leaderboard, keep top 10 each."""
    today = datetime.date.today().isoformat()
    entry = {"name": name, "emoji": emoji_idx, "score": score, "date": today}
    if _IS_WEB:
        return  # no local file system in browser
    data = _load_scores()
    data.setdefault("alltime", []).append(entry)
    data["alltime"] = sorted(data["alltime"], key=lambda e: e["score"], reverse=True)[:10]
    data.setdefault("daily", {})[today] = sorted(
        data["daily"].get(today, []) + [entry],
        key=lambda e: e["score"], reverse=True)[:10]
    try:
        os.makedirs(os.path.dirname(_SCORES_PATH), exist_ok=True)
        with open(_SCORES_PATH, "w") as f:
            json.dump(data, f)
    except Exception:
        pass

# ─── Game ─────────────────────────────────────────────────────────────────────
class Game:
    MENU, PLAYING, LEVEL_DONE, GAME_OVER, VICTORY, SETTINGS, INTRO, RESULTS = \
        "menu","play","lvldone","over","win","settings","intro","results"

    def __init__(self):
        self.screen = pygame.display.set_mode((SCREEN_W, SCREEN_H))
        pygame.display.set_caption("Zoo Keeper's Rescue & Feast")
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
        self._lb_alltime: list = []        # [{"name","emoji","score","date"}, ...]
        self._lb_daily: list   = []

        # Always start at MENU
        self.state = self.MENU
        self._prev_state = self.MENU

        self._load_level(0)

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

        # Ensure at least 20 feeder slots, generating extras if needed
        _TARGET_N = 20
        _STEP = 900
        if len(self.feeders) < _TARGET_N:
            _extra = _TARGET_N - len(self.feeders)
            _last_x = max((f.x for f in self.feeders), default=200.0)
            for _i in range(_extra):
                _x = _last_x + _STEP * (_i + 1)
                _y = 610.0 if _i % 2 == 0 else 570.0
                self.platforms.append(pygame.Rect(int(_x) - 130, int(_y), 260, 18))
                self.pstyles.append(["dirt", "rock", "log"][_i % 3])
                self.feeders.append(FeedingStation(_x, _y, "?"))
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

        self.coins     = [Coin(c[0], c[1]) for c in ld["coins"]]
        self._next_shine_tick = self.tick + random.randint(180, 420)
        self.fed_here  = 0
        self.consecutive_feeds = 0
        self.max_streak = 0
        self.bonus_messages = []      # [(text, frames_left, color), ...]
        self.level_timer = 120 * 60   # 2 minutes at 60 fps
        self.rocket_coins = []        # list of [x, y, collected]
        self._rc_spawn_times = [90 * 60, 60 * 60, 30 * 60]  # level_timer values at which to spawn
        self._rc_spawned = [False, False, False]
        self._boost_t = 0.0       # 0 = normal, 1 = full boost (drives smooth transition)
        self._boost_flash = 0     # frames of white flash remaining
        self._boost_prev = False  # boost state last frame
        self.fast_food_timer = 0
        self._ff_t = 0.0          # smooth pink fade 0→1
        self.burger_coins = []    # [x, y, collected]
        self._bc_spawn_times = [30 * 60, random.randint(55, 75) * 60]
        self._bc_spawned = [False, False]
        self.time_coins = []      # [x, y, collected]
        self._tc_spawn_time = random.randint(10, 40) * 60
        self._tc_spawned = False
        self._time_up_exit_set = False
        _speed_by_level = [3.2, 4.2, 5.5]
        self.level_speed = _speed_by_level[min(idx, len(_speed_by_level)-1)]
        self.last_safe_x = float(ld["spawn_x"])
        self.last_safe_y = float(ld["ground_y"])
        self.exit_sign_x = ld["exit_x"] - 60
        if self.state != self.MENU:
            self._play_level_music(idx)
            self.state = self.INTRO
            self._intro_timer = 180   # 3 seconds at 60 fps

    def _extend_level(self, n=5):
        import random as _rnd
        _STEP = 900
        _last_x = max((f.x for f in self.feeders), default=200.0)
        _all = list(ANIMAL_INFO.keys())
        _tail = [f.animal_id for f in self.feeder_order[-2:]]
        new_feeders = []
        for i in range(n):
            _x = _last_x + _STEP * (i + 1)
            _y = 610.0 if i % 2 == 0 else 570.0
            self.platforms.append(pygame.Rect(int(_x) - 130, int(_y), 260, 18))
            self.pstyles.append(["dirt", "rock", "log"][i % 3])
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

    def _handle_tap(self):
        p = self.player
        if self.state == self.MENU:
            self.menu_music.stop()
            self._menu_music_playing = False
            self._play_level_music(self.level_idx)
            self.state = self.PLAYING
            return
        if self.state == self.LEVEL_DONE:
            if self.level_idx < len(LEVELS)-1:
                self.level_idx += 1
                self._load_level(self.level_idx)
                self.state = self.PLAYING
            else:
                self._stop_level_music()
                self.state = self.VICTORY
            return
        if self.state in (self.GAME_OVER, self.VICTORY, self.RESULTS):
            self._go_to_results()
            return
        if self.state != self.PLAYING:
            return
        if getattr(self, '_time_up_exit_set', False):
            return  # no input after time expires — player auto-walks to exit
        if p.state == p.DEAD or p.state == p.FEEDING:
            return
        now = pygame.time.get_ticks()
        if p.state == p.JUMPING and not p._super_jumped and (now - self._last_space_ms) < 300:
            p.vel_y = SUPER_JUMP_VEL
            p._super_jumped = True
            self._play_sfx("jump")
        elif p.on_ground:
            p._super_jumped = False
            self._last_space_ms = now
            p.jump()
            self._play_sfx("jump")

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
                self.consecutive_feeds += 1
                if self.consecutive_feeds > self.max_streak:
                    self.max_streak = self.consecutive_feeds
                if self.consecutive_feeds == 10:
                    self.score += 2000
                    self.bonus_messages.append(["10 IN A ROW!  +2000", 180, (255, 220, 50)])
                elif self.consecutive_feeds == 3:
                    self.score += 500
                    self.bonus_messages.append(["3 IN A ROW!  +500", 150, (100, 255, 120)])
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

        # Respawn needed
        if p._needs_respawn:
            self.lives -= 1
            if self.lives <= 0:
                self._stop_level_music()
                self.state = self.GAME_OVER
                return
            p.respawn(self.last_safe_x, self.ground_y)
            self.sounds["die"].play()
            self.cam_x = max(0.0, self.last_safe_x - SCREEN_W * 0.28)

        # Hazard collision
        if p.state != p.DEAD and p.invinc == 0:
            pr = p.rect()
            for i, hr in enumerate(self.hazards):
                if pr.colliderect(hr):
                    p.die()
                    self._play_sfx("die")
                    break

        # Track last safe position
        if p.on_ground and p.state != p.DEAD:
            safe = True
            pr = p.rect()
            for hr in self.hazards:
                if pr.colliderect(hr):
                    safe = False; break
            if safe:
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
                # Exit sign just off the right edge of the screen
                self.exit_sign_x = p.x + 768   # 4 seconds of running ahead
                ld["exit_x"] = self.exit_sign_x + 60

        # Level exit — only once timer has expired and player reaches the sign
        if self.level_timer == 0 and self._time_up_exit_set and p.x >= ld["exit_x"]:
            self.state = self.LEVEL_DONE
            self.transition_timer = 180

        # Fast food countdown + transition
        if self.fast_food_timer > 0:
            self.fast_food_timer -= 1
        ff_now = self.fast_food_timer > 0
        self._ff_t = min(1.0, self._ff_t + 0.07) if ff_now else max(0.0, self._ff_t - 0.055)

        # Speed boost countdown + transition
        if p.speed_boost_timer > 0:
            p.speed_boost_timer -= 1
        boost_now = p.speed_boost_timer > 0
        if boost_now and not self._boost_prev:
            self._boost_flash = 20   # enter flash
        elif not boost_now and self._boost_prev:
            self._boost_flash = 16   # exit flash
        self._boost_prev = boost_now
        self._boost_t = min(1.0, self._boost_t + 0.07) if boost_now else max(0.0, self._boost_t - 0.055)
        if self._boost_flash > 0:
            self._boost_flash -= 1

        # Rocket coins: spawn 3 coins at 90s, 60s, 30s remaining
        for _i, _spawn_t in enumerate(self._rc_spawn_times):
            if not self._rc_spawned[_i] and self.level_timer <= _spawn_t and p.speed_boost_timer == 0:
                self.rocket_coins.append([p.x + 320, self.ground_y - 180, False])
                self._rc_spawned[_i] = True
        for _rc in self.rocket_coins:
            if not _rc[2]:
                _rr = pygame.Rect(int(_rc[0]) - 30, int(_rc[1]) - 30, 60, 60)
                if p.rect().colliderect(_rr):
                    _rc[2] = True
                    p.speed_boost_timer = 10 * 60
                    self._play_sfx("coin")

        # Burger coins: spawn 2 coins (Fast Food Mode)
        for _i, _spawn_t in enumerate(self._bc_spawn_times):
            if not self._bc_spawned[_i] and self.level_timer <= _spawn_t and self.fast_food_timer == 0:
                self.burger_coins.append([p.x + 320, self.ground_y - 180, False])
                self._bc_spawned[_i] = True
        for _bc in self.burger_coins:
            if not _bc[2]:
                if p.rect().colliderect(pygame.Rect(int(_bc[0]) - 30, int(_bc[1]) - 30, 60, 60)):
                    _bc[2] = True
                    self.fast_food_timer = 25 * 60
                    self._play_sfx("coin")

        # Time coin: spawn once, adds 25s
        if not self._tc_spawned and self.level_timer <= self._tc_spawn_time:
            self.time_coins.append([p.x + 320, self.ground_y - 180, False])
            self._tc_spawned = True
        for _tc in self.time_coins:
            if not _tc[2]:
                if p.rect().colliderect(pygame.Rect(int(_tc[0]) - 30, int(_tc[1]) - 30, 60, 60)):
                    _tc[2] = True
                    self.level_timer += 25 * 60
                    self._play_sfx("coin")

        # Extend level ahead of player so feeders never run out
        if self.feeder_order and p.x + 2500 > self.feeder_order[-1].x:
            self._extend_level(5)

    def _render_world(self):
        surf = self.screen
        bg_fn = BG_FNS[self.ld["theme"]]
        _parallax = int(self.cam_x * 0.3)
        # Normal background — always drawn first
        if self.level_idx == 0:
            _draw_bg_level1(surf, _parallax, self.ground_y)
            _draw_clouds_l1(surf, int(self.cam_x * 0.12))
        elif self.level_idx == 1:
            _draw_bg_level2(surf, _parallax, self.ground_y)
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
        elif self.level_idx == 1:
            _draw_ground_l2(surf, int(self.cam_x), self.ground_y)
        else:
            draw_ground_strip(surf, self.cam_x, self.ground_y, self.ld["world_w"], self.ld["theme"])
        surf.blit(_get_dim_surf(), (0, 0))
        if self.level_idx == 1 and self._boost_t < 0.9:
            _draw_treetops(surf, int(self.cam_x * 0.45))
        for i,h in enumerate(self.hazards):
            draw_hazard(surf, h, self.htypes[i], self.cam_x, self.tick)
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
        self.player.draw(surf, self.cam_x)
        # Bowls above player only when on the same platform
        for f in self.feeders:
            if abs(int(f.y) - _py) < 10:
                f.draw_bowl(surf, self.cam_x)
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
        # Grass strip — only for levels that use procedural ground
        if self.level_idx not in (0, 1):
            draw_grass_top_layer(surf, self.cam_x, self.ground_y)

    def _render_hud(self):
        surf = self.screen
        # semi-transparent HUD panel
        surf.blit(self._hud_panel, (0,0))
        pygame.draw.line(surf,(80,70,100),(0,182),(SCREEN_W,182),2)
        _pixel_text(surf, f"v{VERSION}", SCREEN_W - 4, 175, 10, (80,80,110), right=True)

        # Score
        _pixel_text(surf,f"Score",SCREEN_W-8,6,14,C['white'],right=True)
        _pixel_text(surf,f"{self.score:05d}",SCREEN_W-8,22,18,C['score_txt'],right=True)

        # Level name centred
        _pixel_text(surf,self.ld["name"],SCREEN_W//2,6,14,(200,200,255),center=True)

        # Bonus streak messages (tick down each render frame)
        self.bonus_messages = [[t, f-1, c] for t, f, c in self.bonus_messages if f > 1]
        for i, (text, frames, col) in enumerate(self.bonus_messages):
            alpha = min(255, frames * 4)
            scale_up = 1.0 + 0.3 * min(1.0, frames / 30.0)
            size = int(22 * scale_up)
            _pixel_text(surf, text, SCREEN_W // 2, 200 + i * 30, size, col, center=True)

        # Speed boost indicator
        p = self.player
        if p.speed_boost_timer > 0:
            _bs = p.speed_boost_timer // 60 + 1
            _bcol = (255, 200, 50) if (self.tick // 10) % 2 == 0 else (255, 140, 0)
            _pixel_text(surf, f"🚀 x2  {_bs}s", SCREEN_W//2, 38, 14, _bcol, center=True)

        # Fast food indicator
        if self.fast_food_timer > 0:
            _fs = self.fast_food_timer // 60 + 1
            _fcol = (255, 80, 200) if (self.tick // 10) % 2 == 0 else (255, 200, 50)
            _pixel_text(surf, f"🍔 x4  {_fs}s", SCREEN_W//2, 54, 14, _fcol, center=True)

        # Countdown timer
        _secs = self.level_timer // 60
        _mins = _secs // 60; _s = _secs % 60
        _tcol = (255, 80, 80) if _secs <= 10 else (255, 220, 60) if _secs <= 30 else C['white']
        _pixel_text(surf, f"{_mins}:{_s:02d}", SCREEN_W//2, 22, 20, _tcol, center=True)

        # Fed count + streak
        streak = self.consecutive_feeds
        streak_col = (255, 220, 50) if streak >= 3 else C['white']
        _pixel_text(surf, f"Fed: {self.fed_here}   Streak: {streak}", 10, 52, 13, streak_col)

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
            "lion": 117, "parrot": 144,
            "elephant": 156, "horse": 156,
            "kangaroo": 150, "rabbit": 138,
            "bear": 144, "tortoise": 144,
            "zebra": 124, "ostrich": 156, "boar": 180, "panda": 144, "parrot": 158, "goat": 138,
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
            _pixel_text(surf, "FEED!", cx2, cy2-8, 16, (255,240,180), center=True)
        else:
            pygame.draw.circle(surf, (80, 60, 30),  (cx2, cy2), r)
            pygame.draw.circle(surf, (160, 130, 70), (cx2, cy2), r, 3)
            _pixel_text(surf, "TAP", cx2, cy2-8, 16, C['white'], center=True)

    def _render_intro(self):
        surf = self.screen
        # Draw level background
        if self.level_idx == 0:
            _draw_bg_level1(surf, 0, self.ground_y)
            _draw_clouds_l1(surf, 0)
            _draw_ground_image(surf, 0, self.ground_y)
        elif self.level_idx == 1:
            _draw_bg_level2(surf, 0, self.ground_y)
            _draw_treetops(surf, 0)
            _draw_ground_l2(surf, 0, self.ground_y)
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
        # Level name + GET READY text
        _pixel_text(surf, f"LEVEL {self.level_idx + 1}", SCREEN_W//2, SCREEN_H//2 - 160, 28,
                    (255,220,60), center=True)
        _pixel_text(surf, self.ld["name"], SCREEN_W//2, SCREEN_H//2 - 126, 18,
                    (200,220,255), center=True)
        # Pulsing GET READY
        pulse = int(200 + 55 * math.sin(self.tick * 0.12))
        _pixel_text(surf, "GET READY!", SCREEN_W//2, SCREEN_H//2 - 88, 22,
                    (pulse, 240, pulse), center=True)
        # Countdown dots
        secs_left = max(0, self._intro_timer // 60) + 1
        for i in range(3):
            col = (255,200,60) if i < secs_left else (60,60,60)
            pygame.draw.circle(surf, col, (SCREEN_W//2 - 24 + i*24, SCREEN_H//2 - 56), 8)

    # ── Login screen ──────────────────────────────────────────────────────────
    # ── Results / Highscore screen ────────────────────────────────────────────

    # Sign image scaled to fit screen width nicely
    _SIGN_W = 430
    _SIGN_H = int(1024 * 430 / 1536)
    _SIGN_X = (SCREEN_W - _SIGN_W) // 2
    _FIELD_X1 = 64
    _FIELD_CY  = 102
    _CIRC_X    = 358
    _CIRC_Y    = 142
    _CIRC_R    = 63

    def _go_to_results(self):
        scores = _load_scores()
        today = datetime.date.today().isoformat()
        self._lb_alltime = scores.get("alltime", [])
        self._lb_daily   = scores.get("daily", {}).get(today, [])
        self._result_name = ""
        self._result_submitted = False
        self.state = self.RESULTS

    def _submit_result(self):
        name = self._result_name.strip()
        if not name:
            return
        _save_score(name, self._result_emoji, self._result_score)
        self._result_submitted = True
        # Reload leaderboards
        scores = _load_scores()
        today = datetime.date.today().isoformat()
        self._lb_alltime = scores.get("alltime", [])
        self._lb_daily   = scores.get("daily", {}).get(today, [])

    def _handle_results_key(self, ev):
        if self._result_submitted:
            if ev.key in (pygame.K_SPACE, pygame.K_RETURN):
                self._restart_from_results()
            return
        if ev.key == pygame.K_BACKSPACE:
            self._result_name = self._result_name[:-1]
        elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self._submit_result()
        elif ev.unicode and len(self._result_name) < 12 and ev.unicode.isprintable():
            self._result_name += ev.unicode

    def _handle_results_click(self, pos):
        x, y = pos
        if self._result_submitted:
            self._restart_from_results()
            return
        # Emoji circle click → cycle
        sign_y = 70
        ecx = self._SIGN_X + self._CIRC_X
        ecy = sign_y + self._CIRC_Y
        if math.hypot(x - ecx, y - ecy) < self._CIRC_R + 10:
            self._result_emoji = (self._result_emoji + 1) % 10
            return
        # Submit button
        if 100 <= x <= 380 and 395 <= y <= 435 and self._result_name.strip():
            self._submit_result()
            return
        # Skip / play again
        if 100 <= x <= 380 and 445 <= y <= 480:
            self._restart_from_results()

    def _restart_from_results(self):
        self._stop_level_music()
        self.lives = 3; self.score = 0; self.level_idx = 0; self.fed_total = 0
        self._used_animals = set()
        self._load_level(0)
        self.state = self.MENU

    def _render_results(self):
        _load_nick_assets()
        surf = self.screen
        won = getattr(self, '_result_won', False)

        # Background
        if self._menu_bg:
            surf.blit(self._menu_bg, (0, 0))
        else:
            _draw_bg_savannah(surf, 0, self.tick)
        dim = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 150))
        surf.blit(dim, (0, 0))

        # Score header
        if won:
            _pixel_text(surf, "YOU WIN!", SCREEN_W//2, 18, 26, (255, 220, 50), center=True)
        else:
            _pixel_text(surf, "GAME OVER", SCREEN_W//2, 18, 26, (255, 80, 80), center=True)
        _pixel_text(surf, f"Score: {self._result_score:,}", SCREEN_W//2, 50, 20, (255, 240, 160), center=True)

        sign_y = 70

        if not self._result_submitted:
            # Show the wooden sign with name field + emoji
            if _NICKNAME_SIGN_IMG:
                scaled = pygame.transform.smoothscale(_NICKNAME_SIGN_IMG, (self._SIGN_W, self._SIGN_H))
                surf.blit(scaled, (self._SIGN_X, sign_y))
            else:
                pygame.draw.rect(surf, (100,70,30), (self._SIGN_X, sign_y, self._SIGN_W, self._SIGN_H), border_radius=10)

            # Emoji in the circle
            if _EMOJI_CELLS and 0 <= self._result_emoji < len(_EMOJI_CELLS):
                ecx = self._SIGN_X + self._CIRC_X
                ecy = sign_y + self._CIRC_Y
                ew = self._CIRC_R * 2 - 6
                emoji_sc = pygame.transform.smoothscale(_EMOJI_CELLS[self._result_emoji], (ew, ew))
                surf.blit(emoji_sc, (ecx - ew//2, ecy - ew//2))

            # Text in beige field
            field_x = self._SIGN_X + self._FIELD_X1 + 5
            field_y = sign_y + self._FIELD_CY - 9
            cursor = "|" if (self.tick // 30) % 2 == 0 else ""
            _pixel_text(surf, self._result_name + cursor, field_x, field_y, 16, (55, 35, 10))

            prompt_y = sign_y + self._SIGN_H + 6
            _pixel_text(surf, "You did it! What's your name?", SCREEN_W//2, prompt_y, 13, (255, 240, 160), center=True)

            # Submit button
            can = bool(self._result_name.strip())
            bcol = (40, 120, 40) if can else (50, 50, 60)
            bcol2 = (120, 200, 120) if can else (80, 80, 90)
            pygame.draw.rect(surf, bcol, (100, 395, 280, 38), border_radius=8)
            pygame.draw.rect(surf, bcol2, (100, 395, 280, 38), 2, border_radius=8)
            _pixel_text(surf, "Save to Highscore", SCREEN_W//2, 407, 15,
                        (200, 255, 200) if can else (100, 100, 110), center=True)

            # Skip
            _pixel_text(surf, "Skip → Play Again", SCREEN_W//2, 448, 13, (160, 160, 200), center=True)
        else:
            # Submitted — show emoji + name
            if _EMOJI_CELLS and 0 <= self._result_emoji < len(_EMOJI_CELLS):
                ew = 70
                emoji_sc = pygame.transform.smoothscale(_EMOJI_CELLS[self._result_emoji], (ew, ew))
                surf.blit(emoji_sc, (SCREEN_W//2 - ew//2, sign_y))
            _pixel_text(surf, self._result_name, SCREEN_W//2, sign_y + 78, 18, (255, 230, 120), center=True)
            _pixel_text(surf, "Saved!", SCREEN_W//2, sign_y + 100, 14, (120, 255, 120), center=True)

        # ── Leaderboards ──────────────────────────────────────────────────────
        lb_y = 450 if not self._result_submitted else sign_y + 120

        # Daily
        _pixel_text(surf, "Today's Best", SCREEN_W//2, lb_y, 14, (255, 200, 80), center=True)
        lb_y += 18
        if self._lb_daily:
            for i, e in enumerate(self._lb_daily[:5]):
                eidx = e.get("emoji", 0)
                esurf = None
                if _EMOJI_CELLS and 0 <= eidx < len(_EMOJI_CELLS):
                    esurf = pygame.transform.smoothscale(_EMOJI_CELLS[eidx], (20, 20))
                ex = SCREEN_W//2 - 100
                if esurf:
                    surf.blit(esurf, (ex, lb_y))
                _pixel_text(surf, f"{e['name']}  {e['score']:,}", ex + 26, lb_y + 2, 12, (220, 220, 200))
                lb_y += 18
        else:
            _pixel_text(surf, "No entries yet", SCREEN_W//2, lb_y, 11, (140, 140, 140), center=True)
            lb_y += 18

        lb_y += 6
        # All-time
        _pixel_text(surf, "All-Time Best", SCREEN_W//2, lb_y, 14, (255, 200, 80), center=True)
        lb_y += 18
        if self._lb_alltime:
            for i, e in enumerate(self._lb_alltime[:5]):
                eidx = e.get("emoji", 0)
                esurf = None
                if _EMOJI_CELLS and 0 <= eidx < len(_EMOJI_CELLS):
                    esurf = pygame.transform.smoothscale(_EMOJI_CELLS[eidx], (20, 20))
                ex = SCREEN_W//2 - 100
                if esurf:
                    surf.blit(esurf, (ex, lb_y))
                _pixel_text(surf, f"{e['name']}  {e['score']:,}", ex + 26, lb_y + 2, 12, (220, 220, 200))
                lb_y += 18
        else:
            _pixel_text(surf, "No entries yet", SCREEN_W//2, lb_y, 11, (140, 140, 140), center=True)

        _pixel_text(surf, "SPACE / TAP to play again", SCREEN_W//2, SCREEN_H - 18, 12, (160, 200, 255), center=True)

    def _render_menu(self):
        surf = self.screen

        # ── Start looping menu music once ─────────────────────────────────────
        if not self._menu_music_playing and not self.music_muted:
            if self._active_lvl_music is not None:
                self._stop_level_music()
            self.menu_music.play(loops=-1)
            self._menu_music_playing = True

        # ── Background ────────────────────────────────────────────────────────
        if not hasattr(self, '_menu_bg'):
            try:
                self._menu_bg = pygame.image.load('animals/ui/menu_bg.jpg').convert()
            except Exception:
                self._menu_bg = None
        if self._menu_bg:
            surf.blit(self._menu_bg, (0, 0))
        else:
            _draw_bg_savannah(surf, 0, self.tick)

        # ── Floating title logo ────────────────────────────────────────────────
        if not hasattr(self, '_title_logo'):
            try:
                self._title_logo = pygame.image.load('animals/ui/title_logo.png').convert_alpha()
            except Exception:
                self._title_logo = None
        if self._title_logo:
            logo = self._title_logo
            float_y = int(8 * math.sin(self.tick * 0.04))
            x = (SCREEN_W - logo.get_width()) // 2
            surf.blit(logo, (x, 40 + float_y))

        # ── Zookeeper standing image ───────────────────────────────────────────
        if self._zk_menu_img is None:
            try:
                self._zk_menu_img = pygame.image.load('animals/zookeeper/zookeeper_menu.png').convert_alpha()
            except Exception:
                self._zk_menu_img = False
        if self._zk_menu_img:
            zk = self._zk_menu_img
            zk_x = (SCREEN_W - zk.get_width()) // 2
            zk_y = SCREEN_H - zk.get_height() - 20
            surf.blit(zk, (zk_x, zk_y))

        # Bottom "press space" prompt
        panel = pygame.Surface((480, 70), pygame.SRCALPHA)
        panel.fill((10, 8, 20, 200))
        surf.blit(panel, (0, SCREEN_H - 70))
        _pixel_text(surf, "Press SPACE / TAP to START", SCREEN_W//2, SCREEN_H - 58, 18, (200, 240, 255), center=True)

        _pixel_text(surf, f"v{VERSION}", SCREEN_W - 6, SCREEN_H - 8, 11, (100,100,130), right=True)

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
        _pixel_text(surf,"SETTINGS",SCREEN_W//2,py+16,22,(255,220,80),center=True)
        pygame.draw.line(surf,(100,80,40),(px+16,py+46),(px+PW-16,py+46),2)

        def _toggle_btn(label, val, y):
            bw,bh = 260,50
            bx2 = (SCREEN_W-bw)//2
            bcol = (40,100,40) if val else (90,40,40)
            pygame.draw.rect(surf,bcol,(bx2,y,bw,bh),border_radius=8)
            pygame.draw.rect(surf,(160,140,60),(bx2,y,bw,bh),2,border_radius=8)
            state_txt = "ON" if val else "OFF"
            state_col = (120,240,120) if val else (240,100,100)
            _pixel_text(surf,f"{label}:  {state_txt}",SCREEN_W//2,y+15,16,state_col,center=True)

        _toggle_btn("Music",  not self.music_muted, py+68)
        _toggle_btn("Effects",not self.sfx_muted,   py+132)

        # restart button
        ry = py+200
        pygame.draw.rect(surf,(100,30,30),(px+PW//2-70,ry,140,44),border_radius=8)
        pygame.draw.rect(surf,(220,80,80),(px+PW//2-70,ry,140,44),2,border_radius=8)
        _pixel_text(surf,"RESTART",SCREEN_W//2,ry+13,16,(255,160,160),center=True)

        # close button
        cy3=py+PH-60
        pygame.draw.rect(surf,(60,50,30),(px+PW//2-60,cy3,120,40),border_radius=8)
        pygame.draw.rect(surf,(180,150,60),(px+PW//2-60,cy3,120,40),2,border_radius=8)
        _pixel_text(surf,"CLOSE",SCREEN_W//2,cy3+12,16,(200,200,200),center=True)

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
        # Restart
        elif px+PW//2-70 <= x <= px+PW//2+70 and py+200 <= y <= py+244:
            self.lives = 3; self.score = 0; self.level_idx = 0; self.fed_total = 0
            self._used_animals = set()
            self._load_level(0)
            self.state = self.PLAYING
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
                        else:
                            pygame.quit(); raise SystemExit
                    if self.state == self.RESULTS:
                        self._handle_results_key(ev)
                    elif ev.key == pygame.K_2:
                        # Dev shortcut: jump straight to level 2
                        self.score = 0; self.level_idx = 1; self.fed_total = 0
                        self._used_animals = set()
                        self._load_level(1)
                        self.state = self.PLAYING
                    elif ev.key == pygame.K_SPACE:
                        if self.state != self.SETTINGS:
                            self._handle_tap()
                if ev.type == pygame.MOUSEBUTTONDOWN:
                    pos = ev.pos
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
                        else:
                            self._handle_tap()
                if ev.type == pygame.FINGERDOWN:
                    _fp = (int(ev.x * SCREEN_W), int(ev.y * SCREEN_H))
                    if self.state == self.RESULTS:
                        self._handle_results_click(_fp)
                    else:
                        self._handle_tap()

            # Transition to RESULTS when game ends
            if self.state in (self.GAME_OVER, self.VICTORY):
                self._result_score = self.score
                self._result_won   = (self.state == self.VICTORY)
                self._stop_level_music()
                self._go_to_results()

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
            elif base == self.MENU or self.state == self.MENU:
                self._render_menu()
            elif base == self.INTRO or self.state == self.INTRO:
                self._render_intro()
            elif base in (self.PLAYING, self.LEVEL_DONE):
                self._render_world()
                self._render_hud()
                self._render_tap_button()
                if base == self.LEVEL_DONE:
                    self._render_overlay(
                        f"LEVEL {self.level_idx+1} CLEAR!",
                        f"Fed {self.fed_here} animals  •  Score: {self.score}",
                        "SPACE / TAP to continue")

            # Settings overlay + gear button
            if self.state not in (self.RESULTS,):
                if self.state == self.SETTINGS:
                    self._render_settings()
                self._render_settings_btn(self.screen)

            # Boost transition flash (full-screen, on top of everything)
            if hasattr(self, '_boost_flash') and self._boost_flash > 0:
                _fl = _get_boost_flash()
                _fl.set_alpha(int(230 * self._boost_flash / 20))
                self.screen.blit(_fl, (0, 0))

            pygame.display.flip()
            await asyncio.sleep(0)

# ─── Entry Point ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    asyncio.run(Game().run())
