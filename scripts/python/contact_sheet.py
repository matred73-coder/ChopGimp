#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
#   PhotoGIMP Pro — Planche contact (Contact Sheet)
#   Generate a contact sheet / image grid from a folder of images.
#
#   License: GPL v3+

import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp
gi.require_version('Gegl', '0.4')
from gi.repository import Gegl
from gi.repository import GObject
from gi.repository import GLib
from gi.repository import Gio
import os
import sys

def N_(message): return message
def _(message): return GLib.dgettext(None, message)

IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.tif', '.tiff', '.bmp',
                    '.webp', '.gif', '.xcf', '.psd', '.ora'}


def load_thumbnail(path, sheet_image, thumb_size):
    """Charge une image et la copie, réduite, dans un calque de la planche (non inséré)."""
    src_image = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(path))
    if src_image is None:
        raise RuntimeError("lecture impossible")
    try:
        if src_image.get_base_type() == Gimp.ImageBaseType.INDEXED:
            src_image.convert_rgb()   # une image indexée serait réduite sans lissage
        if src_image.flatten() is None:
            raise RuntimeError("aucun calque visible")
        orig_w, orig_h = src_image.get_width(), src_image.get_height()
        ratio = min(thumb_size / orig_w, thumb_size / orig_h)
        src_image.scale(max(1, int(orig_w * ratio)), max(1, int(orig_h * ratio)))
        thumb = Gimp.Layer.new_from_drawable(src_image.get_layers()[0], sheet_image)
        if thumb is None:
            raise RuntimeError("copie impossible")
        return thumb
    finally:
        src_image.delete()


def add_filename(sheet_image, filename, x_pos, y_pos, thumb_size):
    """Écrit le nom du fichier, raccourci à la largeur de la vignette."""
    name = os.path.splitext(filename)[0]
    font = Gimp.Font.get_by_name("Sans-serif") or Gimp.context_get_font()
    text_layer = Gimp.TextLayer.new(sheet_image, name[:60], font, 12, Gimp.Unit.pixel())
    sheet_image.insert_layer(text_layer, None, 0)
    text_layer.set_color(Gegl.Color.new("black"))
    keep = min(len(name), 60)
    while keep > 1 and (keep < len(name) or text_layer.get_width() > thumb_size):
        keep -= 1
        text_layer.set_text(name[:keep] + "…")
        if text_layer.get_width() <= thumb_size:
            break
    text_x = x_pos + (thumb_size - text_layer.get_width()) // 2
    text_layer.set_offsets(max(x_pos, text_x), y_pos + thumb_size + 2)


