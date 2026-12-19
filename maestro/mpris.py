"""MPRIS: teclas de mídia e controles de música do GNOME (barra superior, tela de bloqueio)."""

from gi.repository import Gio, GLib

from .catalog import thumb_url
from .store import artist_names

XML = """
<node>
  <interface name="org.mpris.MediaPlayer2">
    <method name="Raise"/><method name="Quit"/>
    <property name="CanQuit" type="b" access="read"/>
    <property name="CanRaise" type="b" access="read"/>
    <property name="HasTrackList" type="b" access="read"/>
    <property name="Identity" type="s" access="read"/>
    <property name="DesktopEntry" type="s" access="read"/>
    <property name="SupportedUriSchemes" type="as" access="read"/>
    <property name="SupportedMimeTypes" type="as" access="read"/>
  </interface>
  <interface name="org.mpris.MediaPlayer2.Player">
    <method name="Next"/><method name="Previous"/><method name="Pause"/>
    <method name="PlayPause"/><method name="Stop"/><method name="Play"/>
    <method name="Seek"><arg direction="in" name="Offset" type="x"/></method>
    <method name="SetPosition"><arg direction="in" name="TrackId" type="o"/><arg direction="in" name="Position" type="x"/></method>
    <property name="PlaybackStatus" type="s" access="read"/>
    <property name="Metadata" type="a{sv}" access="read"/>
    <property name="Position" type="x" access="read"/>
    <property name="Rate" type="d" access="read"/>
    <property name="MinimumRate" type="d" access="read"/>
    <property name="MaximumRate" type="d" access="read"/>
    <property name="Volume" type="d" access="readwrite"/>
    <property name="CanGoNext" type="b" access="read"/>
    <property name="CanGoPrevious" type="b" access="read"/>
    <property name="CanPlay" type="b" access="read"/>
    <property name="CanPause" type="b" access="read"/>
    <property name="CanSeek" type="b" access="read"/>
    <property name="CanControl" type="b" access="read"/>
  </interface>
  <interface name="br.dev.garagem.Maestro">
    <method name="ShowWindow"/>
    <method name="Quit"/>
    <method name="PipChanged"><arg direction="in" name="visible" type="b"/></method>
    <method name="GetQueue"><arg direction="out" name="tracks" type="a(sssss)"/></method>
    <method name="JumpTo"><arg direction="in" name="offset" type="i"/></method>
    <signal name="QueueChanged"/>
  </interface>
</node>
"""
PATH = '/org/mpris/MediaPlayer2'


