"""Algoritmo de recomendação próprio, por perfil.

O YouTube Music só fornece *candidatos* (as faixas relacionadas a cada semente). Quem
decide o que tocar é o gosto aprendido aqui:

- ouvir até o fim soma, pular nos primeiros 30 s pesa contra, curtir pesa muito a favor e
  "não curti" bane a faixa;
- tudo "esfria" com o tempo (meia-vida de 30 dias), então o gosto acompanha a fase atual;
- o gosto por artista é a soma do gosto pelas faixas dele;
- um candidato ganha pontos por aparecer junto de várias sementes (consenso), por ser de
  artista querido e por ser novidade, e perde por ter tocado há pouco;
- no máximo 2 faixas por artista em cada mix, sem o mesmo artista em sequência.
"""

import math
import random
import time

from . import catalog
from .store import artist_names

HALF_LIFE_DAYS = 30
RELATED_MAX_AGE = 3 * 24 * 3600
EARLY_SKIP = 30


DISCOVERY_DEFAULT = 0.3  # posição inicial do fader: equivale aos pesos de antes


def artist_key(track):
    first = track['artists'][0] if track.get('artists') else {}
    return first.get('id') or (first.get('name') or '').lower()


class Taste:
    """Fotografia do gosto do perfil num instante."""

    def __init__(self, store):
        now = time.time()
        self.track = {}        # video_id -> pontuação
        self.last_played = {}  # video_id -> timestamp
        self.early_skips = {}
        ratings = store.ratings()
        self.banned = {v for v, (value, _) in ratings.items() if value < 0}

        for e in store.events():
            decay = 0.5 ** ((now - e['at']) / 86400 / HALF_LIFE_DAYS)
            if e['kind'] == 'complete':
                delta = 1.0
            elif (e['position'] or 0) < EARLY_SKIP:
                delta = -1.5
                self.early_skips[e['video_id']] = self.early_skips.get(e['video_id'], 0) + 1
            else:
                delta = -0.3
            self.track[e['video_id']] = self.track.get(e['video_id'], 0) + delta * decay
            self.last_played[e['video_id']] = max(self.last_played.get(e['video_id'], 0), e['at'])
        for video_id, (value, _) in ratings.items():
            self.track[video_id] = self.track.get(video_id, 0) + (4 if value > 0 else -6)

        meta = {t['video_id']: t for t in store.tracks(list(self.track))}
        self.meta = meta
        self.artist = {}
        for video_id, score in self.track.items():
            if video_id in meta:
                key = artist_key(meta[video_id])
                self.artist[key] = self.artist.get(key, 0) + score

    @property
    def is_empty(self):
        return not any(score > 0 for score in self.track.values())

    def hours_since(self, video_id):
        last = self.last_played.get(video_id)
        return (time.time() - last) / 3600 if last else None

    def recency_penalty(self, video_id):
        hours = self.hours_since(video_id)
        if hours is None:
            return 0.0
        if hours < 12:
            return 3.0
        if hours < 72:
            return 0.8
        if hours < 24 * 7:
            return 0.3
        return 0.0

    def excluded(self, track):
        return (track['video_id'] in self.banned
                or self.early_skips.get(track['video_id'], 0) >= 2
                or self.artist.get(artist_key(track), 0) < -3)

    def seeds(self, count, exclude=()):
        """Sorteia sementes entre as faixas queridas (peso = gosto), não sempre as mesmas."""
        pool = [(v, s) for v, s in self.track.items() if s > 0 and v not in exclude and v in self.meta]
        chosen = []
        while pool and len(chosen) < count:
            total = sum(s for _, s in pool)
            pick = random.uniform(0, total)
            for i, (video_id, score) in enumerate(pool):
                pick -= score
                if pick <= 0:
                    chosen.append(video_id)
                    pool.pop(i)
                    break
        return chosen


