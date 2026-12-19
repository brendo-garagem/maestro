"""Perfis: lista em ~/.config/maestro, dados de cada um em ~/.local/share/maestro/profiles/<id>."""

import json
import os
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

from gi.repository import GLib

APP_ID = 'br.dev.garagem.Maestro'
SLUG = 'maestro'
CONFIG_DIR = Path(GLib.get_user_config_dir()) / SLUG
DATA_DIR = Path(GLib.get_user_data_dir()) / SLUG
CACHE_DIR = Path(GLib.get_user_cache_dir()) / SLUG
PROFILES_FILE = CONFIG_DIR / 'profiles.json'
LAUNCHERS_DIR = Path(GLib.get_user_data_dir()) / 'applications'
PACKAGE_DIR = Path(__file__).resolve().parent

# Instalado pelo .deb existe o comando no PATH; rodando do código-fonte, chama o python direto.
if str(PACKAGE_DIR).startswith('/usr/'):
    LAUNCH_CMD = [SLUG]
else:
    LAUNCH_CMD = [sys.executable, '-m', 'maestro']


def load():
    try:
        return json.loads(PROFILES_FILE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def _save(profiles):
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    tmp = PROFILES_FILE.with_suffix('.tmp')
    tmp.write_text(json.dumps(profiles, ensure_ascii=False, indent=2))
    tmp.replace(PROFILES_FILE)


def get(profile_id):
    return next((p for p in load() if p['id'] == profile_id), None)


def app_id(profile_id):
    return f'{APP_ID}.p{profile_id}'


def db_path(profile_id):
    return DATA_DIR / 'profiles' / profile_id / 'maestro.db'


def create(name):
    profile = {'id': secrets.token_hex(4), 'name': name}
    _save([*load(), profile])
    _write_launcher(profile)
    return profile


def rename(profile_id, name):
    profiles = load()
    for p in profiles:
        if p['id'] == profile_id:
            p['name'] = name
            _write_launcher(p)
    _save(profiles)


def delete(profile_id):
    _save([p for p in load() if p['id'] != profile_id])
    (LAUNCHERS_DIR / f'{app_id(profile_id)}.desktop').unlink(missing_ok=True)
    shutil.rmtree(DATA_DIR / 'profiles' / profile_id, ignore_errors=True)


def launch(profile_id=None):
    args = [*LAUNCH_CMD, *(['--profile', profile_id] if profile_id else [])]
    env = dict(os.environ)
    # Poucas "arenas" de memória por thread: buscas em paralelo não deixam memória presa.
    env.setdefault('MALLOC_ARENA_MAX', '2')
    if LAUNCH_CMD[0] == sys.executable:
        env['PYTHONPATH'] = os.pathsep.join(filter(None, [str(PACKAGE_DIR.parent), env.get('PYTHONPATH')]))
    subprocess.Popen(args, env=env, start_new_session=True)


def _write_launcher(profile):
    """Atalho no menu de aplicativos para abrir o perfil direto ("Maestro — Nome")."""
    LAUNCHERS_DIR.mkdir(parents=True, exist_ok=True)
    exec_line = ' '.join(GLib.shell_quote(a) for a in [*LAUNCH_CMD, '--profile', profile['id']])
    (LAUNCHERS_DIR / f"{app_id(profile['id'])}.desktop").write_text(
        '[Desktop Entry]\n'
        'Type=Application\n'
        f"Name=Maestro — {profile['name']}\n"
        f"Comment=Músicas de {profile['name']}\n"
        f'Exec={exec_line}\n'
        f'Icon={APP_ID}\n'
        'Categories=AudioVideo;Audio;Player;\n'
        'StartupNotify=true\n'
    )
