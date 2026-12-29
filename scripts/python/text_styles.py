#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
#   PhotoGIMP Pro — Styles de texte
#   Save, apply, and manage text style presets (font, size, color,
#   letter-spacing, line-spacing) as JSON files.
#
#   License: GPL v3+

import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp
gi.require_version('Gegl', '0.4')
from gi.repository import Gegl
from gi.repository import GObject
from gi.repository import GLib
import json
import os
import sys

def N_(message): return message
def _(message): return GLib.dgettext(None, message)

STYLES_DIR = os.path.join(GLib.get_user_config_dir(), "GIMP", "3.0", "text-styles")


def _ensure_styles_dir():
    """Create styles directory if it doesn't exist."""
    os.makedirs(STYLES_DIR, exist_ok=True)


def _list_styles():
    """Return list of (name, filepath) for all saved styles."""
    _ensure_styles_dir()
    styles = []
    for fname in sorted(os.listdir(STYLES_DIR)):
        if fname.endswith('.json'):
            name = fname[:-5]
            styles.append((name, os.path.join(STYLES_DIR, fname)))
    return styles


def _read_style(filepath):
    """Read a style JSON file and return the dict."""
    with open(filepath, 'r', encoding='utf-8') as f:
        return json.load(f)


def _safe_name(name):
    """Nom de fichier d'un style."""
    return "".join(c if c.isalnum() or c in '-_ ' else '_' for c in name.strip())


def _write_style(name, style):
    """Écrit le style → (nom, chemin). Un style lisible du même nom est gardé :
    le nouveau s'appelle « nom 2 »."""
    _ensure_styles_dir()
    base = _safe_name(name)
    final, i = base, 2
    while True:
        filepath = os.path.join(STYLES_DIR, f"{final}.json")
        if not os.path.lexists(filepath):
            break
        try:
            if isinstance(_read_style(filepath), dict):
                final, i = f"{base} {i}", i + 1
                continue
        except ValueError:
            pass   # fichier abîmé par les anciennes versions : remplacé
        break

    # écrit à côté puis renommé : jamais de fichier à moitié écrit
    text = json.dumps(style, indent=2, ensure_ascii=False)
    with open(filepath + ".tmp", 'w', encoding='utf-8') as f:
        f.write(text)
    os.replace(filepath + ".tmp", filepath)
    return final, filepath


def _get_text_layer_style(layer):
    """Extract text style properties from a text layer."""
    font = layer.get_font()
    size = layer.get_font_size()   # (valeur, unité)
    size_px = size[0]
    if size.unit != Gimp.Unit.pixel():
        resolution = layer.get_image().get_resolution()
        size_px = Gimp.units_to_pixels(size[0], size.unit, resolution.yresolution)

    # valeurs de GeglColor, relues telles quelles par set_rgba()
    rgba = layer.get_color().get_rgba()

    return {
        "font": font.get_name() if font else "Sans-serif",
        "size": size_px,
        "color": {"r": rgba.red, "g": rgba.green, "b": rgba.blue},
        "letter_spacing": layer.get_letter_spacing(),
        "line_spacing": layer.get_line_spacing(),
    }


def _apply_style_to_layer(layer, style):
    """Apply a style dict to a text layer → list of what could not be applied."""
    failed = []

    # Font
    if "font" in style:
        font = Gimp.Font.get_by_name(style["font"])
        if not font or not layer.set_font(font):
            failed.append(f"police « {style['font']} »")

    # Size
    if "size" in style and not layer.set_font_size(style["size"], Gimp.Unit.pixel()):
        failed.append("taille")

    # Color
    if "color" in style:
        c = style["color"]
        color = Gegl.Color.new("black")
        color.set_rgba(c.get("r", 0.0), c.get("g", 0.0), c.get("b", 0.0), 1.0)
        if not layer.set_color(color):
            failed.append("couleur")

    # Letter spacing
    if "letter_spacing" in style and not layer.set_letter_spacing(style["letter_spacing"]):
        failed.append("espacement des lettres")

    # Line spacing
    if "line_spacing" in style and not layer.set_line_spacing(style["line_spacing"]):
        failed.append("espacement des lignes")

    return failed


