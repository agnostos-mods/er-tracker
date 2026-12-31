#!/usr/bin/env python3
"""Draws the map's own category symbols (original artwork, no traced sources).

    python3 make_icons.py [out_dir]

Needs rsvg-convert (librsvg) and Pillow. Each symbol is an SVG on a 128 px grid,
rendered at 4x and reduced, with the same ring, margin and glow as its neighbours.
"""
import io
import subprocess
import sys
from pathlib import Path

from PIL import Image

DEFS = '''<defs>
 <filter id="glow" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="4.2"/></filter>
 <filter id="soft" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="2.4"/></filter>
 <filter id="paint" x="-15%" y="-15%" width="130%" height="130%"><feTurbulence type="fractalNoise" baseFrequency=".09 .13" numOctaves="3" seed="7" result="n"/>
  <feColorMatrix in="n" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  1.100 0 0 0 -.38" result="d"/>
  <feComposite in="d" in2="SourceAlpha" operator="in" result="g"/><feMerge><feMergeNode in="SourceGraphic"/><feMergeNode in="g"/></feMerge></filter>
 <radialGradient id="disc" cx=".5" cy=".42" r=".62"><stop offset="0" stop-color="{d0}"/><stop offset="1" stop-color="{d1}"/></radialGradient>
 <linearGradient id="ring" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{r0}"/><stop offset="1" stop-color="{r1}"/></linearGradient>
 <linearGradient id="bone" x1=".2" y1="0" x2=".7" y2="1"><stop offset="0" stop-color="#fffaf0"/><stop offset=".55" stop-color="#e2d3b0"/><stop offset="1" stop-color="#a08a62"/></linearGradient>
 <linearGradient id="horn" x1="1" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#8d7446"/><stop offset="1" stop-color="#fff0c8"/></linearGradient>
 <linearGradient id="steelL" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#f4f1ee"/><stop offset="1" stop-color="#9a9698"/></linearGradient>
 <linearGradient id="steelR" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#a29da0"/><stop offset="1" stop-color="#5b5559"/></linearGradient>
 <linearGradient id="gold" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffe9a0"/><stop offset="1" stop-color="#b98528"/></linearGradient>
 <linearGradient id="cloak" x1=".1" y1="0" x2=".8" y2="1"><stop offset="0" stop-color="#a9ecd6"/><stop offset=".5" stop-color="#4fa58d"/><stop offset="1" stop-color="#22584b"/></linearGradient>
 <linearGradient id="face" x1=".1" y1="0" x2=".9" y2="1"><stop offset="0" stop-color="#fff3df"/><stop offset="1" stop-color="#c39c78"/></linearGradient>
</defs>'''

INK = '#0b0906'


def svg(body, d0='#3a332a', d1='#15110c', r0='#fff6c8', r1='#cdb765'):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 128 128">'
            + DEFS.format(d0=d0, d1=d1, r0=r0, r1=r1) + body + '</svg>')


def both(half):
    """A half drawing plus its mirror image."""
    return half + f'<g transform="translate(128 0) scale(-1 1)">{half}</g>'


def framed(shape, glow, body, width=6):
    """A frame like the neighbouring sprites have: glow, dark edge, field, bright ring."""
    return (f'<g fill="{glow}" stroke="{glow}" stroke-width="9" filter="url(#glow)" opacity=".85">{shape}</g>'
            f'<g fill="url(#disc)" stroke="{INK}" stroke-width="{width + 4}">{shape}</g>'
            f'<g filter="url(#paint)">{body}</g>'
            f'<g fill="none" stroke="url(#ring)" stroke-width="{width}">{shape}</g>')


CIRCLE = '<circle cx="64" cy="64" r="45"/>'
DIAMOND = '<path stroke-linejoin="round" d="M64 12 L112 64 L64 116 L16 64 Z"/>'
CLIP = '<clipPath id="in"><circle cx="64" cy="64" r="43"/></clipPath>'
JADE = dict(d0='#29433c', d1='#0d1a17', r0='#dcfff2', r1='#6fc0a6')
BLOOD = dict(d0='#5c1210', d1='#1a0505', r0='#ff9a86', r1='#d3261d')
AMBER = dict(d0='#5e4310', d1='#1c1304', r0='#fff6c8', r1='#e0a92e')
CRIMSON = dict(d0='#a3231c', d1='#3d0806', r0='#ffeeb0', r1='#c9942f')


