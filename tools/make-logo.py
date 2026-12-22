#!/usr/bin/env python3
"""Gera a marca do Maestro (direção Cabine): símbolo, logotipo do app e ícones.

O símbolo são três faders de mesa de DJ: os botões (laranja) ficam em alto, baixo e alto e a
linha entre eles desenha o M; os trilhos de fora são as hastes do M. Grade de 24 unidades.
O nome "MAESTRO" vem da fonte Big Shoulders Display (OFL, fonts.google.com/specimen/Big+Shoulders+Display),
convertida em contornos para o app não depender da fonte.

Uso: tools/make-logo.py caminho/BigShouldersDisplay[wght].ttf   (precisa de fonttools e do Inkscape)
Saídas: maestro/logo.svg, maestro/simbolo.svg, os ícones do app em data/icons/ e os arquivos-mestre em design/marca/.
Manual da marca: design/marca/manual/index.html.
"""
import re
import subprocess
import sys
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parent.parent
MARCA = ROOT / 'design' / 'marca'
ICONS = ROOT / 'data' / 'icons' / 'hicolor'

# Paleta oficial (ver o manual).
CABINE = '#0F0F10'   # fundo
PAINEL = '#17171A'   # superfícies, placa do ícone
TRILHO = '#45454B'   # trilho do meio e elementos inativos (no escuro)
TRILHO_CLARO = '#C9C6BE'
PAPEL = '#F2F0EB'    # texto e hastes no escuro
SINAL = '#FF6A1A'    # o único acento: botões, ação e estado ativo

TRACO = 2.4                               # espessura dos traços, em unidades da grade
BOTOES = ((5, 6), (12, 14), (19, 6))      # centro de cada botão
BOTAO_W, BOTAO_H, BOTAO_R = 6, 3.2, 1.1
TOPO, BASE = 3.4, 21.2                    # extensão vertical visível do símbolo (com as pontas)
PESO = 800
ESPACO_LETRAS = 0.02                      # +2% do corpo entre as letras do nome


def botao(x, y, s=1.0, ox=0.0, oy=0.0):
    """Botão do fader como caminho (retângulo arredondado), já na escala e posição finais."""
    w, h, r = BOTAO_W * s, BOTAO_H * s, BOTAO_R * s
    x0, y0 = ox + x * s - w / 2, oy + y * s - h / 2
    return (f'M{x0 + r:.3f} {y0:.3f}H{x0 + w - r:.3f}A{r:.3f} {r:.3f} 0 0 1 {x0 + w:.3f} {y0 + r:.3f}'
            f'V{y0 + h - r:.3f}A{r:.3f} {r:.3f} 0 0 1 {x0 + w - r:.3f} {y0 + h:.3f}H{x0 + r:.3f}'
            f'A{r:.3f} {r:.3f} 0 0 1 {x0:.3f} {y0 + h - r:.3f}V{y0 + r:.3f}A{r:.3f} {r:.3f} 0 0 1 {x0 + r:.3f} {y0:.3f}Z')


def simbolo(haste, meio, acento, s=1.0, ox=0.0, oy=0.0, mono=False, ranhura=None):
    """O símbolo em coordenadas absolutas (sem transform: os ícones simbólicos do GTK não os aplicam)."""
    p = lambda x, y: f'{ox + x * s:.3f} {oy + y * s:.3f}'
    w = TRACO * s
    g = '<g stroke-linecap="round" stroke-linejoin="round" fill="none">'
    if not mono:
        g += f'<path d="M{p(12, 4)}V{oy + 20 * s:.3f}" stroke="{meio}" stroke-width="{w:.3f}"/>'
    g += (f'<path d="M{p(5, 4.6)}V{oy + 20 * s:.3f}M{p(19, 4.6)}V{oy + 20 * s:.3f}" '
          f'stroke="{haste}" stroke-width="{w:.3f}"/>')
    g += f'<path d="M{p(5, 6)}L{p(12, 14)}L{p(19, 6)}" stroke="{acento}" stroke-width="{w:.3f}"/>'
    for x, y in BOTOES:
        g += f'<path d="{botao(x, y, s, ox, oy)}" fill="{acento}" stroke="none"/>'
        if ranhura:  # linha de indicação do botão, só em tamanhos grandes
            g += (f'<path d="M{p(x - 2, y)}H{ox + (x + 2) * s:.3f}" stroke="{ranhura}" '
                  f'stroke-width="{0.45 * s:.3f}" stroke-opacity=".55"/>')
    return g + '</g>'


def svg(w, h, corpo, vb=None):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:g}" height="{h:g}" '
            f'viewBox="{vb or f"0 0 {w:g} {h:g}"}">{corpo}</svg>\n')


