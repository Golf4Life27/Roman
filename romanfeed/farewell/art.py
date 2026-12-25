"""The elves go home: a five-minute picture story, drawn frame by frame.

Three houses (living room, kitchen, kid's bedroom), five shots each:

  down     elves sitting up on the shelves wake, climb down ribbons and gather
  pack     they toss their things into little suitcases on the rug
  goodbye  packs on, they wave, tiptoe past a sleeping pet and leave
  sleigh   out of the front door, over the snow and into Santa's sleigh
  fly      the sleigh crosses the moon, everyone waving

Drawn with the workshop's brushes (romanfeed/workshop/art.py) and new
characters of our own: knitted caps with pompoms, long scarves, button coats
in many colours, each elf its own person. They are deliberately not any
brand's elf: no red one-piece suit, no white pointed collar, no doll body or
painted sideways glance, and no brand's name anywhere.
"""
from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass, field

import cairo

from romanfeed.workshop import art as wa
from romanfeed.workshop.art import (
    H, TAU, W, BULBS, Sky, ellipse, fill, fireplace, gift, outline_fill, ph, reindeer, rgb, rrect, sparkle,
    star_path, stroke, text, vignette, warm_light,
)

INK = "#2E1F2B"


def clamp(v, a=0.0, b=1.0):
    return max(a, min(b, v))


def ease(u):
    u = clamp(u)
    return u * u * (3 - 2 * u)


def span(t, a, b):
    """0..1 as t goes a..b."""
    return clamp((t - a) / (b - a))


def lerp(a, b, u):
    return a + (b - a) * u


# --- our elves -----------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Who:
    skin: str
    hair: str
    cap: str
    coat: str
    scarf: str
    boots: str
    style: str        # braids | glasses | beard | curls | plain


CAST = [
    Who("#F7CBA4", "#B5532A", "#2A9D8F", "#F2A33A", "#7D4CC2", "#5A3A6E", "braids"),
    Who("#9C6644", "#2B1A12", "#F2B632", "#3569B8", "#F06C9B", "#6B3E1C", "glasses"),
    Who("#FBD9BC", "#E9E4DA", "#6B4BB5", "#3E9E5F", "#F2B632", "#3A3F58", "beard"),
    Who("#C98B62", "#3B2416", "#F06C9B", "#2A9D8F", "#FFF0D0", "#6B3E1C", "curls"),
    Who("#E9AE84", "#E8873A", "#3569B8", "#A24BA0", "#9BE0C0", "#5A3A6E", "plain"),
    Who("#7C4B30", "#1E1410", "#EE7B3C", "#5DA9E0", "#F9E27D", "#3A3F58", "curls"),
    Who("#F7CBA4", "#F2C94C", "#3E9E5F", "#F06C9B", "#3569B8", "#6B3E1C", "glasses"),
    Who("#E9AE84", "#7A4A24", "#A24BA0", "#F2B632", "#2A9D8F", "#5A3A6E", "braids"),
]


def _limb(cr, x, y, ang, length, col, w, end=None, end_r=12, bend=0.0):
    """A limb hanging from (x, y); ang from straight down, positive to +x."""
    ex, ey = x + length * math.sin(ang), y + length * math.cos(ang)
    mx, my = (x + ex) / 2 + bend * math.cos(ang), (y + ey) / 2 - bend * math.sin(ang)
    for c, ww in ((INK, w + 7), (col, w)):
        cr.move_to(x, y)
        cr.curve_to(mx, my, mx, my, ex, ey)
        stroke(cr, c, ww)
    if end:
        cr.arc(ex, ey, end_r, 0, TAU)
        outline_fill(cr, end, line=INK, width=3.5)
    return ex, ey


def elf(cr, x, y, s, who: Who, t, *, arm_l=0.35, arm_r=0.35, leg_l=0.0, leg_r=0.0, facing=1, tilt=0.0,
        blink=None, look_x=0.0, mouth="smile", hop=0.0, pack=False, shadow=True, off=0.0, sleepy=0.0,
        hold: Callable | None = None, rot=0.0):
    """Feet at (x, y). Arms: radians from straight down, outward and up."""
    cr.save()
    cr.translate(x, y)
    if shadow:
        cr.save()
        cr.scale(s, s * 0.22)
        cr.arc(0, 6, 58 * (1 - clamp(hop / 300, 0, 0.6)), 0, TAU)
        cr.restore()
        fill(cr, "#000000", 0.22)
    cr.translate(0, -hop)
    cr.rotate(rot)
    cr.scale(s * facing, s)
    if pack:                                      # a round backpack with a bedroll, behind the body
        rrect(cr, -78, -150, 92, 92, 26)
        outline_fill(cr, "#B9774A", line=INK)
        rrect(cr, -84, -172, 100, 30, 15)
        outline_fill(cr, who.scarf, line=INK)
        rrect(cr, -70, -112, 34, 40, 8)
        outline_fill(cr, "#9A5E36", line=INK, width=3)
    # legs and boots
    for lx, a in ((-17, leg_l), (17, leg_r)):
        ex, ey = _limb(cr, lx, -62, a, 46, "#4B4560", 17)
        cr.save()
        cr.translate(ex, ey)
        cr.rotate(-a * 0.6)
        cr.move_to(-13, -12)
        cr.line_to(13, -12)
        cr.curve_to(16, 0, 34, -2, 34, 10)
        cr.curve_to(34, 17, -13, 17, -14, 14)
        cr.close_path()
        outline_fill(cr, who.boots, line=INK, width=3.5)
        rrect(cr, -16, -18, 32, 11, 5)
        outline_fill(cr, "#FFF6E8", line=INK, width=2.5)
        cr.restore()
    _limb(cr, -34, -134, -arm_l, 56, who.coat, 21, who.scarf, 13)
    # coat: a rounded bell shape with buttons and pockets
    cr.move_to(-30, -150)
    cr.curve_to(-46, -120, -60, -80, -58, -56)
    cr.curve_to(-30, -44, 30, -44, 58, -56)
    cr.curve_to(60, -80, 46, -120, 30, -150)
    cr.close_path()
    outline_fill(cr, who.coat, line=INK)
    cr.move_to(4, -140)
    cr.line_to(6, -50)
    stroke(cr, INK, 2.5, 0.35)
    for by in (-116, -92, -68):
        cr.arc(14, by, 5, 0, TAU)
        outline_fill(cr, "#FFF6E8", line=INK, width=2)
    for px in (-38, 24):
        rrect(cr, px, -84, 20, 16, 5)
        stroke(cr, INK, 2.5, 0.4)
    # head
    cr.save()
    cr.translate(0, -192)
    cr.rotate(tilt)
    if who.style == "braids":
        for d in (-1, 1):
            for k in range(4):
                ellipse(cr, 46 * d + 3 * math.sin(ph(t, 4, off + k * 0.1)), 18 + k * 15, 10 - k, 9)
                outline_fill(cr, who.hair, line=INK, width=2.5)
            ellipse(cr, 46 * d, 76, 6, 5)
            fill(cr, who.scarf)
    for d in (-1, 1):                             # leaf-shaped ears
        cr.move_to(42 * d, -10)
        cr.curve_to(58 * d, -30, 76 * d, -30, 88 * d, -34)
        cr.curve_to(80 * d, -8, 62 * d, 14, 42 * d, 12)
        cr.close_path()
        outline_fill(cr, who.skin, line=INK)
    ellipse(cr, 0, 0, 52, 47)
    outline_fill(cr, who.skin, line=INK)
    if who.style == "curls":
        for k in range(7):
            cr.arc(-42 + k * 14, -28 + 4 * math.cos(k * 2), 12, 0, TAU)
            fill(cr, who.hair)
    else:
        for hx in (-34, -18, 0, 18, 34):
            ellipse(cr, hx, -29, 15, 9)
            fill(cr, who.hair)
    for d in (-1, 1):
        ellipse(cr, 32 * d, 13, 10, 7)
        fill(cr, "#FF7F8E", 0.5)
    if who.style in ("plain", "curls"):
        for k, (fx, fy) in enumerate(((-26, 6), (-20, 11), (24, 6), (30, 10), (19, 12))):
            cr.arc(fx, fy, 1.8, 0, TAU)
            fill(cr, "#8A4A2A", 0.7)
    op = wa.blink(t, 3, off) if blink is None else blink
    op *= 1 - 0.9 * sleepy
    for d in (-1, 1):
        ex, ey = 18 * d + 3, -3
        if op < 0.3:
            cr.arc(ex, ey - 2, 9, 0.15 * math.pi, 0.85 * math.pi)
            stroke(cr, INK, 4)
        else:
            ellipse(cr, ex, ey, 9, 11.5 * op)
            fill(cr, INK)
            cr.arc(ex + 3 + look_x * 3, ey - 4, 3.6, 0, TAU)
            fill(cr, "#FFFFFF")
    if who.style == "glasses":
        for d in (-1, 1):
            cr.arc(18 * d + 3, -3, 16, 0, TAU)
            stroke(cr, "#4A3550", 3.5)
        cr.move_to(1, -4)
        cr.line_to(5, -4)
        stroke(cr, "#4A3550", 3.5)
    if who.style == "beard":
        cr.move_to(-40, 14)
        cr.curve_to(-40, 58, -14, 74, 2, 78)
        cr.curve_to(20, 74, 42, 58, 42, 14)
        cr.curve_to(26, 26, 14, 14, 3, 18)
        cr.curve_to(-8, 14, -24, 26, -40, 14)
        cr.close_path()
        outline_fill(cr, who.hair, line=INK, width=3)
    cr.arc(4, 9, 7.5, 0, TAU)
    fill(cr, "#E27F6B")
    if mouth == "open":
        cr.arc(4, 22, 11, 0, math.pi)
        cr.close_path()
        outline_fill(cr, "#8A2438", line=INK, width=3)
    elif mouth == "oh":
        ellipse(cr, 4, 27, 6, 7)
        outline_fill(cr, "#8A2438", line=INK, width=3)
    else:
        cr.arc(4, 15, 14, 0.18 * math.pi, 0.82 * math.pi)
        stroke(cr, INK, 4)
    # knitted cap: slouches over, ribbed band, pompom
    sway = 10 * math.sin(ph(t, 2, off))
    px, py = -46 + sway, -96
    cr.move_to(-52, -24)
    cr.curve_to(-56, -70, -40, -104, -4, -104)
    cr.curve_to(-20, -112, px + 14, py - 16, px, py)
    cr.curve_to(px + 24, py + 6, 0, -92, 20, -88)
    cr.curve_to(46, -78, 54, -50, 52, -24)
    cr.close_path()
    outline_fill(cr, who.cap, line=INK)
    for k in range(3):                            # knitted stripes
        cr.move_to(-46 + k * 5, -50 - k * 14)
        cr.curve_to(-16, -58 - k * 14, 18, -58 - k * 14, 46 - k * 7, -50 - k * 13)
        stroke(cr, "#FFFFFF", 4, 0.35)
    rrect(cr, -58, -40, 116, 25, 12)
    outline_fill(cr, who.scarf, line=INK)
    for k in range(9):
        cr.move_to(-46 + k * 11.5, -35)
        cr.line_to(-46 + k * 11.5, -20)
        stroke(cr, INK, 2, 0.25)
    cr.arc(px - 4, py + 4, 15, 0, TAU)
    outline_fill(cr, "#FFF6E8", line=INK, width=3)
    cr.restore()
    # scarf: wrapped, one long end that swings
    if who.style != "beard":
        rrect(cr, -36, -158, 72, 24, 12)
        outline_fill(cr, who.scarf, line=INK)
    sw = 6 * math.sin(ph(t, 4, off))
    cr.move_to(-30, -142)
    cr.line_to(-14, -140)
    cr.line_to(-14 + sw, -86)
    cr.line_to(-34 + sw, -88)
    cr.close_path()
    outline_fill(cr, who.scarf, line=INK, width=3)
    for k in range(2):
        cr.move_to(-31 + sw * (0.4 + k * 0.3), -108 + k * 10)
        cr.line_to(-15 + sw * (0.4 + k * 0.3), -106 + k * 10)
        stroke(cr, "#FFFFFF", 4, 0.6)
    hx, hy = _limb(cr, 34, -134, arm_r, 56, who.coat, 21, who.scarf, 13)
    if hold:
        cr.save()
        cr.translate(hx, hy)
        cr.scale(facing, 1)
        hold(cr)
        cr.restore()
    cr.restore()


