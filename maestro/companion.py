"""Processo auxiliar do Maestro: ícone na barra superior ("gaveta") e player flutuante.

Roda separado e em GTK3 pelo XWayland porque, no GNOME em Wayland, uma janela não pode
se colocar "sempre por cima" sozinha; em X11 pode. Fala com o app principal só pelo D-Bus
(a mesma interface MPRIS usada pelas teclas de mídia), então não toca áudio nem guarda dados.
Sai sozinho quando o app principal fecha.
"""

import argparse
import json
import os
import re
import threading
import urllib.request

import gi

gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('AyatanaAppIndicator3', '0.1')
from gi.repository import AyatanaAppIndicator3 as AppIndicator  # noqa: E402
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk  # noqa: E402

PATH = '/org/mpris/MediaPlayer2'
PLAYER = 'org.mpris.MediaPlayer2.Player'
APP_IFACE = 'br.dev.garagem.Maestro'
COMPANION_XML = """
<node><interface name="br.dev.garagem.MaestroCompanion">
  <method name="SetPip"><arg direction="in" name="visible" type="b"/></method>
</interface></node>
"""
EDGE = 10  # px da borda que contam como "redimensionar"

CSS = b"""
.pip-overlay { background-image: linear-gradient(to bottom, rgba(15,15,16,0.6), rgba(15,15,16,0) 28%,
                                                  rgba(15,15,16,0) 42%, rgba(15,15,16,0.92)); }
.pip-queue { background: rgba(15,15,16,0.9); }
.pip-overlay label, .pip-queue label { color: #F2F0EB; }
.pip-overlay button, .pip-queue button { color: #fff; background: none; border: none; box-shadow: none;
                                         min-width: 30px; min-height: 30px; }
.pip-overlay button:hover { background: rgba(255,255,255,0.16); border-radius: 999px; }
.pip-overlay button.play { background: #FF6A1A; color: #0F0F10; border-radius: 13px;
                           min-width: 46px; min-height: 46px; }
.pip-overlay button:checked { background: rgba(255,255,255,0.22); border-radius: 999px; }
.pip-title { font-weight: 800; font-size: 1.1em; }
.pip-artist { color: rgba(255,255,255,0.78); }
.pip-queue .pip-reason { color: #FF6A1A; font-size: 0.85em; }
.pip-heading { font-weight: 800; font-size: 0.8em; letter-spacing: 0.14em; color: #A3A19B; }
.pip-queue list, .pip-queue row { background: none; }
.pip-queue row { border-radius: 10px; }
.pip-queue row:hover { background: rgba(255,255,255,0.08); }
.pip-overlay scale trough { min-height: 4px; border-radius: 2px; background: rgba(255,255,255,0.22); }
.pip-overlay scale highlight { border-radius: 2px; background: #FF6A1A; }
.pip-overlay scale slider { min-width: 8px; min-height: 14px; border-radius: 3px; background: #F2F0EB;
                            border: none; box-shadow: inset 0 -2px #C9C6BE; }
"""


class Remote:
    """Chamadas e eventos do app principal pelo D-Bus."""

    def __init__(self, bus_name):
        self.bus_name = bus_name
        self.conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)

    def call(self, iface, method, params=None, on_reply=None):
        def done(conn, result):
            try:
                reply = conn.call_finish(result)
            except GLib.Error:
                return
            if on_reply:
                on_reply(reply.unpack())
        self.conn.call(self.bus_name, PATH, iface, method, params, None, Gio.DBusCallFlags.NONE, 2000, None, done)

    def get(self, prop, on_reply):
        self.call('org.freedesktop.DBus.Properties', 'Get', GLib.Variant('(ss)', (PLAYER, prop)),
                  lambda r: on_reply(r[0]))

    def set(self, prop, value):
        self.call('org.freedesktop.DBus.Properties', 'Set', GLib.Variant('(ssv)', (PLAYER, prop, value)))

    def on_signal(self, iface, name, callback):
        self.conn.signal_subscribe(self.bus_name, iface, name, PATH, None, Gio.DBusSignalFlags.NONE,
                                   lambda *_: callback())

    def on_changed(self, callback):
        self.conn.signal_subscribe(self.bus_name, 'org.freedesktop.DBus.Properties', 'PropertiesChanged', PATH,
                                   None, Gio.DBusSignalFlags.NONE,
                                   lambda *a: callback(a[5].unpack()[1]))


