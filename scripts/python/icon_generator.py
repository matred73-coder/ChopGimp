#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
#   PhotoGIMP Pro — Icon Generator
#   Generate multi-size icon sets (favicon, iOS, Android, custom) from current image
#
#   License: GPL v3+

import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp
gi.require_version('GimpUi', '3.0')
from gi.repository import GimpUi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk
from gi.repository import GLib
from gi.repository import Gio
import sys
import os

def N_(message): return message
def _(message): return GLib.dgettext(None, message)


ICON_PRESETS = {
    "Favicon": {
        "sizes": [16, 32, 48, 64, 96, 128, 192, 256, 512],
        "prefix": "favicon",
    },
    "iOS": {
        "sizes": [20, 29, 40, 58, 60, 76, 80, 87, 120, 152, 167, 180, 1024],
        "prefix": "ios-icon",
    },
    "Android": {
        "sizes": [36, 48, 72, 96, 144, 192, 512],
        "prefix": "android-icon",
    },
}

ANDROID_DENSITY = {
    36: "ldpi",
    48: "mdpi",
    72: "hdpi",
    96: "xhdpi",
    144: "xxhdpi",
    192: "xxxhdpi",
    512: "playstore",
}


def free_path(path):
    """Chemin libre : « nom (2).ext » si le fichier existe (jamais écrasé)."""
    base, ext = os.path.splitext(path)
    i = 2
    while os.path.lexists(path):
        path = "%s (%d)%s" % (base, i, ext)
        i += 1
    return path


def collect_tasks(out_dir, presets, custom_sizes="", custom_prefix="icon"):
    """→ (liste de (taille, chemin), tailles personnalisées refusées)."""
    tasks, rejected = [], []
    for preset_name in presets:
        prefix = ICON_PRESETS[preset_name]["prefix"]
        sub_dir = os.path.join(out_dir, preset_name.lower())
        for size in ICON_PRESETS[preset_name]["sizes"]:
            if preset_name == "Android" and size in ANDROID_DENSITY:
                fname = f"{prefix}-{ANDROID_DENSITY[size]}-{size}x{size}.png"
            else:
                fname = f"{prefix}-{size}x{size}.png"
            tasks.append((size, os.path.join(sub_dir, fname)))

    prefix = custom_prefix.strip().replace("/", "_").replace("\\", "_") or "icon"
    seen = set()
    for part in custom_sizes.split(","):
        part = part.strip()
        if not part:
            continue
        if not part.isdecimal() or not 1 <= int(part) <= 4096:
            rejected.append(part)
        elif int(part) not in seen:
            size = int(part)
            seen.add(size)
            tasks.append((size, os.path.join(out_dir, "custom", f"{prefix}-{size}x{size}.png")))
    return tasks, rejected


def export_icon_size(image, size, filepath):
    """Exporte l'image réduite à size x size en PNG (transparence gardée).

    → le chemin écrit ; lève une exception en cas d'échec."""
    filepath = free_path(filepath)
    dup = image.duplicate()
    Gimp.context_push()
    try:
        if dup.get_base_type() == Gimp.ImageBaseType.INDEXED:
            dup.convert_rgb()   # une image indexée serait réduite sans lissage
        if dup.merge_visible_layers(Gimp.MergeType.CLIP_TO_IMAGE) is None:
            raise RuntimeError("aucun calque visible")
        Gimp.context_set_interpolation(Gimp.InterpolationType.CUBIC)
        if not dup.scale(size, size):
            raise RuntimeError("redimensionnement impossible")
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        if not Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, dup,
                              Gio.File.new_for_path(filepath), None) \
           or not os.path.isfile(filepath):
            raise RuntimeError("export PNG impossible")
    finally:
        Gimp.context_pop()
        dup.delete()
    return filepath


def generate_icons(image, tasks, progress=None):
    """→ (chemins écrits, « fichier : erreur » des échecs)."""
    written, failed = [], []
    for i, (size, filepath) in enumerate(tasks):
        if progress:
            progress(i, len(tasks), size)
        try:
            written.append(export_icon_size(image, size, filepath))
        except Exception as e:
            failed.append(f"{os.path.basename(filepath)} : {getattr(e, 'message', None) or e}")
    return written, failed


