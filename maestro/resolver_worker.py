"""Processo auxiliar: descobre a URL do áudio de cada faixa com o yt-dlp.

Roda separado do app porque o yt-dlp ocupa ~100 MB enquanto trabalha; terminando,
o processo sai e a memória volta para o sistema. Uma linha JSON por faixa na saída.
"""

import json
import os
import sys
from urllib.parse import parse_qs, urlparse

for path in reversed(os.environ.get('MAESTRO_PATH', '').split(os.pathsep)):
    if path:
        sys.path.insert(0, path)

import yt_dlp  # noqa: E402

# `--alt`: segunda tentativa com outro formato (AAC) quando o YouTube recusa o Opus.
ALT = sys.argv[1:2] == ['--alt']
VIDEO_IDS = sys.argv[2:] if ALT else sys.argv[1:]

OPTIONS = {
    'quiet': True,
    'no_warnings': True,
    'format': 'bestaudio[ext=m4a]/bestaudio' if ALT else 'bestaudio[acodec=opus]/bestaudio',
    'skip_download': True,
    'noplaylist': True,
    'js_runtimes': {'node': {}, 'deno': {}},
}

# Login do YouTube do navegador ("chrome:Default", "firefox"...): passa pela verificação
# anti-robô quando o YouTube bloqueia a conexão. Os cookies são lidos a cada execução, direto
# do navegador, e não são guardados pelo Maestro.
COOKIES = os.environ.get('MAESTRO_COOKIES', '')
if COOKIES:
    browser, _, profile = COOKIES.partition(':')
    OPTIONS['cookiesfrombrowser'] = (browser, profile or None, None, None)

with yt_dlp.YoutubeDL(OPTIONS) as ydl:
    for video_id in VIDEO_IDS:
        try:
            info = ydl.extract_info(f'https://music.youtube.com/watch?v={video_id}', download=False)
            expire = parse_qs(urlparse(info['url']).query).get('expire', ['0'])[0]
            out = {
                'id': video_id,
                'url': info['url'],
                'user_agent': (info.get('http_headers') or {}).get('User-Agent'),
                'expires': int(expire) if expire.isdigit() else 0,
                'duration': info.get('duration'),
            }
        except Exception as exc:
            out = {'id': video_id, 'error': str(exc).replace('\n', ' ')[:300]}
        print(json.dumps(out), flush=True)
