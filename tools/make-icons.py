#!/usr/bin/env python3
"""Gera os ícones de interface do Maestro em data/icons a partir de design/ (usa o Inkscape).

Os simbólicos saem só com formas preenchidas, que é o que o GTK recolore com a cor do tema.
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'design'))
from icons import ICONS  # noqa: E402

OUT = ROOT / 'data' / 'icons' / 'hicolor'


def to_fill(parts):
    shapes = ''.join(
        f'<path d="{d}" fill="none" stroke="#000" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>'
        if kind == 's' else f'<path d="{d}" fill="#000"/>' for kind, d in parts)
    src = f'<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">{shapes}</svg>'
    out = subprocess.run(
        ['inkscape', '--pipe', '--actions=select-all:all;object-stroke-to-path;select-all:all;path-union',
         '--export-type=svg', '--export-plain-svg', '--export-filename=-'],
        input=src, capture_output=True, text=True, timeout=120).stdout
    paths = re.findall(r'\sd="([^"]+)"', out)
    if not paths:
        raise SystemExit(f'Inkscape não devolveu caminhos:\n{out[:500]}')
    body = ''.join(f'<path fill="#222" d="{d}"/>' for d in paths)
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">{body}</svg>\n'


def main():
    sym = OUT / 'symbolic' / 'apps'
    sym.mkdir(parents=True, exist_ok=True)
    for name, parts in ICONS.items():
        (sym / f'maestro-{name}-symbolic.svg').write_text(to_fill(parts))
        print('ok', name)
    # O logotipo e o ícone do app saem do tools/make-logo.py.


if __name__ == '__main__':
    main()
