"""Dados de cada perfil num SQLite próprio: faixas, histórico, notas, listas e caches."""

import functools
import json
import sqlite3
import threading
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS tracks (
    video_id   TEXT PRIMARY KEY,
    title      TEXT NOT NULL,
    artists    TEXT NOT NULL,          -- JSON: [{"name":..., "id":...}]
    album      TEXT,
    duration   INTEGER,
    thumb      TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id        INTEGER PRIMARY KEY,
    video_id  TEXT NOT NULL,
    kind      TEXT NOT NULL,           -- complete | skip
    position  REAL,
    at        REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS events_video ON events(video_id);
CREATE INDEX IF NOT EXISTS events_at ON events(at);
CREATE TABLE IF NOT EXISTS ratings (
    video_id  TEXT PRIMARY KEY,
    value     INTEGER NOT NULL,        -- 1 curti, -1 não curti
    at        REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS playlists (
    id        INTEGER PRIMARY KEY,
    name      TEXT NOT NULL,
    created   REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS playlist_items (
    playlist_id INTEGER NOT NULL REFERENCES playlists(id) ON DELETE CASCADE,
    video_id    TEXT NOT NULL,
    pos         INTEGER NOT NULL,
    PRIMARY KEY (playlist_id, video_id)
);
CREATE TABLE IF NOT EXISTS related_cache (
    seed_id   TEXT PRIMARY KEY,
    items     TEXT NOT NULL,           -- JSON: [video_id, ...] na ordem do YouTube
    at        REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


def _locked(cls):
    """A interface e as threads do algoritmo usam a mesma conexão, uma de cada vez."""
    for name, func in list(vars(cls).items()):
        if callable(func) and not name.startswith('_'):
            def wrap(func):
                @functools.wraps(func)
                def inner(self, *args, **kwargs):
                    with self._lock:
                        return func(self, *args, **kwargs)
                return inner
            setattr(cls, name, wrap(func))
    return cls


@_locked
class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA foreign_keys = ON')
        self.db.execute('PRAGMA journal_mode = WAL')
        self.db.executescript(SCHEMA)

    # --- faixas ------------------------------------------------------------

    def save_tracks(self, tracks):
        self.db.executemany(
            'INSERT INTO tracks VALUES (:video_id, :title, :artists, :album, :duration, :thumb) '
            'ON CONFLICT(video_id) DO UPDATE SET title=excluded.title, '
            "artists=CASE WHEN excluded.artists = '[]' THEN artists ELSE excluded.artists END, "
            'album=COALESCE(excluded.album, album), duration=COALESCE(excluded.duration, duration), '
            'thumb=COALESCE(excluded.thumb, thumb)',
            [{**t, 'artists': json.dumps(t['artists'], ensure_ascii=False)} for t in tracks],
        )
        self.db.commit()

    def tracks(self, video_ids):
        if not video_ids:
            return []
        marks = ','.join('?' * len(video_ids))
        rows = {r['video_id']: r for r in self.db.execute(f'SELECT * FROM tracks WHERE video_id IN ({marks})', video_ids)}
        return [_track(rows[v]) for v in video_ids if v in rows]

    def track(self, video_id):
        found = Store.tracks(self, [video_id])
        return found[0] if found else None

    # --- histórico e notas -------------------------------------------------

    def add_event(self, video_id, kind, position=None):
        self.db.execute('INSERT INTO events (video_id, kind, position, at) VALUES (?, ?, ?, ?)',
                        (video_id, kind, position, time.time()))
        self.db.commit()

    def events(self, since=0):
        return self.db.execute('SELECT video_id, kind, position, at FROM events WHERE at >= ? ORDER BY at',
                               (since,)).fetchall()

    def history(self, limit=100):
        rows = self.db.execute(
            'SELECT video_id, MAX(at) AS last FROM events GROUP BY video_id ORDER BY last DESC LIMIT ?', (limit,))
        return Store.tracks(self, [r['video_id'] for r in rows])

    def set_rating(self, video_id, value):
        if value:
            self.db.execute('INSERT INTO ratings VALUES (?, ?, ?) ON CONFLICT(video_id) DO UPDATE '
                            'SET value=excluded.value, at=excluded.at', (video_id, value, time.time()))
        else:
            self.db.execute('DELETE FROM ratings WHERE video_id = ?', (video_id,))
        self.db.commit()

    def rating(self, video_id):
        row = self.db.execute('SELECT value FROM ratings WHERE video_id = ?', (video_id,)).fetchone()
        return row['value'] if row else 0

    def ratings(self):
        return {r['video_id']: (r['value'], r['at']) for r in self.db.execute('SELECT * FROM ratings')}

    def liked(self):
        rows = self.db.execute('SELECT video_id FROM ratings WHERE value > 0 ORDER BY at DESC')
        return self.tracks([r['video_id'] for r in rows])

    # --- listas ------------------------------------------------------------

    def playlists(self):
        return self.db.execute(
            'SELECT p.id, p.name, COUNT(i.video_id) AS count FROM playlists p '
            'LEFT JOIN playlist_items i ON i.playlist_id = p.id GROUP BY p.id ORDER BY p.created').fetchall()

    def create_playlist(self, name):
        cur = self.db.execute('INSERT INTO playlists (name, created) VALUES (?, ?)', (name, time.time()))
        self.db.commit()
        return cur.lastrowid

    def rename_playlist(self, playlist_id, name):
        self.db.execute('UPDATE playlists SET name = ? WHERE id = ?', (name, playlist_id))
        self.db.commit()

    def delete_playlist(self, playlist_id):
        self.db.execute('DELETE FROM playlists WHERE id = ?', (playlist_id,))
        self.db.commit()

    def playlist_tracks(self, playlist_id):
        rows = self.db.execute('SELECT video_id FROM playlist_items WHERE playlist_id = ? ORDER BY pos', (playlist_id,))
        return self.tracks([r['video_id'] for r in rows])

    def add_to_playlist(self, playlist_id, video_id):
        self.db.execute(
            'INSERT OR IGNORE INTO playlist_items VALUES (?, ?, '
            '(SELECT COALESCE(MAX(pos), 0) + 1 FROM playlist_items WHERE playlist_id = ?))',
            (playlist_id, video_id, playlist_id))
        self.db.commit()

    def remove_from_playlist(self, playlist_id, video_id):
        self.db.execute('DELETE FROM playlist_items WHERE playlist_id = ? AND video_id = ?', (playlist_id, video_id))
        self.db.commit()

    # --- caches e preferências --------------------------------------------

    def related(self, seed_id, max_age):
        row = self.db.execute('SELECT items, at FROM related_cache WHERE seed_id = ?', (seed_id,)).fetchone()
        if row and time.time() - row['at'] < max_age:
            return json.loads(row['items'])
        return None

    def save_related(self, seed_id, video_ids):
        self.db.execute('INSERT OR REPLACE INTO related_cache VALUES (?, ?, ?)',
                        (seed_id, json.dumps(video_ids), time.time()))
        self.db.commit()

    def get(self, key, default=None):
        row = self.db.execute('SELECT value FROM settings WHERE key = ?', (key,)).fetchone()
        return json.loads(row['value']) if row else default

    def put(self, key, value):
        self.db.execute('INSERT OR REPLACE INTO settings VALUES (?, ?)', (key, json.dumps(value)))
        self.db.commit()


def _track(row):
    return {
        'video_id': row['video_id'],
        'title': row['title'],
        'artists': json.loads(row['artists']),
        'album': row['album'],
        'duration': row['duration'],
        'thumb': row['thumb'],
    }


def artist_names(track):
    return ', '.join(a['name'] for a in track['artists']) or 'Artista desconhecido'