# ---------------------------------------------------------------------------
#  Save Text Style
# ---------------------------------------------------------------------------
def save_text_style(procedure, run_mode, image, drawables, config, data):
    """Save current text layer's style as a named preset."""
    if run_mode == Gimp.RunMode.INTERACTIVE:
        gi.require_version('GimpUi', '3.0')
        from gi.repository import GimpUi
        GimpUi.init('python-fu-save-text-style')
        dialog = GimpUi.ProcedureDialog(procedure=procedure, config=config)
        dialog.fill(None)
        if not dialog.run():
            dialog.destroy()
            return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, GLib.Error())
        dialog.destroy()

    style_name = config.get_property('style-name')
    if not style_name or not style_name.strip():
        return procedure.new_return_values(
            Gimp.PDBStatusType.CALLING_ERROR,
            GLib.Error("Veuillez saisir un nom de style."))

    # Find the first text layer among selected drawables
    text_layer = None
    for d in drawables:
        if d.is_text_layer():
            text_layer = d
            break

    if text_layer is None:
        return procedure.new_return_values(
            Gimp.PDBStatusType.EXECUTION_ERROR,
            GLib.Error("Veuillez sélectionner un calque texte."))

    try:
        saved_name, filepath = _write_style(style_name, _get_text_layer_style(text_layer))
    except Exception as e:
        return procedure.new_return_values(
            Gimp.PDBStatusType.EXECUTION_ERROR,
            GLib.Error(f"Style non enregistré : {e}"))

    Gimp.message(f"Style « {saved_name} » enregistré dans {filepath}")
    return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, GLib.Error())


# ---------------------------------------------------------------------------
#  Apply Text Style
# ---------------------------------------------------------------------------
def apply_text_style(procedure, run_mode, image, drawables, config, data):
    """Apply a saved text style to the current text layer."""
    if run_mode == Gimp.RunMode.INTERACTIVE:
        gi.require_version('GimpUi', '3.0')
        from gi.repository import GimpUi
        GimpUi.init('python-fu-apply-text-style')
        dialog = GimpUi.ProcedureDialog(procedure=procedure, config=config)
        dialog.fill(None)
        if not dialog.run():
            dialog.destroy()
            return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, GLib.Error())
        dialog.destroy()

    style_name = config.get_property('style-name')
    styles = _list_styles()

    if not styles:
        return procedure.new_return_values(
            Gimp.PDBStatusType.EXECUTION_ERROR,
            GLib.Error("Aucun style enregistré. Utilisez 'Enregistrer style de texte' d'abord."))

    # Find the matching style
    style_path = None
    for name, path in styles:
        if name in (style_name, _safe_name(style_name or '')):
            style_path = path
            break

    if style_path is None:
        available = ", ".join(n for n, _ in styles)
        return procedure.new_return_values(
            Gimp.PDBStatusType.EXECUTION_ERROR,
            GLib.Error(f"Style « {style_name} » introuvable. Styles disponibles : {available}"))

    try:
        style = _read_style(style_path)
        if not isinstance(style, dict):
            raise ValueError("contenu inattendu")
    except (OSError, ValueError) as e:
        return procedure.new_return_values(
            Gimp.PDBStatusType.EXECUTION_ERROR,
            GLib.Error(f"Style « {style_name} » illisible : {e}"))

    text_layer = None
    for d in drawables:
        if d.is_text_layer():
            text_layer = d
            break

    if text_layer is None:
        return procedure.new_return_values(
            Gimp.PDBStatusType.EXECUTION_ERROR,
            GLib.Error("Veuillez sélectionner un calque texte."))

    Gimp.context_push()
    image.undo_group_start()

    try:
        failed = _apply_style_to_layer(text_layer, style)
    except Exception as e:
        return procedure.new_return_values(
            Gimp.PDBStatusType.EXECUTION_ERROR,
            GLib.Error(f"Style « {style_name} » non appliqué : {e}"))
    finally:
        Gimp.displays_flush()
        image.undo_group_end()
        Gimp.context_pop()

    if failed:
        Gimp.message(f"Style « {style_name} » appliqué en partie. "
                     f"Non appliqué : {', '.join(failed)}")
    else:
        Gimp.message(f"Style « {style_name} » appliqué.")
    return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, GLib.Error())