# --- characters ---------------------------------------------------------------
def npc_hood():
    body = CLIP + f'''<g clip-path="url(#in)" stroke="{INK}" stroke-linejoin="round">
     <path fill="url(#cloak)" stroke-width="5" d="M65 23 C44 25 34 42 36 60 C36 70 32 76 26 81 C18 86 15 98 15 114 L113 114 C113 98 110 86 102 81 C96 76 92 70 92 60 C94 42 84 27 65 23 Z"/>
     <path fill="none" stroke="#d9fff2" stroke-width="3.500" stroke-linecap="round" opacity=".85" d="M58 29 C46 34 41 46 42 60"/>
     <path fill="#0e1d19" stroke="none" d="M64 35 C49 37 44 49 45 62 C46 76 54 87 64 90 C74 87 82 76 83 62 C84 49 79 37 64 35 Z"/>
     <path fill="url(#face)" stroke="none" d="M64 47 C53 47 50 54 51 63 C52 74 58 83 64 84 C70 83 76 74 77 63 C78 54 75 47 64 47 Z"/>
     <path fill="#6b4a33" stroke="none" opacity=".55" d="M51 60 C50 52 54 47 64 47 C74 47 78 52 77 60 C72 54 56 54 51 60 Z"/>
     <path fill="#7a5238" stroke="none" opacity=".5" d="M65 48 C74 47 78 54 77 63 C76 74 70 83 64 84 L67 74 L64 70 Z"/>
     {both('<path fill="none" stroke="#3a2416" stroke-width="2.600" stroke-linecap="round" d="M55 64.500 L60.500 65.500"/>')}
     <path fill="none" stroke="#6b3a2a" stroke-width="2.200" stroke-linecap="round" d="M60.500 77 L67.500 77"/>
     <path fill="none" stroke="#17352d" stroke-width="4" stroke-linecap="round" d="M64 95 L64 108 M44 90 L36 108 M84 90 L92 108"/>
    </g>'''
    return svg(framed(CIRCLE, '#8fd6be', body), **JADE)


# --- invaders -----------------------------------------------------------------
HELM_HALF = f'''<path fill="url(#steelL)" d="M64 27 C49 31 42 43 42 57 L45 80 L64 98 Z"/>'''


def helm(scale=1, dy=0):
    return f'''<g transform="translate({64 - 64 * scale} {64 - 64 * scale + dy}) scale({scale})">
     <path fill="{INK}" stroke="{INK}" stroke-width="8" stroke-linejoin="round" d="M64 27 C49 31 42 43 42 57 L45 80 L64 98 L83 80 L86 57 C86 43 79 31 64 27 Z"/>
     {HELM_HALF}
     <path fill="url(#steelR)" d="M64 27 C79 31 86 43 86 57 L83 80 L64 98 Z"/>
     {both(f'<path fill="{INK}" d="M41 52 L64 62 L64 72 L43 66 Z"/>')}
     {both('<path fill="#ff3a22" d="M46 57.500 L60 63.500 L59 67.500 L47 63.500 Z"/>')}
     <path stroke="{INK}" stroke-width="3" d="M64 72 L64 97"/>
     {both(f'<path fill="none" stroke="{INK}" stroke-width="2.600" stroke-linecap="round" d="M50 76 L58 82 M52 83 L58 87"/>')}
     <path fill="none" stroke="#fff" stroke-width="2.500" stroke-linecap="round" opacity=".8" d="M58 33 C50 38 47 45 47 51"/></g>'''


def invader_helm():
    return svg(framed(DIAMOND, '#ff3524', helm(.98, 1)), **BLOOD)


