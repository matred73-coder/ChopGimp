#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
#   PhotoGIMP Pro — Fusion de donnees (Data Merge)
#   Photoshop-style Variables / Data-Driven Graphics:
#   Load CSV, replace text layers matching column headers, export variations.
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
import csv
import html
import io
import os
import re
import sys

def N_(message): return message
def _(message): return GLib.dgettext(None, message)


def _find_text_layers(image, layer=None):
    """Recursively find all text layers in the image, return dict {name: [layers]}."""
    result = {}
    if layer is None:
        children = image.get_layers()
    else:
        if hasattr(layer, 'get_children'):
            children = layer.get_children()
        else:
            children = []

    for child in children:
        if child.is_group():
            for name, layers in _find_text_layers(image, child).items():
                result.setdefault(name, []).extend(layers)
        elif child.is_text_layer():
            result.setdefault(child.get_name(), []).append(child)
    return result


def free_path(path):
    """Chemin libre : « nom (2).ext » si le fichier existe (jamais écrasé)."""
    base, ext = os.path.splitext(path)
    i = 2
    while os.path.lexists(path):
        path = "%s (%d)%s" % (base, i, ext)
        i += 1
    return path


def read_csv(path):
    """→ (en-têtes, lignes). Virgule, point-virgule (Excel français) ou tabulation ;
    UTF-8, sinon Windows-1252."""
    with open(path, 'rb') as f:
        raw = f.read()
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = raw.decode('cp1252', errors='replace')
    first_line = text.split('\n', 1)[0]
    delimiter = max(',;\t', key=first_line.count)
    reader = csv.DictReader(io.StringIO(text, newline=''), delimiter=delimiter)
    headers = [(h or '').strip() for h in reader.fieldnames or []]
    reader.fieldnames = headers
    rows = [row for row in reader
            if any(isinstance(v, str) and v.strip() for v in row.values())]
    return [h for h in headers if h], rows


def replace_text(layer, value):
    """Remplace le texte ; un style posé sur tout le texte est gardé."""
    markup = layer.get_markup()
    styled = re.fullmatch(r'<markup>((?:<[^/][^>]*>)+)[^<]*((?:</[^>]+>)+)</markup>',
                          (markup or '').strip())
    if styled and value:
        ok = layer.set_markup('<markup>%s%s%s</markup>'
                              % (styled[1], html.escape(value, quote=False), styled[2]))
    else:
        ok = layer.set_text(value)
    if not ok:
        raise RuntimeError(f"texte du calque « {layer.get_name()} » non modifiable")


def export_row(image, headers, row, out_path, name, fmt, jpeg_quality):
    """Exporte une ligne du CSV → le chemin écrit ; lève une exception en cas d'échec."""
    export_img = image.duplicate()
    try:
        text_layers = _find_text_layers(export_img)
        for header in headers:
            for layer in text_layers[header]:
                replace_text(layer, row.get(header) or '')
        if export_img.flatten() is None:
            raise RuntimeError("aplatissement impossible")

        ext = "png" if fmt == "png" else "jpg"
        fpath = free_path(os.path.join(out_path, f"{name}.{ext}"))
        pdb = Gimp.get_pdb()
        proc = pdb.lookup_procedure('file-png-export' if fmt == "png" else 'file-jpeg-export')
        pconfig = proc.create_config()
        pconfig.set_property('run-mode', Gimp.RunMode.NONINTERACTIVE)
        pconfig.set_property('image', export_img)
        pconfig.set_property('file', Gio.File.new_for_path(fpath))
        if fmt != "png":
            pconfig.set_property('quality', jpeg_quality / 100.0)
        result = proc.run(pconfig)
        if result.index(0) != Gimp.PDBStatusType.SUCCESS or not os.path.isfile(fpath):
            raise RuntimeError(pdb.get_last_error() or "export impossible")
        return fpath
    finally:
        export_img.delete()