def run_icon_generator(procedure, run_mode, image, drawables, config, data):
    """Main plugin: dialog to select presets and sizes, then generate icons."""
    if run_mode == Gimp.RunMode.INTERACTIVE:
        GimpUi.init("python-fu-icon-generator")

        dialog = Gtk.Dialog(title="Generate Icons", flags=0)
        dialog.set_default_size(500, 480)
        dialog.add_button("_Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("_Generate", Gtk.ResponseType.OK)

        content = dialog.get_content_area()
        content.set_spacing(8)
        content.set_border_width(12)

        # Output folder
        hbox_dir = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        hbox_dir.pack_start(Gtk.Label(label="Output folder:"), False, False, 0)
        folder_chooser = Gtk.FileChooserButton(
            title="Select Output Folder",
            action=Gtk.FileChooserAction.SELECT_FOLDER)
        folder_chooser.set_current_folder(os.path.expanduser("~/Pictures/icons"))
        hbox_dir.pack_start(folder_chooser, True, True, 0)
        content.pack_start(hbox_dir, False, False, 0)

        # Preset checkboxes
        frame_presets = Gtk.Frame(label="Icon Presets")
        vbox_presets = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        vbox_presets.set_border_width(8)

        chk_presets = {}
        for preset_name, preset_data in ICON_PRESETS.items():
            sizes_str = ", ".join(str(s) for s in preset_data["sizes"])
            chk = Gtk.CheckButton(label=f"{preset_name}  ({sizes_str})")
            chk.set_active(preset_name == "Favicon")
            chk_presets[preset_name] = chk
            vbox_presets.pack_start(chk, False, False, 0)

        frame_presets.add(vbox_presets)
        content.pack_start(frame_presets, False, False, 0)

        # Custom sizes
        frame_custom = Gtk.Frame(label="Custom Sizes")
        vbox_custom = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        vbox_custom.set_border_width(8)

        chk_custom = Gtk.CheckButton(label="Enable custom sizes")
        chk_custom.set_active(False)
        vbox_custom.pack_start(chk_custom, False, False, 0)

        hbox_custom = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        hbox_custom.pack_start(
            Gtk.Label(label="Sizes (comma-separated):"), False, False, 0)
        custom_entry = Gtk.Entry()
        custom_entry.set_text("24, 48, 64, 128, 256")
        custom_entry.set_sensitive(False)
        hbox_custom.pack_start(custom_entry, True, True, 0)
        vbox_custom.pack_start(hbox_custom, False, False, 0)

        hbox_prefix = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        hbox_prefix.pack_start(Gtk.Label(label="Prefix:"), False, False, 0)
        prefix_entry = Gtk.Entry()
        prefix_entry.set_text("icon")
        prefix_entry.set_sensitive(False)
        hbox_prefix.pack_start(prefix_entry, True, True, 0)
        vbox_custom.pack_start(hbox_prefix, False, False, 0)

        def on_custom_toggle(_widget):
            active = chk_custom.get_active()
            custom_entry.set_sensitive(active)
            prefix_entry.set_sensitive(active)
        chk_custom.connect("toggled", on_custom_toggle)

        frame_custom.add(vbox_custom)
        content.pack_start(frame_custom, False, False, 0)

        # Info label
        info_label = Gtk.Label()
        info_label.set_markup(
            "<small>Source image will be scaled to square. "
            "Best results with a square source image.</small>")
        info_label.set_xalign(0)
        content.pack_start(info_label, False, False, 0)

        # Progress
        progress = Gtk.ProgressBar()
        progress.set_show_text(True)
        content.pack_start(progress, False, False, 0)

        dialog.show_all()
        response = dialog.run()

        if response == Gtk.ResponseType.OK:
            out_dir = folder_chooser.get_filename()
            if not out_dir:
                out_dir = os.path.expanduser("~/Pictures/icons")

            tasks, rejected = collect_tasks(
                out_dir,
                [name for name, chk in chk_presets.items() if chk.get_active()],
                custom_entry.get_text() if chk_custom.get_active() else "",
                prefix_entry.get_text())

            def show_progress(i, total, size):
                progress.set_text(f"Génération {size}x{size}... ({i+1}/{total})")
                progress.set_fraction((i + 0.5) / total)
                while Gtk.events_pending():
                    Gtk.main_iteration()

            for button in (Gtk.ResponseType.CANCEL, Gtk.ResponseType.OK):
                dialog.set_response_sensitive(button, False)
            written, failed = generate_icons(image, tasks, show_progress)
            dialog.destroy()

            details = ""
            if failed:
                details += "\nÉchecs :\n" + "\n".join(failed)
            if rejected:
                details += "\nTailles ignorées (1 à 4096) : " + ", ".join(rejected)
            if not written:
                return procedure.new_return_values(
                    Gimp.PDBStatusType.EXECUTION_ERROR,
                    GLib.Error("Aucune icône générée." + (details or "\nAucune taille choisie.")))
            Gimp.message(f"{len(written)} icône(s) générée(s) dans {out_dir}" + details)
        else:
            dialog.destroy()
            return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, GLib.Error())
    else:
        return procedure.new_return_values(
            Gimp.PDBStatusType.CALLING_ERROR,
            GLib.Error("Le générateur d'icônes ne fonctionne qu'avec sa fenêtre."))

    return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, GLib.Error())


class IconGenerator(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return False

    def do_query_procedures(self):
        return ['python-fu-icon-generator']

    def do_create_procedure(self, name):
        if name == 'python-fu-icon-generator':
            procedure = Gimp.ImageProcedure.new(
                self, name, Gimp.PDBProcType.PLUGIN, run_icon_generator, None)
            procedure.set_image_types("*")
            procedure.set_sensitivity_mask(
                Gimp.ProcedureSensitivityMask.DRAWABLE |
                Gimp.ProcedureSensitivityMask.DRAWABLES)
            procedure.set_documentation(
                _("Generer des icones..."),
                _("Generer des jeux d'icones multi-tailles (favicon, iOS, Android) a partir de l'image courante."),
                name)
            procedure.set_menu_label(_("Generer des _icones..."))
            procedure.set_attribution("PhotoGIMP Pro", "GPL v3+", "2026")
            # 3.32.0 : placé dans Fichier > Générer par tools/build_menus.py
            return procedure

        return None


Gimp.main(IconGenerator.__gtype__, sys.argv)