def walk(t, off=0.0, per_s=2.0):
    """Leg angles and bounce for a walking elf."""
    a = TAU * (per_s * t / 2 + off)
    return dict(leg_l=0.55 * math.sin(a), leg_r=-0.55 * math.sin(a), hop=7 * abs(math.cos(a)))


def wave(t, off=0.0):
    return 2.55 + 0.35 * math.sin(TAU * (1.5 * t + off))


def santa(cr, x, y, s, t, *, arm_l=0.4, arm_r=0.4, facing=1, legs=True, off=0.0, mouth="smile"):
    """Folklore Santa, our own drawing: round, a long red coat, a big beard."""
    cr.save()
    cr.translate(x, y)
    if legs:
        cr.save()
        cr.scale(s, s * 0.22)
        cr.arc(0, 8, 100, 0, TAU)
        cr.restore()
        fill(cr, "#000000", 0.2)
    cr.scale(s * facing, s)
    if legs:
        for lx in (-34, 34):
            rrect(cr, lx - 24, -62, 48, 50, 10)
            outline_fill(cr, "#8E1B26", line=INK)
            cr.move_to(lx - 28, 0)
            cr.curve_to(lx - 32, -36, lx + 30, -36, lx + 34, -14)
            cr.curve_to(lx + 48, -12, lx + 50, 0, lx + 44, 0)
            cr.close_path()
            outline_fill(cr, "#33283A", line=INK)
    _limb(cr, -74, -190, -arm_l, 86, "#C4283A", 40, "#3E7D57", 22)
    cr.move_to(-62, -220)
    cr.curve_to(-116, -170, -118, -90, -98, -48)
    cr.curve_to(-50, -30, 50, -30, 98, -48)
    cr.curve_to(118, -90, 116, -170, 62, -220)
    cr.close_path()
    outline_fill(cr, "#C4283A", line=INK, width=5)
    cr.move_to(-100, -52)
    cr.curve_to(-50, -32, 50, -32, 100, -52)
    stroke(cr, INK, 30)
    cr.move_to(-100, -52)
    cr.curve_to(-50, -32, 50, -32, 100, -52)
    stroke(cr, "#FFF6E8", 22)
    cr.move_to(-110, -118)
    cr.curve_to(-50, -102, 50, -102, 110, -118)
    stroke(cr, "#33283A", 22)
    rrect(cr, -18, -124, 36, 30, 5)
    stroke(cr, "#FFD23F", 7)
    cr.save()
    cr.translate(0, -262)
    cr.rotate(0.03 * math.sin(ph(t, 4, off)))
    ellipse(cr, 0, 0, 62, 56)
    outline_fill(cr, "#F7CBA4", line=INK)
    cr.move_to(-62, -6)
    cr.curve_to(-88, 50, -60, 112, 0, 128)
    cr.curve_to(60, 112, 88, 50, 62, -6)
    cr.curve_to(46, 28, 26, 14, 0, 22)
    cr.curve_to(-26, 14, -46, 28, -62, -6)
    cr.close_path()
    outline_fill(cr, "#FFFFFF", line=INK)
    for d in (-1, 1):
        cr.move_to(0, 22)
        cr.curve_to(14 * d, 8, 40 * d, 16, 46 * d, 34)
        cr.curve_to(28 * d, 44, 8 * d, 42, 0, 26)
        cr.close_path()
        outline_fill(cr, "#FFFFFF", line=INK, width=3)
        op = wa.blink(t, 3, off + 0.3)
        ellipse(cr, 20 * d, -10, 7, 9 * op)
        fill(cr, INK)
        cr.move_to(12 * d, -28)
        cr.curve_to(18 * d, -36, 30 * d, -34, 34 * d, -26)
        stroke(cr, "#FFFFFF", 8)
        ellipse(cr, 38 * d, 6, 12, 8)
        fill(cr, "#FF7F8E", 0.55)
    if mouth == "open":
        cr.arc(0, 40, 13, 0, math.pi)
        cr.close_path()
        fill(cr, "#8A2438")
    cr.arc(0, 8, 12, 0, TAU)
    fill(cr, "#E98A78")
    sway = 10 * math.sin(ph(t, 2, off))
    cr.move_to(-60, -34)
    cr.curve_to(-50, -110, 10, -140, 70, -96)
    cr.curve_to(96, -76, 104 + sway, -40, 98 + sway, -16)
    cr.curve_to(84 + sway, -50, 66, -66, 60, -34)
    cr.close_path()
    outline_fill(cr, "#C4283A", line=INK, width=5)
    rrect(cr, -70, -52, 140, 32, 16)
    outline_fill(cr, "#FFF6E8", line=INK)
    cr.arc(100 + sway, -10, 17, 0, TAU)
    outline_fill(cr, "#FFF6E8", line=INK)
    cr.restore()
    _limb(cr, 74, -190, arm_r, 86, "#C4283A", 40, "#3E7D57", 22)
    cr.restore()


# --- props ---------------------------------------------------------------------------------------------

def suitcase(cr, x, y, s, col, lid=0.0, bulge=0.0):
    """Bottom centre at (x, y). lid 1 = wide open, 0 = shut."""
    cr.save()
    cr.translate(x, y)
    cr.scale(s, s)
    if lid > 0.02:                                # the open lid stands behind
        h = 92 * lid
        rrect(cr, -92, -78 - h, 184, h + 14, 16)
        outline_fill(cr, col, line=INK)
        rrect(cr, -78, -68 - h, 156, max(h - 8, 2), 10)
        fill(cr, "#FFF0D0")
    rrect(cr, -92, -84 - bulge, 184, 84 + bulge, 16)
    outline_fill(cr, col, line=INK)
    for d in (-1, 1):
        cr.rectangle(58 * d - 9, -84 - bulge, 18, 84 + bulge)
        fill(cr, "#6B3E1C")
        cr.rectangle(58 * d - 6, -50, 12, 12)
        fill(cr, "#FFD23F")
    star_path(cr, 0, -40, 17, 8)
    fill(cr, "#FFF0D0")
    if lid <= 0.02:
        cr.arc(0, -86 - bulge, 22, math.pi, TAU)
        stroke(cr, INK, 11)
        cr.arc(0, -86 - bulge, 22, math.pi, TAU)
        stroke(cr, "#6B3E1C", 6)
    cr.restore()


def thing(cr, kind: str):
    """Small belongings, drawn around (0, 0)."""
    if kind == "mug":
        rrect(cr, -18, -18, 36, 38, 7)
        outline_fill(cr, "#5DA9E0", line=INK, width=3)
        cr.arc(20, 0, 10, -TAU / 4, TAU / 4)
        stroke(cr, INK, 5)
        cr.rectangle(-18, -6, 36, 7)
        fill(cr, "#FFFFFF")
    elif kind == "cane":
        for c, w in ((INK, 17), ("#FFFFFF", 11)):
            cr.move_to(-8, 28)
            cr.line_to(-8, -14)
            cr.arc(4, -14, 12, math.pi, TAU)
            stroke(cr, c, w)
        for k in range(4):
            cr.move_to(-13, 22 - k * 11)
            cr.line_to(-3, 16 - k * 11)
            stroke(cr, "#E0405A", 5)
    elif kind == "book":
        rrect(cr, -24, -18, 48, 36, 4)
        outline_fill(cr, "#A24BA0", line=INK, width=3)
        cr.rectangle(-18, -18, 6, 36)
        fill(cr, "#FFD23F")
        star_path(cr, 6, 0, 10, 4)
        fill(cr, "#FFD23F")
    elif kind == "mitten":
        rrect(cr, -14, -20, 28, 34, 13)
        outline_fill(cr, "#3E9E5F", line=INK, width=3)
        ellipse(cr, 16, 0, 7, 11)
        outline_fill(cr, "#3E9E5F", line=INK, width=3)
        rrect(cr, -17, 8, 34, 14, 6)
        outline_fill(cr, "#FFF6E8", line=INK, width=3)
    elif kind == "cookie":
        star_path(cr, 0, 0, 24, 13)
        outline_fill(cr, "#D9964F", line=INK, width=3)
        for k in range(5):
            a = TAU * k / 5
            cr.arc(9 * math.cos(a), 9 * math.sin(a), 3, 0, TAU)
            fill(cr, BULBS[k])
    elif kind == "globe":
        cr.arc(0, -4, 22, 0, TAU)
        outline_fill(cr, "#CDE9FF", line=INK, width=3)
        cr.move_to(0, -20)
        cr.line_to(-10, 6)
        cr.line_to(10, 6)
        cr.close_path()
        fill(cr, "#3E9E5F")
        rrect(cr, -20, 14, 40, 13, 5)
        outline_fill(cr, "#6B3E1C", line=INK, width=3)
    else:                                         # pillow
        rrect(cr, -28, -17, 56, 34, 14)
        outline_fill(cr, "#9BE0C0", line=INK, width=3)
        cr.move_to(-14, 0)
        cr.line_to(14, 0)
        stroke(cr, "#FFFFFF", 5)


