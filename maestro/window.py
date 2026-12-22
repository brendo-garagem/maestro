"""Janela de um perfil: Início (DJ e mixes), Buscar, Biblioteca, Histórico, "A seguir" e o player."""

import sys
import time

from gi.repository import Adw, Gio, GLib, GObject, Gtk

from . import catalog, profiles, youtube_login
from .player import list_outputs
from .store import artist_names
from .cabine import DiscoveryFader, NavRail, Waveform, crate, crate_covers, eta, meta, upcoming_times
from .widgets import (Backdrop, Cover, clear, fmt_time, icon_button, label, loading, page_body, play_buttons,
                      track_list)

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
        self.elapsed = label('0:00', 'track-time', ellipsize=False, xalign=1)
        self.total = label('0:00', 'track-time', ellipsize=False)
        self.wave = Waveform()
        self.wave.connect('seek', lambda _w, v: s.player.seek(v))
        self.wave.connect('hover', lambda _w, v: self._preview_time(v))
        self.elapsed.set_size_request(40, -1)
        self.total.set_size_request(40, -1)
        progress = Gtk.Box(spacing=12, width_request=460)
        for w in (self.elapsed, self.wave, self.total):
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
        self.wave.set_track(track.get('video_id'), track.get('duration'))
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
            self.total.set_text(fmt_time(duration))
        self.wave.set_position(position, duration)
        if not self.elapsed.has_css_class('previewing'):
            self.elapsed.set_text(fmt_time(position))

    def _preview_time(self, seconds):
        """Passando o mouse na onda, o tempo da esquerda mostra (em laranja) onde o clique levaria."""
        if seconds < 0:
            self.elapsed.remove_css_class('previewing')
            self.elapsed.set_text(fmt_time(self.session.player.position()[0]))
        else:
            self.elapsed.add_css_class('previewing')
            self.elapsed.set_text(fmt_time(seconds))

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
    """Setlist: o que está no ar, o fader do DJ e as próximas com a hora em que entram."""

    def __init__(self, window):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=14, css_classes=['queue-panel'],
                         width_request=330)
        self.window, self.session = window, window.session
        head = Gtk.Box(spacing=8)
        head.append(label('SETLIST', 'section-title', hexpand=True))
        self.save = icon_button('maestro-save-symbolic', 'Salvar esta sessão do DJ como lista', self._save)
        head.append(self.save)
        self.append(head)

        self.now = Gtk.Box(spacing=12, css_classes=['now-card'])
        self.now_cover = Cover(window.thumbs, None, 56, small=True)
        self.now_title = label('', 'card-title')
        self.now_artist = label('', 'muted', 'caption')
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, hexpand=True)
        on_air = Gtk.Box(spacing=6)
        on_air.append(Gtk.Box(css_classes=['on-air-dot'], valign=Gtk.Align.CENTER))
        on_air.append(label('NO AR', 'kicker', 'on-air', ellipsize=False))
        texts.append(on_air)
        texts.append(self.now_title)
        texts.append(self.now_artist)
        self.now.append(self.now_cover)
        self.now.append(texts)
        self.append(self.now)

        # Mesa do DJ: o fader só aparece quando é o DJ quem escolhe.
        self.desk = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, css_classes=['desk'])
        self.desk.append(DiscoveryFader(self.session))
        self.append(self.desk)

        self.source = Gtk.Box(spacing=8)
        self.source_icon = Gtk.Image(icon_name='maestro-dj-symbolic', css_classes=['reason'])
        self.source_text = label('', 'kicker', hexpand=True, lines=2, ellipsize=False, wrap=True)
        self.thinking = Adw.Spinner(visible=False)
        for w in (self.source_icon, self.source_text, self.thinking):
            self.source.append(w)
        self.append(self.source)

        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=['setlist'])
        self.list.connect('row-activated', lambda _l, row: self.session.jump(row.offset))
        self.append(Gtk.ScrolledWindow(child=self.list, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER))

        self.empty = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, vexpand=True, valign=Gtk.Align.CENTER)
        self.empty.append(Gtk.Image(icon_name='maestro-dj-symbolic', pixel_size=48, css_classes=['dim-label']))
        self.empty.append(label('Toque qualquer música e o DJ Maestro monta o setlist a partir dela.', 'muted',
                                xalign=0.5, ellipsize=False, wrap=True, justify=Gtk.Justification.CENTER))
        self.append(self.empty)

        for signal in ('queue-changed', 'track-changed', 'dj-changed'):
            self.session.connect(signal, lambda *_: self.refresh())
        # Os horários "em 3:12" andam com a música.
        GLib.timeout_add_seconds(5, self._tick)
        self.refresh()

    def _tick(self):
        if self.get_mapped() and self.session.player.playing:
            for row, wait in zip(self._rows, upcoming_times(self.session)):
                row.eta.set_text(eta(wait))
        return True

    def refresh(self):
        s = self.session
        track = s.current
        self.empty.set_visible(track is None)
        for w in (self.now, self.source, self.list.get_parent()):
            w.set_visible(track is not None)
        # No Início o fader já está na mesa; aqui ele aparece nas outras telas.
        self.desk.set_visible(track is not None and s.dj_active
                              and self.window.stack.get_visible_child_name() != 'home')
        self.save.set_visible(s.dj_active and bool(s.dj_history))
        self._rows = []
        if not track:
            return
        self.now_title.set_text(track['title'])
        self.now_artist.set_text(artist_names(track))
        self.now_cover.set_url(track.get('thumb'))
        self.thinking.set_visible(s.dj_thinking)
        if s.dj_active:
            self.source_icon.set_from_icon_name('maestro-dj-symbolic')
            self.source_text.set_text('O DJ ESTÁ ESCOLHENDO…' if s.dj_thinking else 'ESCOLHIDAS PELO DJ')
        else:
            self.source_icon.set_from_icon_name('maestro-library-symbolic')
            self.source_text.set_text(f'TOCANDO “{s.source.upper()}”' if s.source else 'TOCANDO SUA SELEÇÃO')

        clear(self.list)
        times = upcoming_times(s)
        for offset, (item, wait) in enumerate(zip(s.upcoming[:50], times), start=1):
            row = self._row(item, offset, wait)
            self._rows.append(row)
            self.list.append(row)

    def _row(self, track, offset, wait):
        box = Gtk.Box(spacing=10, css_classes=['queue-row'])
        when = label(eta(wait), 'setlist-eta', ellipsize=False, xalign=0)
        box.append(when)
        box.append(Cover(self.window.thumbs, track.get('thumb'), 40, small=True))
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, hexpand=True)
        texts.append(label(track['title'], 'card-title'))
        texts.append(label(artist_names(track), 'muted', 'caption'))
        if track.get('reason'):
            texts.append(label(track['reason'], 'reason'))
        box.append(texts)
        remove = icon_button('maestro-close-symbolic', 'Tirar do setlist', lambda: self.session.remove_upcoming(offset))
        remove.add_css_class('row-remove')
        box.append(remove)
        row = Gtk.ListBoxRow(child=box, activatable=True)
        row.offset, row.eta = offset, when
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

        # Sem abas no topo: os canais ficam na barra lateral (NavRail) e o topo só leva voltar e menu.
        self.page_title = label('', 'header-title', ellipsize=True)
        header = Adw.HeaderBar(title_widget=self.page_title, css_classes=['compact', 'flat-header'])
        # As páginas empilhadas (artista, playlist) não têm cabeçalho próprio: o "voltar" fica aqui.
        self.back_button = Gtk.Button(icon_name='go-previous-symbolic', tooltip_text='Voltar', visible=False)
        self.back_button.connect('clicked', lambda *_: self.stack.get_visible_child().pop())
        header.pack_start(self.back_button)
        for nav in (self.home_nav, self.search_nav, self.library_nav, self.history_nav):
            nav.connect('notify::visible-page', lambda *_: self._update_back())
        menu = Gio.Menu()
        menu.append('Trocar de perfil', 'win.switch-profile')
        menu.append('Login do YouTube…', 'win.youtube-login')
        menu.append('Atualizar conexão com o YouTube', 'win.update-ytdlp')
        menu.append('Sobre o Maestro', 'win.about')
        header.pack_end(Gtk.MenuButton(icon_name='maestro-menu-symbolic', menu_model=menu, tooltip_text='Menu'))
        for name, func in (('switch-profile', lambda: profiles.launch()), ('about', self._about),
                           ('update-ytdlp', self._update_ytdlp),
                           ('youtube-login', lambda: youtube_login.choose(self, self.session))):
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
        inner = Adw.ToolbarView(content=self.split)
        inner.add_top_bar(header)
        body = Gtk.Box()
        body.append(NavRail(self.stack, session.profile['name'], lambda: profiles.launch()))
        inner.set_hexpand(True)
        body.append(inner)
        view = Adw.ToolbarView(content=body, bottom_bar_style=Adw.ToolbarStyle.FLAT)
        view.add_bottom_bar(self.bar)
        self.toasts.set_child(view)
        self.set_content(self.toasts)

        # A fila aparece sozinha quando a primeira música começa (dá para fechar depois).
        self._queue_shown = False
        session.connect('track-changed', self._first_track)
        session.connect('notice', lambda _s, text: self.toast(text))
        for signal in ('dj-changed', 'track-changed', 'queue-changed', 'rating-changed'):
            session.connect(signal, lambda *_: self._update_deck())
        session.player.connect('state-changed', lambda *_: self._update_deck())
        self._build_search()
        self.refresh_home()

    def _first_track(self, *_):
        if not self._queue_shown and self.session.current and self.get_width() > 1000:
            self._queue_shown = True
            self.bar.queue_button.set_active(True)

    def toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=3))

    def _about(self):
        Adw.AboutDialog(application_name='Maestro', application_icon=profiles.APP_ID, version='2.1.0',
                        developer_name='Brendo',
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
        deep = nav is not None and nav.get_navigation_stack().get_n_items() > 1
        self.back_button.set_visible(deep)
        # Em página empilhada (artista, mix, lista) o nome dela aparece pequeno no topo.
        page = nav.get_visible_page() if nav else None
        self.page_title.set_text(page.get_title().upper() if deep and page else '')

    def _on_tab(self):
        self._update_back()
        if hasattr(self, 'queue_panel'):
            self.queue_panel.refresh()
        name = self.stack.get_visible_child_name()
        if name == 'library':
            self._build_library()
        elif name == 'history':
            self._build_history()

    # --- Início ------------------------------------------------------------

    def refresh_home(self):
        scroller, body = page_body(spacing=22)
        hour = time.localtime().tm_hour
        greeting = 'Bom dia' if 5 <= hour < 12 else 'Boa tarde' if hour < 18 else 'Boa noite'
        top = Gtk.Box(spacing=8, valign=Gtk.Align.END)
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        titles.append(label(time.strftime('%d/%m').upper() + ' · CABINE', 'kicker'))
        titles.append(label(f"{greeting}, {self.session.profile['name']}".upper(), 'greeting'))
        top.append(titles)
        body.append(top)
        body.append(self._deck())
        mixes_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        mixes_box.append(loading('Montando seus mixes…'))
        body.append(mixes_box)
        self.home_nav.replace([Adw.NavigationPage(title='Início', child=scroller)])
        catalog.run_async(self.session.recommender.home, lambda mixes, err: self._render_mixes(mixes_box, mixes, err))

    # --- Mesa do DJ (topo do Início) ----------------------------------------

    def _deck(self):
        """A mesa: o que está no ar (ou o convite para o DJ começar), o fader e as próximas."""
        deck = Gtk.Box(spacing=28, css_classes=['deck'])
        self.deck_cover = Cover(self.thumbs, None, 176)
        self.deck_idle = Gtk.Box(css_classes=['deck-idle'], width_request=176, height_request=176,
                                 valign=Gtk.Align.CENTER)
        self.deck_idle.append(Gtk.Image(icon_name='maestro-dj-symbolic', pixel_size=64, hexpand=True,
                                        halign=Gtk.Align.CENTER))
        art = Gtk.Stack(transition_type=Gtk.StackTransitionType.SLIDE_UP, transition_duration=180,
                        valign=Gtk.Align.CENTER)
        art.add_named(self.deck_idle, 'idle')
        art.add_named(self.deck_cover, 'track')
        self.deck_art = art
        deck.append(art)

        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, hexpand=True, valign=Gtk.Align.CENTER)
        status = Gtk.Box(spacing=8)
        self.deck_dot = Gtk.Box(css_classes=['on-air-dot'], valign=Gtk.Align.CENTER)
        self.deck_kicker = label('', 'kicker', ellipsize=False)
        status.append(self.deck_dot)
        status.append(self.deck_kicker)
        info.append(status)
        self.deck_title = label('', 'deck-title', lines=2, ellipsize=True, wrap=True)
        self.deck_artist = label('', 'deck-artist')
        self.deck_reason = label('', 'reason', 'deck-reason', ellipsize=False, wrap=True)
        info.append(self.deck_title)
        info.append(self.deck_artist)
        info.append(self.deck_reason)
        actions = Gtk.Box(spacing=8, margin_top=10)
        self.deck_start = Gtk.Button(css_classes=['suggested-action', 'deck-start'],
                                     child=Adw.ButtonContent(icon_name='maestro-play-symbolic', label='Começar o DJ'))
        self.deck_start.connect('clicked', lambda *_: self.session.start_dj())
        self.deck_toggle = Gtk.Button(icon_name='maestro-pause-symbolic', css_classes=['play-main'],
                                      tooltip_text='Tocar/Pausar')
        self.deck_toggle.connect('clicked', lambda *_: self.session.toggle())
        self.deck_skip = Gtk.Button(css_classes=['ghost'], tooltip_text='Pular (o DJ aprende com isso)',
                                    child=Adw.ButtonContent(icon_name='maestro-next-symbolic', label='Pular'))
        self.deck_skip.connect('clicked', lambda *_: self.session.next())
        self.deck_like = Gtk.Button(css_classes=['ghost'], tooltip_text='Curti',
                                    child=Adw.ButtonContent(icon_name='maestro-heart-symbolic', label='Curti'))
        self.deck_like.connect('clicked', lambda *_: self.session.rate(1))
        for w in (self.deck_start, self.deck_toggle, self.deck_skip, self.deck_like):
            actions.append(w)
        info.append(actions)
        deck.append(info)

        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16, width_request=280,
                       valign=Gtk.Align.CENTER, css_classes=['deck-side'])
        side.append(DiscoveryFader(self.session))
        self.deck_next_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.deck_next_box.append(label('PRÓXIMAS', 'kicker'))
        self.deck_next = Gtk.Box(spacing=6)
        self.deck_next_box.append(self.deck_next)
        side.append(self.deck_next_box)
        deck.append(side)
        self._update_deck()
        return deck

    def _update_deck(self):
        if not hasattr(self, 'deck_title'):
            return
        s = self.session
        track = s.current
        playing = track is not None
        self.deck_art.set_visible_child_name('track' if playing else 'idle')
        for w in (self.deck_toggle, self.deck_skip, self.deck_like, self.deck_artist):
            w.set_visible(playing)
        self.deck_start.set_visible(not playing or not s.dj_active)
        self.deck_dot.set_visible(playing)
        if not playing:
            self.deck_kicker.set_text('DJ MAESTRO · PRONTO')
            self.deck_kicker.remove_css_class('on-air')
            self.deck_title.set_text('O DJ ESCOLHE, VOCÊ AJUSTA')
            self.deck_reason.set_text('Toque qualquer música ou deixe o DJ começar. Pule, curta e mexa no '
                                      'fader: as próximas mudam na hora.')
            self.deck_reason.remove_css_class('reason')
            self.deck_reason.add_css_class('muted')
            self.deck_next_box.set_visible(False)
            return
        self.deck_cover.set_url(track.get('thumb'))
        self.deck_kicker.set_text('NO AR · DJ MAESTRO' if s.dj_active else
                                  f'NO AR · {(s.source or "SUA SELEÇÃO").upper()}')
        self.deck_kicker.add_css_class('on-air')
        self.deck_title.set_text(track['title'].upper())
        self.deck_artist.set_text(artist_names(track))
        reason = track.get('reason') or ('Você escolheu esta' if not track.get('dj') else '')
        self.deck_reason.set_text(reason)
        self.deck_reason.set_visible(bool(reason))
        self.deck_reason.add_css_class('reason')
        self.deck_reason.remove_css_class('muted')
        self.deck_start.get_child().set_label('Ligar o DJ daqui')
        self.deck_toggle.set_icon_name('maestro-pause-symbolic' if s.player.playing else 'maestro-play-symbolic')
        liked = s.store.rating(track['video_id']) > 0
        self.deck_like.get_child().set_icon_name('maestro-heart-filled-symbolic' if liked else 'maestro-heart-symbolic')
        (self.deck_like.add_css_class if liked else self.deck_like.remove_css_class)('liked')
        clear(self.deck_next)
        upcoming = s.upcoming[:5]
        self.deck_next_box.set_visible(bool(upcoming))
        for offset, item in enumerate(upcoming, start=1):
            button = Gtk.Button(css_classes=['flat', 'deck-next'], child=Cover(self.thumbs, item.get('thumb'), 44, small=True),
                                tooltip_text=f"{item['title']} — {artist_names(item)}")
            button.connect('clicked', lambda *_, o=offset: s.jump(o))
            self.deck_next.append(button)

    # Compatibilidade: chamado quando o DJ muda de estado.
    _update_hero = _update_deck

    # --- Mixes ---------------------------------------------------------------

    def _render_mixes(self, box, mixes, error):
        clear(box)
        if error:
            box.append(label('Não foi possível montar os mixes agora. Tente de novo mais tarde.', 'muted'))
            return
        if not mixes:
            self._render_welcome(box)
            return
        head = Gtk.Box(spacing=12, margin_top=6)
        head.append(label('MIXES PARA AGORA', 'section-title', hexpand=True))
        refresh = Gtk.Button(css_classes=['ghost'], valign=Gtk.Align.CENTER, tooltip_text='Montar mixes novos',
                             child=Adw.ButtonContent(icon_name='maestro-radio-symbolic', label='Novos mixes'))
        refresh.connect('clicked', lambda *_: self.refresh_home())
        head.append(refresh)
        box.append(head)
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, column_spacing=18, row_spacing=18,
                           min_children_per_line=2, max_children_per_line=5, homogeneous=True)
        for title, subtitle, tracks in mixes:
            flow.append(crate(self.thumbs, title, subtitle, tracks,
                              lambda t=tracks, n=title, d=subtitle: self.open_mix(n, d, t),
                              lambda t=tracks, n=title: self.session.play_list(t, name=n)))
        box.append(flow)

    def open_mix(self, title, subtitle, tracks):
        scroller, body = page_body(spacing=18)
        head = Gtk.Box(spacing=28)
        head.append(crate_covers(self.thumbs, tracks, size=190, still=True))
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, valign=Gtk.Align.END, hexpand=True)
        texts.append(label('MIX', 'kicker', 'on-air'))
        texts.append(label(title.upper(), 'page-title', lines=2, wrap=True))
        texts.append(label(subtitle, 'muted'))
        texts.append(label(meta(tracks), 'kicker', margin_bottom=8))
        texts.append(play_buttons(lambda: self.session.play_list(tracks, name=title),
                                  lambda: self.session.play_list(tracks, shuffle=True, name=title)))
        head.append(texts)
        body.append(head)
        body.append(track_list(self, tracks, name=title))
        self.home_nav.push(Adw.NavigationPage(title=title, child=scroller))

    def _render_welcome(self, box):
        box.append(label('COMECE POR UM ARTISTA', 'section-title', margin_top=6))
        box.append(label('Quanto mais você ouve, melhor o Maestro conhece o seu gosto.', 'muted'))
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
            texts.append(label(name.upper(), 'page-title'))
            buttons = play_buttons(lambda: self.session.play_list(tracks, name=name),
                                   lambda: self.session.play_list(tracks, shuffle=True, name=name))
            dj = Gtk.Button(css_classes=['ghost'], child=Adw.ButtonContent(
                icon_name='maestro-dj-symbolic', label='DJ a partir do artista'))
            dj.connect('clicked', lambda *_: self.session.play_track(tracks[0]))
            buttons.append(dj)
            texts.append(buttons)
            head.append(texts)
            body.append(head)
            body.append(label('POPULARES', 'section-title'))
            body.append(track_list(self, tracks, dj=True))

        catalog.run_async(catalog.artist_songs, done, artist['id'])

    # --- Buscar ------------------------------------------------------------

    def _build_search(self):
        self.search_entry = Gtk.SearchEntry(placeholder_text='Uma música, um artista, um clima…', search_delay=400,
                                            hexpand=True, css_classes=['search-big'])
        scroller, self.search_body = page_body()
        top = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_start=20, margin_end=20)
        top.append(label('O QUE VAMOS OUVIR?', 'greeting'))
        top.append(self.search_entry)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        outer.append(Adw.Clamp(child=top, maximum_size=1180, tightening_threshold=1000))
        outer.append(scroller)
        self.search_nav.add(Adw.NavigationPage(title='Buscar', tag='search', child=outer))
        self.search_entry.connect('search-changed', lambda *_: self._search())
        self._search_request = 0
        self._search_hint()

    def _search_hint(self):
        clear(self.search_body)
        tip = Gtk.Box(spacing=10, css_classes=['tip'])
        tip.append(Gtk.Image(icon_name='maestro-dj-symbolic', css_classes=['reason']))
        tip.append(label('Tocar uma música da busca liga o DJ Maestro: ele monta o setlist a partir dela.',
                         'muted', ellipsize=False, wrap=True, hexpand=True))
        self.search_body.append(tip)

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
                self.search_body.append(label('ARTISTAS', 'section-title'))
                self.search_body.append(flow)
            if result['songs']:
                self.session.store.save_tracks(result['songs'])
                self.search_body.append(label('MÚSICAS', 'section-title', margin_top=8))
                self.search_body.append(track_list(self, result['songs'], dj=True))
            if not result['artists'] and not result['songs']:
                self.search_body.append(label('Nada encontrado.', 'dim-label'))

        catalog.run_async(catalog.search, done, query)

    # --- Biblioteca e histórico -------------------------------------------

    def _build_library(self):
        store = self.session.store
        scroller, body = page_body()
        body.append(label('BIBLIOTECA', 'page-title'))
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
        new = Gtk.Button(halign=Gtk.Align.START, css_classes=['ghost'],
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
            head.append(label(title.upper(), 'page-title', hexpand=True))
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
        body.append(label('OUVIDAS RECENTEMENTE', 'page-title'))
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