# ---------------------------------------------------------------------------
#  Manage Text Styles
# ---------------------------------------------------------------------------
def manage_text_styles(procedure, run_mode, image, drawables, config, data):
    """List and optionally delete saved text styles."""
    if run_mode == Gimp.RunMode.INTERACTIVE:
        gi.require_version('GimpUi', '3.0')
        from gi.repository import GimpUi
        GimpUi.init('python-fu-manage-text-styles')
        dialog = GimpUi.ProcedureDialog(procedure=procedure, config=config)
        dialog.fill(None)
        if not dialog.run():
            dialog.destroy()
            return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, GLib.Error())
        dialog.destroy()

    delete_name = config.get_property('delete-style')
    styles = _list_styles()

    if not styles:
        Gimp.message("Aucun style de texte enregistre.")
        return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, GLib.Error())

    # If a delete name is specified, delete it
    if delete_name and delete_name.strip():
        deleted = False
        for name, path in styles:
            if name == delete_name.strip():
                os.remove(path)
                Gimp.message(f"Style '{name}' supprime.")
                deleted = True
                break
        if not deleted:
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR,
                GLib.Error(f"Style « {delete_name} » introuvable."))
    else:
        # Just list all styles
        lines = ["Styles de texte enregistres :\n"]
        for name, path in styles:
            try:
                style = _read_style(path)
                lines.append(
                    f"  - {name} : {style.get('font', '?')}, "
                    f"{style.get('size', '?')}px, "
                    f"espacement lettres={style.get('letter_spacing', 0)}, "
                    f"espacement lignes={style.get('line_spacing', 0)}")
            except Exception:
                lines.append(f"  - {name} : (erreur de lecture)")
        Gimp.message("\n".join(lines))

    return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, GLib.Error())


class TextStyles(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return False

    def do_query_procedures(self):
        return [
            'python-fu-save-text-style',
            'python-fu-apply-text-style',
            'python-fu-manage-text-styles',
        ]

    def do_create_procedure(self, name):
        Gegl.init(None)

        if name == 'python-fu-save-text-style':
            procedure = Gimp.ImageProcedure.new(self, name,
                                                Gimp.PDBProcType.PLUGIN,
                                                save_text_style, None)
            procedure.set_image_types("*")
            procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE |
                                           Gimp.ProcedureSensitivityMask.DRAWABLES)
            procedure.set_documentation(
                _("Save Text Style Preset"),
                _("Lire les proprietes du calque texte actif (police, taille, couleur, "
                  "espacement) et les enregistrer comme preset JSON."),
                name)
            procedure.set_menu_label(_("_Enregistrer style de texte"))
            procedure.set_attribution("PhotoGIMP Pro", "GPL v3+", "2026")
            procedure.add_menu_path("<Image>/Filters/Typographie")

            procedure.add_string_argument("style-name",
                                          _("_Nom du style"),
                                          _("Nom pour identifier ce style de texte"),
                                          "Mon style",
                                          GObject.ParamFlags.READWRITE)

        elif name == 'python-fu-apply-text-style':
            procedure = Gimp.ImageProcedure.new(self, name,
                                                Gimp.PDBProcType.PLUGIN,
                                                apply_text_style, None)
            procedure.set_image_types("*")
            procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE |
                                           Gimp.ProcedureSensitivityMask.DRAWABLES)
            procedure.set_documentation(
                _("Apply Text Style Preset"),
                _("Appliquer un style de texte enregistre au calque texte actif."),
                name)
            procedure.set_menu_label(_("_Appliquer style de texte..."))
            procedure.set_attribution("PhotoGIMP Pro", "GPL v3+", "2026")
            procedure.add_menu_path("<Image>/Filters/Typographie")

            procedure.add_string_argument("style-name",
                                          _("_Nom du style"),
                                          _("Nom du style a appliquer"),
                                          "",
                                          GObject.ParamFlags.READWRITE)

        elif name == 'python-fu-manage-text-styles':
            procedure = Gimp.ImageProcedure.new(self, name,
                                                Gimp.PDBProcType.PLUGIN,
                                                manage_text_styles, None)
            procedure.set_image_types("*")
            procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.ALWAYS)
            procedure.set_documentation(
                _("Manage Text Styles"),
                _("Lister et supprimer les styles de texte enregistres."),
                name)
            procedure.set_menu_label(_("_Gerer les styles de texte"))
            procedure.set_attribution("PhotoGIMP Pro", "GPL v3+", "2026")
            procedure.add_menu_path("<Image>/Filters/Typographie")

            procedure.add_string_argument("delete-style",
                                          _("_Supprimer le style"),
                                          _("Nom du style a supprimer (laisser vide pour lister)"),
                                          "",
                                          GObject.ParamFlags.READWRITE)
        else:
            return None

        return procedure


Gimp.main(TextStyles.__gtype__, sys.argv)
