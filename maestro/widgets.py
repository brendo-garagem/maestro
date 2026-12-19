"""Tema visual do Maestro e peças de interface reutilizadas pelas telas."""

import re
from pathlib import Path

from gi.repository import Adw, Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango

from .store import artist_names

LOGO = Path(__file__).with_name('logo.svg')

CSS = """
:root {
  --accent-bg-color: #7C5CFF;
  --accent-color: #B3A2FF;
  --accent-fg-color: #FFFFFF;
  --destructive-bg-color: #FF5E7E;
  --window-bg-color: #0D0C14;
  --window-fg-color: #ECEAF6;
  --view-bg-color: #0D0C14;
  --headerbar-bg-color: #0D0C14;
  --headerbar-shade-color: transparent;
  --card-bg-color: rgba(255, 255, 255, 0.045);
  --popover-bg-color: #1B1828;
  --dialog-bg-color: #171522;
  --sidebar-bg-color: #12101C;
  --secondary-sidebar-bg-color: #12101C;
}

headerbar.compact { min-height: 36px; padding: 0 4px; }
headerbar.compact viewswitcher button { min-height: 26px; padding: 0 10px; margin: 4px 1px; }
headerbar.compact viewswitcher button label { font-size: 0.92em; }
headerbar.compact button { min-height: 26px; min-width: 26px; }

.cover { border-radius: 12px; background: rgba(255, 255, 255, 0.06); }
.cover.small { border-radius: 8px; }
.cover.round { border-radius: 999px; }

.brand-gradient, .play-main, .dj-badge {
  background-image: linear-gradient(135deg, #7C5CFF, #FF5E7E);
  color: #FFFFFF;
}
.play-main { min-width: 50px; min-height: 50px; border-radius: 999px; padding: 0; box-shadow: 0 6px 18px rgba(124, 92, 255, 0.35); }
.play-main:hover { filter: brightness(1.1); }
.dj-badge { border-radius: 999px; padding: 1px 8px; font-size: 0.75em; font-weight: 800; letter-spacing: 0.08em; }

.hero {
  border-radius: 26px; padding: 26px 28px;
  background-image: linear-gradient(120deg, rgba(124, 92, 255, 0.95), rgba(255, 94, 126, 0.88));
  color: #FFFFFF;
}
.hero .hero-title { font-size: 1.9em; font-weight: 900; }
.hero .hero-text { opacity: 0.92; }
.hero button.hero-button { background: #FFFFFF; color: #2A1E5C; font-weight: 800; border-radius: 999px; padding: 8px 20px; }

.greeting { font-size: 2.1em; font-weight: 900; }
.section-title { font-size: 1.35em; font-weight: 800; }
.card-title { font-weight: 700; }
.reason { color: #B3A2FF; font-size: 0.82em; }

.mix-card { border-radius: 16px; padding: 8px; }
.mix-card:hover { background: rgba(255, 255, 255, 0.06); }

.chip { border-radius: 999px; padding: 4px 16px 4px 4px; background: rgba(255, 255, 255, 0.06); }
.chip:hover { background: rgba(255, 255, 255, 0.11); }

.playerbar { padding: 10px 18px; }
.playerbar-shade { background: rgba(13, 12, 20, 0.72); border-top: 1px solid rgba(255, 255, 255, 0.07); }
.progress trough { min-height: 4px; border-radius: 99px; background: rgba(255, 255, 255, 0.14); }
.progress highlight { border-radius: 99px; background-image: linear-gradient(90deg, #7C5CFF, #FF5E7E); }
.progress slider { min-width: 12px; min-height: 12px; margin: -5px; background: #FFFFFF; box-shadow: none; opacity: 0; }
.progress:hover slider { opacity: 1; }
.liked { color: #FF5E7E; }

.queue-panel { padding: 18px 14px; background: #12101C; border-left: 1px solid rgba(255, 255, 255, 0.06); }
.queue-row { border-radius: 12px; padding: 6px; }
.queue-row:hover { background: rgba(255, 255, 255, 0.06); }
.now-card { border-radius: 18px; padding: 12px; background: rgba(255, 255, 255, 0.05); }

.profile-tile { border-radius: 24px; padding: 14px; }
.profile-tile:hover { background: rgba(255, 255, 255, 0.06); }
.avatar-ring { border-radius: 999px; padding: 4px; background-image: linear-gradient(135deg, #7C5CFF, #FF5E7E); }
"""


