"""Tema visual do Maestro e peças de interface reutilizadas pelas telas."""

import re
from pathlib import Path

import gi

gi.require_version('PangoCairo', '1.0')
from gi.repository import Adw, Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango, PangoCairo  # noqa: E402

from .store import artist_names

LOGO = Path(__file__).with_name('logo.svg')
SYMBOL = Path(__file__).with_name('simbolo.svg')
FONTS = Path(__file__).with_name('fonts')

CSS = """
/* Cabine (design/marca/manual): mesa de som à noite. Fundo Cabine, superfícies Painel,
   trilhos em grafite, texto Papel e um único acento, o Sinal (laranja), para ação e estado ativo.
   Movimento: o de um fader, vertical, 180 ms; o GTK desliga sozinho com animações desativadas. */
:root {
  --accent-bg-color: #FF6A1A;
  --accent-color: #FF6A1A;
  --accent-fg-color: #0F0F10;
  --destructive-bg-color: #E5484D;
  --destructive-color: #FF7A7E;
  --window-bg-color: #0F0F10;
  --window-fg-color: #F2F0EB;
  --view-bg-color: #0F0F10;
  --view-fg-color: #F2F0EB;
  --headerbar-bg-color: #0F0F10;
  --headerbar-shade-color: rgba(255, 255, 255, 0.06);
  --card-bg-color: #17171A;
  --card-fg-color: #F2F0EB;
  --popover-bg-color: #202024;
  --dialog-bg-color: #17171A;
  --sidebar-bg-color: #141416;
  --secondary-sidebar-bg-color: #141416;
  --border-color: rgba(255, 255, 255, 0.08);
}

/* --- Tipografia ---------------------------------------------------------- */
.display, .greeting, .section-title, .hero-title, .page-title {
  font-family: "Big Shoulders Display", sans-serif;
  font-weight: 800;
  letter-spacing: 0.02em;
}
.greeting { font-size: 3.1em; line-height: 0.95; }
.page-title { font-size: 3.1em; line-height: 0.95; }
.section-title { font-size: 1.7em; }
.kicker { font-size: 0.72em; font-weight: 800; letter-spacing: 0.14em; color: #A3A19B; }
.kicker.on-air { color: #FF6A1A; }
.card-title { font-weight: 600; }
.muted, .subtitle { color: #A3A19B; }
.numeric { font-feature-settings: "tnum"; }
.reason { color: #FF6A1A; font-size: 0.82em; font-weight: 600; }

/* --- Barra superior: abas como canais, a ativa acende embaixo ---------- */
headerbar.compact { min-height: 40px; padding: 0 6px; box-shadow: inset 0 -1px rgba(255, 255, 255, 0.06); }
headerbar.compact button { min-height: 28px; min-width: 28px; }
headerbar.compact viewswitcher button {
  min-height: 38px; margin: 0 2px; padding: 0 12px; border-radius: 0;
  background: none; color: #A3A19B; box-shadow: inset 0 -2px transparent;
  transition: color 180ms cubic-bezier(.2,.8,.2,1), box-shadow 180ms cubic-bezier(.2,.8,.2,1);
}
headerbar.compact viewswitcher button:hover { color: #F2F0EB; box-shadow: inset 0 -2px #45454B; }
headerbar.compact viewswitcher button:checked { color: #F2F0EB; box-shadow: inset 0 -2px #FF6A1A; }
headerbar.compact viewswitcher button label { font-weight: 600; }

/* --- Botões -------------------------------------------------------------- */
button { transition: background 180ms cubic-bezier(.2,.8,.2,1), color 180ms cubic-bezier(.2,.8,.2,1),
                     transform 180ms cubic-bezier(.2,.8,.2,1), box-shadow 180ms cubic-bezier(.2,.8,.2,1); }
button.suggested-action, button.hero-button, .brand-gradient, .play-main, .dj-badge {
  background: #FF6A1A; color: #0F0F10;
}
button.suggested-action, button.hero-button { font-weight: 800; border-radius: 10px; }
button.suggested-action:hover, button.hero-button:hover, .play-main:hover { background: #FF7D36; }
button.suggested-action:active, button.hero-button:active, .play-main:active { transform: translateY(1px); background: #E85A0E; }
button.ghost { border-radius: 10px; background: none; box-shadow: inset 0 0 0 1px #45454B; font-weight: 700; }
button.ghost:hover { box-shadow: inset 0 0 0 1px #C9C6BE; background: rgba(255, 255, 255, 0.04); }
button.ghost:active { transform: translateY(1px); }
.play-main { min-width: 46px; min-height: 46px; border-radius: 12px; padding: 0; box-shadow: none; }
.dj-badge { border-radius: 4px; padding: 1px 6px; font-size: 0.7em; font-weight: 800; letter-spacing: 0.1em; }

/* --- Capas --------------------------------------------------------------- */
.cover { border-radius: 10px; background: #202024; }
.cover.small { border-radius: 6px; }
.cover.round { border-radius: 999px; }

/* --- DJ Maestro: o canal principal da mesa ------------------------------ */
.hero {
  border-radius: 16px; padding: 26px 28px 26px 30px;
  background: #17171A; color: #F2F0EB;
  box-shadow: inset 3px 0 #FF6A1A;
}
.hero .hero-title { font-size: 2.4em; line-height: 1; }
.hero .hero-text { color: #A3A19B; }
.hero button.hero-button { padding: 10px 22px; }
.hero-mark { color: #F2F0EB; }

/* --- Cartões de mix: o botão ▶ sobe como um fader ao passar o mouse ---- */
.mix-card { border-radius: 14px; padding: 8px; background: none; }
.mix-card:hover { background: #17171A; }
.card-play {
  min-width: 40px; min-height: 40px; padding: 0; margin: 8px; border-radius: 10px;
  background: #FF6A1A; color: #0F0F10;
  opacity: 0; transform: translateY(8px);
  transition: opacity 180ms cubic-bezier(.2,.8,.2,1), transform 180ms cubic-bezier(.2,.8,.2,1);
}
.mix-card:hover .card-play, .mix-card:focus-visible .card-play { opacity: 1; transform: none; }

/* --- Artistas (chips) ---------------------------------------------------- */
.chip { border-radius: 12px; padding: 5px 16px 5px 5px; background: #17171A; box-shadow: inset 0 0 0 1px transparent; }
.chip:hover { background: #1C1C20; box-shadow: inset 0 0 0 1px #45454B; }

/* --- Listas de faixas: número vira ▶ no hover, linha fina entre faixas -- */
list.tracks { background: none; }
list.tracks > row { border-radius: 10px; margin: 0; box-shadow: inset 0 -1px rgba(255, 255, 255, 0.05);
                    transition: background 180ms cubic-bezier(.2,.8,.2,1); }
list.tracks > row:hover { background: #17171A; box-shadow: none; }
list.tracks > row:last-child { box-shadow: none; }
.track-num { min-width: 22px; color: #A3A19B; font-feature-settings: "tnum"; }
.track-num-play { color: #FF6A1A; opacity: 0; }
.track-num-label { transition: opacity 120ms ease; }
.track-num-play { transition: opacity 120ms ease; }
row:hover .track-num-label { opacity: 0; }
row:hover .track-num-play { opacity: 1; }
.track-time { color: #A3A19B; font-feature-settings: "tnum"; font-size: 0.9em; }

list.boxed-list { background: #17171A; border-radius: 14px; box-shadow: none; }
list.boxed-list > row { border-radius: 0; }

/* --- Barra do player ----------------------------------------------------- */
.playerbar { padding: 10px 18px; }
.playerbar-shade { background: rgba(15, 15, 16, 0.86); box-shadow: inset 0 1px rgba(255, 255, 255, 0.07); }
.playerbar .track-time { min-width: 38px; }
/* Trilho + botão de fader: o "botão" é a tampa retangular de um fader de mesa. */
scale.fader trough { min-height: 4px; border-radius: 2px; background: #45454B; }
scale.fader highlight { border-radius: 2px; background: #FF6A1A; }
scale.fader slider {
  min-width: 10px; min-height: 16px; margin: -6px -5px; border-radius: 3px;
  background: #F2F0EB; box-shadow: inset 0 -2px #C9C6BE; outline: none;
  opacity: 0; transition: opacity 180ms cubic-bezier(.2,.8,.2,1);
}
scale.fader:hover slider, scale.fader:focus-visible slider, scale.fader.always slider { opacity: 1; }
.progress trough { min-height: 4px; }
popover.scale-popup scale highlight { background: #FF6A1A; }
popover.scale-popup scale slider { min-width: 16px; min-height: 10px; border-radius: 3px; background: #F2F0EB; box-shadow: none; }
.liked { color: #FF6A1A; }

/* --- Fila "A seguir" ----------------------------------------------------- */
.queue-panel { padding: 18px 14px; background: #141416; box-shadow: inset 1px 0 rgba(255, 255, 255, 0.06); }
.queue-row { border-radius: 10px; padding: 6px; transition: background 180ms cubic-bezier(.2,.8,.2,1); }
.queue-row:hover { background: rgba(255, 255, 255, 0.05); }
.now-card { border-radius: 14px; padding: 12px; background: #1C1C20; box-shadow: inset 3px 0 #FF6A1A; }
.on-air-dot { min-width: 6px; min-height: 6px; border-radius: 1px; background: #FF6A1A; }

/* --- Barra lateral de canais (NavRail) ---------------------------------- */
.rail { background: #0B0B0C; box-shadow: inset -1px 0 rgba(255, 255, 255, 0.06); }
.rail-item {
  margin: 0 8px; padding: 10px 0 8px; border-radius: 12px; background: none; color: #A3A19B;
  box-shadow: inset 3px 0 transparent;
  transition: color 180ms cubic-bezier(.2,.8,.2,1), background 180ms cubic-bezier(.2,.8,.2,1),
              box-shadow 180ms cubic-bezier(.2,.8,.2,1);
}
.rail-item:hover { color: #F2F0EB; background: #17171A; }
.rail-item:checked { color: #F2F0EB; background: #17171A; box-shadow: inset 3px 0 #FF6A1A; }
.rail-item:checked image { color: #FF6A1A; }
.rail-label { font-size: 0.72em; font-weight: 700; letter-spacing: 0.02em; }
.rail-profile { padding: 2px; border-radius: 999px; }
headerbar.flat-header { background: none; box-shadow: none; }
.header-title { font-size: 0.78em; font-weight: 800; color: #A3A19B; }

/* --- Mesa do DJ (Início) -------------------------------------------------- */
.deck {
  border-radius: 20px; padding: 24px 28px 24px 24px; background: #17171A;
  box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.05);
}
.deck-idle { border-radius: 14px; background: #0F0F10; color: #FF6A1A; box-shadow: inset 0 0 0 1px #2A2A2F; }
.deck .cover { border-radius: 14px; }
.deck-title {
  font-family: "Big Shoulders Display", sans-serif; font-weight: 800; font-size: 2.7em;
  line-height: 0.95; letter-spacing: 0.01em;
}
.deck-artist { font-size: 1.1em; color: #C9C6BE; }
.deck-reason { margin-top: 2px; }
.deck-side { padding-left: 24px; box-shadow: inset 1px 0 rgba(255, 255, 255, 0.06); }
.deck-next { padding: 0; border-radius: 8px; transition: transform 180ms cubic-bezier(.2,.8,.2,1); }
.deck-next:hover { transform: translateY(-4px); }
.discovery-scale marks indicator { min-height: 6px; min-width: 1px; color: #45454B; }
.discovery-scale { margin: 0 -4px; }

/* --- Caixotes de mix: as capas se abrem em leque no hover ----------------- */
.crate { border-radius: 16px; padding: 10px; transition: background 180ms cubic-bezier(.2,.8,.2,1); }
.crate:hover, .crate:focus-visible { background: #17171A; }
.crate-stack .cover { box-shadow: 0 6px 14px rgba(0, 0, 0, 0.45);
                      transition: transform 220ms cubic-bezier(.2,.8,.2,1); }
.crate-stack .crate-c2 { opacity: 0.85; }
.crate-stack .crate-c3 { opacity: 0.6; }
.crate:hover .crate-c1 { transform: translate(-6px, 2px) rotate(-3deg); }
.crate:hover .crate-c2 { transform: translate(10px, -4px) rotate(4deg); opacity: 1; }
.crate:hover .crate-c3 { transform: translate(24px, -6px) rotate(9deg); opacity: 1; }
.crate .card-play { margin: 0 4px 2px 0; }
.crate:hover .card-play, .crate:focus-visible .card-play { opacity: 1; transform: none; }
.crate-title { font-family: "Big Shoulders Display", sans-serif; font-weight: 800; font-size: 1.45em; }

/* --- Setlist -------------------------------------------------------------- */
.desk { padding: 14px; border-radius: 14px; background: #1C1C20; }
list.setlist { background: none; }
list.setlist > row { border-radius: 10px; padding: 0; }
.setlist-eta { min-width: 52px; font-size: 0.78em; font-weight: 700; color: #A3A19B; font-feature-settings: "tnum"; }
list.setlist > row:first-child .setlist-eta { color: #FF6A1A; }
.row-remove { opacity: 0; transition: opacity 180ms ease; }
list.setlist > row:hover .row-remove, .row-remove:focus-visible { opacity: 1; }

/* --- Onda de progresso ---------------------------------------------------- */
.previewing { color: #FF6A1A; }

/* --- Busca ---------------------------------------------------------------- */
entry.search-big, .search-big {
  min-height: 52px; font-size: 1.2em; border-radius: 14px; padding: 0 16px;
  background: #17171A; box-shadow: inset 0 0 0 1px #2A2A2F;
  transition: box-shadow 180ms cubic-bezier(.2,.8,.2,1);
}
.search-big:focus-within { box-shadow: inset 0 0 0 2px #FF6A1A; outline: none; }
.tip { padding: 14px 16px; border-radius: 12px; background: #141416; }

/* --- Perfis -------------------------------------------------------------- */
.profile-tile { border-radius: 20px; padding: 14px; transition: background 180ms cubic-bezier(.2,.8,.2,1); }
.profile-tile:hover { background: #17171A; }
.avatar-ring { border-radius: 999px; padding: 3px; background: #45454B;
               transition: background 180ms cubic-bezier(.2,.8,.2,1); }
.profile-tile:hover .avatar-ring { background: #FF6A1A; }
"""


