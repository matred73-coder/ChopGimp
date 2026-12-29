#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
#   PhotoGIMP Pro — Actions Recorder
#   Record, play, and manage macro action scripts
#
#   License: GPL v3+

import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp
gi.require_version('Gegl', '0.4')
from gi.repository import Gegl
from gi.repository import GObject
from gi.repository import GLib
import sys
import os
import json
import time
import glob

def N_(message): return message
def _(message): return GLib.dgettext(None, message)

ACTIONS_DIR = os.path.expanduser("~/.config/GIMP/3.0/photogimp-actions")


def _ensure_actions_dir():
    """Create the actions directory if it does not exist."""
    os.makedirs(ACTIONS_DIR, exist_ok=True)


def _list_actions():
    """Return sorted list of (name, filepath) for saved actions."""
    _ensure_actions_dir()
    actions = []
    for fp in sorted(glob.glob(os.path.join(ACTIONS_DIR, "*.json"))):
        name = os.path.splitext(os.path.basename(fp))[0]
        actions.append((name, fp))
    return actions


def _safe_name(name):
    """Nom de fichier d'une action (pas de séparateur de dossier)."""
    return "".join(c if c.isalnum() or c in "-_ ()." else "_" for c in name.strip()).lstrip(".")


# effets à plusieurs canaux : GIMP ne donne aux plug-ins que le canal affiché
MULTI_CHANNEL_OPS = ("gimp:levels", "gimp:curves", "gimp:hue-saturation", "gimp:color-balance")


def _curve_to_dict(curve):
    if curve.get_curve_type() == Gimp.CurveType.FREE:
        n = curve.get_n_samples()
        return {"samples": [curve.get_sample(i / (n - 1)) for i in range(n)]}
    points = []
    for i in range(curve.get_n_points()):
        point = curve.get_point(i)
        points.append([point[0], point[1], int(curve.get_point_type(i))])
    return {"points": points}


def _curve_from_dict(data):
    curve = Gimp.Curve.new()
    if "samples" in data:
        curve.set_curve_type(Gimp.CurveType.FREE)
        curve.set_n_samples(len(data["samples"]))
        for i, y in enumerate(data["samples"]):
            curve.set_sample(i / (len(data["samples"]) - 1), y)
        return curve
    # une courbe neuve n'a pas de point
    for x, y, kind in data["points"]:
        curve.set_point_type(curve.add_point(x, y), Gimp.CurvePointType(kind))
    return curve


def capture_effects(layer):
    """→ (étapes rejouables, réserves) d'après les effets du calque, du premier au dernier."""
    steps, notes = [], []
    for effect in reversed(list(layer.get_filters() or [])):
        config = effect.get_config()
        params, lost = {}, []
        for spec in config.list_properties() if config else []:
            value = config.get_property(spec.name)
            if value is None or isinstance(value, (bool, int, float, str)):
                # les énumérations de GIMP sont des entiers
                params[spec.name] = int(value) if isinstance(value, GObject.GEnum) else value
            elif isinstance(value, Gegl.Color):
                params[spec.name] = {"rgba": list(value.get_rgba())}
            elif isinstance(value, Gimp.Curve):
                params[spec.name] = {"curve": _curve_to_dict(value)}
            else:
                lost.append(spec.name)
        name = effect.get_name()
        if lost:
            notes.append(_("« {} » non enregistré (réglage non lisible : {})").format(
                name, ", ".join(lost)))
            continue
        if effect.get_operation_name() in MULTI_CHANNEL_OPS:
            notes.append(_("« {} » : seul le canal affiché est enregistré").format(name))
        steps.append({
            "effect": effect.get_operation_name(),
            "name": name,
            "visible": effect.get_visible(),
            "opacity": effect.get_opacity(),
            "blend_mode": int(effect.get_blend_mode()),
            "params": params,
        })
    return steps, notes