class PipWindow(Gtk.Window):
    def __init__(self, companion, title, state_file):
        super().__init__(title=title)
        self.companion, self.state_file = companion, state_file
        self.cover = None
        self._scaled = None
        self._save_id = 0
        self._hide_id = 0
        self.duration = 0

        state = self._load_state()
        self.set_decorated(False)
        self.set_keep_above(True)          # sobrepõe as outras janelas
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        self.set_default_size(state.get('w', 300), state.get('h', 300))
        self.set_size_request(180, 180)
        if 'x' in state:
            self.move(state['x'], state['y'])
        self.stick()                        # aparece em todas as áreas de trabalho
        self.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.BUTTON_PRESS_MASK
                        | Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)

        self.area = Gtk.DrawingArea()
        self.area.connect('draw', self._draw)

        self.queue_btn = Gtk.ToggleButton(image=Gtk.Image.new_from_icon_name('maestro-queue-symbolic', Gtk.IconSize.BUTTON),
                                          tooltip_text='A seguir', relief=Gtk.ReliefStyle.NONE)
        self.queue_btn.connect('toggled', lambda b: self.show_queue(b.get_active()))
        top = Gtk.Box(spacing=2, margin=6)
        top.pack_start(self.queue_btn, False, False, 0)
        top.pack_start(Gtk.Box(), True, True, 0)
        top.pack_start(self._button('maestro-open-symbolic', 'Abrir o Maestro', companion.open_app), False, False, 0)
        top.pack_start(self._button('maestro-close-symbolic', 'Fechar player flutuante (a música continua)',
                                    lambda: companion.set_pip(False, notify=True)), False, False, 0)

        self.title = Gtk.Label(xalign=0, ellipsize=3)
        self.title.get_style_context().add_class('pip-title')
        self.artist = Gtk.Label(xalign=0, ellipsize=3)
        self.artist.get_style_context().add_class('pip-artist')
        self.play = self._button('maestro-play-symbolic', 'Tocar/Pausar',
                                 lambda: companion.remote.call(PLAYER, 'PlayPause'))
        self.play.get_style_context().add_class('play')
        self.volume = Gtk.ScaleButton.new(Gtk.IconSize.BUTTON, 0, 1, 0.05, [
            'maestro-volume-muted-symbolic', 'maestro-volume-high-symbolic',
            'maestro-volume-low-symbolic', 'maestro-volume-medium-symbolic'])
        self.volume.set_relief(Gtk.ReliefStyle.NONE)
        self.volume.set_tooltip_text('Volume')
        self._volume_handler = self.volume.connect(
            'value-changed', lambda _b, v: companion.remote.set('Volume', GLib.Variant('d', v)))
        controls = Gtk.Box(spacing=6, halign=Gtk.Align.CENTER)
        controls.pack_start(self._button('maestro-prev-symbolic', 'Anterior',
                                         lambda: companion.remote.call(PLAYER, 'Previous')), False, False, 0)
        controls.pack_start(self.play, False, False, 0)
        controls.pack_start(self._button('maestro-next-symbolic', 'Próxima',
                                         lambda: companion.remote.call(PLAYER, 'Next')), False, False, 0)
        controls.pack_start(self.volume, False, False, 0)
        self.scale = Gtk.Scale(draw_value=False, adjustment=Gtk.Adjustment(upper=1))
        self.scale.connect('change-value', self._on_seek)

        bottom = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin=10)
        for w in (self.title, self.artist, controls, self.scale):
            bottom.pack_start(w, False, False, 0)
        player_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        player_page.pack_end(bottom, False, False, 0)

        # Lista "A seguir" dentro do próprio player flutuante.
        self.queue_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.queue_list.connect('row-activated', lambda _l, row: companion.remote.call(
            APP_IFACE, 'JumpTo', GLib.Variant('(i)', (row.offset,))))
        heading = Gtk.Label(label='A SEGUIR', xalign=0, margin_start=10)
        heading.get_style_context().add_class('pip-heading')
        queue_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin_bottom=8)
        queue_page.get_style_context().add_class('pip-queue')
        queue_page.pack_start(heading, False, False, 0)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.add(self.queue_list)
        queue_page.pack_start(scroll, True, True, 0)

        self.pages = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=150)
        self.pages.add_named(player_page, 'player')
        self.pages.add_named(queue_page, 'queue')

        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        panel.get_style_context().add_class('pip-overlay')
        panel.pack_start(top, False, False, 0)
        panel.pack_start(self.pages, True, True, 0)
        self.revealer = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.CROSSFADE, transition_duration=150,
                                     child=panel)

        overlay = Gtk.Overlay()
        overlay.add(self.area)
        overlay.add_overlay(self.revealer)
        overlay.set_overlay_pass_through(self.revealer, True)
        self.add(overlay)

        self.connect('button-press-event', self._on_press)
        self.connect('motion-notify-event', self._on_motion)
        self.connect('enter-notify-event', lambda *_: self._reveal(True))
        self.connect('leave-notify-event', self._on_leave)
        self.connect('configure-event', self._on_configure)
        self.connect('delete-event', lambda *_: companion.set_pip(False, notify=True) or True)

    def _button(self, icon, tooltip, action):
        button = Gtk.Button(image=Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON), tooltip_text=tooltip,
                            relief=Gtk.ReliefStyle.NONE, valign=Gtk.Align.CENTER)
        button.connect('clicked', lambda *_: action())
        return button

    # --- conteúdo ----------------------------------------------------------

    def set_track(self, title, artist, length):
        self.title.set_text(title or '')
        self.artist.set_text(artist or '')
        self.duration = length
        self.scale.get_adjustment().set_upper(max(length, 1))

    def set_cover(self, pixbuf):
        self.cover, self._scaled = pixbuf, None
        self.area.queue_draw()

    def set_playing(self, playing):
        icon = 'maestro-pause-symbolic' if playing else 'maestro-play-symbolic'
        self.play.set_image(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.LARGE_TOOLBAR))

    def set_volume(self, value):
        self.volume.handler_block(self._volume_handler)
        self.volume.set_value(value)
        self.volume.handler_unblock(self._volume_handler)

    def show_queue(self, show):
        self.pages.set_visible_child_name('queue' if show else 'player')
        if show:
            self.companion.refresh_queue()
            self._reveal(True)

    def set_queue(self, tracks):
        for row in self.queue_list.get_children():
            self.queue_list.remove(row)
        if not tracks:
            empty = Gtk.Label(label='Nada na fila ainda', margin=12)
            empty.get_style_context().add_class('pip-artist')
            self.queue_list.add(empty)
        for offset, (title, artist, _thumb, reason, _vid) in enumerate(tracks, start=1):
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin=6, margin_start=10)
            for text, cls in ((title, 'pip-title'), (artist, 'pip-artist'), (reason, 'pip-reason')):
                if text:
                    lbl = Gtk.Label(label=text, xalign=0, ellipsize=3)
                    lbl.get_style_context().add_class(cls)
                    box.pack_start(lbl, False, False, 0)
            row = Gtk.ListBoxRow()
            row.add(box)
            row.offset = offset
            self.queue_list.add(row)
        self.queue_list.show_all()

    def set_position(self, seconds):
        self.scale.set_value(seconds)

    def _draw(self, area, cr):
        w, h = area.get_allocated_width(), area.get_allocated_height()
        cr.set_source_rgb(0.1, 0.1, 0.12)
        cr.paint()
        if not self.cover:
            return
        # Preenche o quadro cortando o excesso (como "cover" no CSS); escala só quando o tamanho muda.
        if not self._scaled or self._scaled[0] != (w, h):
            cw, ch = self.cover.get_width(), self.cover.get_height()
            scale = max(w / cw, h / ch)
            sw, sh = max(1, int(cw * scale)), max(1, int(ch * scale))
            self._scaled = ((w, h), self.cover.scale_simple(sw, sh, GdkPixbuf.InterpType.BILINEAR))
        pix = self._scaled[1]
        Gdk.cairo_set_source_pixbuf(cr, pix, (w - pix.get_width()) / 2, (h - pix.get_height()) / 2)
        cr.paint()

    # --- mover, redimensionar, mostrar controles --------------------------

    def _edge(self, x, y):
        w, h = self.get_size()
        top, bottom, left, right = y < EDGE, y > h - EDGE, x < EDGE, x > w - EDGE
        return {
            (True, False, True, False): Gdk.WindowEdge.NORTH_WEST, (True, False, False, True): Gdk.WindowEdge.NORTH_EAST,
            (False, True, True, False): Gdk.WindowEdge.SOUTH_WEST, (False, True, False, True): Gdk.WindowEdge.SOUTH_EAST,
            (True, False, False, False): Gdk.WindowEdge.NORTH, (False, True, False, False): Gdk.WindowEdge.SOUTH,
            (False, False, True, False): Gdk.WindowEdge.WEST, (False, False, False, True): Gdk.WindowEdge.EAST,
        }.get((top, bottom, left, right))

    CURSORS = {
        Gdk.WindowEdge.NORTH_WEST: 'nw-resize', Gdk.WindowEdge.NORTH_EAST: 'ne-resize',
        Gdk.WindowEdge.SOUTH_WEST: 'sw-resize', Gdk.WindowEdge.SOUTH_EAST: 'se-resize',
        Gdk.WindowEdge.NORTH: 'n-resize', Gdk.WindowEdge.SOUTH: 's-resize',
        Gdk.WindowEdge.WEST: 'w-resize', Gdk.WindowEdge.EAST: 'e-resize',
    }

    def _on_press(self, _win, event):
        if event.button != 1:
            return False
        if event.type == Gdk.EventType._2BUTTON_PRESS:
            self.companion.open_app()
            return True
        edge = self._edge(*self._pointer())
        if edge is not None:
            self.begin_resize_drag(edge, event.button, int(event.x_root), int(event.y_root), event.time)
        else:
            self.begin_move_drag(event.button, int(event.x_root), int(event.y_root), event.time)
        return True

    def _pointer(self):
        _win, x, y, _mask = self.get_window().get_pointer()
        return x, y

    def _on_motion(self, _win, _event):
        edge = self._edge(*self._pointer())
        name = self.CURSORS.get(edge, 'default')
        self.get_window().set_cursor(Gdk.Cursor.new_from_name(self.get_display(), name))
        self._reveal(True)
        return False

    def _on_leave(self, _win, event):
        if event.detail != Gdk.NotifyType.INFERIOR and not self._hide_id:
            self._hide_id = GLib.timeout_add(900, self._auto_hide)
        return False

    def _auto_hide(self):
        self._hide_id = 0
        if not self.queue_btn.get_active():
            self.revealer.set_reveal_child(False)
        return False

    def _reveal(self, show):
        if self._hide_id:
            GLib.source_remove(self._hide_id)
            self._hide_id = 0
        self.revealer.set_reveal_child(show)
        return False

    def _on_seek(self, _scale, _scroll, value):
        self.companion.remote.call(PLAYER, 'SetPosition',
                                   GLib.Variant('(ox)', ('/org/mpris/MediaPlayer2/TrackList/NoTrack', int(value * 1e6))))
        return False

    # --- lembrar tamanho e posição ----------------------------------------

    def _load_state(self):
        try:
            return json.loads(open(self.state_file).read())
        except (OSError, json.JSONDecodeError):
            return {}

    def _on_configure(self, _win, _event):
        if self._save_id:
            GLib.source_remove(self._save_id)
        self._save_id = GLib.timeout_add(500, self._save_state)
        return False

    def _save_state(self):
        self._save_id = 0
        x, y = self.get_position()
        w, h = self.get_size()
        try:
            os.makedirs(os.path.dirname(self.state_file), exist_ok=True)
            with open(self.state_file, 'w') as f:
                json.dump({'x': x, 'y': y, 'w': w, 'h': h}, f)
        except OSError:
            pass
        return False


