#!/usr/bin/env python3
"""Gera o logotipo "Maestro" e os ícones do app a partir da marca M.

O "M" é desenhado aqui (é a marca, igual no ícone); "aestro" vem da fonte Outfit (OFL,
fonts.google.com/specimen/Outfit), convertida em contornos para não depender da fonte.
Uso: tools/make-logo.py caminho/Outfit[wght].ttf   (precisa de fonttools)
"""
import subprocess
import sys
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parent.parent
WEIGHT = 500
GRADIENT = ('#2A1E5C', '#5B3BD9', '#FF5E7E')


def m_path(stem, cap, x0=0.0, baseline=0.0):
    """Marca M: hastes retas, cantos de cima e o "V" do meio arredondados, V até 62% da altura."""
    w = cap * 0.98
    half = stem / 2
    top = baseline - cap + half
    return (f'M{x0 + half:.1f} {baseline:.1f}V{top:.1f}L{x0 + w / 2:.1f} {baseline - cap * 0.38:.1f}'
            f'L{x0 + w - half:.1f} {top:.1f}V{baseline:.1f}'), w


def stroke_to_fill(svg):
    out = subprocess.run(
        ['inkscape', '--pipe', '--actions=select-all:all;object-stroke-to-path;select-all:all;path-union',
         '--export-type=svg', '--export-plain-svg', '--export-filename=-'],
        input=svg, capture_output=True, text=True, timeout=120).stdout
    import re
    return re.findall(r'\sd="([^"]+)"', out)


def main(font_path):
    font = instantiateVariableFont(TTFont(font_path), {'wght': WEIGHT})
    glyphs, cmap = font.getGlyphSet(), font.getBestCmap()
    cap = font['OS/2'].sCapHeight
    # Espessura da haste: largura do "l" no peso escolhido.
    from fontTools.pens.boundsPen import BoundsPen
    bp = BoundsPen(glyphs)
    glyphs[cmap[ord('l')]].draw(bp)
    stem = bp.bounds[2] - bp.bounds[0]

    baseline = cap + 20
    m_d, m_w = m_path(stem, cap, 0, baseline)
    m_fill = stroke_to_fill(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="2000" height="1000"><path d="{m_d}" fill="none" '
        f'stroke="#000" stroke-width="{stem}" stroke-linejoin="round" stroke-linecap="butt"/></svg>')

    x = m_w + cap * 0.07
    parts = []
    for ch in 'aestro':
        name = cmap[ord(ch)]
        pen = SVGPathPen(glyphs)
        glyphs[name].draw(TransformPen(pen, (1, 0, 0, -1, x, baseline)))
        parts.append(pen.getCommands())
        x += glyphs[name].width
    width, height = x, baseline + 20
    paths = ''.join(f'<path d="{d}"/>' for d in [*m_fill, *parts])
    (ROOT / 'maestro' / 'logo.svg').write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.0f} {height:.0f}" '
        f'width="{width:.0f}" height="{height:.0f}"><g fill="#FFFFFF">{paths}</g></svg>\n')

    # Ícone do app: a marca M branca sobre o quadro em degradê.
    scale = 54 / cap
    icon_m = ''.join(f'<path d="{d}"/>' for d in m_fill)
    mx = 64 - m_w * scale / 2
    my = 64 - (baseline - cap / 2) * scale
    stops = ''.join(f'<stop offset="{i / (len(GRADIENT) - 1):.2f}" stop-color="{c}"/>' for i, c in enumerate(GRADIENT))
    (ROOT / 'data/icons/hicolor/scalable/apps/br.dev.garagem.Maestro.svg').write_text(f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="128" height="128">
  <defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">{stops}</linearGradient>
    <radialGradient id="glow" cx="0.3" cy="0.2" r="0.8"><stop offset="0" stop-color="#fff" stop-opacity="0.2"/>
      <stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient></defs>
  <rect x="8" y="8" width="112" height="112" rx="30" fill="url(#bg)"/>
  <rect x="8" y="8" width="112" height="112" rx="30" fill="url(#glow)"/>
  <g fill="#FFFFFF" transform="translate({mx:.2f} {my:.2f}) scale({scale:.4f})">{icon_m}</g>
</svg>
''')

    # Ícone simbólico (gaveta): o M redesenhado direto no quadro de 16 (o GTK não aplica
    # transformações de grupo em ícones simbólicos).
    s16 = 11 / cap
    d16, w16 = m_path(stem * s16, cap * s16, 8 - m_w * s16 / 2, 8 + cap * s16 / 2)
    sym = stroke_to_fill(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16"><path d="{d16}" '
        f'fill="none" stroke="#000" stroke-width="{stem * s16:.3f}" stroke-linejoin="round"/></svg>')
    (ROOT / 'data/icons/hicolor/symbolic/apps/br.dev.garagem.Maestro-symbolic.svg').write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">'
        + ''.join(f'<path fill="#222" d="{d}"/>' for d in sym) + '</svg>\n')
    print(f'ok: cap={cap} stem={stem:.0f} largura={width:.0f}')


if __name__ == '__main__':
    main(sys.argv[1])
