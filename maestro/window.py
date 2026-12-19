"""Janela de um perfil: Início (DJ e mixes), Buscar, Biblioteca, Histórico, "A seguir" e o player."""

import sys
import time

from gi.repository import Adw, Gio, GLib, GObject, Gtk

from . import catalog, profiles
from .player import list_outputs
from .store import artist_names
from .widgets import (Backdrop, Cover, clear, fmt_time, icon_button, label, loading, logo, page_body,
                      play_buttons, track_list)

VOLUME_ICONS = ['maestro-volume-muted-symbolic', 'maestro-volume-high-symbolic',
                'maestro-volume-low-symbolic', 'maestro-volume-medium-symbolic']


class PlayerBar(Gtk.Overlay):
    def __init__(self, window):
        super().__init__()
        self.window, self.session = window, window.session
        s = self.session
        self._syncing = False

        # Fundo: cores da capa atual, com uma sombra por cima para o texto ler bem.
        self.backdrop = Backdrop(window.thumbs)
        self.set_child(self.backdrop)
        shade = Gtk.Box(css_classes=['playerbar-shade'])
        self.add_overlay(shade)
        content = Gtk.Box(spacing=16, css_classes=['playerbar'])
        self.add_overlay(content)
        self.set_measure_overlay(content, True)

        # Faixa atual
        self.cover = Cover(window.thumbs, None, 58, small=True)
        self.title = label('', 'card-title')
        self.artist = label('', 'dim-label')
        self.badge = label('DJ', 'dj-badge', ellipsize=False, halign=Gtk.Align.START,
                           tooltip_text='O DJ Maestro está escolhendo as próximas')
        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
        info.append(self.title)
        info.append(self.artist)
        info.append(self.badge)
        left = Gtk.Box(spacing=12, hexpand=True, width_request=220)
        left.append(self.cover)
        left.append(info)

        # Controles + progresso
        self.play_btn = Gtk.Button(icon_name='maestro-play-symbolic', css_classes=['play-main'],
                                   tooltip_text='Tocar/Pausar', valign=Gtk.Align.CENTER)
        self.play_btn.connect('clicked', lambda *_: s.toggle())
        self.spinner = Adw.Spinner(visible=False)
        controls = Gtk.Box(spacing=10, halign=Gtk.Align.CENTER)
        for w in (icon_button('maestro-prev-symbolic', 'Anterior', s.previous), self.play_btn,
                  icon_button('maestro-next-symbolic', 'Próxima', s.next), self.spinner):
            controls.append(w)
        self.elapsed = label('0:00', 'dim-label', 'caption', 'numeric', ellipsize=False)
        self.total = label('0:00', 'dim-label', 'caption', 'numeric', ellipsize=False)
        self.scale = Gtk.Scale(hexpand=True, draw_value=False, css_classes=['progress'],
                               adjustment=Gtk.Adjustment(upper=1, step_increment=5))
        self.scale.connect('change-value', lambda _s, _t, v: s.player.seek(v) or False)
        progress = Gtk.Box(spacing=10, width_request=360)
        for w in (self.elapsed, self.scale, self.total):
            progress.append(w)
        center = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.CENTER)
        center.append(controls)
        center.append(progress)

        # Ações
        self.like = icon_button('maestro-heart-symbolic', 'Curti', lambda: self._rate(1), toggle=True)
        dislike = icon_button('maestro-ban-symbolic', 'Não curti (não toca mais)', lambda: s.rate(-1))

        self.outputs_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        out_content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=8, margin_bottom=8,
                              margin_start=8, margin_end=8)
        out_content.append(label('Saída de som', 'heading', margin_start=4))
        out_content.append(self.outputs_box)
        out_pop = Gtk.Popover(child=out_content)
        out_pop.connect('show', lambda *_: self._fill_outputs())
        output = Gtk.MenuButton(icon_name='maestro-output-symbolic', css_classes=['flat', 'circular'],
                                popover=out_pop, tooltip_text='Saída de som', valign=Gtk.Align.CENTER)

        self.pip_button = icon_button('maestro-pip-symbolic', 'Player flutuante', toggle=True)
        volume = Gtk.ScaleButton(adjustment=Gtk.Adjustment(lower=0, upper=1, step_increment=0.05),
                                 icons=VOLUME_ICONS, valign=Gtk.Align.CENTER, tooltip_text='Volume')
        volume.set_value(s.player.volume)
        volume.connect('value-changed', lambda _b, v: s.set_volume(v))
        s.player.connect('volume-changed', lambda _p, v: abs(volume.get_value() - v) > 0.01 and volume.set_value(v))
        self.queue_button = icon_button('maestro-queue-symbolic', 'A seguir', toggle=True)

        right = Gtk.Box(spacing=2, hexpand=True, halign=Gtk.Align.END)
        for w in (self.like, dislike, output, self.pip_button, volume, self.queue_button):
            right.append(w)

        content.append(left)
        content.append(center)
        content.append(right)

        s.connect('track-changed', lambda *_: self._update_track())
        s.connect('rating-changed', lambda *_: self._update_rating())
        s.connect('dj-changed', lambda *_: self.badge.set_visible(s.dj_active))
        s.connect('loading', lambda _s, busy: self.spinner.set_visible(busy))
        s.player.connect('state-changed', lambda _p, playing: self.play_btn.set_icon_name(
            'maestro-pause-symbolic' if playing else 'maestro-play-symbolic'))
        s.player.connect('position', self._on_position)
        self.badge.set_visible(False)

    def _update_track(self):
        track = self.session.current
        self.set_visible(track is not None)
        if not track:
            return
        self.title.set_text(track['title'])
        self.artist.set_text(artist_names(track))
        self.cover.set_url(track.get('thumb'))
        self.backdrop.set_url(track.get('thumb'))
        self.scale.set_value(0)
        self.elapsed.set_text('0:00')
        self.total.set_text(fmt_time(track.get('duration')))
        self._update_rating()

    def _update_rating(self):
        track = self.session.current
        liked = bool(track) and self.session.store.rating(track['video_id']) > 0
        self._syncing = True
        self.like.set_active(liked)
        self._syncing = False
        self.like.set_icon_name('maestro-heart-filled-symbolic' if liked else 'maestro-heart-symbolic')
        (self.like.add_css_class if liked else self.like.remove_css_class)('liked')

    def _rate(self, value):
        if not self._syncing:
            self.session.rate(value)

    def _on_position(self, _player, position, duration):
        if duration:
            self.scale.get_adjustment().set_upper(duration)
            self.total.set_text(fmt_time(duration))
        self.scale.set_value(position)
        self.elapsed.set_text(fmt_time(position))

    def _fill_outputs(self):
        clear(self.outputs_box)
        current = self.session.store.get('output')
        group = None
        for name, title in [(None, 'Padrão do sistema'), *list_outputs()]:
            check = Gtk.CheckButton(label=title, active=(name == current), group=group)
            group = group or check
            check.connect('toggled', lambda b, n=name: b.get_active() and self.session.set_output(n))
            self.outputs_box.append(check)


