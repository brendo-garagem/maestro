"""Reprodução só de áudio com GStreamer, tocando direto na saída escolhida do PipeWire."""

import gi

gi.require_version('Gst', '1.0')
gi.require_version('GstAudio', '1.0')
from gi.repository import GLib, GObject, Gst, GstAudio  # noqa: E402

Gst.init(None)


def list_outputs():
    """[(node_name, nome amigável)] das saídas de som do sistema."""
    monitor = Gst.DeviceMonitor.new()
    monitor.add_filter('Audio/Sink', None)
    monitor.start()
    devices = monitor.get_devices() or []
    monitor.stop()
    outputs, seen = [], set()
    for device in devices:
        props = device.get_properties()
        if not props or not props.has_field('node.name'):
            continue
        name = props.get_value('node.name')
        if name not in seen:
            seen.add(name)
            outputs.append((name, device.get_display_name()))
    return outputs


class Player(GObject.Object):
    __gsignals__ = {
        'state-changed': (GObject.SignalFlags.RUN_FIRST, None, (bool,)),   # tocando?
        'position': (GObject.SignalFlags.RUN_FIRST, None, (float, float)),  # posição, duração (s)
        'ended': (GObject.SignalFlags.RUN_FIRST, None, ()),
        'error': (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        'volume-changed': (GObject.SignalFlags.RUN_FIRST, None, (float,)),
    }

    def __init__(self, client_name):
        super().__init__()
        self.client_name = client_name
        self.output = None
        self.user_agent = None
        self.playing = False
        self._tick = 0
        self._volume = 1.0

        self.bin = Gst.ElementFactory.make('playbin3') or Gst.ElementFactory.make('playbin')
        # Só áudio: nada de vídeo, legendas ou visualização.
        self.bin.set_property('video-sink', Gst.ElementFactory.make('fakesink'))
        self.bin.connect('source-setup', self._on_source_setup)
        self._apply_output()

        bus = self.bin.get_bus()
        bus.add_signal_watch()
        bus.connect('message::eos', lambda *_: self._finish())
        bus.connect('message::error', self._on_error)
        bus.connect('message::buffering', self._on_buffering)

    # --- saída de som ------------------------------------------------------

    def _make_sink(self):
        sink = Gst.ElementFactory.make('pipewiresink')
        if sink is None:
            return Gst.ElementFactory.make('autoaudiosink')
        sink.set_property('client-name', self.client_name)
        props = Gst.Structure.new_empty('props')
        props.set_value('media.role', 'Music')
        props.set_value('application.name', self.client_name)
        if self.output:
            sink.set_property('target-object', self.output)
            # Políticas de roteamento personalizadas podem usar isto para respeitar a escolha.
            props.set_value('maestro.respect-target', 'true')
        sink.set_property('stream-properties', props)
        return sink

    def _apply_output(self):
        self.bin.set_property('audio-sink', self._make_sink())

    def set_output(self, node_name):
        """Troca a saída na hora, retomando do mesmo ponto."""
        if node_name == self.output:
            return
        self.output = node_name
        ok, position = self.bin.query_position(Gst.Format.TIME)
        uri = self.bin.get_property('current-uri') if self.bin.find_property('current-uri') else None
        was_playing = self.playing
        self.bin.set_state(Gst.State.NULL)
        self._apply_output()
        if not uri:
            return
        self.bin.set_property('uri', uri)
        self.bin.set_state(Gst.State.PAUSED)
        if ok and position > 0:
            self.bin.get_state(2 * Gst.SECOND)
            self.bin.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH | Gst.SeekFlags.KEY_UNIT, position)
        if was_playing:
            self.bin.set_state(Gst.State.PLAYING)

    # --- controle ----------------------------------------------------------

    def load(self, url, user_agent=None):
        self.user_agent = user_agent
        self.bin.set_state(Gst.State.NULL)
        self.bin.set_property('uri', url)
        self.play()

    def play(self):
        self.bin.set_state(Gst.State.PLAYING)
        self._set_playing(True)

    def pause(self):
        self.bin.set_state(Gst.State.PAUSED)
        self._set_playing(False)

    def toggle(self):
        self.pause() if self.playing else self.play()

    def stop(self):
        self.bin.set_state(Gst.State.NULL)
        self._set_playing(False)

    def seek(self, seconds):
        self.bin.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH | Gst.SeekFlags.KEY_UNIT,
                             int(seconds * Gst.SECOND))

    def position(self):
        ok, pos = self.bin.query_position(Gst.Format.TIME)
        ok2, dur = self.bin.query_duration(Gst.Format.TIME)
        return (pos / Gst.SECOND if ok else 0.0), (dur / Gst.SECOND if ok2 and dur > 0 else 0.0)

    @property
    def volume(self):
        return self._volume

    @volume.setter
    def volume(self, value):
        """0..1 na escala que o ouvido percebe (cúbica)."""
        self._volume = max(0.0, min(1.0, value))
        linear = GstAudio.StreamVolume.convert_volume(
            GstAudio.StreamVolumeFormat.CUBIC, GstAudio.StreamVolumeFormat.LINEAR, self._volume)
        self.bin.set_property('volume', linear)
        self.emit('volume-changed', self._volume)

    # --- internos ----------------------------------------------------------

    def _set_playing(self, playing):
        if playing == self.playing:
            return
        self.playing = playing
        if playing and not self._tick:
            self._tick = GLib.timeout_add(500, self._emit_position)
        elif not playing and self._tick:
            GLib.source_remove(self._tick)
            self._tick = 0
        self.emit('state-changed', playing)

    def _emit_position(self):
        self.emit('position', *self.position())
        return GLib.SOURCE_CONTINUE

    def _on_source_setup(self, _bin, source):
        if source.find_property('user-agent') and self.user_agent:
            source.set_property('user-agent', self.user_agent)
        # O YouTube recusa (403) pedidos com o cabeçalho de rádio da internet (Icy-MetaData).
        if source.find_property('iradio-mode'):
            source.set_property('iradio-mode', False)

    def _on_buffering(self, _bus, message):
        percent = message.parse_buffering()
        if self.playing:
            self.bin.set_state(Gst.State.PAUSED if percent < 100 else Gst.State.PLAYING)

    def _on_error(self, _bus, message):
        err, _debug = message.parse_error()
        self.stop()
        self.emit('error', err.message)

    def _finish(self):
        self.bin.set_state(Gst.State.NULL)
        self._set_playing(False)
        self.emit('ended')