class Mpris:
    def __init__(self, session, bus_name, desktop_entry, raise_window, quit_app, pip_changed):
        self.session = session
        self.desktop_entry = desktop_entry
        self.raise_window = raise_window
        self.quit_app = quit_app
        self.pip_changed = pip_changed
        self.connection = None
        self.info = Gio.DBusNodeInfo.new_for_xml(XML)
        Gio.bus_own_name(Gio.BusType.SESSION, bus_name,
                         Gio.BusNameOwnerFlags.NONE, self._on_bus, None, None)
        session.connect('track-changed', lambda *_: self._changed('Metadata', 'PlaybackStatus'))
        session.player.connect('state-changed', lambda *_: self._changed('PlaybackStatus'))
        session.player.connect('volume-changed', lambda *_: self._changed('Volume'))
        for signal in ('queue-changed', 'track-changed', 'dj-changed'):
            session.connect(signal, lambda *_: self._queue_changed())

    def _on_bus(self, connection, _name):
        self.connection = connection
        for iface in self.info.interfaces:
            connection.register_object(PATH, iface, self._on_call, self._on_get, self._on_set)

    def _on_call(self, _conn, _sender, _path, _iface, method, params, invocation):
        s = self.session
        actions = {
            'Raise': self.raise_window, 'ShowWindow': self.raise_window, 'Quit': self.quit_app,
            'PipChanged': lambda: self.pip_changed(params.unpack()[0]),
            'Next': s.next, 'Previous': s.previous, 'PlayPause': s.toggle, 'Stop': s.player.pause,
            'Pause': s.player.pause, 'Play': lambda: s.current and s.player.play(),
            'Seek': lambda: s.player.seek(s.player.position()[0] + params.unpack()[0] / 1e6),
            'SetPosition': lambda: s.player.seek(params.unpack()[1] / 1e6),
        }
        if method == 'GetQueue':
            invocation.return_value(GLib.Variant('(a(sssss))', (self._queue(),)))
            return
        if method == 'JumpTo':
            offset = params.unpack()[0]
            if 0 < offset <= len(s.upcoming):
                s.jump(offset)
        elif method in actions:
            actions[method]()
        invocation.return_value(None)

    def _queue(self):
        """Próximas para o player flutuante: (título, artista, capa, motivo do DJ, id)."""
        return [(t['title'], artist_names(t), thumb_url(t.get('thumb'), 96) or '', t.get('reason') or '', t['video_id'])
                for t in self.session.upcoming[:30]]

    def _queue_changed(self):
        if self.connection:
            self.connection.emit_signal(None, PATH, 'br.dev.garagem.Maestro', 'QueueChanged', None)

    def _on_set(self, _conn, _sender, _path, _iface, prop, value):
        if prop == 'Volume':
            self.session.set_volume(value.unpack())
        return True

    def _status(self):
        if not self.session.current:
            return 'Stopped'
        return 'Playing' if self.session.player.playing else 'Paused'

    def _metadata(self):
        track = self.session.current
        if not track:
            return GLib.Variant('a{sv}', {'mpris:trackid': GLib.Variant('o', '/org/mpris/MediaPlayer2/TrackList/NoTrack')})
        data = {
            'mpris:trackid': GLib.Variant('o', f'/br/dev/garagem/Maestro/t/{track["video_id"].replace("-", "_")}'),
            'xesam:title': GLib.Variant('s', track['title']),
            'xesam:artist': GLib.Variant('as', [artist_names(track)]),
        }
        if track.get('album'):
            data['xesam:album'] = GLib.Variant('s', track['album'])
        if track.get('duration'):
            data['mpris:length'] = GLib.Variant('x', int(track['duration'] * 1e6))
        if track.get('thumb'):
            data['mpris:artUrl'] = GLib.Variant('s', thumb_url(track['thumb'], 256))
        return GLib.Variant('a{sv}', data)

    def _on_get(self, _conn, _sender, _path, _iface, prop):
        s = self.session
        values = {
            'CanQuit': ('b', True), 'CanRaise': ('b', True), 'HasTrackList': ('b', False),
            'Identity': ('s', f"Maestro — {s.profile['name']}"), 'DesktopEntry': ('s', self.desktop_entry),
            'SupportedUriSchemes': ('as', []), 'SupportedMimeTypes': ('as', []),
            'PlaybackStatus': ('s', self._status()),
            'Position': ('x', int(s.player.position()[0] * 1e6)),
            'Rate': ('d', 1.0), 'MinimumRate': ('d', 1.0), 'MaximumRate': ('d', 1.0),
            'Volume': ('d', s.player.volume),
            'CanGoNext': ('b', True), 'CanGoPrevious': ('b', True), 'CanPlay': ('b', True),
            'CanPause': ('b', True), 'CanSeek': ('b', True), 'CanControl': ('b', True),
        }
        if prop == 'Metadata':
            return self._metadata()
        kind, value = values[prop]
        return GLib.Variant(kind, value)

    def _changed(self, *props):
        if not self.connection:
            return
        def value(prop):
            if prop == 'Metadata':
                return self._metadata()
            if prop == 'Volume':
                return GLib.Variant('d', self.session.player.volume)
            return GLib.Variant('s', self._status())
        changed = {p: value(p) for p in props}
        self.connection.emit_signal(None, PATH, 'org.freedesktop.DBus.Properties', 'PropertiesChanged',
                                    GLib.Variant('(sa{sv}as)', ('org.mpris.MediaPlayer2.Player', changed, [])))