class QueuePanel(Gtk.Box):
    """Painel "A seguir": o que toca agora, quem está escolhendo e as próximas."""

    def __init__(self, window):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=14, css_classes=['queue-panel'],
                         width_request=320)
        self.window, self.session = window, window.session
        head = Gtk.Box(spacing=8)
        head.append(label('A seguir', 'section-title', hexpand=True))
        self.save = icon_button('maestro-save-symbolic', 'Salvar esta sessão do DJ como lista', self._save)
        head.append(self.save)
        self.append(head)

        self.now = Gtk.Box(spacing=12, css_classes=['now-card'])
        self.now_cover = Cover(window.thumbs, None, 56, small=True)
        self.now_title = label('', 'card-title')
        self.now_artist = label('', 'dim-label', 'caption')
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, hexpand=True)
        texts.append(label('Tocando agora', 'caption', 'dim-label'))
        texts.append(self.now_title)
        texts.append(self.now_artist)
        self.now.append(self.now_cover)
        self.now.append(texts)
        self.append(self.now)

        self.source = Gtk.Box(spacing=8)
        self.source_icon = Gtk.Image(icon_name='maestro-dj-symbolic', css_classes=['reason'])
        self.source_text = label('', 'reason', hexpand=True, lines=2)
        self.thinking = Adw.Spinner(visible=False)
        for w in (self.source_icon, self.source_text, self.thinking):
            self.source.append(w)
        self.append(self.source)

        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=['navigation-sidebar'])
        self.list.connect('row-activated', lambda _l, row: self.session.jump(row.offset))
        self.append(Gtk.ScrolledWindow(child=self.list, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER))

        self.empty = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, vexpand=True, valign=Gtk.Align.CENTER)
        self.empty.append(Gtk.Image(icon_name='maestro-dj-symbolic', pixel_size=48, css_classes=['dim-label']))
        self.empty.append(label('Toque qualquer música e o DJ Maestro escolhe as próximas.', 'dim-label',
                                xalign=0.5, ellipsize=False, wrap=True, justify=Gtk.Justification.CENTER))
        self.append(self.empty)

        for signal in ('queue-changed', 'track-changed', 'dj-changed'):
            self.session.connect(signal, lambda *_: self.refresh())
        self.refresh()

    def refresh(self):
        s = self.session
        track = s.current
        self.empty.set_visible(track is None)
        for w in (self.now, self.source, self.list.get_parent()):
            w.set_visible(track is not None)
        self.save.set_visible(s.dj_active and bool(s.dj_history))
        if not track:
            return
        self.now_title.set_text(track['title'])
        self.now_artist.set_text(artist_names(track))
        self.now_cover.set_url(track.get('thumb'))
        self.thinking.set_visible(s.dj_thinking)
        if s.dj_active:
            self.source_icon.set_from_icon_name('maestro-dj-symbolic')
            self.source_text.set_text('O DJ está escolhendo…' if s.dj_thinking and not s.upcoming
                                      else 'DJ Maestro: escolhidas a partir do que você está ouvindo')
        else:
            self.source_icon.set_from_icon_name('maestro-library-symbolic')
            self.source_text.set_text(f'Tocando “{s.source}”' if s.source else 'Tocando sua seleção')

        clear(self.list)
        for offset, item in enumerate(s.upcoming[:50], start=1):
            self.list.append(self._row(item, offset))

    def _row(self, track, offset):
        box = Gtk.Box(spacing=10, css_classes=['queue-row'])
        box.append(Cover(self.window.thumbs, track.get('thumb'), 40, small=True))
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, hexpand=True)
        texts.append(label(track['title'], 'card-title'))
        texts.append(label(artist_names(track), 'dim-label', 'caption'))
        if track.get('reason'):
            texts.append(label(track['reason'], 'reason'))
        box.append(texts)
        box.append(icon_button('maestro-close-symbolic', 'Tirar da fila', lambda: self.session.remove_upcoming(offset)))
        row = Gtk.ListBoxRow(child=box, activatable=True)
        row.offset = offset
        return row

    def _save(self):
        default = f'DJ Maestro — {time.strftime("%d/%m %H:%M")}'
        self.window.ask_name('Salvar sessão do DJ', default, self.session.save_dj)


