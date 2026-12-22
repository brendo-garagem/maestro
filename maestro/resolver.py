"""Fila de resolução de áudio: chama o resolver_worker em segundo plano e guarda as URLs."""

import json
import os
import sys
import time
from pathlib import Path

from gi.repository import Gio, GLib

WORKER = Path(__file__).with_name('resolver_worker.py')
BATCH = 3               # faixas por processo auxiliar
SAFETY_MARGIN = 15 * 60  # URL perto de expirar é resolvida de novo


class Resolver:
    def __init__(self, module_paths, cookies=None):
        self.env_path = os.pathsep.join(str(p) for p in module_paths)
        self.cookies = cookies  # "navegador:perfil" cujo login do YouTube vai nos pedidos, ou None
        self.cache = {}       # video_id -> info
        self.waiting = {}     # video_id -> [callbacks]
        self.queue = []
        self.running = False

    def cached(self, video_id):
        info = self.cache.get(video_id)
        if info and info['expires'] - time.time() > SAFETY_MARGIN:
            return info
        return None

    def resolve(self, video_id, callback=None, urgent=False, retry=0):
        """callback(info, error). `urgent` fura a fila (é o que o usuário quer ouvir agora).

        `retry` > 0 ignora o cache; a partir de 2, pede outro formato de áudio.
        """
        if retry:
            self.cache.pop(video_id, None)
        if retry >= 2:
            if callback:
                self.waiting.setdefault(video_id, []).append(callback)
            self._spawn([video_id], alt=True)
            return
        info = self.cached(video_id)
        if info:
            if callback:
                GLib.idle_add(callback, info, None)
            return
        if callback:
            self.waiting.setdefault(video_id, []).append(callback)
        if video_id in self.queue:
            if urgent:
                self.queue.remove(video_id)
                self.queue.insert(0, video_id)
        elif urgent:
            self.queue.insert(0, video_id)
        else:
            self.queue.append(video_id)
        self._next()

    def _next(self):
        if self.running or not self.queue:
            return
        batch, self.queue = self.queue[:BATCH], self.queue[BATCH:]
        self.running = True
        self._spawn(batch, on_exit=self._finished)

    def _finished(self):
        self.running = False
        self._next()

    def _spawn(self, batch, alt=False, on_exit=None):
        launcher = Gio.SubprocessLauncher.new(Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
        launcher.setenv('MAESTRO_PATH', self.env_path, True)
        if self.cookies:
            launcher.setenv('MAESTRO_COOKIES', self.cookies, True)
        else:
            launcher.unsetenv('MAESTRO_COOKIES')
        try:
            proc = launcher.spawnv([sys.executable, '-I', str(WORKER), *(['--alt'] if alt else []), *batch])
        except GLib.Error as err:
            for video_id in batch:
                self._deliver(video_id, None, err.message)
            if on_exit:
                on_exit()
            return
        stream = Gio.DataInputStream.new(proc.get_stdout_pipe())
        pending = set(batch)

        def on_line(stream, result):
            line, _ = stream.read_line_finish_utf8(result)
            if line is None:
                # Processo terminou: quem não recebeu resposta recebe erro.
                for video_id in pending:
                    self._deliver(video_id, None, 'O resolvedor de áudio parou sem responder')
                if on_exit:
                    on_exit()
                return
            try:
                data = json.loads(line)
            except json.JSONDecodeError:
                data = None
            if data and data.get('id') in pending:
                pending.discard(data['id'])
                if 'error' in data:
                    self._deliver(data['id'], None, data['error'])
                else:
                    self.cache[data['id']] = data
                    self._deliver(data['id'], data, None)
            stream.read_line_async(GLib.PRIORITY_DEFAULT, None, on_line)

        stream.read_line_async(GLib.PRIORITY_DEFAULT, None, on_line)

    def _deliver(self, video_id, info, error):
        for callback in self.waiting.pop(video_id, []):
            callback(info, error)