class Companion:
    def __init__(self, args):
        self.args = args
        self.remote = Remote(args.bus)
        self.playing = False
        self.track_title = ''
        self.art_url = None
        self._position_id = 0

        css = Gtk.CssProvider()
        css.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        Gtk.Settings.get_default().set_property('gtk-application-prefer-dark-theme', True)
        if args.icon_dir:
            Gtk.IconTheme.get_default().prepend_search_path(args.icon_dir)

        self.pip = PipWindow(self, args.title, args.state_file)
        self._build_indicator()

        Gio.bus_own_name(Gio.BusType.SESSION, args.companion_bus, Gio.BusNameOwnerFlags.NONE,
                         self._on_bus, None, None)
        # Quando o app principal fecha, o auxiliar fecha junto.
        Gio.bus_watch_name(Gio.BusType.SESSION, args.bus, Gio.BusNameWatcherFlags.NONE,
                           lambda *_: self._refresh(), lambda *_: Gtk.main_quit())
        self.remote.on_changed(self._on_changed)
        self.remote.on_signal(APP_IFACE, 'QueueChanged', self.refresh_queue)
        if args.pip:
            self.set_pip(True)

    # --- gaveta (indicador na barra superior) ------------------------------

    def _build_indicator(self):
        self.indicator = AppIndicator.Indicator.new(
            f'maestro-{self.args.bus.rsplit(".", 1)[-1]}', 'br.dev.garagem.Maestro-symbolic',
            AppIndicator.IndicatorCategory.APPLICATION_STATUS)
        if self.args.icon_dir:
            self.indicator.set_icon_theme_path(self.args.icon_dir)
        self.indicator.set_title(self.args.title)
        self.indicator.set_status(AppIndicator.IndicatorStatus.ACTIVE)

        menu = Gtk.Menu()
        self.now_item = Gtk.MenuItem(label='Nada tocando', sensitive=False)
        menu.append(self.now_item)
        menu.append(Gtk.SeparatorMenuItem())
        self.play_item = self._item(menu, 'Tocar', lambda: self.remote.call(PLAYER, 'PlayPause'))
        self._item(menu, 'Próxima', lambda: self.remote.call(PLAYER, 'Next'))
        self._item(menu, 'Anterior', lambda: self.remote.call(PLAYER, 'Previous'))
        menu.append(Gtk.SeparatorMenuItem())
        self.pip_item = Gtk.CheckMenuItem(label='Player flutuante')
        self._pip_handler = self.pip_item.connect('toggled', lambda i: self.set_pip(i.get_active(), notify=True))
        menu.append(self.pip_item)
        self._item(menu, 'Abrir o Maestro', self.open_app)
        menu.append(Gtk.SeparatorMenuItem())
        self._item(menu, 'Sair', lambda: self.remote.call(APP_IFACE, 'Quit'))
        menu.show_all()
        self.indicator.set_menu(menu)
        self.indicator.set_secondary_activate_target(self.play_item)  # clique do meio: tocar/pausar

    @staticmethod
    def _item(menu, text, action):
        item = Gtk.MenuItem(label=text)
        item.connect('activate', lambda *_: action())
        menu.append(item)
        return item

    def open_app(self):
        self.remote.call(APP_IFACE, 'ShowWindow')

    # --- player flutuante --------------------------------------------------

    def set_pip(self, visible, notify=False):
        if visible:
            self.pip.show_all()
            self.pip.present()
            self._poll_position()
            self.refresh_queue()
        else:
            self.pip.hide()
        self.pip_item.handler_block(self._pip_handler)
        self.pip_item.set_active(visible)
        self.pip_item.handler_unblock(self._pip_handler)
        if notify:
            self.remote.call(APP_IFACE, 'PipChanged', GLib.Variant('(b)', (visible,)))

    def _poll_position(self):
        if self._position_id:
            return
        def tick():
            if not self.pip.get_visible():
                self._position_id = 0
                return False
            if self.playing:
                self.remote.get('Position', lambda v: self.pip.set_position(v / 1e6))
            return True
        self._position_id = GLib.timeout_add(1000, tick)

    def _on_bus(self, conn, _name):
        info = Gio.DBusNodeInfo.new_for_xml(COMPANION_XML)

        def on_call(_c, _s, _p, _i, method, params, invocation):
            if method == 'SetPip':
                self.set_pip(params.unpack()[0])
            invocation.return_value(None)

        conn.register_object(PATH, info.interfaces[0], on_call, None, None)

    # --- estado do app principal -------------------------------------------

    def refresh_queue(self):
        if self.pip.get_visible():
            self.remote.call(APP_IFACE, 'GetQueue', None, lambda r: self.pip.set_queue(r[0]))

    def _refresh(self):
        self.remote.get('Volume', lambda v: self._on_changed({'Volume': v}))
        self.remote.get('Metadata', lambda m: self._on_changed({'Metadata': m}))
        self.remote.get('PlaybackStatus', lambda s: self._on_changed({'PlaybackStatus': s}))

    def _on_changed(self, props):
        if 'PlaybackStatus' in props:
            self.playing = props['PlaybackStatus'] == 'Playing'
            self.play_item.set_label('Pausar' if self.playing else 'Tocar')
            self.pip.set_playing(self.playing)
        if 'Volume' in props:
            self.pip.set_volume(props['Volume'])
        if 'Metadata' in props:
            meta = props['Metadata']
            title = meta.get('xesam:title', '')
            artist = ', '.join(meta.get('xesam:artist', []))
            self.now_item.set_label(f'{title} — {artist}' if title else 'Nada tocando')
            self.pip.set_track(title, artist, meta.get('mpris:length', 0) / 1e6)
            self._load_cover(meta.get('mpris:artUrl'))

    def _load_cover(self, url):
        if not url or url == self.art_url:
            return
        self.art_url = url
        big = re.sub(r'=w\d+-h\d+', '=w720-h720', url)

        def worker():
            try:
                data = urllib.request.urlopen(big, timeout=10).read()
                loader = GdkPixbuf.PixbufLoader()
                loader.write(data)
                loader.close()
                pixbuf = loader.get_pixbuf()
            except Exception:
                return
            GLib.idle_add(lambda: url == self.art_url and self.pip.set_cover(pixbuf) and False)

        threading.Thread(target=worker, daemon=True).start()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--bus', required=True)
    parser.add_argument('--companion-bus', required=True)
    parser.add_argument('--title', default='Maestro')
    parser.add_argument('--icon-dir', default='')
    parser.add_argument('--state-file', required=True)
    parser.add_argument('--pip', action='store_true')
    args = parser.parse_args()
    GLib.set_prgname('br.dev.garagem.Maestro')
    Companion(args)
    Gtk.main()


if __name__ == '__main__':
    main()
