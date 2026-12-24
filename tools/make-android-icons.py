#!/usr/bin/env python3
"""Converte os ícones da marca (SVG) nos desenhos vetoriais do app Android."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / 'data/icons/hicolor/symbolic/apps'
RES = ROOT / 'android/app/src/main/res'
ICONS = ('add ban close dj heart heart-filled history home library more next pause play prev queue '
         'radio save search shuffle trash').split()
HEAD = '<vector xmlns:android="http://schemas.android.com/apk/res/android" android:width="{w}dp" ' \
       'android:height="{w}dp" android:viewportWidth="{v}" android:viewportHeight="{v}">\n'


def symbolic(source, target):
    paths = re.findall(r' d="([^"]+)"', source.read_text())
    body = ''.join(f'    <path android:fillColor="#FFFFFFFF" android:pathData="{d}"/>\n' for d in paths)
    (RES / 'drawable' / target).write_text(HEAD.format(w=24, v=16) + body + '</vector>\n')


for name in ICONS:
    symbolic(SRC / f'maestro-{name}-symbolic.svg', f'ic_{name.replace("-", "_")}.xml')
symbolic(SRC / 'br.dev.garagem.Maestro-symbolic.svg', 'media3_notification_small_icon.xml')


def shapes(svg, mono=False):
    out = ''
    for tag in re.findall(r'<path [^>]+>', svg):
        attr = dict(re.findall(r'([\w-]+)="([^"]*)"', tag))
        if 'stroke-opacity' in attr:
            continue
        if attr.get('stroke', 'none') != 'none':
            color = '#FFFFFF' if mono else attr['stroke']
            out += (f'        <path android:strokeColor="{color}" android:strokeWidth="{attr["stroke-width"]}" '
                    f'android:strokeLineCap="round" android:strokeLineJoin="round" android:pathData="{attr["d"]}"/>\n')
        else:
            color = '#FFFFFF' if mono else attr['fill']
            out += f'        <path android:fillColor="{color}" android:pathData="{attr["d"]}"/>\n'
    return out


logo = (ROOT / 'maestro/simbolo.svg').read_text()
(RES / 'drawable/simbolo.xml').write_text(
    HEAD.format(w=24, v=24) + '    <group>\n' + shapes(logo) + '    </group>\n</vector>\n')
# Ícone adaptativo: 108 dp de lado, com o símbolo dentro dos 66 dp centrais que nunca são cortados.
group = '    <group android:scaleX="2.5" android:scaleY="2.5" android:translateX="24" android:translateY="24">\n'
for target, mono in (('ic_launcher_foreground.xml', False), ('ic_launcher_mono.xml', True)):
    (RES / 'drawable' / target).write_text(
        HEAD.format(w=108, v=108) + group + shapes(logo, mono) + '    </group>\n</vector>\n')
(RES / 'mipmap-anydpi-v26/ic_launcher.xml').write_text('''<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@color/painel"/>
    <foreground android:drawable="@drawable/ic_launcher_foreground"/>
    <monochrome android:drawable="@drawable/ic_launcher_mono"/>
</adaptive-icon>
''')