THINGS = ["mug", "cane", "book", "mitten", "cookie", "globe", "pillow"]


def tree(cr, x, y, s, t, lit=1.0):
    cr.save()
    cr.translate(x, y)
    cr.scale(s, s)
    rrect(cr, -26, -50, 52, 50, 6)
    outline_fill(cr, "#6B3E1C", line=INK)
    for k in range(4):
        w, top = 210 - k * 40, -190 - k * 105
        cr.move_to(0, top - 60)
        cr.curve_to(-30, top + 40, -w * 0.7, top + 120, -w, top + 150)
        cr.curve_to(-w * 0.5, top + 172, w * 0.5, top + 172, w, top + 150)
        cr.curve_to(w * 0.7, top + 120, 30, top + 40, 0, top - 60)
        cr.close_path()
        outline_fill(cr, ("#1F6B45", "#247A4E", "#2A8A58", "#309A62")[k], line="#0F3A26", width=5)
    rnd = random.Random(12)
    for k in range(30):
        yy = -60 - k * 17.5
        half = 185 * (1 - (k * 17.5) / 600) * 0.86
        xx = rnd.uniform(-half, half)
        col = BULBS[k % len(BULBS)]
        on = 0.5 + 0.5 * math.sin(ph(t, 4, k * 0.41))
        warm_light(cr, xx, yy, 34, 0.7 * on * lit, col)
        cr.arc(xx, yy, 9, 0, TAU)
        fill(cr, col, 0.45 + 0.55 * on)
    warm_light(cr, 0, -575, 110, (0.45 + 0.15 * math.sin(ph(t, 4))) * lit, "#FFE27A")
    star_path(cr, 0, -575, 42, 18)
    outline_fill(cr, "#FFD23F", line="#8A5A10", width=4)
    cr.restore()


def cat(cr, x, y, s, t, col="#E8873A"):
    cr.save()
    cr.translate(x, y)
    b = 1 + 0.03 * math.sin(ph(t, 4))
    cr.scale(s, s)
    cr.move_to(60, -10)
    cr.curve_to(120, 0, 120, 34, 30, 30)
    stroke(cr, INK, 27)
    cr.move_to(60, -10)
    cr.curve_to(120, 0, 120, 34, 30, 30)
    stroke(cr, col, 20)
    ellipse(cr, 0, 0 - 14 * (b - 1), 84, 44 * b)
    outline_fill(cr, col, line=INK)
    for k in range(3):
        cr.move_to(4 + k * 20, -42)
        cr.line_to(10 + k * 18, -20)
        stroke(cr, "#FFFFFF", 5, 0.45)
    for d in (-1, 1):
        cr.move_to(-62 + d * 26, -28)
        cr.line_to(-62 + d * 30, -58)
        cr.line_to(-62 + d * 4, -38)
        cr.close_path()
        outline_fill(cr, col, line=INK)
    ellipse(cr, -62, -8, 38, 32)
    outline_fill(cr, col, line=INK)
    for d in (-1, 1):
        cr.arc(-62 + d * 15, -12, 7, 0.1 * math.pi, 0.9 * math.pi)
        stroke(cr, INK, 3.5)
    cr.arc(-62, -1, 4, 0, TAU)
    fill(cr, "#F06C9B")
    cr.restore()


def dog(cr, x, y, s, t):
    cr.save()
    cr.translate(x, y)
    cr.scale(s, s)
    b = 1 + 0.03 * math.sin(ph(t, 4, 0.2))
    rrect(cr, -140, 6, 290, 46, 23)               # its bed
    outline_fill(cr, "#5C78B8", line=INK)
    wag = 12 * max(0, math.sin(ph(t, 8)))
    cr.move_to(110, -14)
    cr.curve_to(140, -20, 150, -40 - wag, 146, -52 - wag)
    stroke(cr, INK, 22)
    cr.move_to(110, -14)
    cr.curve_to(140, -20, 150, -40 - wag, 146, -52 - wag)
    stroke(cr, "#C98B52", 15)
    ellipse(cr, 30, -8, 98, 48 * b)
    outline_fill(cr, "#C98B52", line=INK)
    ellipse(cr, -72, -8, 50, 38)
    outline_fill(cr, "#E0AB74", line=INK)
    ellipse(cr, -108, 2, 24, 18)
    outline_fill(cr, "#F3D3A8", line=INK, width=3)
    ellipse(cr, -124, -6, 9, 7)
    fill(cr, INK)
    cr.arc(-82, -14, 8, 0.1 * math.pi, 0.9 * math.pi)
    stroke(cr, INK, 4)
    ellipse(cr, -44, 2, 17, 34)
    outline_fill(cr, "#8A5A32", line=INK)
    cr.restore()


def zzz(cr, x, y, t):
    for k in range(3):
        f = wa.frac(t, 3, k / 3)
        text(cr, "z", x + f * 40, y - f * 90, 24 + f * 22, "#FFFFFF", outline=INK, ow=5)


def clock(cr, x, y, r):
    cr.arc(x, y, r, 0, TAU)
    outline_fill(cr, "#FFF6E8", line="#6B3E1C", width=12)
    for k in range(12):
        a = TAU * k / 12
        cr.arc(x + r * 0.78 * math.cos(a), y + r * 0.78 * math.sin(a), 3.5, 0, TAU)
        fill(cr, INK)
    for a, ln, w in ((-TAU / 4 - 0.06, 0.45, 7), (-TAU / 4 - 0.35, 0.65, 5)):
        cr.move_to(x, y)
        cr.line_to(x + r * ln * math.cos(a), y + r * ln * math.sin(a))
        stroke(cr, INK, w)


def books(cr, x, y, w, seed):
    """A row of books standing on y from x, about w wide."""
    rnd = random.Random(seed)
    pal = ["#C4544A", "#3569B8", "#F2A33A", "#3E9E5F", "#7D4CC2", "#E5D6B8", "#2A9D8F", "#8A5A32"]
    end = x + w
    while x < end - 16:
        bw, bh = rnd.uniform(18, 34), rnd.uniform(86, 132)
        cr.rectangle(x, y - bh, bw, bh)
        c = rnd.choice(pal)
        outline_fill(cr, c, line=INK, width=3)
        cr.rectangle(x + 3, y - bh + 14, bw - 6, 6)
        fill(cr, "#FFF0D0", 0.7)
        x += bw + 2


def plant(cr, x, y, s=1.0):
    cr.save()
    cr.translate(x, y)
    cr.scale(s, s)
    for k in range(7):
        a = -TAU / 4 + (k - 3) * 0.36
        cr.move_to(0, -40)
        cr.curve_to(50 * math.cos(a) - 12, -40 + 50 * math.sin(a), 80 * math.cos(a), -40 + 80 * math.sin(a),
                    92 * math.cos(a), -34 + 84 * math.sin(a))
        cr.curve_to(70 * math.cos(a) + 14, -30 + 50 * math.sin(a), 20, -40, 0, -40)
        outline_fill(cr, "#3E9E5F", line="#1B4A2E", width=3)
    cr.move_to(-32, -46)
    cr.line_to(32, -46)
    cr.line_to(22, 0)
    cr.line_to(-22, 0)
    cr.close_path()
    outline_fill(cr, "#D9784F", line=INK)
    cr.restore()


def plank(cr, x, y, w, col="#A8713F"):
    """A wall shelf whose top is y."""
    for bx in (x + 40, x + w - 40):
        cr.move_to(bx, y + 20)
        cr.line_to(bx, y + 62)
        cr.curve_to(bx - 4, y + 40, bx - 20, y + 26, bx - 32, y + 22)
        cr.close_path()
        outline_fill(cr, "#7A4A24", line=INK, width=3)
    rrect(cr, x, y, w, 24, 6)
    outline_fill(cr, col, line=INK)


def night_window(cr, sky: Sky, x, y, w, h, t, frame="#F3E6CF", curtain="#C4544A"):
    cr.save()
    rrect(cr, x, y, w, h, 8)
    cr.clip()
    sky.draw(cr, x, y, w, h, t, aurora=False)
    warm = rgb("#FFF6D0")
    cr.arc(x + w * 0.74, y + h * 0.26, w * 0.11, 0, TAU)
    cr.set_source_rgba(*warm)
    cr.fill()
    cr.restore()
    rrect(cr, x, y, w, h, 8)
    stroke(cr, INK, 24)
    rrect(cr, x, y, w, h, 8)
    stroke(cr, frame, 16)
    cr.move_to(x + w / 2, y)
    cr.line_to(x + w / 2, y + h)
    cr.move_to(x, y + h / 2)
    cr.line_to(x + w, y + h / 2)
    stroke(cr, frame, 9)
    rrect(cr, x - 26, y + h + 4, w + 52, 20, 6)
    outline_fill(cr, frame, line=INK, width=3)
    for d in (0, 1):                               # curtains, tied back
        x0, k = (x - 34, 1) if d == 0 else (x + w + 34, -1)
        cr.move_to(x0, y - 26)
        cr.line_to(x0 + 96 * k, y - 26)
        cr.curve_to(x0 + 84 * k, y + h * 0.4, x0 + 26 * k, y + h * 0.5, x0 + 22 * k, y + h * 0.62)
        cr.line_to(x0 + 44 * k, y + h + 40)
        cr.line_to(x0, y + h + 40)
        cr.close_path()
        outline_fill(cr, curtain, line=INK)
    rrect(cr, x - 56, y - 40, w + 112, 16, 8)
    outline_fill(cr, "#A8713F", line=INK, width=3)