def install_theme(icon_dir=None):
    Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
    display = Gdk.Display.get_default()
    provider = Gtk.CssProvider()
    provider.load_from_string(CSS)
    Gtk.StyleContext.add_provider_for_display(display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    if icon_dir and Path(icon_dir).is_dir():
        Gtk.IconTheme.get_for_display(display).add_search_path(str(icon_dir))


def _logo_ratio():
    match = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', LOGO.read_text())
    return float(match.group(1)) / float(match.group(2)) if match else 5.0


class Logo(Gtk.DrawingArea):
    """Logotipo "Maestro" branco em tamanho exato. (Um Gtk.Picture informaria ao GTK o
    tamanho natural do SVG, enorme, e esticaria a barra superior.)"""

    def __init__(self, height):
        width = round(height * _logo_ratio())
        super().__init__(content_width=width, content_height=height, valign=Gtk.Align.CENTER,
                         halign=Gtk.Align.CENTER, can_target=False)
        self._pixbuf = None
        self.set_draw_func(self._draw)

    def _draw(self, _area, cr, width, height):
        scale = self.get_scale_factor()
        if not self._pixbuf or self._pixbuf.get_height() != height * scale:
            self._pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_size(str(LOGO), width * scale, height * scale)
        cr.scale(1 / scale, 1 / scale)
        Gdk.cairo_set_source_pixbuf(cr, self._pixbuf, 0, 0)
        cr.paint()


def logo(height=14):
    return Logo(height)


def icon_button(icon, tooltip, action=None, toggle=False, classes=('flat', 'circular')):
    cls = Gtk.ToggleButton if toggle else Gtk.Button
    button = cls(icon_name=icon, tooltip_text=tooltip, css_classes=list(classes), valign=Gtk.Align.CENTER)
    if action:
        button.connect('toggled' if toggle else 'clicked', lambda *_: action())
    return button


def fmt_time(seconds):
    seconds = int(seconds or 0)
    return f'{seconds // 60}:{seconds % 60:02d}'


def label(text, *classes, xalign=0, ellipsize=True, lines=1, **kwargs):
    lbl = Gtk.Label(label=text or '', xalign=xalign, css_classes=list(classes), **kwargs)
    if ellipsize:
        lbl.set_ellipsize(Pango.EllipsizeMode.END)
    if lines > 1:
        lbl.set_wrap(True)
        lbl.set_lines(lines)
    return lbl


class Cover(Gtk.Overlay):
    """Capa quadrada com ícone de nota enquanto a imagem não chega."""

    def __init__(self, thumbs, url, size, small=False, round_=False):
        classes = ['cover', *(['small'] if small else []), *(['round'] if round_ else [])]
        super().__init__(css_classes=classes, overflow=Gtk.Overflow.HIDDEN, width_request=size,
                         height_request=size, halign=Gtk.Align.START, valign=Gtk.Align.CENTER)
        self.thumbs, self.size = thumbs, size
        self.set_child(Gtk.Image(icon_name='maestro-library-symbolic', pixel_size=max(16, size // 3),
                                 css_classes=['dim-label']))
        self.picture = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True)
        self.add_overlay(self.picture)
        self.set_url(url)

    def set_url(self, url):
        self.picture.set_paintable(None)
        if url:
            # Pede o dobro para ficar nítida em telas HiDPI.
            self.thumbs.load(url, self.size * 2, self.picture.set_paintable)


class Backdrop(Gtk.Picture):
    """Fundo desfocado a partir da capa: reduz para 6×6 e deixa o GTK ampliar com
    interpolação, o que dá um degradê suave das cores da capa sem custo de desfoque."""

    def __init__(self, thumbs):
        super().__init__(content_fit=Gtk.ContentFit.COVER, can_shrink=True)
        self.thumbs = thumbs

    def do_measure(self, orientation, for_size):
        # Só preenche o espaço da barra. Um Gtk.Picture normal mantém a proporção da capa
        # (quadrada) e pediria a largura inteira da janela como altura.
        return 0, 0, -1, -1

    def set_url(self, url):
        if not url:
            self.set_paintable(None)
            return
        self.thumbs.load(url, 60, self._from_texture)

    def _from_texture(self, texture):
        pixbuf = Gdk.pixbuf_get_from_texture(texture)
        if pixbuf:
            tiny = pixbuf.scale_simple(6, 6, GdkPixbuf.InterpType.BILINEAR)
            self.set_paintable(Gdk.Texture.new_for_pixbuf(tiny))


class TrackRow(Adw.ActionRow):
    """Linha de faixa: clique toca; o menu ⋮ tem fila, DJ e listas."""

    def __init__(self, window, track, on_activate, on_remove=None):
        subtitle = artist_names(track)
        if track.get('duration'):
            subtitle += f' · {fmt_time(track["duration"])}'
        super().__init__(title=track['title'], subtitle=subtitle, use_markup=False,
                         activatable=True, title_lines=1, subtitle_lines=1)
        self.window, self.track = window, track
        self.add_prefix(Cover(window.thumbs, track.get('thumb'), 44, small=True))
        self.connect('activated', lambda *_: on_activate())

        menu = Gtk.MenuButton(icon_name='maestro-more-symbolic', valign=Gtk.Align.CENTER,
                              css_classes=['flat', 'circular'], tooltip_text='Mais opções')
        menu.set_create_popup_func(self._build_menu)
        self.add_suffix(menu)

        group = Gio.SimpleActionGroup()
        session = window.session
        for name, func in (('next', lambda: session.play_next(track)),
                           ('queue', lambda: session.enqueue(track)),
                           ('dj', lambda: session.play_track(track))):
            action = Gio.SimpleAction.new(name, None)
            action.connect('activate', lambda _a, _p, f=func: f())
            group.add_action(action)
        add_to = Gio.SimpleAction.new('add-to', GLib.VariantType.new('x'))
        add_to.connect('activate', lambda _a, p: window.add_to_playlist(track, p.get_int64()))
        group.add_action(add_to)
        if on_remove:
            remove = Gio.SimpleAction.new('remove', None)
            remove.connect('activate', lambda *_: on_remove(track))
            group.add_action(remove)
        self.insert_action_group('row', group)
        self.has_remove = on_remove is not None

    def _build_menu(self, button):
        menu = Gio.Menu()
        menu.append('Tocar em seguida', 'row.next')
        menu.append('Adicionar à fila', 'row.queue')
        menu.append('Começar o DJ por esta', 'row.dj')
        lists = Gio.Menu()
        for playlist in self.window.session.store.playlists():
            lists.append(playlist['name'], f'row.add-to({playlist["id"]})')
        lists.append('Nova lista…', 'row.add-to(-1)')
        menu.append_submenu('Adicionar à lista', lists)
        if self.has_remove:
            menu.append('Remover desta lista', 'row.remove')
        button.set_menu_model(menu)


def track_list(window, tracks, on_remove=None, dj=False, name=None):
    """Faixas em lista. `dj=True`: tocar uma liga o DJ a partir dela (busca, artista,
    histórico). Senão, toca a lista inteira a partir dela (mix, playlist, curtidas)."""
    box = Gtk.ListBox(css_classes=['boxed-list'], selection_mode=Gtk.SelectionMode.NONE)
    session = window.session
    for i, track in enumerate(tracks):
        if dj:
            play = lambda t=track: session.play_track(t)
        else:
            play = lambda i=i: session.play_list(tracks, i, name=name)
        box.append(TrackRow(window, track, play, on_remove))
    return box


def page_body(*children, spacing=14):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing,
                  margin_top=16, margin_bottom=28, margin_start=20, margin_end=20)
    for child in children:
        box.append(child)
    scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True,
                                  child=Adw.Clamp(child=box, maximum_size=1180, tightening_threshold=1000))
    return scroller, box


def play_buttons(on_play, on_shuffle=None, play_label='Tocar'):
    box = Gtk.Box(spacing=8, valign=Gtk.Align.CENTER)
    play = Gtk.Button(css_classes=['pill', 'suggested-action'],
                      child=Adw.ButtonContent(icon_name='maestro-play-symbolic', label=play_label))
    play.connect('clicked', lambda *_: on_play())
    box.append(play)
    if on_shuffle:
        shuffle = Gtk.Button(css_classes=['pill'], tooltip_text='Embaralhar',
                             child=Adw.ButtonContent(icon_name='maestro-shuffle-symbolic', label='Embaralhar'))
        shuffle.connect('clicked', lambda *_: on_shuffle())
        box.append(shuffle)
    return box


def loading(text='Carregando…'):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, valign=Gtk.Align.CENTER,
                  halign=Gtk.Align.CENTER, margin_top=48)
    box.append(Adw.Spinner(width_request=32, height_request=32))
    box.append(label(text, 'dim-label', xalign=0.5))
    return box


def clear(box):
    while child := box.get_first_child():
        box.remove(child)