class Recommender:
    def __init__(self, store):
        self.store = store

    # --- candidatos (rede; chamar fora da thread da interface) -------------

    def _related(self, seed_id):
        cached = self.store.related(seed_id, RELATED_MAX_AGE)
        if cached is not None:
            return cached
        tracks = catalog.related(seed_id)
        self.store.save_tracks(tracks)
        ids = [t['video_id'] for t in tracks]
        self.store.save_related(seed_id, ids)
        return ids

    def _candidates(self, weighted_seeds):
        support = {}
        for seed_id, weight in weighted_seeds:
            try:
                related = self._related(seed_id)
            except Exception:
                continue
            for rank, video_id in enumerate(related):
                support[video_id] = support.get(video_id, 0) + weight / (1 + rank / 8)
        return support

    # --- montagem ----------------------------------------------------------

    @staticmethod
    def _reason(track, known, artist, focus):
        """Uma frase curta que explica por que o DJ escolheu a faixa."""
        if known is not None and known > 0.5:
            return 'Uma das suas favoritas'
        if artist > 1:
            return f'Você curte {artist_names(track)}'
        if focus:
            return f'Combina com “{focus["title"]}”'
        return 'Novidade pra você'

    def _rank(self, taste, support, weights, exclude=(), focus=None):
        top = max(support.values(), default=1) or 1
        tracks = {t['video_id']: t for t in self.store.tracks(list(support))}
        scored = []
        for video_id, sup in support.items():
            track = tracks.get(video_id)
            if not track or video_id in exclude or taste.excluded(track):
                continue
            artist = taste.artist.get(artist_key(track), 0)
            known = taste.track.get(video_id)
            if weights.get('only_new') and (known is not None or artist > 1):
                continue
            score = (sup / top
                     + weights['artist'] * math.tanh(artist / 4)
                     + weights['novelty'] * (known is None)
                     + weights['known'] * math.tanh(known or 0)
                     - taste.recency_penalty(video_id)
                     + random.gauss(0, 0.05))
            scored.append((score, {**track, 'reason': self._reason(track, known, artist, focus)}))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [t for _, t in scored]

    @staticmethod
    def _diversify(tracks, size, per_artist=2):
        counts, picked = {}, []
        for track in tracks:
            key = artist_key(track)
            if counts.get(key, 0) < per_artist:
                counts[key] = counts.get(key, 0) + 1
                picked.append(track)
                if len(picked) == size:
                    break
        # Evita o mesmo artista duas vezes seguidas.
        for i in range(1, len(picked)):
            if artist_key(picked[i]) == artist_key(picked[i - 1]):
                for j in range(i + 1, len(picked)):
                    if artist_key(picked[j]) != artist_key(picked[i - 1]):
                        picked[i], picked[j] = picked[j], picked[i]
                        break
        return picked

    def home(self):
        """Mixes da tela inicial: [(título, subtítulo, faixas)]."""
        taste = Taste(self.store)
        if taste.is_empty:
            return []
        mixes = []

        seeds = taste.seeds(6)
        support = self._candidates([(s, 1.0) for s in seeds])
        balanced = dict(artist=0.6, novelty=0.25, known=0.3)
        mix = self._diversify(self._rank(taste, support, balanced), 25)
        if mix:
            mixes.append(('Seu mix', 'O que você curte, com algumas novidades', mix))

        discover = dict(artist=0.1, novelty=0.6, known=0, only_new=True)
        disc = self._diversify(self._rank(taste, support, discover, {t['video_id'] for t in mix}), 20, per_artist=1)
        if disc:
            mixes.append(('Descobertas', 'Artistas e músicas que você ainda não ouviu', disc))

        old = [(score * min(3, 1 + (taste.hours_since(v) or 0) / 168), v)
               for v, score in taste.track.items() if score > 0.8 and taste.recency_penalty(v) == 0]
        old.sort(reverse=True)
        back = self._diversify(self.store.tracks([v for _, v in old[:60]]), 20)
        if len(back) >= 5:
            mixes.append(('De volta às favoritas', 'Faz um tempo que você não ouve estas', back))

        liked = self.store.liked()
        if liked:
            focus = random.choice(liked[:10])
            radio = self.radio(focus, exclude={focus['video_id']}, size=20, taste=taste)
            if radio:
                mixes.append((f'Porque você curtiu “{focus["title"]}”', artist_names(focus), radio))
        return mixes

    def radio(self, focus, exclude=(), size=15, taste=None, discovery=DISCOVERY_DEFAULT):
        """Continuação infinita a partir de uma faixa, temperada pelo gosto do perfil.

        `discovery` (0 a 1) é o fader "Familiar ↔ Descobertas" da mesa do DJ: em 0 prefere o que
        você já ouve e os mesmos artistas; em 1, artistas e faixas novas."""
        taste = taste or Taste(self.store)
        seeds = [(focus['video_id'], 3.0)]
        seeds += [(s, 1.0) for s in taste.seeds(2, exclude={focus['video_id']})]
        support = self._candidates(seeds)
        d = min(1.0, max(0.0, discovery))
        weights = dict(artist=0.5 - 0.4 * d, novelty=0.05 + 0.55 * d, known=0.35 - 0.35 * d)
        ranked = self._rank(taste, support, weights, set(exclude) | {focus['video_id']}, focus=focus)
        return self._diversify(ranked, size)

    def dj(self, focus, exclude=(), size=8, discovery=DISCOVERY_DEFAULT):
        """Próximas do DJ: parte da música atual e reage na hora ao que foi pulado ou curtido
        (o gosto é recalculado a cada chamada, já com os eventos desta sessão)."""
        return [{**t, 'dj': True} for t in self.radio(focus, exclude, size, discovery=discovery)]

    def starter(self):
        """Faixa para o DJ começar sozinho: uma querida, ou algo em alta no primeiro uso."""
        taste = Taste(self.store)
        seeds = taste.seeds(1)
        if seeds:
            return self.store.track(seeds[0])
        artists = catalog.top_artists()
        if artists:
            tracks = catalog.artist_songs(random.choice(artists[:6])['id'], limit=10)['tracks']
            if tracks:
                self.store.save_tracks(tracks)
                return random.choice(tracks[:5])
        return None