# --- the three houses ----------------------------------------------------------------------------------

@dataclass(frozen=True)
class Spot:
    """Where an elf has been sitting: seat (x, y), then where it stands on the floor."""
    x: float
    y: float
    floor_x: float
    who: int


@dataclass
class House:
    id: str
    wall_a: str
    wall_b: str
    pattern: str                 # stripes | dots | stars
    floor_a: str
    floor_b: str
    rug: str
    base: Callable               # fixed furniture
    live: Callable               # what moves in the room: fire, window, tree
    spots: list = field(default_factory=list)
    front: str = "#8FB0C9"       # outside wall
    door: str = "#C4544A"
    roof: str = "#5B4A63"
    pet: str = "cat"
    light: tuple = (980, 700)
    flight: str = "#0B1640"


FLOOR = 850


def _shell(cr, hs: House):
    g = cairo.LinearGradient(0, 0, 0, FLOOR)
    g.add_color_stop_rgba(0, *rgb(hs.wall_a))
    g.add_color_stop_rgba(1, *rgb(hs.wall_b))
    cr.rectangle(0, 0, W, FLOOR)
    cr.set_source(g)
    cr.fill()
    if hs.pattern == "stripes":
        for x in range(0, W, 120):
            cr.rectangle(x, 0, 60, FLOOR)
            fill(cr, "#FFFFFF", 0.05)
    else:
        for r in range(12):
            for c in range(22):
                x, y = c * 92 + (46 if r % 2 else 0), 40 + r * 74
                if hs.pattern == "dots":
                    cr.arc(x, y, 7, 0, TAU)
                else:
                    star_path(cr, x, y, 11, 5)
                fill(cr, "#FFFFFF", 0.09)
    cr.rectangle(0, FLOOR - 44, W, 44)
    outline_fill(cr, "#F3E6CF", line=INK, width=3)
    g = cairo.LinearGradient(0, FLOOR, 0, H)
    g.add_color_stop_rgba(0, *rgb(hs.floor_a))
    g.add_color_stop_rgba(1, *rgb(hs.floor_b))
    cr.rectangle(0, FLOOR, W, H - FLOOR)
    cr.set_source(g)
    cr.fill()
    if hs.id == "kitchen":
        for k in range(-14, 34):
            cr.move_to(W / 2 + k * 90, FLOOR)
            cr.line_to(W / 2 + k * 90 * 1.9, H)
            stroke(cr, INK, 2, 0.18)
        for y in (890, 950, 1030):
            cr.move_to(0, y)
            cr.line_to(W, y)
            stroke(cr, INK, 2, 0.18)
    else:
        for y in (884, 926, 978, 1040):
            cr.move_to(0, y)
            cr.line_to(W, y)
            stroke(cr, INK, 2.5, 0.22)
        rnd = random.Random(5)
        for y, h in ((850, 34), (884, 42), (926, 52), (978, 62), (1040, 40)):
            for _ in range(7):
                x = rnd.uniform(0, W)
                cr.move_to(x, y)
                cr.line_to(x, y + h)
                stroke(cr, INK, 2.5, 0.18)
    ellipse(cr, W / 2, 985, 720, 86)
    outline_fill(cr, hs.rug, line=INK)
    ellipse(cr, W / 2, 985, 660, 70)
    stroke(cr, "#FFF0D0", 7, 0.8)
    ellipse(cr, W / 2, 985, 560, 54)
    stroke(cr, "#FFF0D0", 4, 0.5)


# living room

_sky_l, _sky_k, _sky_b = Sky(31, n_snow=70), Sky(32, n_snow=70), Sky(33, n_snow=70)


def _living_base(cr):
    # wall shelf, left
    plank(cr, 330, 330, 420)
    books(cr, 350, 330, 110, 1)
    plant(cr, 690, 330, 0.8)
    # bookcase, right
    rrect(cr, 1330, 270, 480, 590, 10)
    outline_fill(cr, "#8A5A2E", line=INK, width=6)
    for y0 in (300, 490, 680):
        cr.rectangle(1352, y0, 436, 160 if y0 < 680 else 150)
        fill(cr, "#4A2C18")
    for y in (460, 650):
        cr.rectangle(1340, y, 460, 28)
        outline_fill(cr, "#A8713F", line=INK, width=3)
    rrect(cr, 1312, 252, 516, 28, 6)
    outline_fill(cr, "#A8713F", line=INK)
    books(cr, 1362, 460, 420, 2)
    books(cr, 1362, 650, 170, 3)
    books(cr, 1362, 830, 250, 4)
    for k, c in enumerate(("#F2A33A", "#5DA9E0")):
        wa.toy_block(cr, 1660 + k * 62, 830, 0.85, c, "XO"[k])
    # mantel clock
    clock(cr, 985, 225, 74)
    # presents under the tree
    gift(cr, 330, 900, 96, 74, "#5DA9E0", "#FFF0D0")
    gift(cr, 70, 915, 110, 90, "#F06C9B", "#FFD23F")


def _living_live(cr, t, lit):
    night_window(cr, _sky_l, 440, 470, 230, 270, t, curtain="#B5563C")
    fireplace(cr, 790, FLOOR, 390, 350, t)
    rrect(cr, 738, FLOOR - 398, 494, 34, 8)
    outline_fill(cr, "#A8713F", line=INK)
    for i, c in enumerate(("#3E9E5F", "#F2A33A", "#7D4CC2")):
        cr.save()
        cr.translate(830 + i * 155, FLOOR - 362)
        cr.rotate(0.05 * math.sin(ph(t, 2, i * 0.3)))
        cr.move_to(-18, 0)
        cr.line_to(18, 0)
        cr.line_to(18, 66)
        cr.curve_to(18, 98, -34, 98, -40, 82)
        cr.curve_to(-42, 70, -18, 66, -18, 56)
        cr.close_path()
        outline_fill(cr, c, line=INK)
        rrect(cr, -24, -8, 48, 20, 8)
        outline_fill(cr, "#FFF6E8", line=INK, width=3)
        cr.restore()
    tree(cr, 170, 900, 1.05, t, lit)


# kitchen

def _cabinet(cr, x, y, w, h, col, doors=2):
    rrect(cr, x, y, w, h, 8)
    outline_fill(cr, col, line=INK)
    dw = w / doors
    for k in range(doors):
        rrect(cr, x + k * dw + 14, y + 16, dw - 28, h - 32, 8)
        stroke(cr, INK, 3, 0.45)
        cr.arc(x + k * dw + (dw - 28 if k % 2 == 0 else 28), y + h * 0.5, 7, 0, TAU)
        outline_fill(cr, "#FFD23F", line=INK, width=2.5)


def _kitchen_base(cr):
    # fridge
    rrect(cr, 90, 330, 300, 540, 26)
    outline_fill(cr, "#9BD6CF", line=INK, width=6)
    cr.move_to(90, 520)
    cr.line_to(390, 520)
    stroke(cr, INK, 5)
    for y0, y1 in ((410, 490), (560, 690)):
        cr.move_to(356, y0)
        cr.line_to(356, y1)
        stroke(cr, INK, 15)
        cr.move_to(356, y0)
        cr.line_to(356, y1)
        stroke(cr, "#FFF6E8", 9)
    rrect(cr, 150, 570, 120, 90, 4)               # a child's drawing on the door
    outline_fill(cr, "#FFFFFF", line=INK, width=3)
    tree_pts = ((180, 640), (210, 584), (240, 640))
    cr.move_to(*tree_pts[0])
    for p in tree_pts[1:]:
        cr.line_to(*p)
    cr.close_path()
    fill(cr, "#3E9E5F")
    cr.arc(160, 580, 6, 0, TAU)
    fill(cr, "#F06C9B")
    # wall cabinets, right
    _cabinet(cr, 1360, 250, 470, 230, "#F3D9A4", 3)
    # wall shelf, middle left
    plank(cr, 480, 330, 330)
    for i, c in enumerate(("#F06C9B", "#5DA9E0")):
        cr.save()
        cr.translate(520 + i * 58, 310)
        thing(cr, "mug")
        cr.restore()
    plant(cr, 770, 330, 0.7)
    # counter
    rrect(cr, 470, 640, 1360, 230, 6)
    outline_fill(cr, "#F3D9A4", line=INK)
    for k in range(5):
        rrect(cr, 490 + k * 270, 680, 240, 170, 8)
        stroke(cr, INK, 3, 0.45)
        cr.arc(490 + k * 270 + 206, 760, 7, 0, TAU)
        outline_fill(cr, "#FFD23F", line=INK, width=2.5)
    rrect(cr, 450, 614, 1400, 32, 8)
    outline_fill(cr, "#8A5A2E", line=INK)
    # cookies for Santa and a glass of milk
    ellipse(cr, 640, 606, 74, 13)
    outline_fill(cr, "#FFFFFF", line=INK, width=3)
    for k in range(4):
        cr.save()
        cr.translate(596 + k * 30, 588 - (k % 2) * 8)
        cr.scale(0.7, 0.7)
        thing(cr, "cookie")
        cr.restore()
    rrect(cr, 742, 548, 40, 64, 6)
    outline_fill(cr, "#FFFFFF", line=INK, width=3)
    # stove pot
    rrect(cr, 1560, 552, 130, 62, 12)
    outline_fill(cr, "#C4544A", line=INK)
    rrect(cr, 1550, 538, 150, 18, 8)
    outline_fill(cr, "#D9786E", line=INK, width=3)