# --- bosses -------------------------------------------------------------------
def skull(horns=True, crown=False):
    h = f'<path fill="url(#horn)" stroke="{INK}" stroke-width="5" stroke-linejoin="round" d="M50 42 C36 44 25 36 22 14 C9 34 14 60 42 62 Z"/><path fill="none" stroke="#5a4522" stroke-width="2.600" stroke-linecap="round" d="M19 40 L27 35 M26 50 L33 43"/>'
    c = f'<path fill="url(#gold)" stroke="{INK}" stroke-width="4" stroke-linejoin="round" d="M36 46 L30 18 L46 31 L64 12 L82 31 L98 18 L92 46 Z"/>'
    return ((both(h) if horns else '') + f'''
     <path fill="url(#bone)" stroke="{INK}" stroke-width="5" stroke-linejoin="round" d="M64 33 C45 33 37 45 38 60 C38 69 42 74 48 78 L50 93 C54 98 74 98 78 93 L80 78 C86 74 90 69 90 60 C91 45 83 33 64 33 Z"/>
     <path fill="#6d5733" opacity=".35" d="M74 35 C87 40 90 52 89 62 C88 70 84 74 79 78 L77 93 C74 95 70 96 68 96 C76 86 84 60 74 35 Z"/>
     {both(f'<path fill="{INK}" d="M44 58 L60 65 C61 74 56 77 51 76 C45 74 43 67 44 58 Z"/>')}
     <path fill="{INK}" d="M64 72 L69 82 L59 82 Z"/>
     <path stroke="{INK}" stroke-width="3.500" d="M57 87 L57 96 M64 87 L64 96 M71 87 L71 96"/>''' + (c if crown else ''))


def boss_break():
    """Horns rise over the ring, so the outline itself is horned."""
    ring = framed('<circle cx="64" cy="70" r="43"/>', '#ff5a3c', '', 6)
    glow = '<g filter="url(#glow)" opacity=".8" fill="#ff5a3c" stroke="#ff5a3c" stroke-width="1">' + both('<path d="M46 40 C32 42 20 34 17 10 C3 32 9 60 40 62 Z"/>') + '</g>'
    return svg(glow + ring + f'<g transform="translate(-7.680 -1) scale(1.120)" filter="url(#paint)">{skull()}</g>', **CRIMSON)


# --- enemies that come only once ----------------------------------------------
def scarab():
    """A beetle from above, rolling its teardrop."""
    leg = f'<path fill="none" stroke="{INK}" stroke-width="7" stroke-linecap="round" d="{{0}}"/><path fill="none" stroke="#8fd3e6" stroke-width="3" stroke-linecap="round" d="{{0}}"/>'
    legs = both(''.join(leg.format(d) for d in ('M50 62 L36 52 L33 41', 'M48 74 L32 74 L25 66', 'M51 86 L39 94 L37 104')))
    body = CLIP + f'''<g clip-path="url(#in)">{legs}
     <path fill="#dffaff" stroke="{INK}" stroke-width="4" stroke-linejoin="round" d="M64 18 C71 29 76 34 76 42 C76 50 71 55 64 55 C57 55 52 50 52 42 C52 34 57 29 64 18 Z"/>
     <path fill="#fff" opacity=".9" d="M60 34 C56 39 56 45 59 48 C58 43 58 39 60 34 Z"/>
     <path fill="url(#steelR)" stroke="{INK}" stroke-width="4" stroke-linejoin="round" d="M50 62 C50 53 78 53 78 62 L76 69 L52 69 Z"/>
     <path fill="url(#shell)" stroke="{INK}" stroke-width="4" stroke-linejoin="round" d="M51 68 L77 68 C86 80 83 99 64 106 C45 99 42 80 51 68 Z"/>
     <path stroke="{INK}" stroke-width="3" d="M64 69 L64 105"/>
     <path fill="none" stroke="#f2fdff" stroke-width="2.600" stroke-linecap="round" opacity=".85" d="M53 75 C49 82 50 90 55 96"/></g>'''
    shell = '<defs><linearGradient id="shell" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#c9f2fb"/><stop offset="1" stop-color="#3c8398"/></linearGradient></defs>'
    return svg(shell + framed(CIRCLE, '#9fe0f0', body), d0='#24464f', d1='#0a1619', r0='#eafcff', r1='#79c1d3')