def apply_effect(drawable, step):
    """Ajoute au calque un effet enregistré par capture_effects()."""
    effect = Gimp.DrawableFilter.new(drawable, step["effect"], step.get("name") or "")
    if effect is None:
        raise RuntimeError(_("effet absent de cette version"))
    config = effect.get_config()
    for key, value in step.get("params", {}).items():
        if isinstance(value, dict) and "curve" in value:
            value = _curve_from_dict(value["curve"])
        elif isinstance(value, dict):
            color = Gegl.Color.new("black")
            color.set_rgba(*value["rgba"])
            value = color
        config.set_property(key, value)
    effect.set_opacity(step.get("opacity", 1.0))
    effect.set_blend_mode(Gimp.LayerMode(step.get("blend_mode", int(Gimp.LayerMode.REPLACE))))
    effect.set_visible(step.get("visible", True))
    drawable.append_filter(effect)
    # append_filter() ne dit rien en cas de refus
    if effect.get_id() not in [f.get_id() for f in drawable.get_filters() or []]:
        raise RuntimeError(_("effet refusé par le calque"))


def record_action(procedure, run_mode, image, drawables, config, data):
    """Enregistre les effets du calque actif (réglages compris) comme action rejouable.

    GIMP ne laisse pas un plug-in suivre les commandes de l'utilisateur : ce qui
    s'enregistre, ce sont les effets non destructifs posés sur le calque."""
    if run_mode == Gimp.RunMode.INTERACTIVE:
        gi.require_version('GimpUi', '3.0')
        from gi.repository import GimpUi
        GimpUi.init('python-fu-record-action')
        dialog = GimpUi.ProcedureDialog(procedure=procedure, config=config)
        dialog.fill(None)
        if not dialog.run():
            dialog.destroy()
            return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, GLib.Error())
        dialog.destroy()

    action_name = config.get_property('action-name')
    if not action_name or not action_name.strip():
        action_name = "action_" + time.strftime("%Y%m%d_%H%M%S")

    drawable = drawables[0] if drawables else None
    steps, notes = capture_effects(drawable) if drawable else ([], [])
    if not steps:
        return procedure.new_return_values(
            Gimp.PDBStatusType.EXECUTION_ERROR,
            GLib.Error(_("Rien à enregistrer : le calque actif n'a pas d'effet. Une action reprend "
                         "les effets (filtres non fusionnés) du calque sélectionné.")
                       + "".join("\n" + note for note in notes)))

    action_data = {
        "name": action_name,
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "source_image": {
            "width": image.get_width(),
            "height": image.get_height(),
            "base_type": image.get_base_type().value_nick,
            "layers": len(image.get_layers()),
            "active_layer": drawable.get_name(),
        },
        "steps": steps,
    }

    # Une action existante n'est jamais écrasée : « nom (2) »
    base, i = _safe_name(action_name) or "action", 2
    action_name = base
    try:
        _ensure_actions_dir()
        while os.path.lexists(os.path.join(ACTIONS_DIR, action_name + ".json")):
            action_name, i = f"{base} ({i})", i + 1
        action_data["name"] = action_name
        text = json.dumps(action_data, indent=2, ensure_ascii=False)
        filepath = os.path.join(ACTIONS_DIR, action_name + ".json")
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(text)
    except (OSError, TypeError) as e:
        return procedure.new_return_values(
            Gimp.PDBStatusType.EXECUTION_ERROR,
            GLib.Error(_("Action non enregistrée : {}").format(e)))

    Gimp.message(_("Action « {} » enregistrée ({} effet(s)) dans :\n{}").format(
        action_name, len(steps), filepath) + "".join("\n" + note for note in notes))
    return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, GLib.Error())