def _kitchen_live(cr, t, lit):
    night_window(cr, _sky_k, 920, 210, 330, 300, t, curtain="#E0A23A")
    wa.steam(cr, 1625, 530, t, h=80)
    for k in range(17):                            # lights along the cabinets
        x = 1370 + k * 28
        y = 492 + 12 * math.sin(k * 0.8)
        on = 0.5 + 0.5 * math.sin(ph(t, 4, k * 0.31))
        col = BULBS[k % len(BULBS)]
        warm_light(cr, x, y, 30, 0.6 * on * lit, col)
        cr.arc(x, y, 7, 0, TAU)
        fill(cr, col, 0.5 + 0.5 * on)
    sw = 0.03 * math.sin(ph(t, 2))                 # hanging lamp
    cr.save()
    cr.translate(870, 0)
    cr.rotate(sw)
    cr.move_to(0, 0)
    cr.line_to(0, 90)
    stroke(cr, INK, 5)
    cr.move_to(-60, 140)
    cr.curve_to(-50, 90, 50, 90, 60, 140)
    cr.close_path()
    outline_fill(cr, "#C4544A", line=INK)
    warm_light(cr, 0, 150, 420, 0.34 * lit)
    cr.restore()


# bedroom

def _bedroom_base(cr):
    # tall toy shelf, left
    rrect(cr, 90, 300, 420, 560, 10)
    outline_fill(cr, "#6F8FC4", line=INK, width=6)
    for y0, h in ((330, 150), (510, 150), (690, 140)):
        cr.rectangle(112, y0, 376, h)
        fill(cr, "#34466E")
    for y in (480, 660):
        cr.rectangle(100, y, 400, 28)
        outline_fill(cr, "#86A5D8", line=INK, width=3)
    rrect(cr, 74, 282, 452, 28, 6)
    outline_fill(cr, "#86A5D8", line=INK)
    wa.toy_bear(cr, 170, 480, 0.85)
    wa.toy_ball(cr, 260, 446, 32, "#F2A33A", "#FFFFFF")
    wa.toy_car(cr, 190, 660, 0.9, "#C4544A", 0, spin=False)
    wa.toy_robot(cr, 300, 660, 0.85, "#3E9E5F", 0)
    books(cr, 124, 830, 180, 9)
    for k, c in enumerate(("#F06C9B", "#F2A33A", "#5DA9E0")):
        wa.toy_block(cr, 350 + k * 55, 830, 0.8, c, "ABC"[k])
    # wall shelf, middle
    plank(cr, 1010, 330, 330, "#86A5D8")
    wa.toy_drum(cr, 1290, 330, 0.8, "#C4544A")
    # bed, right
    rrect(cr, 1300, 520, 40, 350, 14)
    outline_fill(cr, "#8A5A2E", line=INK)
    rrect(cr, 1826, 420, 44, 450, 14)
    outline_fill(cr, "#8A5A2E", line=INK)
    rrect(cr, 1330, 700, 510, 130, 20)
    outline_fill(cr, "#F3E6CF", line=INK)


def _bedroom_live(cr, t, lit):
    night_window(cr, _sky_b, 620, 300, 280, 330, t, curtain="#8A6BC4")
    # the sleeper: only a tuft of hair and a big blanket that breathes
    b = 5 * math.sin(ph(t, 4))
    rrect(cr, 1690, 612, 150, 100, 40)
    outline_fill(cr, "#FFFFFF", line=INK)
    ellipse(cr, 1732, 668, 52, 44)
    outline_fill(cr, "#E9AE84", line=INK)
    ellipse(cr, 1748, 640, 48, 27)
    fill(cr, "#5A3220")
    cr.arc(1712, 672, 8, 0.1 * math.pi, 0.9 * math.pi)
    stroke(cr, INK, 4)
    cr.move_to(1320, 830)
    cr.curve_to(1320, 690 - b, 1420, 650 - b, 1520, 660 - b)
    cr.curve_to(1610, 640 - b, 1680, 680, 1716, 706)
    cr.line_to(1722, 830)
    cr.close_path()
    outline_fill(cr, "#C96F9B", line=INK)
    cr.save()
    cr.move_to(1320, 830)
    cr.curve_to(1320, 690 - b, 1420, 650 - b, 1520, 660 - b)
    cr.curve_to(1610, 640 - b, 1680, 680, 1716, 706)
    cr.line_to(1722, 830)
    cr.close_path()
    cr.clip()
    for r in range(4):
        for c in range(9):
            star_path(cr, 1340 + c * 48 + (24 if r % 2 else 0), 700 + r * 40 - b * 0.5, 11, 5)
            fill(cr, "#FFF0D0", 0.8)
    cr.restore()
    zzz(cr, 1660, 600, t)
    tree(cr, 1130, 860, 0.52, t, lit)
    # string of star lights over the window
    for k in range(20):
        x = 90 + k * 92
        y = 96 + 34 * math.sin(k * 1.05)
        on = 0.5 + 0.5 * math.sin(ph(t, 4, k * 0.27))
        warm_light(cr, x, y, 46, 0.5 * on * lit, "#FFE27A")
        star_path(cr, x, y, 15, 7)
        fill(cr, "#FFE27A", 0.55 + 0.45 * on)


HOUSES = [
    House("living", "#3F6F6B", "#2C4F52", "stripes", "#A86A3A", "#6E4020", "#8C3F4E", _living_base, _living_live,
          [Spot(545, 330, 560, 0), Spot(1080, FLOOR - 398, 1210, 1), Spot(1480, 252, 1290, 2), Spot(1660, 650, 1640, 3)],
          front="#C9695A", door="#3E7D57", roof="#57465F", pet="cat", light=(985, 760)),
    House("kitchen", "#C98F5A", "#A66C42", "dots", "#D8C7A8", "#A08A6C", "#3E7D74", _kitchen_base, _kitchen_live,
          [Spot(240, 330, 430, 4), Spot(660, 330, 660, 5), Spot(1470, 250, 1330, 6), Spot(1700, 250, 1600, 1)],
          front="#E3C583", door="#3569B8", roof="#6B3B3B", pet="dog", light=(870, 300)),
    House("bedroom", "#51508C", "#3C3A6B", "stars", "#9A6B4A", "#5E3E2A", "#4E7FB0", _bedroom_base, _bedroom_live,
          [Spot(200, 282, 330, 7), Spot(400, 282, 560, 3), Spot(1080, 330, 860, 2), Spot(1210, 330, 1180, 5)],
          front="#8FB0C9", door="#C4544A", roof="#3F4C6B", pet="cat", light=(1130, 620)),
]

_rooms: dict[str, cairo.ImageSurface] = {}


def room(cr, hs: House, t, *, lit=1.0):
    if hs.id not in _rooms:
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        c = cairo.Context(surf)
        _shell(c, hs)
        hs.base(c)
        _rooms[hs.id] = surf
    cr.set_source_surface(_rooms[hs.id], 0, 0)
    cr.paint()
    hs.live(cr, t, lit)


def night_mood(cr, hs: House, t, lit=1.0):
    """Blue night over the room with the warm light left in."""
    cr.rectangle(0, 0, W, H)
    fill(cr, "#0A1038", 0.20 + 0.34 * (1 - lit))
    warm_light(cr, hs.light[0], hs.light[1], 900, 0.17 * lit + 0.05)
    vignette(cr, 0.5)


def pet(cr, hs: House, x, y, s, t):
    (cat if hs.pet == "cat" else dog)(cr, x, y, s, t)
    zzz(cr, x - 60 * s, y - 60 * s, t)