def data_merge(procedure, run_mode, image, drawables, config, data):
    """Load CSV, replace text layers matching column headers, export each row."""
    if run_mode == Gimp.RunMode.INTERACTIVE:
        gi.require_version('GimpUi', '3.0')
        from gi.repository import GimpUi

        GimpUi.init('python-fu-data-merge')
        dialog = GimpUi.ProcedureDialog(procedure=procedure, config=config)
        dialog.fill(None)
        if not dialog.run():
            dialog.destroy()
            return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, GLib.Error())
        dialog.destroy()

    csv_file = config.get_property('csv-file')
    output_dir = config.get_property('output-folder')
    fmt = config.get_property('export-format')
    jpeg_quality = config.get_property('jpeg-quality')
    prefix = config.get_property('filename-prefix')

    # Validate CSV file
    if csv_file is None:
        return procedure.new_return_values(
            Gimp.PDBStatusType.CALLING_ERROR,
            GLib.Error("Aucun fichier CSV specifie."))

    csv_path = csv_file.get_path()
    if not os.path.isfile(csv_path):
        return procedure.new_return_values(
            Gimp.PDBStatusType.EXECUTION_ERROR,
            GLib.Error(f"Fichier CSV introuvable : {csv_path}"))

    # Validate output directory
    if output_dir is None:
        return procedure.new_return_values(
            Gimp.PDBStatusType.CALLING_ERROR,
            GLib.Error("Aucun dossier de sortie specifie."))

    out_path = output_dir.get_path()
    os.makedirs(out_path, exist_ok=True)

    # Read CSV
    try:
        headers, rows = read_csv(csv_path)
    except Exception as e:
        return procedure.new_return_values(
            Gimp.PDBStatusType.EXECUTION_ERROR,
            GLib.Error(f"Erreur lecture CSV : {e}"))

    if not headers or not rows:
        return procedure.new_return_values(
            Gimp.PDBStatusType.EXECUTION_ERROR,
            GLib.Error("Le fichier CSV est vide ou sans en-tetes."))

    # Find text layers matching headers
    text_layers = _find_text_layers(image)
    matching_headers = [h for h in headers if h in text_layers]

    if not matching_headers:
        return procedure.new_return_values(
            Gimp.PDBStatusType.EXECUTION_ERROR,
            GLib.Error(
                f"Aucun calque texte ne correspond aux en-tetes CSV.\n"
                f"En-tetes CSV : {', '.join(headers)}\n"
                f"Calques texte : {', '.join(text_layers.keys()) if text_layers else '(aucun)'}"))

    prefix = (prefix or '').replace('/', '_').replace('\\', '_')
    written, failed = [], []
    for row_idx, row in enumerate(rows, 1):
        # First column value as part of the name if available
        value = row.get(headers[0]) or ''
        safe_name = "".join(c if c.isalnum() or c in '-_ ' else '_' for c in value)[:60].strip()
        row_name = f"{prefix}{safe_name}_{row_idx}" if safe_name else f"{prefix}{row_idx:04d}"
        try:
            written.append(export_row(image, matching_headers, row, out_path,
                                      row_name, fmt, jpeg_quality))
        except Exception as e:
            failed.append(f"ligne {row_idx} ({row_name}) : {getattr(e, 'message', None) or e}")

    if not written:
        return procedure.new_return_values(
            Gimp.PDBStatusType.EXECUTION_ERROR,
            GLib.Error("Fusion de données : aucune image exportée.\n" + "\n".join(failed)))

    details = "\nÉchecs :\n" + "\n".join(failed) if failed else ""
    Gimp.message(f"Fusion de données terminée : {len(written)} image(s) sur {len(rows)} "
                 f"exportée(s) dans {out_path}{details}")
    return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, GLib.Error())


class DataMerge(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return False

    def do_query_procedures(self):
        return ['python-fu-data-merge']

    def do_create_procedure(self, name):
        Gegl.init(None)

        procedure = Gimp.ImageProcedure.new(self, name,
                                            Gimp.PDBProcType.PLUGIN,
                                            data_merge, None)
        procedure.set_image_types("*")
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.ALWAYS)
        procedure.set_documentation(
            _("Data Merge — Fusion de donnees"),
            _("Charger un fichier CSV et generer une image par ligne en "
              "remplacant les calques texte correspondant aux en-tetes. "
              "Ideal pour badges, cartes de visite, certificats."),
            name)
        procedure.set_menu_label(_("_Fusion de donnees..."))
        procedure.set_attribution("PhotoGIMP Pro", "GPL v3+", "2026")
        procedure.add_menu_path("<Image>/Filters/Production")

        procedure.add_file_argument("csv-file",
                                    _("Fichier _CSV"),
                                    _("Fichier CSV avec les donnees a fusionner"),
                                    Gimp.FileChooserAction.OPEN,
                                    False, None,
                                    GObject.ParamFlags.READWRITE)
        procedure.add_file_argument("output-folder",
                                    _("Dossier de _sortie"),
                                    _("Dossier de destination pour les images generees"),
                                    Gimp.FileChooserAction.SELECT_FOLDER,
                                    False, None,
                                    GObject.ParamFlags.READWRITE)

        fmt_choice = Gimp.Choice.new()
        fmt_choice.add("png", 0, _("PNG"), "")
        fmt_choice.add("jpeg", 1, _("JPEG"), "")
        procedure.add_choice_argument("export-format",
                                      _("_Format d'export"),
                                      _("Format de fichier pour les images exportees"),
                                      fmt_choice, "png",
                                      GObject.ParamFlags.READWRITE)

        procedure.add_int_argument("jpeg-quality",
                                   _("_Qualite JPEG"),
                                   _("Qualite JPEG si format JPEG selectionne (1-100)"),
                                   1, 100, 90,
                                   GObject.ParamFlags.READWRITE)
        procedure.add_string_argument("filename-prefix",
                                      _("_Prefixe des fichiers"),
                                      _("Prefixe ajoute au nom de chaque fichier exporte"),
                                      "merge_",
                                      GObject.ParamFlags.READWRITE)

        return procedure


Gimp.main(DataMerge.__gtype__, sys.argv)