def elite():
    """Three claw marks: something strong lives here."""
    claw = lambda dx, k: (f'<g transform="translate({dx} 0)"><path fill="url(#claw)" stroke="{INK}" stroke-width="4" stroke-linejoin="round" '
                          f'd="M74 {64 - 38 * k} C78 {64 - 6 * k} 66 {64 + 24 * k} 42 {64 + 37 * k} C48 {64 + 14 * k} 53 {64 - 14 * k} 74 {64 - 38 * k} Z"/></g>')
    body = CLIP + f'<g clip-path="url(#in)">{claw(-15, .8)}{claw(5, 1)}{claw(25, .8)}</g>'
    grad = '<defs><linearGradient id="claw" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff0d2"/><stop offset="1" stop-color="#ff8a34"/></linearGradient></defs>'
    return svg(grad + framed(CIRCLE, '#f0953c', body), d0='#54290c', d1='#190b03', r0='#ffe3b8', r1='#d5782a')


# --- items --------------------------------------------------------------------
def golden_rune():
    """A bright knot of light: the map is brown, so the symbol must not be."""
    ray = ''.join(f'<path transform="rotate({a} 64 64)" d="M64 27 L69 52 L59 52 Z"/>' for a in range(0, 360, 45))
    swirl = ''.join(f'<path transform="rotate({a} 64 64)" d="M64 44 C78 44 84 56 78 66"/>' for a in (0, 120, 240))
    body = f'''<g fill="#ffb92e" filter="url(#soft)" opacity=".95"><circle cx="64" cy="64" r="27"/></g>
     <g fill="#ffe28a" stroke="{INK}" stroke-width="1.200" stroke-linejoin="round">{ray}</g>
     <circle cx="64" cy="64" r="19" fill="url(#gold)" stroke="{INK}" stroke-width="3"/>
     <g fill="none" stroke="#fffbe6" stroke-width="4" stroke-linecap="round" transform="translate(12.800 12.800) scale(.8)">{swirl}</g>
     <circle cx="64" cy="64" r="5" fill="#fffef2"/>'''
    return svg(framed(CIRCLE, '#ffd24a', body), **AMBER)


def unknown():
    hook = 'M50 53 Q50 38 64.500 38 Q79 38 79 51 Q79 60 70 65 Q65 68 65 77'
    body = (f'<path d="{hook}" fill="none" stroke="{INK}" stroke-width="15" stroke-linecap="round"/>'
            f'<path d="{hook}" fill="none" stroke="url(#steelL)" stroke-width="9" stroke-linecap="round"/>'
            f'<circle cx="65" cy="90" r="6.500" fill="url(#steelL)" stroke="{INK}" stroke-width="3"/>')
    return svg(framed(CIRCLE, '#d6d6d0', body), r0='#f2f2ee', r1='#a5a59f')


SYMBOLS = {'npc.png': npc_hood, 'invader.png': invader_helm, 'boss_mark.png': boss_break,
           'rune.png': golden_rune, 'scarab.png': scarab, 'elite.png': elite,
           'misc.png': unknown}


def render(source, path, size=128):
    png = subprocess.run(['rsvg-convert', '-w', str(size * 4), '-h', str(size * 4)], input=source.encode(),
                         stdout=subprocess.PIPE, check=True).stdout
    Image.open(io.BytesIO(png)).convert('RGBA').resize((size, size), Image.LANCZOS).save(path, optimize=True)


def main(args):
    out = Path(args[0]) if args else Path(__file__).resolve().parent.parent / 'web/icons/categories'
    out.mkdir(parents=True, exist_ok=True)
    for name, draw in SYMBOLS.items():
        render(draw(), out / name)
        print(out / name)


if __name__ == '__main__':
    main(sys.argv[1:])