class MainWindow(Adw.ApplicationWindow):
    def __init__(self, app, session, thumbs):
        super().__init__(application=app, title=f"Maestro — {session.profile['name']}",
                         default_width=1240, default_height=800, width_request=600, height_request=500)
        self.session, self.thumbs = session, thumbs
        self.toasts = Adw.ToastOverlay()

        self.stack = Adw.ViewStack()
        self.home_nav = Adw.NavigationView()
        self.search_nav = Adw.NavigationView()
        self.library_nav = Adw.NavigationView()
        self.history_nav = Adw.NavigationView()
        self.stack.add_titled_with_icon(self.home_nav, 'home', 'Início', 'maestro-home-symbolic')
        self.stack.add_titled_with_icon(self.search_nav, 'search', 'Buscar', 'maestro-search-symbolic')
        self.stack.add_titled_with_icon(self.library_nav, 'library', 'Biblioteca', 'maestro-library-symbolic')
        self.stack.add_titled_with_icon(self.history_nav, 'history', 'Histórico', 'maestro-history-symbolic')
        self.stack.connect('notify::visible-child-name', lambda *_: self._on_tab())

        header = Adw.HeaderBar(title_widget=Adw.ViewSwitcher(stack=self.stack, policy=Adw.ViewSwitcherPolicy.WIDE),
                               css_classes=['compact'])
        header.pack_start(logo(16))
        # As páginas empilhadas (artista, playlist) não têm cabeçalho próprio: o "voltar" fica aqui.
        self.back_button = Gtk.Button(icon_name='go-previous-symbolic', tooltip_text='Voltar', visible=False)
        self.back_button.connect('clicked', lambda *_: self.stack.get_visible_child().pop())
        header.pack_start(self.back_button)
        for nav in (self.home_nav, self.search_nav, self.library_nav, self.history_nav):
            nav.connect('notify::visible-page', lambda *_: self._update_back())
        menu = Gio.Menu()
        menu.append('Trocar de perfil', 'win.switch-profile')
        menu.append('Atualizar conexão com o YouTube', 'win.update-ytdlp')
        menu.append('Sobre o Maestro', 'win.about')
        header.pack_end(Gtk.MenuButton(icon_name='maestro-menu-symbolic', menu_model=menu, tooltip_text='Menu'))
        for name, func in (('switch-profile', lambda: profiles.launch()), ('about', self._about),
                           ('update-ytdlp', self._update_ytdlp)):
            action = Gio.SimpleAction.new(name, None)
            action.connect('activate', lambda *_a, f=func: f())
            self.add_action(action)

        self.queue_panel = QueuePanel(self)
        self.split = Adw.OverlaySplitView(content=self.stack, sidebar=self.queue_panel,
                                          sidebar_position=Gtk.PackType.END, show_sidebar=False,
                                          min_sidebar_width=300, max_sidebar_width=380)
        self.bar = PlayerBar(self)
        self.bar.set_visible(False)
        self.bar.queue_button.bind_property('active', self.split, 'show-sidebar',
                                            GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE)
        view = Adw.ToolbarView(content=self.split, bottom_bar_style=Adw.ToolbarStyle.FLAT)
        view.add_top_bar(header)
        view.add_bottom_bar(self.bar)
        self.toasts.set_child(view)
        self.set_content(self.toasts)

        # A fila aparece sozinha quando a primeira música começa (dá para fechar depois).
        self._queue_shown = False
        session.connect('track-changed', self._first_track)
        session.connect('notice', lambda _s, text: self.toast(text))
        session.connect('dj-changed', lambda *_: self._update_hero())
        self._build_search()
        self.refresh_home()

    def _first_track(self, *_):
        if not self._queue_shown and self.session.current and self.get_width() > 1000:
            self._queue_shown = True
            self.bar.queue_button.set_active(True)

    def toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=3))

    def _about(self):
        Adw.AboutDialog(application_name='Maestro', application_icon=profiles.APP_ID, version='2.0.0',
                        developer_name='Garagem',
                        comments='Suas músicas, seu algoritmo e um DJ que aprende com você. '
                                 'Catálogo do YouTube Music.').present(self)

    def _update_ytdlp(self):
        """Atualiza o yt-dlp na pasta do usuário (tem prioridade sobre a versão do pacote).

        O YouTube muda com frequência e o yt-dlp acompanha; assim não é preciso reinstalar o app.
        """
        target = profiles.DATA_DIR / 'vendor'
        target.mkdir(parents=True, exist_ok=True)
        self.toast('Atualizando a conexão com o YouTube…')
        try:
            proc = Gio.Subprocess.new(
                [sys.executable, '-m', 'pip', 'install', '--quiet', '--upgrade', '--no-deps',
                 '--disable-pip-version-check', '--target', str(target), 'yt-dlp', 'yt-dlp-ejs'],
                Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error:
            self.toast('Não foi possível atualizar: instale o pacote python3-pip')
            return

        def done(proc, result):
            proc.wait_finish(result)
            ok = proc.get_successful()
            if ok:
                self.session.resolver.cache.clear()
            self.toast('Pronto! Conexão atualizada.' if ok else 'A atualização falhou. Verifique a internet.')

        proc.wait_async(None, done)

    def _update_back(self):
        nav = self.stack.get_visible_child()
        self.back_button.set_visible(nav is not None and nav.get_navigation_stack().get_n_items() > 1)

    def _on_tab(self):
        self._update_back()
        name = self.stack.get_visible_child_name()
        if name == 'library':
            self._build_library()
        elif name == 'history':
            self._build_history()

    # --- Início ------------------------------------------------------------

    def refresh_home(self):
        scroller, body = page_body()
        hour = time.localtime().tm_hour
        greeting = 'Bom dia' if 5 <= hour < 12 else 'Boa tarde' if hour < 18 else 'Boa noite'
        top = Gtk.Box(spacing=8)
        top.append(label(f"{greeting}, {self.session.profile['name']}", 'greeting', hexpand=True))
        refresh = Gtk.Button(css_classes=['pill', 'flat'], valign=Gtk.Align.CENTER, tooltip_text='Montar mixes novos',
                             child=Adw.ButtonContent(icon_name='maestro-radio-symbolic', label='Novos mixes'))
        refresh.connect('clicked', lambda *_: self.refresh_home())
        top.append(refresh)
        body.append(top)
        body.append(self._hero())
        mixes_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        mixes_box.append(loading('Montando seus mixes…'))
        body.append(mixes_box)
        self.home_nav.replace([Adw.NavigationPage(title='Início', child=scroller)])
        catalog.run_async(self.session.recommender.home, lambda mixes, err: self._render_mixes(mixes_box, mixes, err))

    def _hero(self):
        hero = Gtk.Box(spacing=22, css_classes=['hero'])
        hero.append(Gtk.Image(icon_name='maestro-dj-symbolic', pixel_size=64, valign=Gtk.Align.CENTER))
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, hexpand=True, valign=Gtk.Align.CENTER)
        texts.append(label('DJ Maestro', 'hero-title'))
        self.hero_text = label('', 'hero-text', ellipsize=False, wrap=True)
        texts.append(self.hero_text)
        hero.append(texts)
        self.hero_button = Gtk.Button(css_classes=['hero-button'], valign=Gtk.Align.CENTER,
                                      child=Adw.ButtonContent(icon_name='maestro-play-symbolic', label='Começar'))
        self.hero_button.connect('clicked', lambda *_: self.session.start_dj())
        hero.append(self.hero_button)
        self._update_hero()
        return hero

    def _update_hero(self):
        if not hasattr(self, 'hero_text'):
            return
        s = self.session
        if s.dj_active and s.current:
            self.hero_text.set_text(f'Tocando “{s.current["title"]}”. As próximas são escolhidas na hora, '
                                    'aprendendo com o que você pula e curte.')
            self.hero_button.set_visible(False)
        else:
            self.hero_text.set_text('Toque qualquer música e eu escolho as próximas pra você, aprendendo com o '
                                    'que você pula e curte. Ou deixe comigo desde a primeira.')
            self.hero_button.set_visible(True)

    def _render_mixes(self, box, mixes, error):
        clear(box)
        if error:
            box.append(label('Não foi possível montar os mixes agora. Tente “Novos mixes”.', 'dim-label'))
            return
        if not mixes:
            self._render_welcome(box)
            return
        for title, subtitle, tracks in mixes:
            head = Gtk.Box(spacing=12, margin_top=14)
            texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
            texts.append(label(title, 'section-title'))
            texts.append(label(subtitle, 'dim-label'))
            head.append(texts)
            head.append(play_buttons(lambda t=tracks, n=title: self.session.play_list(t, name=n),
                                     lambda t=tracks, n=title: self.session.play_list(t, shuffle=True, name=n)))
            box.append(head)
            row = Gtk.Box(spacing=6)
            for i, track in enumerate(tracks[:15]):
                row.append(self._card(track, lambda t=tracks, i=i, n=title: self.session.play_list(t, i, name=n)))
            box.append(Gtk.ScrolledWindow(child=row, vscrollbar_policy=Gtk.PolicyType.NEVER,
                                          propagate_natural_height=True))

    def _card(self, track, on_click):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, width_request=164)
        box.append(Cover(self.thumbs, track.get('thumb'), 164))
        box.append(label(track['title'], 'card-title', max_width_chars=17))
        box.append(label(artist_names(track), 'dim-label', 'caption', max_width_chars=17))
        button = Gtk.Button(child=box, css_classes=['flat', 'mix-card'],
                            tooltip_text=f"{track['title']} — {artist_names(track)}")
        button.connect('clicked', lambda *_: on_click())
        return button

    def _render_welcome(self, box):
        box.append(label('Comece por um artista', 'section-title', margin_top=14))
        box.append(label('Quanto mais você ouve, melhor o Maestro conhece o seu gosto.', 'dim-label'))
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=5, column_spacing=8,
                           row_spacing=8, homogeneous=True)
        box.append(flow)
        def done(artists, _error):
            for artist in artists or []:
                flow.append(self._artist_chip(artist))

        catalog.run_async(catalog.top_artists, done)

    def _artist_chip(self, artist):
        content = Gtk.Box(spacing=10)
        content.append(self.artist_avatar(artist, 40))
        content.append(label(artist['name'], 'card-title', max_width_chars=18))
        button = Gtk.Button(child=content, css_classes=['flat', 'chip'])
        button.connect('clicked', lambda *_: self.open_artist(artist))
        return button

    # --- Artista -----------------------------------------------------------

    def artist_avatar(self, artist, size):
        """Foto redonda do artista (iniciais enquanto a foto não chega)."""
        avatar = Adw.Avatar(size=size, text=artist['name'], show_initials=True)
        if artist.get('thumb'):
            self.thumbs.load(artist['thumb'], size * 2, avatar.set_custom_image)
        return avatar

    def open_artist(self, artist):
        nav = self.stack.get_visible_child()
        scroller, body = page_body()
        body.append(loading())
        nav.push(Adw.NavigationPage(title=artist['name'], child=scroller))

        def done(data, error):
            clear(body)
            if error or not data or not data['tracks']:
                body.append(Adw.StatusPage(icon_name='maestro-search-symbolic', title='Nada encontrado'))
                return
            tracks = data['tracks']
            name = data.get('name') or artist['name']
            self.session.store.save_tracks(tracks)
            head = Gtk.Box(spacing=24, margin_bottom=8)
            ring = Gtk.Box(css_classes=['avatar-ring'], valign=Gtk.Align.CENTER)
            ring.append(self.artist_avatar({**artist, 'thumb': data.get('thumb') or artist.get('thumb')}, 136))
            head.append(ring)
            texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, valign=Gtk.Align.CENTER)
            texts.append(label(name, 'greeting'))
            buttons = play_buttons(lambda: self.session.play_list(tracks, name=name),
                                   lambda: self.session.play_list(tracks, shuffle=True, name=name))
            dj = Gtk.Button(css_classes=['pill'], child=Adw.ButtonContent(
                icon_name='maestro-dj-symbolic', label='DJ a partir do artista'))
            dj.connect('clicked', lambda *_: self.session.play_track(tracks[0]))
            buttons.append(dj)
            texts.append(buttons)
            head.append(texts)
            body.append(head)
            body.append(label('Populares', 'section-title'))
            body.append(track_list(self, tracks, dj=True))

        catalog.run_async(catalog.artist_songs, done, artist['id'])

    # --- Buscar ------------------------------------------------------------

    def _build_search(self):
        self.search_entry = Gtk.SearchEntry(placeholder_text='Músicas ou artistas', search_delay=400, hexpand=True)
        scroller, self.search_body = page_body()
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        outer.append(Adw.Clamp(child=self.search_entry, maximum_size=720, margin_top=14, margin_start=20,
                               margin_end=20))
        outer.append(scroller)
        self.search_nav.add(Adw.NavigationPage(title='Buscar', tag='search', child=outer))
        self.search_entry.connect('search-changed', lambda *_: self._search())
        self._search_request = 0
        self._search_hint()

    def _search_hint(self):
        clear(self.search_body)
        self.search_body.append(Adw.StatusPage(
            icon_name='maestro-search-symbolic', title='O que vamos ouvir?',
            description='Tocar uma música da busca liga o DJ Maestro, que escolhe as próximas.'))

    def _search(self):
        self.search_nav.pop_to_tag('search')
        query = self.search_entry.get_text().strip()
        if not query:
            self._search_hint()
            return
        clear(self.search_body)
        self._search_request += 1
        request = self._search_request
        self.search_body.append(loading('Buscando…'))

        def done(result, error):
            if request != self._search_request:
                return
            clear(self.search_body)
            if error:
                self.search_body.append(label('Não foi possível buscar agora.', 'dim-label'))
                return
            if result['artists']:
                flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=4,
                                   column_spacing=8, row_spacing=8)
                for artist in result['artists']:
                    flow.append(self._artist_chip(artist))
                self.search_body.append(label('Artistas', 'section-title'))
                self.search_body.append(flow)
            if result['songs']:
                self.session.store.save_tracks(result['songs'])
                self.search_body.append(label('Músicas', 'section-title', margin_top=8))
                self.search_body.append(track_list(self, result['songs'], dj=True))
            if not result['artists'] and not result['songs']:
                self.search_body.append(label('Nada encontrado.', 'dim-label'))

        catalog.run_async(catalog.search, done, query)

    # --- Biblioteca e histórico -------------------------------------------

    def _build_library(self):
        store = self.session.store
        scroller, body = page_body()
        body.append(label('Biblioteca', 'greeting'))
        rows = Gtk.ListBox(css_classes=['boxed-list'], selection_mode=Gtk.SelectionMode.NONE)
        liked = Adw.ActionRow(title='Curtidas', subtitle=f'{len(store.liked())} músicas', activatable=True)
        liked.add_prefix(Gtk.Image(icon_name='maestro-heart-filled-symbolic', css_classes=['liked']))
        liked.connect('activated', lambda *_: self._open_list('Curtidas', store.liked))
        rows.append(liked)
        for playlist in store.playlists():
            row = Adw.ActionRow(title=playlist['name'], subtitle=f"{playlist['count']} músicas",
                                activatable=True, use_markup=False)
            icon = 'maestro-dj-symbolic' if playlist['name'].startswith('DJ Maestro') else 'maestro-queue-symbolic'
            row.add_prefix(Gtk.Image(icon_name=icon))
            row.connect('activated', lambda *_a, p=dict(playlist): self._open_list(
                p['name'], lambda: store.playlist_tracks(p['id']), p['id']))
            rows.append(row)
        new = Gtk.Button(halign=Gtk.Align.START, css_classes=['pill'],
                         child=Adw.ButtonContent(icon_name='maestro-add-symbolic', label='Nova lista'))
        new.connect('clicked', lambda *_: self.ask_name('Nova lista', '', lambda n: (store.create_playlist(n),
                                                                                      self._build_library())))
        body.append(rows)
        body.append(new)
        self.library_nav.replace([Adw.NavigationPage(title='Biblioteca', child=scroller)])

    def _open_list(self, title, fetch, playlist_id=None):
        store = self.session.store
        scroller, body = page_body()
        page = Adw.NavigationPage(title=title, child=scroller)

        def render():
            clear(body)
            tracks = fetch()
            head = Gtk.Box(spacing=12)
            head.append(label(title, 'greeting', hexpand=True))
            if playlist_id is not None:
                head.append(icon_button('maestro-edit-symbolic', 'Renomear', lambda: self.ask_name(
                    'Renomear lista', title, lambda n: (store.rename_playlist(playlist_id, n), self._build_library()))))
                head.append(icon_button('maestro-trash-symbolic', 'Apagar lista', lambda: (
                    store.delete_playlist(playlist_id), self._build_library())))
            body.append(head)
            if not tracks:
                body.append(label('Nenhuma música ainda. Use o menu ⋮ de uma faixa para adicionar.', 'dim-label'))
                return
            body.append(play_buttons(lambda: self.session.play_list(tracks, name=title),
                                     lambda: self.session.play_list(tracks, shuffle=True, name=title)))

            def remove(track):
                if playlist_id is None:
                    store.set_rating(track['video_id'], 0)
                else:
                    store.remove_from_playlist(playlist_id, track['video_id'])
                render()

            body.append(track_list(self, tracks, on_remove=remove, name=title))

        render()
        self.library_nav.push(page)

    def _build_history(self):
        scroller, body = page_body()
        tracks = self.session.store.history(100)
        body.append(label('Ouvidas recentemente', 'greeting'))
        if tracks:
            body.append(track_list(self, tracks, dj=True))
        else:
            body.append(label('Nada por aqui ainda.', 'dim-label'))
        self.history_nav.replace([Adw.NavigationPage(title='Histórico', child=scroller)])

    # --- diálogos ----------------------------------------------------------

    def add_to_playlist(self, track, playlist_id):
        store = self.session.store
        store.save_tracks([track])
        if playlist_id < 0:
            def create(name):
                new_id = store.create_playlist(name)
                store.add_to_playlist(new_id, track['video_id'])
                self.toast(f'Adicionada a “{name}”')
            self.ask_name('Nova lista', '', create)
            return
        store.add_to_playlist(playlist_id, track['video_id'])
        name = next((p['name'] for p in store.playlists() if p['id'] == playlist_id), 'lista')
        self.toast(f'Adicionada a “{name}”')

    def ask_name(self, heading, initial, on_done):
        entry = Gtk.Entry(text=initial, activates_default=True)
        dialog = Adw.AlertDialog(heading=heading, extra_child=entry, default_response='ok', close_response='cancel')
        dialog.add_response('cancel', 'Cancelar')
        dialog.add_response('ok', 'Salvar')
        dialog.set_response_appearance('ok', Adw.ResponseAppearance.SUGGESTED)
        dialog.connect('response', lambda _d, r: r == 'ok' and entry.get_text().strip()
                       and on_done(entry.get_text().strip()))
        dialog.present(self)
        entry.grab_focus()
