"""Peças da interface Cabine: a mesa do DJ em forma de app.

- `Waveform`: progresso em barras, como a forma de onda de um deck. Clique ou arraste para
  ir a um ponto; passando o mouse, as barras até ali clareiam e o tempo aparece.
- `DiscoveryFader`: o fader "Familiar ↔ Descobertas" que muda o que o DJ escolhe na hora.
- `crate`: um mix como um caixote de discos; no hover as capas se abrem em leque.
- `NavRail`: a barra lateral de canais (Início, Buscar, Biblioteca, Histórico).
"""

import math
import random

from gi.repository import Adw, Gdk, GLib, GObject, Gtk

from .widgets import Cover, fmt_time, label, symbol

SINAL = (1.0, 0x6A / 255, 0x1A / 255)
TRILHO = (0x45 / 255, 0x45 / 255, 0x4B / 255)
PREVIA = (0x8A / 255, 0x88 / 255, 0x84 / 255)


class Waveform(Gtk.DrawingArea):
    """Barra de progresso em forma de onda. A forma vem do id da faixa (não é o áudio real:
    o app não baixa o arquivo), então cada música tem sempre o mesmo desenho."""

    __gsignals__ = {
        'seek': (GObject.SignalFlags.RUN_FIRST, None, (float,)),     # segundos
        'hover': (GObject.SignalFlags.RUN_FIRST, None, (float,)),    # segundos, ou -1 ao sair
    }
    BAR, GAP = 3, 2

    def __init__(self, height=36):
        super().__init__(hexpand=True, content_height=height, css_classes=['waveform'],
                         valign=Gtk.Align.CENTER)
        self.position = self.duration = 0.0
        self.hover_x = None
        self.drag_x = None
        self.seed = ''
        self._cache = (None, None)
        self.set_draw_func(self._draw)
        self.set_cursor(Gdk.Cursor.new_from_name('pointer'))

        motion = Gtk.EventControllerMotion()
        motion.connect('motion', lambda _c, x, _y: self._set_hover(x))
        motion.connect('leave', lambda *_: self._set_hover(None))
        self.add_controller(motion)
        drag = Gtk.GestureDrag()
        drag.connect('drag-begin', lambda _g, x, _y: self._drag(x))
        drag.connect('drag-update', lambda g, dx, _dy: self._drag(g.get_start_point()[1] + dx))
        drag.connect('drag-end', lambda g, dx, _dy: self._release(g.get_start_point()[1] + dx))
        self.add_controller(drag)

    def set_track(self, video_id, duration):
        self.seed, self.duration, self.position = video_id or '', float(duration or 0), 0.0
        self.queue_draw()

    def set_position(self, position, duration):
        if duration:
            self.duration = duration
        if self.drag_x is None:
            self.position = position
            self.queue_draw()

    def _seconds_at(self, x):
        width = max(1, self.get_width())
        return max(0.0, min(1.0, x / width)) * self.duration

    def _set_hover(self, x):
        self.hover_x = x
        self.emit('hover', -1.0 if x is None else self._seconds_at(x))
        self.queue_draw()

    def _drag(self, x):
        self.drag_x = x
        self.hover_x = x
        self.emit('hover', self._seconds_at(x))
        self.queue_draw()

    def _release(self, x):
        self.drag_x = None
        if self.duration:
            self.position = self._seconds_at(x)
            self.emit('seek', self.position)
        self.queue_draw()

    def _heights(self, count):
        key = (self.seed, count)
        if self._cache[0] == key:
            return self._cache[1]
        rng = random.Random(self.seed)
        raw = [rng.random() for _ in range(count)]
        # Suaviza vizinhos e aplica um envelope (entrada, corpo, saída) para parecer música.
        smooth = [(raw[max(0, i - 1)] + 2 * raw[i] + raw[min(count - 1, i + 1)]) / 4 for i in range(count)]
        phase = rng.random() * math.tau
        heights = []
        for i, value in enumerate(smooth):
            t = i / max(1, count - 1)
            envelope = min(1.0, t * 9, (1 - t) * 7) * (0.75 + 0.25 * math.sin(t * 7 + phase))
            heights.append(max(0.14, min(1.0, envelope * (0.35 + 0.65 * value))))
        self._cache = (key, heights)
        return heights

    def _draw(self, _area, cr, width, height):
        count = max(1, (width + self.GAP) // (self.BAR + self.GAP))
        heights = self._heights(count)
        played = self.position / self.duration if self.duration else 0.0
        mark = self.hover_x / max(1, width) if self.hover_x is not None else None
        for i, h in enumerate(heights):
            t = (i + 0.5) / count
            if mark is not None and self.drag_x is not None:
                color = SINAL if t <= mark else TRILHO
            elif t <= played:
                color = SINAL
            elif mark is not None and t <= mark:
                color = PREVIA
            else:
                color = TRILHO
            bar = max(3.0, h * height)
            cr.set_source_rgb(*color)
            cr.rectangle(i * (self.BAR + self.GAP), (height - bar) / 2, self.BAR, bar)
            cr.fill()


class DiscoveryFader(Gtk.Box):
    """Fader da mesa: o quanto o DJ arrisca. Soltar o fader refaz as próximas na hora."""

    STEPS = ((0.2, 'Mais do que você já conhece'), (0.55, 'Equilibrado: conhecidas com novidades'),
             (1.01, 'Mais artistas e músicas novas'))

    def __init__(self, session, compact=False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6, css_classes=['discovery'])
        self.session = session
        self._syncing = False
        self._timer = 0
        ends = Gtk.Box()
        ends.append(label('FAMILIAR', 'kicker', ellipsize=False, hexpand=True))
        ends.append(label('DESCOBERTAS', 'kicker', ellipsize=False, xalign=1))
        self.append(ends)
        self.scale = Gtk.Scale(adjustment=Gtk.Adjustment(lower=0, upper=1, step_increment=0.05, page_increment=0.25),
                               draw_value=False, css_classes=['fader', 'always', 'discovery-scale'],
                               tooltip_text='Quanto o DJ arrisca nas próximas')
        for mark in (0, 0.25, 0.5, 0.75, 1):
            self.scale.add_mark(mark, Gtk.PositionType.BOTTOM, None)
        self.scale.set_value(session.discovery)
        self.scale.connect('value-changed', self._changed)
        self.append(self.scale)
        self.hint = label('', 'muted', 'caption')
        if not compact:
            self.append(self.hint)
        self._update_hint()
        self._handler = session.connect('discovery-changed', lambda *_: self._sync())
        self.connect('destroy', lambda *_: session.disconnect(self._handler))

    def _update_hint(self):
        value = self.scale.get_value()
        self.hint.set_text(next(text for limit, text in self.STEPS if value < limit))

    def _changed(self, _scale):
        self._update_hint()
        if self._syncing:
            return
        # Espera o fader parar antes de pedir novas faixas ao DJ.
        if self._timer:
            GLib.source_remove(self._timer)
        self._timer = GLib.timeout_add(450, self._commit)

    def _commit(self):
        self._timer = 0
        self.session.set_discovery(self.scale.get_value())
        return False

    def _sync(self):
        if abs(self.scale.get_value() - self.session.discovery) > 0.01:
            self._syncing = True
            self.scale.set_value(self.session.discovery)
            self._syncing = False


def total_time(tracks):
    seconds = sum(t.get('duration') or 0 for t in tracks)
    if not seconds:
        return ''
    hours, minutes = divmod(round(seconds / 60), 60)
    return f'{hours} h {minutes:02d} min' if hours else f'{minutes} min'


def meta(tracks):
    return ' · '.join(x for x in (f'{len(tracks)} faixas', total_time(tracks)) if x)


def crate_covers(thumbs, tracks, size=150, still=False):
    """Três capas empilhadas como discos num caixote (a da frente é a primeira faixa)."""
    area = Gtk.Overlay(css_classes=['crate-stack', *(['still'] if still else [])],
                       width_request=size + 36, height_request=size + 18, halign=Gtk.Align.START)
    area.set_child(Gtk.Box())
    picks = [t for t in tracks if t.get('thumb')][:3] or tracks[:1]
    for depth, track in reversed(list(enumerate(picks))):
        cover = Cover(thumbs, track.get('thumb'), size)
        cover.add_css_class(f'crate-c{depth + 1}')
        cover.set_halign(Gtk.Align.START)
        cover.set_valign(Gtk.Align.END)
        cover.set_margin_start(18 + depth * 9)
        cover.set_margin_bottom(depth * 9)
        cover.set_can_target(False)
        area.add_overlay(cover)
    return area


def crate(thumbs, title, subtitle, tracks, on_open, on_play):
    """Mix como caixote: clique abre o mix; o ▶ (que sobe no hover) toca direto."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, css_classes=['crate'],
                  focusable=True, width_request=210)
    box.set_cursor(Gdk.Cursor.new_from_name('pointer'))
    stage = Gtk.Overlay()
    stage.set_child(crate_covers(thumbs, tracks))
    play = Gtk.Button(icon_name='maestro-play-symbolic', css_classes=['card-play'], tooltip_text='Tocar',
                      halign=Gtk.Align.END, valign=Gtk.Align.END)
    play.connect('clicked', lambda *_: on_play())
    stage.add_overlay(play)
    box.append(stage)
    texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_start=4, margin_end=4)
    texts.append(label(title.upper(), 'crate-title', max_width_chars=20))
    texts.append(label(subtitle, 'muted', 'caption', max_width_chars=26))
    texts.append(label(meta(tracks), 'kicker', margin_top=4))
    box.append(texts)

    click = Gtk.GestureClick()
    click.connect('released', lambda *_: on_open())
    box.add_controller(click)
    keys = Gtk.EventControllerKey()
    keys.connect('key-pressed', lambda _c, key, *_: key in (Gdk.KEY_Return, Gdk.KEY_space) and (on_open() or True))
    box.add_controller(keys)
    return box


class NavRail(Gtk.Box):
    """Barra lateral de canais. O canal ativo acende o LED laranja à esquerda."""

    ITEMS = (('home', 'Início', 'maestro-home-symbolic'), ('search', 'Buscar', 'maestro-search-symbolic'),
             ('library', 'Biblioteca', 'maestro-library-symbolic'), ('history', 'Histórico', 'maestro-history-symbolic'))

    def __init__(self, stack, profile_name, on_profile):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4, css_classes=['rail'], width_request=84)
        self.stack = stack
        top = Gtk.WindowHandle(child=Gtk.Box(halign=Gtk.Align.CENTER, margin_top=16, margin_bottom=18,
                                             css_classes=['rail-logo']))
        top.get_child().append(symbol(30))
        self.append(top)
        self.buttons = {}
        group = None
        for name, title, icon in self.ITEMS:
            content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            content.append(Gtk.Image(icon_name=icon, pixel_size=20))
            content.append(Gtk.Label(label=title, css_classes=['rail-label']))
            button = Gtk.ToggleButton(child=content, css_classes=['rail-item'], group=group, tooltip_text=title)
            group = group or button
            button.connect('toggled', lambda b, n=name: b.get_active() and self.stack.set_visible_child_name(n))
            self.buttons[name] = button
            self.append(button)
        self.append(Gtk.Box(vexpand=True))
        who = Gtk.Button(css_classes=['flat', 'rail-profile'], tooltip_text=f'{profile_name} · Trocar de perfil',
                         child=Adw.Avatar(size=34, text=profile_name, show_initials=True), margin_bottom=14,
                         halign=Gtk.Align.CENTER)
        who.connect('clicked', lambda *_: on_profile())
        self.append(who)
        stack.connect('notify::visible-child-name', lambda *_: self._sync())
        self._sync()

    def _sync(self):
        button = self.buttons.get(self.stack.get_visible_child_name())
        if button and not button.get_active():
            button.set_active(True)


def upcoming_times(session):
    """Quanto falta para cada próxima faixa começar (segundos), na ordem da fila."""
    position, duration = session.player.position()
    current = session.current or {}
    wait = max(0.0, (duration or current.get('duration') or 0) - position)
    times = []
    for track in session.upcoming:
        times.append(wait)
        # Sem a duração de uma faixa não dá para prever as seguintes.
        wait = wait + track['duration'] if wait is not None and track.get('duration') else None
    return times


def eta(seconds):
    return 'depois' if seconds is None else f'em {fmt_time(seconds)}'

