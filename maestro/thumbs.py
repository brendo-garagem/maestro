"""Capas: baixa no tamanho exato, guarda em disco e mantém poucas texturas na memória."""

import hashlib
from collections import OrderedDict
from pathlib import Path

import gi

gi.require_version('Soup', '3.0')
from gi.repository import Gdk, Gio, GLib, Soup  # noqa: E402

from .catalog import thumb_url  # noqa: E402

MEMORY_ITEMS = 120


class Thumbs:
    def __init__(self, cache_dir: Path):
        self.dir = cache_dir
        self.dir.mkdir(parents=True, exist_ok=True)
        self.session = Soup.Session(max_conns=4)
        self.memory = OrderedDict()
        self.waiting = {}

    def load(self, url, size, callback):
        """callback(Gdk.Texture) quando a capa estiver pronta (nada acontece se falhar)."""
        url = thumb_url(url, size)
        if not url:
            return
        texture = self.memory.get(url)
        if texture:
            self.memory.move_to_end(url)
            callback(texture)
            return
        if url in self.waiting:
            self.waiting[url].append(callback)
            return
        self.waiting[url] = [callback]
        path = self.dir / (hashlib.sha1(url.encode()).hexdigest() + '.img')
        if path.exists():
            self._finish(url, path)
            return

        message = Soup.Message.new('GET', url)
        if message is None:
            self.waiting.pop(url, None)
            return

        def on_bytes(session, result):
            try:
                data = session.send_and_read_finish(result)
                if message.get_status() == 200 and data.get_size():
                    path.write_bytes(data.get_data())
            except GLib.Error:
                pass
            self._finish(url, path)

        self.session.send_and_read_async(message, GLib.PRIORITY_LOW, None, on_bytes)

    def _finish(self, url, path):
        callbacks = self.waiting.pop(url, [])
        try:
            texture = Gdk.Texture.new_from_file(Gio.File.new_for_path(str(path)))
        except GLib.Error:
            path.unlink(missing_ok=True)
            return
        self.memory[url] = texture
        while len(self.memory) > MEMORY_ITEMS:
            self.memory.popitem(last=False)
        for callback in callbacks:
            callback(texture)