def label(cr, words, t, dur):
    """The shot's caption: a soft ribbon at the top, gone after a few seconds."""
    a = min(span(t, 0.4, 1.0), 1 - span(t, 5.6, 6.4))
    if a <= 0:
        return
    cr.push_group()
    cr.select_font_face(wa.FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(44)
    w = cr.text_extents(words).width
    x = (W - w) / 2
    rrect(cr, x - 42, 26, w + 84, 84, 42)
    fill(cr, "#1B1440", 0.78)
    text(cr, words, x, 68, 44, "#FFF2C8", outline=None, center=False)
    cr.pop_group_to_source()
    cr.paint_with_alpha(a)


def fades(cr, t, dur, a=0.6, b=0.6):
    k = max(1 - span(t, 0, a), span(t, dur - b, dur))
    if k > 0:
        cr.rectangle(0, 0, W, H)
        fill(cr, "#070B26", k)


# --- shot 1: down from the shelves ---------------------------------------------------------------------

DOWN_S = 26
E_SMALL = 0.62


def ribbon(cr, x, y0, y1, t, drop):
    """A candy-striped ribbon with loops for boots, let down from the shelf."""
    end = lerp(y0, y1, drop)
    n = max(int((end - y0) / 12), 1)

    def pts():
        for i in range(n + 1):
            u = i / n
            yield x + 5 * math.sin(u * 7 + ph(t, 4)) * u, y0 + (end - y0) * u
    for c, w in ((INK, 17), ("#FFF6E8", 11)):
        for i, p in enumerate(pts()):
            (cr.move_to if i == 0 else cr.line_to)(*p)
        stroke(cr, c, w)
    for i, p in enumerate(pts()):
        if i % 3 == 0:
            cr.move_to(p[0] - 4, p[1] + 4)
            cr.line_to(p[0] + 4, p[1] - 4)
            stroke(cr, "#E0405A", 6)


def down(hs: House) -> Callable:
    gather = [610, 850, 1090, 1330]
    order = sorted(range(4), key=lambda i: hs.spots[i].floor_x)
    stand = {i: gather[k] for k, i in enumerate(order)}
    starts = [5.0, 7.5, 10.0, 12.5]

    def draw(cr, t):
        room(cr, hs, t)
        pet(cr, hs, 1650, 985, 0.8, t)
        # a bell of light at the window: time to go
        call = span(t, 2.2, 3.0) * (1 - span(t, 4.2, 5.0))
        if call > 0:
            wx, wy = {"living": (555, 600), "kitchen": (1085, 360), "bedroom": (760, 460)}[hs.id]
            for k in range(10):
                a = TAU * k / 10 + t
                r = 90 + 60 * math.sin(t * 3 + k)
                sparkle(cr, wx + r * math.cos(a), wy + r * math.sin(a), 26, call)
            warm_light(cr, wx, wy, 330, 0.5 * call, "#FFF1B0")
        todo = []
        for i, sp in enumerate(hs.spots):
            who, t0 = CAST[sp.who], starts[i]
            foot = sp.y + 58 * E_SMALL                  # sitting: boots hang below the shelf edge
            land, lx = 958, sp.x
            if t > t0 - 1.4:
                drop = ease(span(t, t0 - 1.4, t0 - 0.3))
                ribbon(cr, lx, sp.y + 4, land - 6, t, drop)
            todo.append((i, sp, who, t0, foot, land, lx))
        for i, sp, who, t0, foot, land, lx in todo:
            off = i * 0.23
            if t < t0 - 0.6:                            # sitting, swinging boots, then wide awake
                awake = span(t, 2.2 + i * 0.15, 2.7 + i * 0.15)
                sw = 0.35 * math.sin(TAU * (0.5 * t + off))
                elf(cr, lx, foot, E_SMALL, who, t, leg_l=sw, leg_r=-sw, shadow=False, off=off,
                    sleepy=1 - awake, tilt=(1 - awake) * 0.18, arm_l=0.35 + (2.0 * call if i % 2 else 0),
                    arm_r=0.35 + 2.0 * call, mouth="oh" if 0 < awake and t < 4 else "smile",
                    look_x=1 if lx < 960 else -1)
            elif t < t0 + 4.2:                          # hand over hand down the ribbon
                u = ease(span(t, t0 - 0.2, t0 + 4.0))
                y = lerp(foot, land, u)
                c = math.sin(TAU * 1.3 * (t - t0))
                elf(cr, lx, y, E_SMALL, who, t, arm_l=2.75 + 0.22 * c, arm_r=2.75 - 0.22 * c, leg_l=0.28 * c,
                    leg_r=0.28 * c, shadow=u > 0.9, off=off, tilt=0.06 * c, rot=0.04 * c)
            else:                                       # stroll to the rug and cheer
                gx = stand[i]
                need = max(abs(gx - lx) / 230, 0.4)
                u = span(t, t0 + 4.2, t0 + 4.2 + need)
                x = lerp(lx, gx, u)
                y = lerp(land, 1000, u)
                if u < 1:
                    elf(cr, x, y, E_SMALL * 1.06, who, t, **walk(t, off), facing=1 if gx >= lx else -1, off=off)
                else:
                    party = t > 20.5
                    j = abs(math.sin(TAU * (0.9 * t + off))) if party else 0
                    elf(cr, x, y, E_SMALL * 1.06, who, t, off=off, hop=34 * j, mouth="open" if party else "smile",
                        arm_l=2.6 if party else 0.4, arm_r=2.6 if party else wave(t, off) if t < t0 + 9 else 0.4)
        night_mood(cr, hs, t)
        label(cr, "Time to climb down!", t, DOWN_S)
        fades(cr, t, DOWN_S)
    return draw


# --- shot 2: packing -----------------------------------------------------------------------------------

PACK_S = 20


def packing(hs: House) -> Callable:
    cast = [CAST[s.who] for s in hs.spots]
    xs = [400, 960, 1520]
    cols = ["#C4544A", "#3E7D9E", "#D9964F"]

    def draw(cr, t):
        cr.save()                                       # the same room, closer
        cr.translate(W / 2, H)
        cr.scale(1.45, 1.45)
        cr.translate(-W / 2, -H)
        room(cr, hs, t)
        cr.restore()
        cr.rectangle(0, 0, W, H)
        fill(cr, "#0A1038", 0.28)
        shut = [13.0, 14.2, 13.6]
        # a heap of belongings between the suitcases
        for k in range(12):
            if k / 12 < 1 - span(t, 1.0, 12.5):
                cr.save()
                cr.translate(680 + (k % 6) * 24 + (0 if k < 6 else 470), 1000 - (k % 3) * 24)
                cr.rotate(k)
                thing(cr, THINGS[k % 7])
                cr.restore()
        for i, x in enumerate(xs):
            off = i * 0.31
            facing = 1 if i < 2 else -1
            f = ((t - 1.0 - i * 0.55) % 1.8) / 1.8
            busy = 1.0 + i * 0.55 < t < shut[i] - 0.6
            hop, al, ar, mouth = 0.0, 0.5, 0.5, "smile"
            lid = 1 - ease(span(t, shut[i] - 0.6, shut[i]))
            bulge = 0.0
            if busy:
                up = math.sin(math.pi * clamp(f / 0.5))
                al = ar = 0.7 + 1.7 * up
            if i == 1 and 13.6 < t < 17.0:             # the middle case is too full: bounce on it
                hop = 120 + 46 * abs(math.sin(TAU * 0.9 * (t - 13.6)))
                bulge = 26 * (1 - span(t, 14, 17)) * (0.6 + 0.4 * abs(math.cos(TAU * 0.9 * (t - 13.6))))
                al = ar = 2.4
                mouth = "open"
            done = t > 17.0
            if done:
                j = abs(math.sin(TAU * (0.9 * t + off)))
                hop, al, ar, mouth = 40 * j, 2.6, 2.6, "open"
            ey = 975 if not (i == 1 and 13.6 < t < 17.0) else 1000
            elf(cr, x, ey, 1.5, cast[i], t, arm_l=al, arm_r=ar, facing=facing, hop=hop * 1.0, off=off, mouth=mouth,
                tilt=0.07 * math.sin(TAU * (0.5 * t + off)))
            suitcase(cr, x, 1050, 1.35, cols[i], 0.0, bulge)
            if lid > 0.05:                              # open: show the inside edge and what sticks out
                for k in range(int(1 + 5 * span(t, 2, 12))):
                    cr.save()
                    cr.translate(x - 84 + k * 33, 934 - (k % 2) * 10 + (1 - lid) * 40)
                    cr.rotate(0.5 * math.sin(k * 2.1))
                    thing(cr, THINGS[(k + i * 2) % 7])
                    cr.restore()
                suitcase(cr, x, 1050, 1.35, cols[i], 0.0, 0)
            if busy and 0.08 < f < 0.8:                 # something flies in
                u = (f - 0.08) / 0.72
                src = x + (270 if facing > 0 else -270)
                gx = lerp(src, x, u)
                gy = lerp(980, 900, u) - 430 * math.sin(math.pi * u)
                cr.save()
                cr.translate(gx, gy)
                cr.rotate(u * TAU)
                cr.scale(1.35, 1.35)
                thing(cr, THINGS[(int((t - 1.0) / 1.8) + i * 3) % 7])
                cr.restore()
            if 0 < t - shut[i] < 0.7:
                for k in range(7):
                    a = TAU * k / 7
                    r = 90 + 200 * (t - shut[i])
                    sparkle(cr, x + r * math.cos(a), 960 + 0.6 * r * math.sin(a), 24, 1 - (t - shut[i]) / 0.7)
        # the fourth checks the list, then runs along the front with one last mitten
        if 6 < t < 12:
            u = (t - 6) / 6
            elf(cr, lerp(-160, W + 160, u), 1072, 1.0, cast[3], t, **walk(t, 0, 2.6), arm_r=2.5, arm_l=1.0, off=0.7,
                mouth="open", hold=lambda c: (c.scale(1.5, 1.5), thing(c, "mitten")))
        warm_light(cr, W / 2, 500, 1000, 0.10)
        vignette(cr, 0.5)
        label(cr, "Packing up...", t, PACK_S)
        fades(cr, t, PACK_S)
    return draw


# --- shot 3: goodbye, house ----------------------------------------------------------------------------

BYE_S = 20


def goodbye(hs: House) -> Callable:
    cast = [CAST[s.who] for s in hs.spots]
    xs = [300, 600, 1290, 1530]

    def draw(cr, t):
        lit = 1 - 0.75 * ease(span(t, 15.6, 16.6))
        room(cr, hs, t, lit=lit)
        # a thank-you card left on the floor by the rug
        cr.save()
        cr.translate(945, 1030)
        cr.rotate(-0.03)
        rrect(cr, -215, -190, 430, 190, 14)
        outline_fill(cr, "#FFF6E8", line=INK, width=5)
        rrect(cr, -201, -176, 402, 162, 10)
        stroke(cr, "#C4544A", 4)
        text(cr, "See you next", 0, -122, 52, "#C4544A", outline=None)
        text(cr, "Christmas!", 0, -62, 60, "#3E7D57", outline=None)
        cr.restore()
        px = 1730
        pet(cr, hs, px, 1010, 1.05, t)
        leave = [10.4, 11.0, 11.6, 15.0]
        for i in (0, 1, 2, 3):
            off, x = i * 0.27, xs[i]
            if t < leave[i]:
                if i == 3 and 5.5 < t < 9.6:            # a pat for the sleeping pet
                    u = ease(span(t, 5.5, 6.3)) - ease(span(t, 8.8, 9.6))
                    pat = 0.95 + 0.25 * math.sin(TAU * 1.2 * t)
                    elf(cr, x + 36 * u, 1050, 1.12, cast[i], t, pack=True, arm_r=lerp(0.4, pat, u), off=off,
                        tilt=0.14 * u, look_x=1)
                    continue
                big = 1.5 < t < 10
                elf(cr, x, 1050, 1.12, cast[i], t, pack=True, off=off, mouth="open" if big and i % 2 == 0 else "smile",
                    arm_r=wave(t, off) if big else 0.4, arm_l=wave(t, off + 0.4) if big and i == 1 else 0.4,
                    hop=12 * abs(math.sin(TAU * (0.75 * t + off))) if big else 0,
                    tilt=0.08 * math.sin(TAU * (0.5 * t + off)))
            else:                                       # off to the left, tiptoe
                sp = 330 if i < 3 else 420
                ex = x - sp * (t - leave[i])
                if ex > -200:
                    w = walk(t, off, 2.4)
                    look_back = i == 3 and 15.2 < t < 16.0
                    elf(cr, ex, 1050, 1.12, cast[i], t, pack=True, facing=1 if look_back else -1, off=off, **w,
                        arm_r=wave(t, 0) if i == 3 else 0.7)
        night_mood(cr, hs, t, lit)
        label(cr, "Goodbye, house! Thank you!", t, BYE_S)
        fades(cr, t, BYE_S)
    return draw


# --- shot 4: out to the sleigh -------------------------------------------------------------------------

SLEIGH_S = 24
_sky_out = Sky(41, n_stars=200, n_snow=200)


def moon(cr, x, y, r):
    warm_light(cr, x, y, r * 2.6, 0.4, "#FFF3C4")
    cr.arc(x, y, r, 0, TAU)
    fill(cr, "#FFF3C4")
    for dx, dy, rr in ((-0.3, -0.2, 0.16), (0.25, 0.1, 0.2), (-0.05, 0.45, 0.12), (0.35, -0.42, 0.1)):
        cr.arc(x + dx * r, y + dy * r, rr * r, 0, TAU)
        fill(cr, "#EFDDA0", 0.8)


def sleigh_back(cr, x, y, s):
    """Inside of the sleigh, behind the riders."""
    cr.save()
    cr.translate(x, y)
    cr.scale(s, s)
    cr.move_to(-330, -40)
    cr.curve_to(-390, -270, -240, -290, -190, -220)
    cr.line_to(300, -190)
    cr.line_to(300, -40)
    cr.close_path()
    outline_fill(cr, "#6E1522", line=INK, width=6)
    cr.restore()


def sleigh_front(cr, x, y, s):
    cr.save()
    cr.translate(x, y)
    cr.scale(s, s)
    for c, w in ((INK, 24), ("#FFD23F", 15)):
        cr.move_to(-380, 40)
        cr.curve_to(-200, 66, 220, 66, 380, 34)
        cr.curve_to(460, 18, 462, -52, 404, -40)
        stroke(cr, c, w)
        for lx in (-220, 0, 220):
            cr.move_to(lx, 46)
            cr.line_to(lx + 14, -20)
            stroke(cr, c, w * 0.7)
    cr.move_to(-340, -20)
    cr.curve_to(-430, -240, -330, -300, -270, -230)
    cr.curve_to(-230, -150, -150, -128, 0, -128)
    cr.curve_to(140, -128, 200, -140, 250, -176)
    cr.curve_to(330, -220, 390, -120, 320, -20)
    cr.close_path()
    outline_fill(cr, "#C4283A", line=INK, width=6)
    cr.move_to(-318, -52)
    cr.curve_to(-160, -40, 160, -40, 322, -52)
    stroke(cr, "#FFD23F", 9)
    for k in range(6):
        star_path(cr, -225 + k * 90, -86, 15, 7)
        fill(cr, "#FFE9A0")
    cr.restore()


RIDE = [-205, -110, -15, 80]        # the elves' places, before scaling
SANTA_SEAT = 205


def sack(cr, x, y, s):
    cr.save()
    cr.translate(x, y)
    cr.scale(s, s)
    cr.move_to(-90, 0)
    cr.curve_to(-120, -130, -60, -190, -20, -190)
    cr.line_to(20, -190)
    cr.curve_to(70, -190, 120, -130, 90, 0)
    cr.close_path()
    outline_fill(cr, "#8A6A4A", line=INK)
    cr.move_to(-34, -186)
    cr.line_to(34, -186)
    stroke(cr, "#FFD23F", 10)
    cr.restore()


def house_front(cr, hs: House, t, open_v):
    bx, by, bw, bh = 110, 330, 640, 470
    for k in range(5):                                  # chimney smoke
        f = wa.frac(t, 3, k / 5)
        cr.arc(620 + 26 * math.sin(f * 5 + k), 60 - f * 160, 18 + f * 34, 0, TAU)
        fill(cr, "#DDE6F5", 0.4 * (1 - f))
    rrect(cr, 580, 70, 84, 180, 4)
    outline_fill(cr, "#8A4A3E", line=INK)
    cr.rectangle(bx, by, bw, bh)
    outline_fill(cr, hs.front, line=INK, width=6)
    for y in range(by + 34, by + bh, 34):
        cr.move_to(bx + 4, y)
        cr.line_to(bx + bw - 4, y)
        stroke(cr, INK, 2, 0.18)
    cr.move_to(bx - 60, by + 14)
    cr.line_to(bx + bw / 2, by - 250)
    cr.line_to(bx + bw + 60, by + 14)
    cr.close_path()
    outline_fill(cr, hs.roof, line=INK, width=6)
    cr.move_to(bx - 74, by + 20)                        # snow on the roof
    cr.line_to(bx + bw / 2, by - 268)
    cr.line_to(bx + bw + 74, by + 20)
    for k in range(9):
        x0 = bx + bw + 74 - k * (bw / 2 + 74) / 9
        y0 = by + 20 - k * 288 / 9
        cr.curve_to(x0 - 10, y0 + 34, x0 - 30, y0 + 14, x0 - (bw / 2 + 74) / 9, y0 - 288 / 9 + 26)
    for k in range(9):
        x0 = bx + bw / 2 - k * (bw / 2 + 74) / 9
        y0 = by - 242 + k * 288 / 9
        cr.curve_to(x0 - 12, y0 + 20, x0 - 26, y0 + 50, x0 - (bw / 2 + 74) / 9, y0 + 288 / 9 - 4)
    cr.close_path()
    outline_fill(cr, "#F4F8FF", line="#8CA2C4", width=4)
    cr.arc(bx + bw / 2, by - 86, 42, 0, TAU)
    outline_fill(cr, "#FFD27A", line=INK, width=6)
    # window with the tree inside
    warm_light(cr, 245, 520, 230, 0.35)
    rrect(cr, 165, 440, 170, 170, 8)
    outline_fill(cr, "#FFD27A", line=INK, width=8)
    cr.save()
    rrect(cr, 169, 444, 162, 162, 6)
    cr.clip()
    tree(cr, 250, 622, 0.27, t)
    cr.restore()
    cr.move_to(250, 440)
    cr.line_to(250, 610)
    cr.move_to(165, 525)
    cr.line_to(335, 525)
    stroke(cr, "#FFF6E8", 7)
    for k in range(20):                                 # lights along the eaves
        x = bx - 40 + k * (bw + 80) / 19
        on = 0.5 + 0.5 * math.sin(ph(t, 4, k * 0.29))
        col = BULBS[k % len(BULBS)]
        warm_light(cr, x, by + 34, 32, 0.7 * on, col)
        cr.arc(x, by + 32, 8, 0, TAU)
        fill(cr, col, 0.55 + 0.45 * on)
    # doorway
    dx, dy, dw, dh = 470, 520, 190, 280
    rrect(cr, dx - 14, dy - 14, dw + 28, dh + 14, 12)
    outline_fill(cr, "#FFF6E8", line=INK)
    cr.rectangle(dx, dy, dw, dh)
    fill(cr, "#FFD88A" if open_v > 0.02 else hs.door)
    if open_v > 0.02:
        warm_light(cr, dx + dw / 2, dy + dh, 460, 0.45 * open_v)
    w = dw * (1 - 0.78 * open_v)
    cr.move_to(dx, dy)
    cr.line_to(dx + w, dy - 16 * open_v)
    cr.line_to(dx + w, dy + dh + 16 * open_v)
    cr.line_to(dx, dy + dh)
    cr.close_path()
    outline_fill(cr, hs.door, line=INK)
    if open_v < 0.5:                                    # wreath
        for k in range(14):
            a = TAU * k / 14
            cr.arc(dx + w / 2 + 38 * math.cos(a) * (1 - open_v), dy + 90 + 38 * math.sin(a), 15, 0, TAU)
            fill(cr, "#2A8A58" if k % 2 else "#1F6B45")
        star_path(cr, dx + w / 2, dy + 130, 15, 7)
        fill(cr, "#FFD23F")
    cr.arc(dx + w - 16, dy + 160, 8, 0, TAU)
    outline_fill(cr, "#FFD23F", line=INK, width=2.5)


def ground(cr, y=790):
    cr.move_to(0, y + 10)
    cr.curve_to(500, y - 20, 1300, y + 40, W, y - 30)
    cr.line_to(W, H)
    cr.line_to(0, H)
    cr.close_path()
    g = cairo.LinearGradient(0, y - 20, 0, H)
    g.add_color_stop_rgba(0, *rgb("#D9E6FB"))
    g.add_color_stop_rgba(1, *rgb("#9FB6DE"))
    cr.set_source(g)
    cr.fill()


def snow_front(cr, t, n=70, seed=3):
    rnd = random.Random(seed)
    for _ in range(n):
        x0, y0, r, k, o = rnd.random(), rnd.random(), rnd.uniform(3, 8), rnd.choice((2, 3)), rnd.random()
        y = (y0 + wa.frac(t, k)) % 1
        cr.arc((x0 + 0.02 * math.sin(ph(t, 2, o))) * W, y * H, r, 0, TAU)
        fill(cr, "#FFFFFF", 0.75)


def to_sleigh(hs: House) -> Callable:
    cast = [CAST[s.who] for s in hs.spots]
    sx, sy, ss = 1180, 960, 0.92
    out = [2.6, 4.4, 6.2, 8.0]                          # each leaves the doorway

    def draw(cr, t):
        _sky_out.draw(cr, 0, 0, W, H, t, hills=True)
        moon(cr, 1640, 190, 92)
        ground(cr)
        open_v = ease(span(t, 1.2, 2.2)) - ease(span(t, 13.0, 14.0))
        house_front(cr, hs, t, open_v)
        reindeer(cr, 1770, 900, 0.95, t, 0.0, facing=1)
        reindeer(cr, 1640, 985, 1.0, t, 0.4, facing=1)
        cr.move_to(sx + 330 * ss, sy - 90)              # reins
        cr.curve_to(1500, 900, 1580, 900, 1640, 880)
        stroke(cr, "#6B3E1C", 6)
        sleigh_back(cr, sx, sy, ss)
        sack(cr, sx - 250 * ss, sy - 90, 0.9)
        walkers = []
        for i, t0 in enumerate(out):
            seat_x, seat_y = sx + RIDE[i] * ss, sy - 52
            t1, t2 = t0 + 3.1, t0 + 3.9                 # reaches the sleigh, lands inside
            off = i * 0.29
            if t0 - 0.4 < t < t1:
                walkers.append((i, t0, t1, seat_x, off))
            elif t1 <= t < t2:
                u = (t - t1) / (t2 - t1)
                x = lerp(seat_x - 170, seat_x, u)
                y = lerp(1010, seat_y, u) - 230 * math.sin(math.pi * u)
                elf(cr, x, y, 0.78, cast[i], t, pack=True, arm_l=2.6, arm_r=2.6, mouth="open", off=off, shadow=False,
                    leg_l=0.5, leg_r=-0.5)
            elif t >= t2:
                j = abs(math.sin(TAU * (0.8 * t + off)))
                elf(cr, seat_x, seat_y, 0.78, cast[i], t, pack=False, arm_r=wave(t, off), off=off, shadow=False,
                    hop=8 * j, mouth="open" if i % 2 else "smile", facing=-1 if i < 2 else 1)
        # Santa waits, waves them in, then takes the reins
        board = ease(span(t, 13.4, 14.6))
        aboard = t >= 16.0
        if aboard:
            santa(cr, sx + SANTA_SEAT * ss, sy - 36, 0.66, t, arm_r=1.35, arm_l=wave(t, 0.2), legs=False, mouth="open")
        sleigh_front(cr, sx, sy, ss)
        if not aboard:
            x = lerp(1430, 1395, board)
            u = span(t, 14.6, 16.0)
            hop = 210 * math.sin(math.pi * u * 0.8)
            if u < 0.98:
                santa(cr, lerp(x, sx + SANTA_SEAT * ss, u), 1046 - hop - 60 * u, lerp(0.8, 0.68, u), t,
                      arm_l=wave(t, 0) if t < 13 else 0.8, arm_r=0.7 + 0.2 * math.sin(TAU * 0.5 * t), facing=1,
                      mouth="open" if t % 4 < 2 else "smile")
        for i, t0, t1, seat_x, off in walkers:          # over the snow, in front of everything
            u = span(t, t0 - 0.4, t1)
            x = lerp(565, seat_x - 170, u)
            y = lerp(806, 1010, ease(u * 1.15))
            w = walk(t, off, 2.6)
            elf(cr, x, y, lerp(0.62, 0.78, u), cast[i], t, pack=True, **w, arm_r=0.8, arm_l=0.6, off=off,
                mouth="open")
        if t > 18:                                      # sparkles gather under the runners
            a = span(t, 18, 21)
            for k in range(26):
                f = (k * 0.137 + t * 0.6) % 1
                sparkle(cr, sx - 400 + (k * 53) % 900, sy + 60 - f * 190, 10 + 12 * a, a * (1 - f))
        snow_front(cr, t)
        vignette(cr, 0.4)
        label(cr, "Santa is here to take them home!", t, SLEIGH_S)
        fades(cr, t, SLEIGH_S)
    return draw


# --- shot 5: home across the moon ----------------------------------------------------------------------

FLY_S = 22
_sky_fly = Sky(42, n_stars=260, n_snow=130)


def _village(cr, t, hs: House):
    rnd = random.Random(8)
    for layer, (y, sc, speed, shade) in enumerate(((930, 0.55, 14, 0.45), (1010, 0.85, 30, 0.2))):
        cr.rectangle(0, y, W, H - y)
        fill(cr, "#B9CBEA" if layer == 0 else "#D9E6FB")
        for k in range(14):
            x = (k * 220 + rnd.uniform(-30, 30) - speed * t) % (14 * 220) - 260
            w, h = 150 * sc, 100 * sc
            col = ("#C9695A", "#E3C583", "#8FB0C9", "#9A7FB8", "#7FB08F")[(k + layer) % 5]
            if k % 3 == 2:
                for j in range(3):
                    cr.move_to(x + 60 * sc, y - (190 - j * 46) * sc)
                    cr.line_to(x + (10 - j * 14) * sc, y - (90 - j * 42) * sc)
                    cr.line_to(x + (110 + j * 14) * sc, y - (90 - j * 42) * sc)
                    cr.close_path()
                    outline_fill(cr, "#2A6B52", line=INK, width=3)
                continue
            cr.rectangle(x, y - h, w, h + 14)
            outline_fill(cr, col, line=INK, width=3)
            cr.move_to(x - 16 * sc, y - h + 4)
            cr.line_to(x + w / 2, y - h - 84 * sc)
            cr.line_to(x + w + 16 * sc, y - h + 4)
            cr.close_path()
            outline_fill(cr, "#F4F8FF", line="#8CA2C4", width=3)
            for wx in (0.2, 0.6):
                rrect(cr, x + wx * w, y - h * 0.72, 30 * sc, 34 * sc, 3)
                outline_fill(cr, "#FFD27A", line=INK, width=2.5)


def fly(hs: House) -> Callable:
    cast = [CAST[s.who] for s in hs.spots]
    ss = 0.74

    def draw(cr, t):
        _sky_fly.draw(cr, 0, 0, W, H, t, hills=False)
        moon(cr, 960, 470, 300)
        _village(cr, t, hs)
        u = t / FLY_S
        x = lerp(-760, W + 460, u)
        y = 740 - 190 * math.sin(math.pi * clamp(u * 0.9)) + 12 * math.sin(TAU * 0.4 * t)
        rot = -0.12 * math.cos(math.pi * clamp(u * 0.9))
        # golden trail
        for k in range(46):
            back = k * 24 + (t * 60) % 24
            tx = x - 330 - back
            uu = clamp((tx + 760) / (W + 1220))
            ty = 740 - 190 * math.sin(math.pi * uu * 0.9) + 40 * math.sin(k * 1.7) + back * 0.05
            sparkle(cr, tx, ty, 18 - k * 0.3, (1 - k / 46) * (0.55 + 0.45 * math.sin(t * 5 + k)))
        cr.save()
        cr.translate(x, y)
        cr.rotate(rot)
        for i, (rx, ry) in enumerate(((560, -20), (760, -50))):
            g = 14 * math.sin(TAU * (0.8 * t + i * 0.3))
            cr.save()
            cr.translate(rx, ry + g)
            cr.rotate(-0.06 + 0.05 * math.sin(TAU * (0.8 * t + i * 0.3)))
            reindeer(cr, 0, 0, 0.8, t, i * 0.4, facing=1)
            cr.restore()
        cr.move_to(300 * ss, -80)
        cr.curve_to(380, -60, 460, -110, 830, -140)
        stroke(cr, "#6B3E1C", 5)
        sleigh_back(cr, 0, 0, ss)
        sack(cr, -250 * ss, -70, 0.72)
        for i in range(4):
            off = i * 0.29
            elf(cr, RIDE[i] * ss, -42, 0.64, cast[i], t, arm_r=wave(t, off), arm_l=wave(t, off + 0.5) if i % 2 else 0.5,
                off=off, shadow=False, hop=6 * abs(math.sin(TAU * (0.8 * t + off))),
                mouth="open" if i % 2 == 0 else "smile")
        santa(cr, SANTA_SEAT * ss, -28, 0.54, t, arm_r=1.35, arm_l=wave(t, 0.1), legs=False, mouth="open")
        sleigh_front(cr, 0, 0, ss)
        cr.restore()
        snow_front(cr, t, 40, 9)
        a = ease(span(t, 7.0, 8.5))
        if a > 0:
            cr.push_group()
            text(cr, "Goodnight, everyone!", W / 2, 150, 118, "#FFFFFF", outline="#2A1B5A", ow=20, max_w=1600)
            text(cr, "The elves will be back next Christmas", W / 2, 268, 62, "#FFE9A0", outline="#2A1B5A", ow=13,
                 max_w=1500)
            cr.pop_group_to_source()
            cr.paint_with_alpha(a)
        vignette(cr, 0.35)
        fades(cr, t, FLY_S, 0.6, 1.0)
    return draw


SHOTS: list[tuple[str, Callable, int]] = [
    ("down", down, DOWN_S), ("pack", packing, PACK_S), ("goodbye", goodbye, BYE_S),
    ("sleigh", to_sleigh, SLEIGH_S), ("fly", fly, FLY_S),
]


def reel_seconds() -> int:
    return len(HOUSES) * sum(s for _, _, s in SHOTS)


def thumbnail(dst) -> None:
    """1280x720 JPEG: the full sleigh by the house, with what happens in big letters."""
    import subprocess
    from pathlib import Path

    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    cr = cairo.Context(surf)
    cr.save()
    cr.translate(W, H)
    cr.scale(1.42, 1.42)
    cr.translate(-W, -H)
    to_sleigh(HOUSES[0])(cr, 17.2)
    cr.restore()
    g = cairo.LinearGradient(0, 0, 0, 520)
    g.add_color_stop_rgba(0, 0.03, 0.03, 0.18, 0.85)
    g.add_color_stop_rgba(1, 0.03, 0.03, 0.18, 0.0)
    cr.rectangle(0, 0, W, 520)
    cr.set_source(g)
    cr.fill()
    text(cr, "THE ELVES ARE", W / 2, 130, 190, "#FFFFFF", outline="#2A1B5A", ow=30, max_w=1700)
    text(cr, "GOING HOME!", W / 2, 320, 190, "#FFE27A", outline="#2A1B5A", ow=30, max_w=1500)
    rrect(cr, 50, H - 190, 330, 130, 65)
    fill(cr, "#E0182D")
    text(cr, "\u25cf LIVE", 215, H - 124, 74, "#FFFFFF", outline=None)
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    png = dst.with_suffix(".tmp.png")
    surf.write_to_png(str(png))
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(png), "-vf", "scale=1280:720",
                    "-q:v", "3", str(dst)], check=True)
    png.unlink(missing_ok=True)
