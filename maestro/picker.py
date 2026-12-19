"""Tela "Quem vai ouvir?": escolher, criar, renomear e apagar perfis."""

from gi.repository import Adw, Gio, GLib, Gtk

from . import profiles
from .widgets import install_theme, label, logo


class ProfilePicker(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title='Maestro', default_width=720, default_height=560)
        view = Adw.ToolbarView()
        view.add_top_bar(Adw.HeaderBar(show_title=False))

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=26, valign=Gtk.Align.CENTER,
                      margin_bottom=40, margin_start=24, margin_end=24)
        box.append(logo(46))
        box.append(label('Quem vai ouvir?', 'section-title', xalign=0.5))
        self.flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, halign=Gtk.Align.CENTER,
                                max_children_per_line=5, column_spacing=10, row_spacing=10, homogeneous=True)
        box.append(self.flow)
        view.set_content(Gtk.ScrolledWindow(child=box, hscrollbar_policy=Gtk.PolicyType.NEVER))
        self.set_content(view)
        self.refresh()

    def refresh(self):
        self.flow.remove_all()
        for profile in profiles.load():
            self.flow.append(self._tile(profile))
        self.flow.append(self._add_tile())

    def _tile(self, profile):
        ring = Gtk.Box(css_classes=['avatar-ring'], halign=Gtk.Align.CENTER)
        ring.append(Adw.Avatar(size=92, text=profile['name'], show_initials=True))
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        content.append(ring)
        content.append(label(profile['name'], 'card-title', xalign=0.5, max_width_chars=14))
        open_btn = Gtk.Button(child=content, css_classes=['flat', 'profile-tile'], tooltip_text=f"Abrir {profile['name']}")
        open_btn.connect('clicked', lambda *_: (profiles.launch(profile['id']), self.close()))

        menu = Gio.Menu()
        menu.append('Renomear', 'tile.rename')
        menu.append('Apagar', 'tile.delete')
        group = Gio.SimpleActionGroup()
        for name, func in (('rename', lambda: self.ask_name('Renomear perfil', profile['name'],
                                                            lambda n: (profiles.rename(profile['id'], n), self.refresh()))),
                           ('delete', lambda: self.confirm_delete(profile))):
            action = Gio.SimpleAction.new(name, None)
            action.connect('activate', lambda *_a, f=func: f())
            group.add_action(action)
        more = Gtk.MenuButton(icon_name='maestro-more-symbolic', menu_model=menu, css_classes=['flat', 'circular'],
                              halign=Gtk.Align.END, valign=Gtk.Align.START, tooltip_text='Gerenciar perfil')
        overlay = Gtk.Overlay(child=open_btn)
        overlay.add_overlay(more)
        overlay.insert_action_group('tile', group)
        return overlay

    def _add_tile(self):
        ring = Gtk.Box(halign=Gtk.Align.CENTER, width_request=100, height_request=100, css_classes=['cover', 'round'])
        ring.append(Gtk.Image(icon_name='maestro-add-symbolic', pixel_size=36, hexpand=True, halign=Gtk.Align.CENTER))
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        content.append(ring)
        content.append(label('Novo perfil', 'dim-label', xalign=0.5))
        button = Gtk.Button(child=content, css_classes=['flat', 'profile-tile'])
        button.connect('clicked', lambda *_: self.ask_name('Novo perfil', '', lambda n: (profiles.create(n),
                                                                                         self.refresh())))
        return button

    def ask_name(self, heading, initial, on_done):
        entry = Gtk.Entry(text=initial, placeholder_text='Ex.: Brendo, Filha', activates_default=True)
        dialog = Adw.AlertDialog(heading=heading, extra_child=entry, default_response='ok', close_response='cancel')
        dialog.add_response('cancel', 'Cancelar')
        dialog.add_response('ok', 'Salvar')
        dialog.set_response_appearance('ok', Adw.ResponseAppearance.SUGGESTED)
        dialog.connect('response', lambda _d, r: r == 'ok' and entry.get_text().strip()
                       and on_done(entry.get_text().strip()))
        dialog.present(self)
        entry.grab_focus()

    def confirm_delete(self, profile):
        dialog = Adw.AlertDialog(
            heading=f"Apagar o perfil “{profile['name']}”?",
            body='As listas, curtidas e o histórico deste perfil serão apagados deste computador.',
            close_response='cancel')
        dialog.add_response('cancel', 'Cancelar')
        dialog.add_response('delete', 'Apagar')
        dialog.set_response_appearance('delete', Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.connect('response', lambda _d, r: r == 'delete' and (profiles.delete(profile['id']), self.refresh()))
        dialog.present(self)


class PickerApp(Adw.Application):
    def __init__(self, icon_dir=None):
        super().__init__(application_id=profiles.APP_ID)
        self.icon_dir = icon_dir

    def do_activate(self):
        if not self.props.active_window:
            install_theme(self.icon_dir)
            ProfilePicker(self)
        self.props.active_window.present()


GLib.set_application_name('Maestro')