def install_theme(icon_dir=None):
    Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
    display = Gdk.Display.get_default()
    # Big Shoulders Display (títulos da marca) vem com o app; registra só para este processo.
    fontmap = PangoCairo.FontMap.get_default()
    for font in sorted(FONTS.glob('*.ttf')):
        fontmap.add_font_file(str(font))
    provider = Gtk.CssProvider()
    provider.load_from_string(CSS)
    Gtk.StyleContext.add_provider_for_display(display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    if icon_dir and Path(icon_dir).is_dir():
        # Os ícones do próprio app vêm antes dos do sistema: um pacote antigo instalado em
        # /usr/share/icons não pode esconder os ícones novos quando o app roda do código.
        theme = Gtk.IconTheme.get_for_display(display)
        theme.set_search_path([str(icon_dir), *[p for p in theme.get_search_path() if p != str(icon_dir)]])


def _logo_ratio(path=LOGO):
    match = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', path.read_text())
    return float(match.group(1)) / float(match.group(2)) if match else 5.0


class Logo(Gtk.DrawingArea):
    """Logotipo "Maestro" branco em tamanho exato. (Um Gtk.Picture informaria ao GTK o
    tamanho natural do SVG, enorme, e esticaria a barra superior.)"""

    def __init__(self, height, path=LOGO):
        self.path = path
        width = round(height * _logo_ratio(path))
        super().__init__(content_width=width, content_height=height, valign=Gtk.Align.CENTER,
                         halign=Gtk.Align.CENTER, can_target=False)
        self._pixbuf = None
        self.set_draw_func(self._draw)

    def _draw(self, _area, cr, width, height):
        scale = self.get_scale_factor()
        if not self._pixbuf or self._pixbuf.get_height() != height * scale:
            self._pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_size(str(self.path), width * scale, height * scale)
        cr.scale(1 / scale, 1 / scale)
        Gdk.cairo_set_source_pixbuf(cr, self._pixbuf, 0, 0)
        cr.paint()


def logo(height=14):
    return Logo(height)


def symbol(height=24):
    """Só o símbolo (os três faders que formam o M)."""
    return Logo(height, SYMBOL)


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

    def __init__(self, window, track, on_activate, on_remove=None, number=None):
        super().__init__(title=track['title'], subtitle=artist_names(track), use_markup=False,
                         activatable=True, title_lines=1, subtitle_lines=1)
        self.window, self.track = window, track
        if number is not None:
            # Estilo de lista de faixas: o número dá lugar ao ▶ quando o mouse passa na linha.
            num = Gtk.Overlay(css_classes=['track-num'], valign=Gtk.Align.CENTER)
            num.set_child(Gtk.Label(label=str(number), css_classes=['track-num-label'], xalign=0.5))
            num.add_overlay(Gtk.Image(icon_name='maestro-play-symbolic', pixel_size=12,
                                      css_classes=['track-num-play'], can_target=False))
        # add_prefix() põe cada prefixo à esquerda dos anteriores: capa primeiro, número por último.
        self.add_prefix(Cover(window.thumbs, track.get('thumb'), 44, small=True))
        if number is not None:
            self.add_prefix(num)
        self.connect('activated', lambda *_: on_activate())
        if track.get('duration'):
            self.add_suffix(Gtk.Label(label=fmt_time(track['duration']), css_classes=['track-time'],
                                      valign=Gtk.Align.CENTER))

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
    box = Gtk.ListBox(css_classes=['tracks'], selection_mode=Gtk.SelectionMode.NONE)
    session = window.session
    for i, track in enumerate(tracks):
        if dj:
            play = lambda t=track: session.play_track(t)
        else:
            play = lambda i=i: session.play_list(tracks, i, name=name)
        box.append(TrackRow(window, track, play, on_remove, number=i + 1))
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
    play = Gtk.Button(css_classes=['suggested-action'],
                      child=Adw.ButtonContent(icon_name='maestro-play-symbolic', label=play_label))
    play.connect('clicked', lambda *_: on_play())
    box.append(play)
    if on_shuffle:
        shuffle = Gtk.Button(css_classes=['ghost'], tooltip_text='Embaralhar',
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