def build_sheet(folder_path, files, columns, rows, thumb_size, spacing, show_filename):
    """→ (image de la planche ou None, images placées, « fichier : erreur » des échecs)."""
    text_height = 20 if show_filename else 0
    cell_w = thumb_size + spacing
    cell_h = thumb_size + spacing + text_height

    sheet_w = spacing + columns * cell_w
    sheet_image = Gimp.Image.new(sheet_w, spacing + rows * cell_h, Gimp.ImageBaseType.RGB)
    placed, failed = 0, []

    Gimp.context_push()
    try:
        Gimp.context_set_background(Gegl.Color.new("white"))
        Gimp.context_set_interpolation(Gimp.InterpolationType.CUBIC)

        # une image illisible ne laisse pas de case vide
        for filename in files:
            if placed >= columns * rows:
                break
            try:
                thumb = load_thumbnail(os.path.join(folder_path, filename),
                                       sheet_image, thumb_size)
            except Exception as e:
                failed.append(f"{filename} : {getattr(e, 'message', None) or e}")
                continue
            x_pos = spacing + (placed % columns) * cell_w
            y_pos = spacing + (placed // columns) * cell_h
            sheet_image.insert_layer(thumb, None, 0)
            thumb.set_offsets(x_pos + (thumb_size - thumb.get_width()) // 2,
                              y_pos + (thumb_size - thumb.get_height()) // 2)
            placed += 1
            if show_filename:
                add_filename(sheet_image, filename, x_pos, y_pos, thumb_size)

        if placed == 0:
            sheet_image.delete()
            return None, 0, failed

        # la planche s'arrête à la dernière ligne occupée
        actual_rows = (placed + columns - 1) // columns
        sheet_image.resize(sheet_w, spacing + actual_rows * cell_h, 0, 0)
        sheet_image.flatten().set_name("Planche contact")
    finally:
        Gimp.context_pop()
    return sheet_image, placed, failed


def contact_sheet_run(procedure, run_mode, image, drawables, config, data):
    """Build a contact sheet from a folder of images."""
    if run_mode == Gimp.RunMode.INTERACTIVE:
        gi.require_version('GimpUi', '3.0')
        from gi.repository import GimpUi
        GimpUi.init('python-fu-contact-sheet')
        dialog = GimpUi.ProcedureDialog(procedure=procedure, config=config)
        dialog.fill(None)
        if not dialog.run():
            dialog.destroy()
            return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, GLib.Error())
        dialog.destroy()

    input_folder  = config.get_property('input-folder')
    columns       = config.get_property('columns')
    rows          = config.get_property('rows')
    thumb_size    = config.get_property('thumb-size')
    spacing       = config.get_property('spacing')
    show_filename = config.get_property('show-filename')

    if input_folder is None:
        return procedure.new_return_values(
            Gimp.PDBStatusType.CALLING_ERROR,
            GLib.Error("Aucun dossier source specifie."))

    folder_path = input_folder.get_path()
    if not os.path.isdir(folder_path):
        return procedure.new_return_values(
            Gimp.PDBStatusType.EXECUTION_ERROR,
            GLib.Error(f"Le dossier n'existe pas : {folder_path}"))

    # Collect image files
    files = sorted([
        f for f in os.listdir(folder_path)
        if os.path.splitext(f)[1].lower() in IMAGE_EXTENSIONS
    ])

    if not files:
        return procedure.new_return_values(
            Gimp.PDBStatusType.EXECUTION_ERROR,
            GLib.Error("Aucune image trouvee dans le dossier."))

    sheet_image, placed, failed = build_sheet(
        folder_path, files, columns, rows, thumb_size, spacing, show_filename)

    if sheet_image is None:
        return procedure.new_return_values(
            Gimp.PDBStatusType.EXECUTION_ERROR,
            GLib.Error("Planche contact non créée, aucune image n'a pu être lue :\n"
                       + "\n".join(failed)))

    if run_mode != Gimp.RunMode.NONINTERACTIVE:
        Gimp.Display.new(sheet_image)
    Gimp.displays_flush()

    notes = []
    if failed:
        notes.append("Images non lues :\n" + "\n".join(failed))
    left_out = len(files) - placed - len(failed)
    if left_out > 0:
        notes.append(f"{left_out} image(s) hors de la planche "
                     f"({columns} x {rows} vignettes au plus).")
    if notes:
        Gimp.message(f"Planche contact : {placed} image(s) placée(s).\n" + "\n".join(notes))

    result = procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, GLib.Error())
    result.remove(1)
    result.insert(1, GObject.Value(Gimp.Image, sheet_image))
    return result


class ContactSheet(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return False

    def do_query_procedures(self):
        return ['python-fu-contact-sheet']

    def do_create_procedure(self, name):
        Gegl.init(None)

        procedure = Gimp.ImageProcedure.new(self, name,
                                            Gimp.PDBProcType.PLUGIN,
                                            contact_sheet_run, None)
        procedure.set_image_types("*")
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.ALWAYS)
        procedure.set_documentation(
            _("Planche contact"),
            _("Generer une planche contact (grille de vignettes) a partir d'un dossier "
              "d'images, avec nom de fichier optionnel sous chaque vignette."),
            name)
        procedure.set_menu_label(_("_Planche contact..."))
        procedure.set_attribution("PhotoGIMP Pro", "GPL v3+", "2026")
        procedure.add_menu_path("<Image>/Filters/Production")

        procedure.add_file_argument("input-folder",
                                    _("_Dossier source"),
                                    _("Dossier contenant les images a inclure"),
                                    Gimp.FileChooserAction.SELECT_FOLDER,
                                    False, None,
                                    GObject.ParamFlags.READWRITE)
        procedure.add_int_argument("columns", _("_Colonnes"),
                                   _("Nombre de colonnes de vignettes"),
                                   1, 20, 5,
                                   GObject.ParamFlags.READWRITE)
        procedure.add_int_argument("rows", _("_Lignes"),
                                   _("Nombre de lignes de vignettes"),
                                   1, 30, 6,
                                   GObject.ParamFlags.READWRITE)
        procedure.add_int_argument("thumb-size", _("_Taille vignette (px)"),
                                   _("Taille maximale de chaque vignette en pixels"),
                                   32, 1024, 200,
                                   GObject.ParamFlags.READWRITE)
        procedure.add_int_argument("spacing", _("E_spacement (px)"),
                                   _("Espacement entre les vignettes en pixels"),
                                   0, 100, 10,
                                   GObject.ParamFlags.READWRITE)
        procedure.add_boolean_argument("show-filename",
                                       _("Afficher le _nom de fichier"),
                                       _("Ajouter le nom de fichier sous chaque vignette"),
                                       True, GObject.ParamFlags.READWRITE)
        procedure.add_image_return_value("sheet", _("Planche"), _("Image de la planche contact"),
                                         False, GObject.ParamFlags.READWRITE)

        return procedure


Gimp.main(ContactSheet.__gtype__, sys.argv)
