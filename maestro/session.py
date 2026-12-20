"""Sessão de um perfil: fila, reprodução, DJ Maestro e registro do que foi ouvido.

Tocar uma lista (mix, álbum, playlist) segue a lista. Tocar uma música solta liga o DJ:
ele escolhe as próximas a partir da música atual e do gosto do perfil, e replaneja a cada
faixa, então reage na hora ao que você pula ou curte. Músicas que você põe na fila à mão
são respeitadas. Quando uma lista acaba, o DJ assume.
"""

import random

from gi.repository import GLib, GObject

from . import catalog
from .player import Player
from .recommender import DISCOVERY_DEFAULT, Recommender
from .resolver import Resolver
from .store import Store

COMPLETE_RATIO = 0.8   # ouvir 80% conta como "ouviu até o fim"
EARLY_SKIP = 30        # pular antes de 30 s faz o DJ trocar as próximas
DJ_AHEAD = 8           # quantas próximas o DJ deixa planejadas


class Session(GObject.Object):
    __gsignals__ = {
        'track-changed': (GObject.SignalFlags.RUN_FIRST, None, ()),
        'queue-changed': (GObject.SignalFlags.RUN_FIRST, None, ()),
        'rating-changed': (GObject.SignalFlags.RUN_FIRST, None, ()),
        'loading': (GObject.SignalFlags.RUN_FIRST, None, (bool,)),
        'notice': (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        'dj-changed': (GObject.SignalFlags.RUN_FIRST, None, ()),
        'discovery-changed': (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    def __init__(self, profile, db_path, module_paths):
        super().__init__()
        self.profile = profile
        self.store = Store(db_path)
        self.recommender = Recommender(self.store)
        self.resolver = Resolver(module_paths, self.store.get('youtube_login'))
        self.player = Player(f"Maestro — {profile['name']}")
        self.player.volume = self.store.get('volume', 0.8)
        self.player.set_output(self.store.get('output'))
        self.player.connect('ended', self._on_ended)
        self.player.connect('error', self._on_player_error)

        self.queue = []
        self.index = -1
        self.source = None        # nome da lista tocando, ou None quando é o DJ
        self.dj_active = False
        self.dj_thinking = False
        self.dj_history = []      # o que o DJ tocou nesta sessão (para salvar como lista)
        self._dj_request = 0
        self._skipped_early = False
        self._failures = 0
        self._retries = {}
        self._request = 0

    @property
    def current(self):
        return self.queue[self.index] if 0 <= self.index < len(self.queue) else None

    @property
    def upcoming(self):
        return self.queue[self.index + 1:]

    # --- fila --------------------------------------------------------------

    def play_list(self, tracks, start=0, shuffle=False, name=None):
        """Toca uma lista (mix, álbum, playlist) do jeito que ela é."""
        tracks = [dict(t) for t in tracks]
        if not tracks:
            return
        self.store.save_tracks(tracks)
        if shuffle:
            random.shuffle(tracks)
            start = 0
        self._record_skip()
        self.queue, self.index = tracks, start
        self._set_dj(False, name)
        self.emit('queue-changed')
        self._start_current()

    def play_track(self, track):
        """Toca uma música solta: o DJ Maestro cuida das próximas."""
        self.store.save_tracks([track])
        self._record_skip()
        self.queue, self.index = [dict(track)], 0
        self.dj_history = []
        self._set_dj(True)
        self.emit('queue-changed')
        self._start_current()

    def start_dj(self):
        """Liga o DJ sem escolher nada: ele começa por uma música que você curte."""
        self._set_dj(True, thinking=True)
        catalog.run_async(self.recommender.starter,
                          lambda track, err: self.play_track(track) if track else self._dj_failed())

    def play_next(self, track):
        self.store.save_tracks([track])
        self.queue.insert(self.index + 1, {**track, 'pinned': True})
        self.emit('queue-changed')
        self.emit('notice', f'“{track["title"]}” toca em seguida')

    def enqueue(self, track):
        self.store.save_tracks([track])
        # Entra antes das sugestões do DJ, que são replanejadas a cada faixa.
        pos = next((i for i, t in enumerate(self.queue) if i > self.index and t.get('dj')), len(self.queue))
        self.queue.insert(pos, {**track, 'pinned': True})
        self.emit('queue-changed')
        self.emit('notice', f'“{track["title"]}” adicionada à fila')

    def remove_upcoming(self, offset):
        if 0 < offset < len(self.queue) - self.index:
            del self.queue[self.index + offset]
            self.emit('queue-changed')

    def save_dj(self, name):
        """Salva a sessão do DJ (o que tocou + o que está planejado) como lista."""
        seen, tracks = set(), []
        for track in [*self.dj_history, *self.upcoming]:
            if track['video_id'] not in seen:
                seen.add(track['video_id'])
                tracks.append(track)
        playlist_id = self.store.create_playlist(name)
        for track in tracks:
            self.store.add_to_playlist(playlist_id, track['video_id'])
        self.emit('notice', f'Lista “{name}” salva com {len(tracks)} músicas')
        return playlist_id

    def jump(self, offset):
        """Pula para uma faixa da lista "A seguir"."""
        self._record_skip()
        self.index += offset
        self._start_current()

    def next(self):
        self._record_skip()
        self._advance()

    def previous(self):
        position, _ = self.player.position()
        if position > 5 or self.index <= 0:
            self.player.seek(0)
            return
        self.index -= 1
        self._start_current()

    def toggle(self):
        if self.current:
            self.player.toggle()

    # --- notas -------------------------------------------------------------

    def rate(self, value):
        track = self.current
        if not track:
            return
        new = 0 if self.store.rating(track['video_id']) == value else value
        self.store.set_rating(track['video_id'], new)
        self.emit('rating-changed')
        if new < 0:
            self.emit('notice', 'Entendido, essa não toca mais')
            self.next()

    def set_youtube_login(self, spec):
        """Usa (ou deixa de usar) o login do YouTube de um navegador nos pedidos de áudio."""
        self.store.put('youtube_login', spec)
        self.resolver.cookies = spec
        self.resolver.cache.clear()
        self._retries.clear()
        if self.current and not self.player.playing:
            self._start_current()

    def set_output(self, node_name):
        self.store.put('output', node_name)
        self.player.set_output(node_name)

    def set_volume(self, value):
        self.player.volume = value
        self.store.put('volume', value)

    # --- internos ----------------------------------------------------------

    def _start_current(self, retry=0):
        track = self.current
        if not track:
            self.player.stop()
            self.emit('track-changed')
            return
        self._request += 1
        request = self._request
        self.player.stop()
        self.emit('track-changed')
        self.emit('loading', True)
        if self.dj_active:
            if not self.dj_history or self.dj_history[-1]['video_id'] != track['video_id']:
                self.dj_history.append(track)
            self._replan()

        def on_resolved(info, error):
            if request != self._request:
                return  # o usuário já foi para outra faixa
            self.emit('loading', False)
            if error:
                self._on_failure(error)
                return
            self._failures = 0
            self._retries.pop(track['video_id'], None)
            self.player.load(info['url'], info.get('user_agent'))
            self._prefetch()

        self.resolver.resolve(track['video_id'], on_resolved, urgent=True, retry=retry)

    def _prefetch(self):
        for track in self.upcoming[:2]:
            self.resolver.resolve(track['video_id'])

    def _advance(self):
        if self.index + 1 < len(self.queue):
            self.index += 1
            self._start_current()
        elif self.current:
            # A lista acabou (ou o DJ ainda está pensando): o DJ assume a partir da última.
            self._set_dj(True)
            self._replan(then_play=True)
        else:
            self.player.stop()

    def _record_skip(self):
        track = self.current
        if not track or not self.player.playing and self.player.position()[0] == 0:
            return
        position, duration = self.player.position()
        self._skipped_early = position < EARLY_SKIP
        if duration and position / duration >= COMPLETE_RATIO:
            self.store.add_event(track['video_id'], 'complete', position)
        elif position > 0:
            self.store.add_event(track['video_id'], 'skip', position)

    def _on_ended(self, _player):
        if self.current:
            self.store.add_event(self.current['video_id'], 'complete')
        self._advance()

    def _on_player_error(self, _player, message):
        self._on_failure(message)

    def _on_failure(self, message):
        print(f'[maestro] falha ao tocar: {message}', flush=True)
        track = self.current
        # Verificação anti-robô do YouTube: vale para a conexão inteira, não para a faixa.
        # Insistir ou pular faixas só faz mais pedidos e prolonga o bloqueio.
        if 'not a bot' in message or 'Sign in to confirm' in message:
            self._failures = 0
            if self.resolver.cookies:
                self.emit('notice', 'O YouTube recusou mesmo com o login. Abra o YouTube no navegador '
                                    'e confira se a conta está conectada.')
            else:
                self.emit('notice', 'O YouTube pediu login para tocar. Ligue em Menu › Login do YouTube.')
            return
        # O YouTube às vezes recusa (403) uma URL boa: resolve de novo e, se insistir,
        # tenta outro formato de áudio antes de pular a faixa.
        if track:
            tries = self._retries.get(track['video_id'], 0) + 1
            if tries <= 2:
                self._retries[track['video_id']] = tries
                self._start_current(retry=tries)
                return
        self._failures += 1
        if self._failures >= 3:
            self.emit('notice', 'Não foi possível tocar. Verifique a internet.')
            self._failures = 0
            return
        self.emit('notice', 'Essa faixa não pôde tocar, pulando…')
        GLib.timeout_add(800, lambda: self._advance() and False)

    # --- DJ ----------------------------------------------------------------

    def _set_dj(self, active, source=None, thinking=False):
        self.dj_active = active
        self.source = None if active else source
        self.dj_thinking = thinking
        self.emit('dj-changed')

    def _dj_failed(self):
        self._set_dj(False)
        self.emit('notice', 'O DJ não conseguiu escolher agora. Verifique a internet.')

    @property
    def discovery(self):
        return self.store.get('dj_discovery', DISCOVERY_DEFAULT)

    def set_discovery(self, value):
        """Fader da mesa: muda o quanto o DJ arrisca e refaz as próximas na hora."""
        value = round(min(1.0, max(0.0, value)), 2)
        if value == self.discovery:
            return
        self.store.put('dj_discovery', value)
        self.emit('discovery-changed')
        if self.dj_active and self.current:
            self._replan(fresh=True)

    def _replan(self, then_play=False, fresh=False):
        """Refaz as próximas do DJ a partir da faixa atual, mantendo o que você escolheu."""
        focus = self.current
        if not focus:
            return
        self._dj_request += 1
        request = self._dj_request
        upcoming = self.upcoming
        keep = [t for t in upcoming if not t.get('dj')]
        # A próxima já resolvida fica, a menos que você tenha pulado cedo (mudou o clima).
        first_dj = next((t for t in upcoming if t.get('dj')), None)
        if first_dj and not self._skipped_early and not then_play and not fresh:
            keep.append(first_dj)
        exclude = {t['video_id'] for t in [*self.queue, *self.dj_history]}
        self.dj_thinking = True
        self.emit('dj-changed')

        def done(picks, error):
            if request != self._dj_request:
                return
            self.dj_thinking = False
            if error or not picks:
                self.emit('dj-changed')
                if then_play:
                    self._dj_failed()
                return
            self.queue[self.index + 1:] = keep + picks[:max(0, DJ_AHEAD - len(keep))]
            self.emit('dj-changed')
            self.emit('queue-changed')
            if then_play:
                self._advance()
            else:
                self._prefetch()

        catalog.run_async(self.recommender.dj, done, focus, exclude, DJ_AHEAD, self.discovery)
