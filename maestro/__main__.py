"""Maestro: sem argumentos abre a tela de perfis; `--profile ID` abre o player do perfil."""

import os
import sys
from pathlib import Path

# A interface é simples: o renderizador cairo do GTK economiza ~40 MB em relação ao OpenGL.
os.environ.setdefault('GSK_RENDERER', 'cairo')

PACKAGE_DIR = Path(__file__).resolve().parent
# Ícones próprios: no código-fonte ficam em data/icons; instalado, no tema do sistema.
ICON_DIR = PACKAGE_DIR.parent / 'data' / 'icons'
# Bibliotecas empacotadas junto (ytmusicapi, yt-dlp). A pasta do usuário vem primeiro para
# permitir atualizar o yt-dlp sem reinstalar o app quando o YouTube mudar algo.
MODULE_PATHS = [
    Path(os.environ.get('XDG_DATA_HOME', Path.home() / '.local/share')) / 'maestro' / 'vendor',
    PACKAGE_DIR.parent / 'vendor',
    *[Path(p) for p in os.environ.get('MAESTRO_VENDOR', '').split(os.pathsep) if p],
]
for path in reversed(MODULE_PATHS):
    if path.is_dir():
        sys.path.insert(0, str(path))

import gi  # noqa: E402

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, Gio, GLib  # noqa: E402

from . import profiles  # noqa: E402


class ProfileApp(Adw.Application):
    def __init__(self, profile):
        # Um app id por perfil: abrir o mesmo perfil de novo só traz a janela para a frente.
        super().__init__(application_id=profiles.app_id(profile['id']))
        self.profile = profile
        self.window = None

    def do_activate(self):
        if self.window:
            self.window.present()
            return
        from .mpris import Mpris
        from .session import Session
        from .thumbs import Thumbs
        from .widgets import install_theme
        from .window import MainWindow

        install_theme(ICON_DIR)
        self.session = Session(self.profile, profiles.db_path(self.profile['id']),
                               [p for p in MODULE_PATHS if p.is_dir()])
        thumbs = Thumbs(profiles.CACHE_DIR / 'thumbs')
        self.window = MainWindow(self, self.session, thumbs)
        self.window.connect('close-request', self._on_close)
        self.window.bar.pip_button.connect('toggled', lambda b: self.set_pip(b.get_active()))

        pid = self.profile['id']
        self.bus_name = f'org.mpris.MediaPlayer2.maestro.p{pid}'
        self.companion_bus = f'br.dev.garagem.Maestro.Companion.p{pid}'
        self.mpris = Mpris(self.session, self.bus_name, profiles.app_id(pid), self.show_window,
                           self.quit_all, self._on_pip_changed)
        self.companion = None
        self._start_companion()
        self.window.present()

    # --- gaveta e player flutuante (processo auxiliar) ---------------------

    def _start_companion(self):
        args = [sys.executable, '-I', str(PACKAGE_DIR / 'companion.py'),
                '--bus', self.bus_name, '--companion-bus', self.companion_bus,
                '--title', f"Maestro — {self.profile['name']}",
                '--state-file', str(profiles.CONFIG_DIR / f"pip-{self.profile['id']}.json")]
        if ICON_DIR.is_dir():
            args += ['--icon-dir', str(ICON_DIR)]
        if self.session.store.get('pip', False):
            args.append('--pip')
        launcher = Gio.SubprocessLauncher.new(Gio.SubprocessFlags.NONE)
        # X11 (XWayland) é o que permite a janela flutuante ficar sempre por cima no GNOME.
        launcher.setenv('GDK_BACKEND', 'x11', True)
        try:
            self.companion = launcher.spawnv(args)
        except GLib.Error as err:
            print(f'[maestro] gaveta/player flutuante indisponível: {err.message}', file=sys.stderr)
            return
        self.companion.wait_async(None, lambda *_: setattr(self, 'companion', None))
        self._restoring = True  # ao abrir o app, restaurar o estado não minimiza a janela
        self.window.bar.pip_button.set_active(self.session.store.get('pip', False))
        self._restoring = False

    def set_pip(self, visible):
        was = self.session.store.get('pip', False)
        self.session.store.put('pip', visible)
        if visible and not was and not getattr(self, '_restoring', False):
            # Com o player flutuante ligado, a janela principal sai da frente.
            self.window.minimize()
        if not self.companion:
            self._start_companion()
            return
        Gio.bus_get_sync(Gio.BusType.SESSION).call(
            self.companion_bus, '/org/mpris/MediaPlayer2', 'br.dev.garagem.MaestroCompanion', 'SetPip',
            GLib.Variant('(b)', (visible,)), None, Gio.DBusCallFlags.NONE, 2000, None, None)

    def _on_pip_changed(self, visible):
        # Fechado/aberto pelo próprio player flutuante ou pelo menu da gaveta.
        # Atualizar o botão reenvia o mesmo estado ao auxiliar (inofensivo) e, se ligou,
        # minimiza a janela como quando o botão é usado aqui.
        self.window.bar.pip_button.set_active(visible)

    def show_window(self):
        self.window.set_visible(True)
        self.window.present()

    def _on_close(self, _window):
        # Com a gaveta funcionando, fechar a janela só a esconde: a música continua.
        if self.companion:
            self.window.set_visible(False)
            return True
        self.quit_all()
        return False

    def quit_all(self):
        self.session.player.stop()
        if self.companion:
            self.companion.send_signal(15)
        self.quit()


def main():
    args = sys.argv[1:]
    if args[:1] == ['--profile'] and len(args) > 1:
        profile = profiles.get(args[1])
        if profile is None:
            print(f'Perfil não encontrado: {args[1]}', file=sys.stderr)
            return 1
        GLib.set_prgname(profiles.app_id(profile['id']))
        return ProfileApp(profile).run([sys.argv[0]])
    from .picker import PickerApp
    return PickerApp(ICON_DIR).run([sys.argv[0]])


if __name__ == '__main__':
    sys.exit(main())