def contornos(fonte):
    """Converte traços em preenchimento (o GTK só recolore preenchimentos nos ícones simbólicos)."""
    saida = subprocess.run(
        ['inkscape', '--pipe', '--actions=select-all:all;object-stroke-to-path;select-all:all;path-union',
         '--export-type=svg', '--export-plain-svg', '--export-filename=-'],
        input=fonte, capture_output=True, text=True, timeout=120).stdout
    caminhos = re.findall(r'\sd="([^"]+)"', saida)
    if not caminhos:
        sys.exit('Inkscape não devolveu contornos.')
    return caminhos


def nome(fonte_path):
    """'MAESTRO' em contornos, com a linha de base em y=0. Devolve (caminhos, largura, altura das maiúsculas)."""
    font = instantiateVariableFont(TTFont(fonte_path), {'wght': PESO})
    glyphs, cmap = font.getGlyphSet(), font.getBestCmap()
    upm = font['head'].unitsPerEm
    cap = font['OS/2'].sCapHeight
    x, partes = 0.0, []
    for i, ch in enumerate('MAESTRO'):
        g = cmap[ord(ch)]
        pen = SVGPathPen(glyphs)
        glyphs[g].draw(TransformPen(pen, (1, 0, 0, -1, x, 0)))
        partes.append(pen.getCommands())
        x += glyphs[g].width + (upm * ESPACO_LETRAS if i < 6 else 0)
    return partes, x, cap


def logotipo(fonte_path):
    """Assinatura horizontal: símbolo da altura das maiúsculas, espaço de 1/3 do símbolo, nome em Papel."""
    partes, largura_nome, cap = nome(fonte_path)
    s = cap / (BASE - TOPO)                    # símbolo visível = altura das maiúsculas
    margem = cap * 0.04
    sx = -2 * s + margem                       # o símbolo visível começa em x=2 da grade
    sy = -TOPO * s + margem
    largura_simb = 20 * s
    gx = margem + largura_simb + largura_simb / 3
    corpo = simbolo(PAPEL, TRILHO, SINAL, s, sx, sy)
    corpo += (f'<g fill="{PAPEL}" transform="translate({gx:.1f} {cap + margem:.1f})">'
              + ''.join(f'<path d="{d}"/>' for d in partes) + '</g>')
    w, h = gx + largura_nome + margem, cap + 2 * margem
    return svg(round(w), round(h), corpo)


def icone_app():
    placa = (f'<rect x="8" y="8" width="112" height="112" rx="28" fill="{PAINEL}"/>'
             f'<rect x="8.5" y="8.5" width="111" height="111" rx="27.5" fill="none" stroke="#fff" stroke-opacity=".08"/>')
    return svg(128, 128, placa + simbolo(PAPEL, TRILHO, SINAL, 3.5, 22, 22, ranhura=CABINE))


def simbolico():
    """Ícone de 16 px da gaveta: símbolo mono desenhado direto no quadro de 16, só preenchimentos."""
    s = 16 / 24
    caminhos = contornos(svg(16, 16, simbolo('#000', '#000', '#000', s, mono=True)))
    return svg(16, 16, ''.join(f'<path fill="#222" d="{d}"/>' for d in caminhos))


def main(fonte_path):
    MARCA.mkdir(parents=True, exist_ok=True)
    saidas = {
        MARCA / 'simbolo-escuro.svg': svg(24, 24, simbolo(PAPEL, TRILHO, SINAL)),
        ROOT / 'maestro' / 'simbolo.svg': svg(24, 24, simbolo(PAPEL, TRILHO, SINAL)),
        MARCA / 'simbolo-claro.svg': svg(24, 24, simbolo(CABINE, TRILHO_CLARO, SINAL)),
        MARCA / 'simbolo-mono.svg': svg(24, 24, simbolo(CABINE, CABINE, CABINE, mono=True)),
        MARCA / 'icone-app.svg': icone_app(),
        ROOT / 'maestro' / 'logo.svg': logotipo(fonte_path),
    }
    sym = simbolico()
    saidas[MARCA / 'simbolo-simbolico.svg'] = sym
    saidas[ICONS / 'symbolic' / 'apps' / 'br.dev.garagem.Maestro-symbolic.svg'] = sym
    saidas[ICONS / 'scalable' / 'apps' / 'br.dev.garagem.Maestro.svg'] = saidas[MARCA / 'icone-app.svg']
    for caminho, conteudo in saidas.items():
        caminho.write_text(conteudo)
        print('ok:', caminho.relative_to(ROOT))


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