def play_action(procedure, run_mode, image, drawables, config, data):
    """Play a saved action by executing its embedded script steps."""
    if run_mode == Gimp.RunMode.INTERACTIVE:
        gi.require_version('GimpUi', '3.0')
        from gi.repository import GimpUi
        GimpUi.init('python-fu-play-action')
        dialog = GimpUi.ProcedureDialog(procedure=procedure, config=config)
        dialog.fill(None)
        if not dialog.run():
            dialog.destroy()
            return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, GLib.Error())
        dialog.destroy()

    action_name = config.get_property('action-name')
    if not action_name or not action_name.strip():
        return procedure.new_return_values(
            Gimp.PDBStatusType.EXECUTION_ERROR,
            GLib.Error(_("Indiquez le nom de l'action.")))

    filepath = os.path.join(ACTIONS_DIR, _safe_name(action_name) + ".json")
    if not os.path.isfile(filepath):
        # Try exact path as fallback
        if os.path.isfile(action_name):
            filepath = action_name
        else:
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR,
                GLib.Error(_("Action introuvable : ") + filepath))

    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            action_data = json.load(f)
        if not isinstance(action_data, dict):
            raise ValueError(_("contenu inattendu"))
    except (OSError, ValueError) as e:
        return procedure.new_return_values(
            Gimp.PDBStatusType.EXECUTION_ERROR,
            GLib.Error(_("Action « {} » illisible : {}").format(action_name, e)))

    # "steps" : effets enregistrés ; "script" : étapes écrites à la main (anciens fichiers)
    script_text = action_data.get("script", "")

    # Execute the embedded script in a controlled namespace
    Gimp.context_push()
    image.undo_group_start()

    pdb = Gimp.get_pdb()
    drawable = drawables[0] if drawables else None

    # Parse STEPS from the script and execute via PDB
    namespace = {}
    try:
        exec(script_text, namespace)
    except Exception as e:
        image.undo_group_end()
        Gimp.context_pop()
        return procedure.new_return_values(
            Gimp.PDBStatusType.EXECUTION_ERROR,
            GLib.Error(_("Script de l'action illisible : ") + str(e)))

    steps = list(action_data.get("steps", [])) + list(namespace.get("STEPS", []))
    errors = []
    done = 0
    for i, step in enumerate(steps):
        if "effect" in step:
            try:
                if drawable is None:
                    raise RuntimeError(_("aucun calque sélectionné"))
                apply_effect(drawable, step)
                done += 1
            except Exception as e:
                errors.append(_("Étape {} : {} — {}").format(
                    i + 1, step.get("name") or step["effect"], e))
            continue

        proc_name = step.get("procedure", "")
        raw_args = step.get("args", [])

        if not proc_name:
            continue

        # Replace placeholder tokens
        resolved_args = []
        for arg in raw_args:
            if arg == "__image__":
                resolved_args.append(image)
            elif arg == "__drawable__":
                resolved_args.append(drawable)
            else:
                resolved_args.append(arg)

        try:
            pdb_proc = pdb.lookup_procedure(proc_name)
            if pdb_proc is None:
                errors.append(_("Étape {} : procédure « {} » introuvable").format(i + 1, proc_name))
                continue

            pdb_config = pdb_proc.create_config()
            arg_specs = pdb_proc.get_arguments()

            for j, arg_val in enumerate(resolved_args):
                if j < len(arg_specs):
                    prop_name = arg_specs[j].get_name()
                    pdb_config.set_property(prop_name, arg_val)

            result = pdb_proc.run(pdb_config)
            status = result.index(0)
            if status != Gimp.PDBStatusType.SUCCESS:
                errors.append(_("Étape {} : {} — {}").format(
                    i + 1, proc_name, pdb.get_last_error()))
            else:
                done += 1
        except Exception as e:
            errors.append(_("Étape {} : {} — {}").format(i + 1, proc_name, str(e)))

    Gimp.displays_flush()
    image.undo_group_end()
    Gimp.context_pop()

    if done == 0:
        return procedure.new_return_values(
            Gimp.PDBStatusType.EXECUTION_ERROR,
            GLib.Error(_("Action « {} » : rien n'a été appliqué.\n").format(action_name)
                       + ("\n".join(errors) or _("L'action ne contient aucune étape."))))

    if errors:
        Gimp.message(_("Action terminée avec des erreurs :\n") + "\n".join(errors))
    else:
        Gimp.message(_("Action « {} » rejouée avec succès ({} étape(s)).").format(
            action_data.get("name", action_name), done))

    return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, GLib.Error())


