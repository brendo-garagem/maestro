"""Escolher o navegador cujo login do YouTube o Maestro usa para pedir o áudio.

Quando o YouTube bloqueia a conexão com a verificação anti-robô ("Sign in to confirm you're
not a bot"), o yt-dlp passa se os pedidos levarem os cookies de uma conta conectada. O Maestro
não copia nem guarda esses cookies: guarda só qual navegador e perfil usar, e o processo
auxiliar (resolver_worker.py) lê os cookies direto do navegador a cada vez.
"""

import configparser
import json
from pathlib import Path

from gi.repository import Adw, Gtk

from .widgets import label

HOME = Path.home()
CHROMIUM_LIKE = (
    ('chrome', 'Chrome', [HOME / '.config/google-chrome']),
    ('chromium', 'Chromium', [HOME / '.config/chromium', HOME / 'snap/chromium/common/chromium']),
    ('brave', 'Brave', [HOME / '.config/BraveSoftware/Brave-Browser']),
    ('edge', 'Edge', [HOME / '.config/microsoft-edge']),
    ('vivaldi', 'Vivaldi', [HOME / '.config/vivaldi']),
)
FIREFOX_DIRS = [HOME / '.mozilla/firefox', HOME / 'snap/firefox/common/.mozilla/firefox']


def browser_profiles():
    """[(spec, título, detalhe)] dos perfis de navegador encontrados neste computador."""
    found = []
    for key, title, dirs in CHROMIUM_LIKE:
        for base in dirs:
            state = base / 'Local State'
            if not state.is_file():
                continue
            try:
                cache = json.loads(state.read_text())['profile']['info_cache']
            except (OSError, ValueError, KeyError):
                continue
            for folder, info in sorted(cache.items()):
                if (base / folder / 'Cookies').exists() or (base / folder / 'Network' / 'Cookies').exists():
                    found.append((f'{key}:{base / folder}', f'{title} · {info.get("name") or folder}',
                                  info.get('user_name') or 'Sem conta do Google conectada'))
            break
    for base in FIREFOX_DIRS:
        ini = base / 'profiles.ini'
        if not ini.is_file():
            continue
        parser = configparser.ConfigParser()
        parser.read(ini)
        for section in parser.sections():
            path = parser.get(section, 'Path', fallback=None)
            if not path:
                continue
            full = (base / path) if parser.getboolean(section, 'IsRelative', fallback=True) else Path(path)
            if (full / 'cookies.sqlite').exists():
                found.append((f'firefox:{full}', f'Firefox · {parser.get(section, "Name", fallback=path)}', str(full.name)))
        break
    return found


def describe(spec):
    for value, title, detail in browser_profiles():
        if value == spec:
            return title
    return spec


def choose(window, session):
    """Diálogo: lista os perfis e salva a escolha na sessão (por perfil do Maestro)."""
    current = session.store.get('youtube_login')
    options = [(None, 'Não usar', 'Pede o áudio sem login (padrão)'), *browser_profiles()]

    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    box.append(label('Use um perfil em que você esteja conectado ao YouTube com uma conta pessoal. '
                     'O Maestro guarda só qual perfil usar; os cookies são lidos do navegador na hora.',
                     'muted', ellipsize=False, wrap=True))
    rows = Gtk.ListBox(css_classes=['boxed-list'], selection_mode=Gtk.SelectionMode.NONE)
    group = None
    checks = []
    for spec, title, detail in options:
        check = Gtk.CheckButton(group=group, active=(spec == current), valign=Gtk.Align.CENTER)
        group = group or check
        row = Adw.ActionRow(title=title, subtitle=detail, activatable_widget=check, use_markup=False)
        row.add_prefix(check)
        rows.append(row)
        checks.append((check, spec))
    scroller = Gtk.ScrolledWindow(child=rows, propagate_natural_height=True, max_content_height=360,
                                  hscrollbar_policy=Gtk.PolicyType.NEVER)
    box.append(scroller)

    dialog = Adw.AlertDialog(heading='Login do YouTube', extra_child=box)
    dialog.add_response('cancel', 'Cancelar')
    dialog.add_response('save', 'Usar este')
    dialog.set_response_appearance('save', Adw.ResponseAppearance.SUGGESTED)
    dialog.set_default_response('save')

    def done(_dialog, response):
        if response != 'save':
            return
        spec = next((s for c, s in checks if c.get_active()), None)
        session.set_youtube_login(spec)
        window.toast(f'Usando o login do YouTube de {describe(spec)}' if spec else 'Sem login do YouTube')

    dialog.connect('response', done)
    dialog.present(window)
