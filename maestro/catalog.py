"""Catálogo do YouTube Music (busca, relacionadas, artistas) normalizado para o formato do app.

Só metadados: o áudio vem do resolver. Tudo aqui é bloqueante, chame de uma thread.
"""

import ctypes
import gc
import re
import threading
from concurrent.futures import ThreadPoolExecutor

from gi.repository import GLib

_client = None
_client_lock = threading.Lock()

THUMB_SIZE_RE = re.compile(r'=(w\d+-h\d+|s\d+)[^/]*$')


def client():
    global _client
    with _client_lock:
        if _client is None:
            from ytmusicapi import YTMusic
            # Idioma padrão (inglês) porque o parser da biblioteca depende dele; a região
            # BR garante resultados e paradas brasileiras.
            _client = YTMusic(location='BR')
        return _client


try:
    _libc = ctypes.CDLL('libc.so.6')
except OSError:
    _libc = None


def release_memory():
    """As respostas do YouTube são JSONs grandes; depois de processadas, o Python libera
    os objetos mas o alocador do sistema guarda as páginas. malloc_trim as devolve."""
    gc.collect()
    if _libc:
        _libc.malloc_trim(0)


def run_async(func, on_done, *args):
    """Roda `func(*args)` numa thread e entrega (resultado, erro) no loop do GTK."""
    def worker():
        try:
            result, error = func(*args), None
        except Exception as exc:  # rede fora, mudança no YouTube...
            result, error = None, exc
        release_memory()

        def deliver():
            on_done(result, error)
            return GLib.SOURCE_REMOVE  # nunca repetir, seja qual for o retorno do callback

        GLib.idle_add(deliver)
    threading.Thread(target=worker, daemon=True).start()


def thumb_url(url, size):
    """As capas do YouTube aceitam o tamanho na própria URL; pedimos só o necessário."""
    if not url:
        return None
    if 'googleusercontent.com' in url:
        return THUMB_SIZE_RE.sub(f'=w{size}-h{size}-l90-rj', url)
    return url


def _duration(item):
    if item.get('duration_seconds'):
        return int(item['duration_seconds'])
    text = item.get('length') or item.get('duration')
    if not text or not isinstance(text, str):
        return None
    secs = 0
    for part in text.split(':'):
        if not part.isdigit():
            return None
        secs = secs * 60 + int(part)
    return secs


def _thumb(item):
    thumbs = item.get('thumbnails') or item.get('thumbnail') or []
    if isinstance(thumbs, dict):
        thumbs = thumbs.get('thumbnails', [])
    return thumbs[-1]['url'] if thumbs else None


def normalize(item):
    if not item or not item.get('videoId'):
        return None
    album = item.get('album')
    return {
        'video_id': item['videoId'],
        'title': item.get('title') or 'Sem título',
        'artists': [{'name': a.get('name'), 'id': a.get('id')} for a in item.get('artists') or [] if a.get('name')],
        'album': album.get('name') if isinstance(album, dict) else album,
        'duration': _duration(item),
        'thumb': _thumb(item),
    }


def _tracks(items):
    return [t for t in map(normalize, items or []) if t]


# ---------------------------------------------------------------------------

def search(query):
    results = client().search(query, limit=20)
    songs, artists = [], []
    for item in results:
        kind = item.get('resultType')
        if kind in ('song', 'video'):
            track = normalize(item)
            if track:
                songs.append(track)
        elif kind == 'artist':
            first = (item.get('artists') or [{}])[0]
            artist_id = item.get('browseId') or first.get('id')
            name = item.get('artist') or item.get('title') or first.get('name')
            if artist_id and name:
                artists.append({'id': artist_id, 'name': name, 'thumb': _thumb(item)})
    # O "melhor resultado" às vezes vem sem artista e reaparece completo mais abaixo.
    best = {}
    for track in songs:
        if track['video_id'] not in best or (track['artists'] and not best[track['video_id']]['artists']):
            best[track['video_id']] = track
    songs = list(best.values())
    _fill_artists([t for t in songs if not t['artists']][:6])
    return {'songs': songs, 'artists': artists[:6]}


def _fill_artists(tracks):
    """Alguns resultados vêm sem artista; a própria faixa no player do YouTube traz."""
    def fill(track):
        try:
            first = client().get_watch_playlist(videoId=track['video_id'], limit=1)['tracks'][0]
            track['artists'] = normalize(first)['artists']
            track['album'] = track['album'] or normalize(first)['album']
        except Exception:
            pass
    if tracks:
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(fill, tracks))


def related(video_id, limit=50):
    """'Rádio' do YouTube para uma faixa: candidatos para o nosso algoritmo."""
    data = client().get_watch_playlist(videoId=video_id, radio=True, limit=limit)
    return [t for t in _tracks(data.get('tracks')) if t['video_id'] != video_id]


def artist_songs(artist_id, limit=50):
    artist = client().get_artist(artist_id)
    songs = artist.get('songs') or {}
    tracks = _tracks(songs.get('results'))
    if songs.get('browseId'):
        try:
            tracks = _tracks(client().get_playlist(songs['browseId'], limit=limit).get('tracks')) or tracks
        except Exception:
            pass
    return {'name': artist.get('name'), 'thumb': _thumb(artist), 'tracks': tracks}


def top_artists():
    charts = client().get_charts(country='BR')
    artists = charts.get('artists') or []
    if isinstance(artists, dict):
        artists = artists.get('items', [])
    return [{'id': a['browseId'], 'name': a['title'], 'thumb': _thumb(a)} for a in artists if a.get('browseId')][:12]