def manage_actions(procedure, run_mode, image, drawables, config, data):
    """Lister toutes les actions enregistrees avec leurs details."""
    actions = _list_actions()

    if not actions:
        Gimp.message(_("Aucune action enregistree trouvee dans :\n") + ACTIONS_DIR)
        return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, GLib.Error())

    lines = [_("Actions enregistrees dans {} :").format(ACTIONS_DIR), ""]
    for name, fp in actions:
        try:
            with open(fp, 'r', encoding='utf-8') as f:
                data_obj = json.load(f)
            created = data_obj.get("created", "unknown")
            src = data_obj.get("source_image", {})
            dims = "{}x{}".format(src.get("width", "?"), src.get("height", "?"))
            lines.append("  - {} (created: {}, source: {})".format(name, created, dims))
        except Exception:
            lines.append("  - {} (error reading metadata)".format(name))

    lines.append("")
    lines.append(_("Pour rejouer une action, utilisez Filtres > Production > Rejouer une action..."))
    lines.append(_("Les fichiers d'actions sont dans : ") + ACTIONS_DIR)

    Gimp.message("\n".join(lines))
    return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, GLib.Error())


class ActionsRecorder(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return False

    def do_query_procedures(self):
        return [
            'python-fu-record-action',
            'python-fu-play-action',
            'python-fu-manage-actions',
        ]

    def do_create_procedure(self, name):
        Gegl.init(None)

        if name == 'python-fu-record-action':
            procedure = Gimp.ImageProcedure.new(self, name,
                                                Gimp.PDBProcType.PLUGIN,
                                                record_action, None)
            procedure.set_image_types("*")
            procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE |
                                           Gimp.ProcedureSensitivityMask.DRAWABLES)
            procedure.set_documentation(
                _("Enregistrer les effets du calque comme action..."),
                _("Enregistrer les effets (filtres non fusionnés) du calque actif, avec leurs "
                  "réglages, pour les rejouer sur un autre calque ou une autre image."),
                name)
            procedure.set_menu_label(_("_Enregistrer les effets du calque comme action..."))
            procedure.set_attribution("PhotoGIMP Pro", "GPL v3+", "2026")
            procedure.add_menu_path("<Image>/Filters/Production")

            procedure.add_string_argument("action-name",
                                          _("_Nom de l'action"),
                                          _("Nom de cette action (alphanumerique, sans espaces)"),
                                          "my_action",
                                          GObject.ParamFlags.READWRITE)

        elif name == 'python-fu-play-action':
            procedure = Gimp.ImageProcedure.new(self, name,
                                                Gimp.PDBProcType.PLUGIN,
                                                play_action, None)
            procedure.set_image_types("*")
            procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE |
                                           Gimp.ProcedureSensitivityMask.DRAWABLES)
            procedure.set_documentation(
                _("Rejouer une action..."),
                _("Rejouer une action (macro) enregistree sur l'image courante."),
                name)
            procedure.set_menu_label(_("_Rejouer une action..."))
            procedure.set_attribution("PhotoGIMP Pro", "GPL v3+", "2026")
            procedure.add_menu_path("<Image>/Filters/Production")

            procedure.add_string_argument("action-name",
                                          _("_Nom de l'action"),
                                          _("Nom de l'action a rejouer"),
                                          "",
                                          GObject.ParamFlags.READWRITE)

        elif name == 'python-fu-manage-actions':
            procedure = Gimp.ImageProcedure.new(self, name,
                                                Gimp.PDBProcType.PLUGIN,
                                                manage_actions, None)
            procedure.set_image_types("*")
            procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE |
                                           Gimp.ProcedureSensitivityMask.DRAWABLES)
            procedure.set_documentation(
                _("Gerer les actions"),
                _("Lister toutes les actions enregistrees avec leurs details."),
                name)
            procedure.set_menu_label(_("_Gerer les actions"))
            procedure.set_attribution("PhotoGIMP Pro", "GPL v3+", "2026")
            procedure.add_menu_path("<Image>/Filters/Production")

        else:
            return None

        return procedure


Gimp.main(ActionsRecorder.__gtype__, sys.argv)
