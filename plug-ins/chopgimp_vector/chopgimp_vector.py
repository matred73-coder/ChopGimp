#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ChopGimp — outils vectoriels avancés (moteur géométrique d'Inkscape, lib2geom).

  Calque > Pathfinder > Réunir, Soustraire, Intersection, Exclure, Diviser
  Calque > Contours   > Décaler, Vectoriser le contour, Simplifier,
                        Arrondir les coins, Inverser le sens, Fermer les chemins
  Calque > Nœuds      > types de nœuds, aligner, répartir, joindre, couper,
                        supprimer en gardant la forme, arrondir
  Calque > Effets de tracé > Effets vivants… (panneau, effets modifiables en
                        direct : le chemin reste éditable nœud par nœud)

Les calculs sont faits dans GIMP par les procédures chopgimp-path-*
(app/path/chopgimp-geom.cc) ; ce plug-in gère les calques et l'interface.
"""
import sys

import gi
gi.require_version("Gimp", "3.0")
gi.require_version("GimpUi", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gimp, GimpUi, GLib, GObject, Gtk

from chopgimp_common import (ok, fail, pdb_call as call, copy_vector_style,
                             get_parasite_text, set_parasite_text, walk_layers, dialog_box, vbox,
                             spin_scale, form_grid, vobjects_command, vobjects_query,
                             vobjects_edit_paths, no_leftovers)

AUTHOR = "ChopGimp"
YEAR = "2026"
LPE_PARASITE = "chopgimp-lpe"

# Barre de menus : ces commandes sont placées dans le menu Vecteur par
# tools/build_menus.py (app.<procédure>) ; pas de chemin « <Image>/… » ici,
# sinon elles apparaîtraient deux fois. Le clic droit du panneau Calques
# garde ses sous-menus.
PF = CT = ND = TRACE = None
PF_L = "<Layers>/Layers Menu/Pathfinder"
CT_L = "<Layers>/Layers Menu/Contours"
TRACE_L = "<Layers>/Layers Menu/Effets de tracé"


# ─── calques vectoriels ─────────────────────────────────────────────────

def new_layer_from_path(image, path, style, name=None, position_layer=None):
    """Calque vectoriel du chemin (déjà inséré dans l'image), au style de « style »."""
    path.set_name(name or style.get_name())
    layer = Gimp.VectorLayer.new(image, path)
    layer.set_name(name or style.get_name())
    copy_vector_style(style, layer)
    ref = position_layer or style
    image.insert_layer(layer, ref.get_parent(), image.get_item_position(ref))
    layer.refresh()
    return layer


def vector_layers(drawables):
    return [d for d in drawables if isinstance(d, Gimp.VectorLayer)]


def stack_order(image, layers):
    """Du haut vers le bas de la pile (même parent)."""
    return sorted(layers, key=lambda l: image.get_item_position(l))


def split_strokes(image, path):
    """Un chemin par sous-chemin (pour combiner les sous-chemins d'un calque)."""
    out = []
    for sid in path.get_strokes():
        t, pts, closed = path.stroke_get_points(sid)
        p = Gimp.Path.new(image, path.get_name())
        p.stroke_new_from_points(t, pts, True)
        image.insert_path(p, None, 0)
        out.append(p)
    return out


def remove_paths(image, paths):
    for p in paths:
        try:
            image.remove_path(p)
        except Exception:
            pass


def target_path(image, drawables):
    """Le chemin à modifier : celui du calque vectoriel sélectionné, sinon le
    chemin sélectionné dans le panneau Chemins."""
    vl = vector_layers(drawables)
    if vl:
        return vl[0].get_path(), vl[0]
    paths = image.get_selected_paths()
    return (paths[0], None) if paths else (None, None)


# ─── Pathfinder ─────────────────────────────────────────────────────────

PF_OPS = {"chopgimp-pathfinder-union": 0, "chopgimp-pathfinder-minus": 1,
          "chopgimp-pathfinder-intersect": 2, "chopgimp-pathfinder-exclude": 3,
          "chopgimp-pathfinder-divide": 4}


def pathfinder(image, drawables, op):
    with no_leftovers(image):
        return _pathfinder(image, drawables, op)


def _pathfinder(image, drawables, op):
    # ChopGimp 3.27 (lot V2) : sur les objets sélectionnés d'un calque
    # vectoriel à plusieurs objets (procédure de GIMP, une étape d'annulation)
    res = call("chopgimp-vobjects-pathfinder", image=image, operation=op)
    if res is not None and res.index(1):
        return None

    layers = stack_order(image, vector_layers(drawables))
    temp = []
    if not layers:
        return "Sélectionnez les formes à combiner (calques vectoriels, Maj+clic dans le panneau Calques)."
    if len(layers) == 1:
        # les sous-chemins d'un même calque
        paths = split_strokes(image, layers[0].get_path())
        temp = paths
        if len(paths) < 2:
            remove_paths(image, temp)
            return "Sélectionnez au moins deux formes (ou un calque à plusieurs sous-chemins)."
        bottom_first = paths
    else:
        bottom_first = [l.get_path() for l in reversed(layers)]

    top, bottom = layers[0], layers[-1]

    if op == 4:
        res = call("chopgimp-path-divide", paths=bottom_first)
        n = res.index(1) if res else 0
        if n == 0:
            # rien à diviser (chemins ouverts, échec du calcul) : on ne
            # touche pas aux formes
            remove_paths(image, temp)
            return "Impossible de diviser ces formes (chemins fermés nécessaires)."
        pieces = image.get_paths()[:n]
        group = Gimp.GroupLayer.new(image, "Division")
        image.insert_layer(group, top.get_parent(), image.get_item_position(top))
        for i, piece in enumerate(pieces):
            style = owner_layer(image, piece, layers) if len(layers) > 1 else top
            nl = Gimp.VectorLayer.new(image, piece)
            nl.set_name("%s %d" % (style.get_name(), i + 1))
            copy_vector_style(style, nl)
            image.insert_layer(nl, group, i)
            nl.refresh()
        result = group
    else:
        # « Soustraire » : la forme du bas moins celles du dessus
        res = call("chopgimp-path-boolean", paths=bottom_first, operation=op)
        if not res or not res.index(1):
            remove_paths(image, temp)
            return "Le résultat est vide."
        path = res.index(1)
        image.insert_path(path, None, 0)
        style = bottom if op == 1 else top
        result = new_layer_from_path(image, path, style, style.get_name(), position_layer=top)

    for l in layers:
        image.remove_layer(l)
    remove_paths(image, temp)
    image.set_selected_layers([result])
    return None


def owner_layer(image, piece, layers):
    """Le calque le plus haut qui couvre l'essentiel du morceau (son style)."""
    info = call("chopgimp-path-info", path=piece)
    if info is None:
        return layers[0]
    area = max(1.0, info.index(2))
    for l in layers:
        res = call("chopgimp-path-boolean", paths=[piece, l.get_path()], operation=2)
        inter = res.index(1) if res else None
        if inter is None:
            continue
        image.insert_path(inter, None, 0)
        info = call("chopgimp-path-info", path=inter)
        image.remove_path(inter)
        if info is not None and info.index(2) > 0.5 * area:
            return l
    return layers[0]


# ─── Contours ───────────────────────────────────────────────────────────

JOINS = ["Angle", "Arrondi", "Biseau"]
CAPS = ["Plate", "Arrondie", "Carrée"]


def replace_layer_path(image, layer, path, name=None):
    image.insert_path(path, None, 0)
    nl = new_layer_from_path(image, path, layer, name or layer.get_name())
    image.remove_layer(layer)
    return nl


def contour_objects(image, layer, name, A):
    """Contours sur un calque à plusieurs objets : chacun garde son style.
    → None (un seul objet simple : comme avant), sinon le nombre d'objets."""
    def one(path, e, clip):
        if name == "chopgimp-contour-close":
            newp = Gimp.Path.new(image, path.get_name())
            for sid in path.get_strokes():
                t, pts, _closed = path.stroke_get_points(sid)
                newp.stroke_new_from_points(t, pts, True)
            return newp
        if name == "chopgimp-contour-outline":
            if clip:
                return path
            strokes = [s for s in e.findall("stroke") if s.get("type") != "none"]
            width = max(float(s.get("width", "1")) for s in strokes) if strokes else A("width")
            res = call("chopgimp-path-outline", path=path, width=width, join=int(A("join")),
                       cap=int(A("cap")))
            if res and res.index(1) and strokes:
                # le contour devient une forme pleine de sa couleur
                fill = {k: v for k, v in strokes[-1].attrib.items()
                        if k not in ("width", "follow-fill", "align", "cap", "join", "miter", "dash", "dash-offset",
                                     "profile", "stroke-gradient") and not k.startswith("arrow")}
                kids = list(strokes[-1])
                pos = list(e).index((e.findall("fill") + e.findall("stroke"))[0])
                for old in e.findall("fill") + e.findall("stroke"):
                    e.remove(old)
                new = e.makeelement("fill", fill)
                new.extend(kids)
                e.insert(pos, new)
                e.set("fill-rule", "nonzero")
        elif name == "chopgimp-contour-offset":
            res = call("chopgimp-path-offset", path=path, distance=A("distance"), join=int(A("join")))
        elif name == "chopgimp-contour-simplify":
            res = call("chopgimp-path-simplify", path=path, tolerance=A("tolerance"))
        elif name == "chopgimp-contour-round":
            res = call("chopgimp-path-round-corners", path=path, radius=A("radius"),
                       **{"selected-only": False})
        else:
            res = call("chopgimp-path-reverse", path=path)
        if res is None:
            raise RuntimeError("le calcul a échoué pour « %s »" % path.get_name())
        return res.index(1)
    # l'épaisseur d'un contour suit la transformation de son objet
    return vobjects_edit_paths(image, layer, one, local=name == "chopgimp-contour-outline")


def contour(image, drawables, name, A):
    layers = vector_layers(drawables)
    if not layers:
        path, _ = target_path(image, drawables)
        if path is None:
            return "Sélectionnez une forme (calque vectoriel) ou un chemin."
        items = [(path, None)]
    else:
        items = [(l.get_path(), l) for l in layers]

    results, report = [], []
    for path, layer in items:
        if layer:
            try:
                n = contour_objects(image, layer, name, A)
            except RuntimeError as e:
                return "Contours : %s." % e
            if n == 0:
                return "Le résultat est vide."
            if n:
                results.append(layer)
                continue
        if name == "chopgimp-contour-offset":
            res = call("chopgimp-path-offset", path=path, distance=A("distance"), join=int(A("join")))
        elif name == "chopgimp-contour-outline":
            width = layer.get_stroke_width() if layer and layer.get_enable_stroke() else A("width")
            res = call("chopgimp-path-outline", path=path, width=width, join=int(A("join")),
                       cap=int(A("cap")))
        elif name == "chopgimp-contour-simplify":
            info = call("chopgimp-path-info", path=path)
            before = info.index(1) if info else 0
            res = call("chopgimp-path-simplify", path=path, tolerance=A("tolerance"))
            if res and res.index(1) and info:
                # (le chemin résultat n'est inséré qu'une fois, plus bas)
                info = call("chopgimp-path-info", path=res.index(1))
                if info:
                    report.append("%d → %d nœuds" % (before, info.index(1)))
        elif name == "chopgimp-contour-round":
            res = call("chopgimp-path-round-corners", path=path, radius=A("radius"),
                       **{"selected-only": False})
        elif name == "chopgimp-contour-reverse":
            res = call("chopgimp-path-reverse", path=path)
        else:  # fermer
            res = None
            newp = Gimp.Path.new(image, path.get_name())
            for sid in path.get_strokes():
                t, pts, closed = path.stroke_get_points(sid)
                newp.stroke_new_from_points(t, pts, True)
            if layer:
                results.append(replace_layer_path(image, layer, newp))
            else:
                image.insert_path(newp, None, 0)
            continue

        if not res or not res.index(1):
            return "Le résultat est vide."
        newp = res.index(1)
        if layer:
            # lu avant de remplacer : l'ancien calque est retiré de l'image
            stroke_color = layer.get_stroke_color() if layer.get_enable_stroke() else None
            nl = replace_layer_path(image, layer, newp)
            if name == "chopgimp-contour-outline" and stroke_color is not None:
                # le contour devient une forme pleine de la couleur du contour
                nl.set_enable_fill(True)
                nl.set_fill_color(stroke_color)
                nl.set_enable_stroke(False)
                nl.refresh()
            results.append(nl)
        else:
            image.insert_path(newp, None, 0)

    if results:
        image.set_selected_layers(results)
    if report:
        Gimp.message("Simplifier : " + ", ".join(report))
    return None


# ─── Nœuds ──────────────────────────────────────────────────────────────

NODE_OPS = {
    "chopgimp-nodes-corner": 0, "chopgimp-nodes-smooth": 1, "chopgimp-nodes-symmetric": 2,
    "chopgimp-nodes-auto": 3, "chopgimp-nodes-line": 4, "chopgimp-nodes-curve": 5,
    "chopgimp-nodes-align-left": 6, "chopgimp-nodes-align-hcenter": 7,
    "chopgimp-nodes-align-right": 8, "chopgimp-nodes-align-top": 9,
    "chopgimp-nodes-align-vcenter": 10, "chopgimp-nodes-align-bottom": 11,
    "chopgimp-nodes-distribute-h": 12, "chopgimp-nodes-distribute-v": 13,
    "chopgimp-nodes-delete": 14, "chopgimp-nodes-join": 15, "chopgimp-nodes-break": 16,
    "chopgimp-nodes-round": 17, "chopgimp-nodes-select-all": 18,
}
NODE_LABELS = {
    "chopgimp-nodes-corner": "Nœud angulaire", "chopgimp-nodes-smooth": "Nœud doux",
    "chopgimp-nodes-symmetric": "Nœud symétrique", "chopgimp-nodes-auto": "Nœud automatique",
    "chopgimp-nodes-line": "Segments en lignes", "chopgimp-nodes-curve": "Segments en courbes",
    "chopgimp-nodes-align-left": "Aligner à gauche", "chopgimp-nodes-align-hcenter": "Aligner au centre (vertical)",
    "chopgimp-nodes-align-right": "Aligner à droite", "chopgimp-nodes-align-top": "Aligner en haut",
    "chopgimp-nodes-align-vcenter": "Aligner au centre (horizontal)", "chopgimp-nodes-align-bottom": "Aligner en bas",
    "chopgimp-nodes-distribute-h": "Répartir horizontalement", "chopgimp-nodes-distribute-v": "Répartir verticalement",
    "chopgimp-nodes-delete": "Supprimer en gardant la forme", "chopgimp-nodes-join": "Joindre deux extrémités",
    "chopgimp-nodes-break": "Couper aux nœuds", "chopgimp-nodes-round": "Arrondir les coins…",
    "chopgimp-nodes-select-all": "Sélectionner tous les nœuds",
}


def nodes(image, drawables, name, value):
    path, _ = target_path(image, drawables)
    if path is None:
        return "Sélectionnez une forme (calque vectoriel) ou un chemin."
    res = call("chopgimp-path-nodes", path=path, operation=NODE_OPS[name], value=float(value))
    if res and not res.index(1) and name != "chopgimp-nodes-select-all":
        Gimp.message("Sélectionnez d'abord des nœuds avec l'outil Sélection directe (A) : "
                     "clic, Maj+clic ou cadre.")
    return None


# ─── Effets vivants ─────────────────────────────────────────────────────
# (clé, libellé, [(paramètre, libellé, min, max, défaut)], forme pleine ?)
EFFECTS = [
    ("taper", "Effilé", [("width", "Épaisseur", 0.5, 500, 12), ("start", "Effilé au début (0-1)", 0, 1, 0.2),
                         ("end", "Effilé à la fin (0-1)", 0, 1, 0.2)], True),
    ("powerstroke", "Épaisseur variable", [("width", "Épaisseur", 0.5, 500, 12),
                                           ("widths", "Profil (position:épaisseur, …)", None, None,
                                            "0:2,0.5:24,1:2")], True),
    ("zigzag", "Zigzag", [("size", "Amplitude", 0, 500, 8), ("ridges", "Nombre de dents", 2, 400, 24),
                          ("smooth", "Vagues arrondies (0/1)", 0, 1, 0)], False),
    ("wave", "Ondulation", [("size", "Amplitude", 0, 500, 8), ("wavelength", "Longueur d'onde", 4, 2000, 60)], False),
    ("roughen", "Rugosité", [("size", "Amplitude", 0, 200, 4), ("detail", "Détail", 1, 100, 20),
                             ("seed", "Variante", 0, 99999, 1)], False),
    ("twist", "Torsion", [("angle", "Angle (°)", -720, 720, 90)], False),
    ("pucker", "Contracter / dilater", [("amount", "Contracter (−) / dilater (+) %", -100, 100, 30)], False),
    ("bend", "Courbure", [("angle", "Angle de l'arc (°)", -360, 360, 60)], False),
    ("envelope", "Enveloppe", [("tl-x", "Haut gauche x", -2000, 2000, 0), ("tl-y", "Haut gauche y", -2000, 2000, 0),
                               ("tr-x", "Haut droit x", -2000, 2000, 0), ("tr-y", "Haut droit y", -2000, 2000, 0),
                               ("br-x", "Bas droit x", -2000, 2000, 0), ("br-y", "Bas droit y", -2000, 2000, 0),
                               ("bl-x", "Bas gauche x", -2000, 2000, 0), ("bl-y", "Bas gauche y", -2000, 2000, 0)],
     False),
    ("pattern", "Motif le long du chemin", [("pattern-tattoo", "Motif (calque vectoriel)", "layer", None, 0),
                                            ("spacing", "Espacement", 0, 1000, 4),
                                            ("repeat", "Répéter (0/1)", 0, 1, 1)], False),
    ("along", "Suivre un chemin", [("spine-tattoo", "Chemin à suivre (calque vectoriel)", "layer", None, 0)],
     False),
    ("offset", "Décalage", [("distance", "Distance (px, − pour rétrécir)", -500, 500, 6)], False),
    ("round", "Coins arrondis", [("radius", "Rayon", 0, 1000, 12)], False),
]
EFFECT_BY_KEY = {e[0]: e for e in EFFECTS}
# faits ailleurs (Objet > Distorsion, poignées d'angle) : gardés tels quels,
# sans réglages ici
OTHER_EFFECTS = {"distort": "Distorsion", "corners": "Angles dynamiques"}


def effect_def(key):
    return EFFECT_BY_KEY.get(key) or (key, OTHER_EFFECTS.get(key, key), [], False)


# 4.5.0 : les effets vivants sont ceux des OBJETS sélectionnés (tous les
# objets du calque sans sélection) : chopgimp-vobjects-query « lpe-get »,
# chopgimp-vobjects-command « lpe-set:… ». Le parasite de calque
# « chopgimp-lpe » des anciens fichiers est lu par ChopGimp et passe dans les
# objets à la première modification. Sans objets vectoriels
# (CHOPGIMP_NO_VOBJECTS=1), le parasite du calque comme avant.

def objects_mode(image, layer):
    return bool(vobjects_query(image, layer, "lpe-count"))


def lpe_text(effects):
    text = ""
    for i, e in enumerate(effects):
        text += "[%d]\n" % i + "".join("%s=%s\n" % (k, v) for k, v in e.items())
    return text


def read_lpe(layer, image=None):
    if image is not None and objects_mode(image, layer):
        text = vobjects_query(image, layer, "lpe-get") or ""
    else:
        text = get_parasite_text(layer, LPE_PARASITE)
    if text is None:
        return []
    kf = GLib.KeyFile.new()
    try:
        kf.load_from_data(text, len(text.encode("utf-8")), GLib.KeyFileFlags.NONE)
    except Exception:
        return []
    out = []
    groups = sorted(kf.get_groups()[0], key=lambda g: int(g) if g.isdigit() else 0)
    for g in groups:
        e = {k: kf.get_value(g, k) for k in kf.get_keys(g)[0]}
        if "type" in e:
            out.append(e)
    return out


def write_lpe(layer, effects, image=None):
    if image is not None and objects_mode(image, layer):
        vobjects_command(image, layer, "lpe-set:" + lpe_text(effects))
        Gimp.displays_flush()
        return
    if not effects:
        try:
            layer.detach_parasite(LPE_PARASITE)
        except Exception:
            pass
    else:
        text = ""
        for i, e in enumerate(effects):
            text += "[%d]\n" % i + "".join("%s=%s\n" % (k, v) for k, v in e.items())
        # 1 = persistant (dans le XCF), 2 = annulable
        set_parasite_text(layer, LPE_PARASITE, text, 3)
    layer.refresh()
    Gimp.displays_flush()


def restore_lpe(layer, original, before, image):
    """« Annuler » : rien si rien n'a changé, sinon l'état d'ouverture."""
    if before:
        now = call("chopgimp-vobjects-get-xml", layer=layer)
        if now is not None and now.index(1) != before:
            call("chopgimp-vobjects-set-xml", layer=layer, xml=before)
            Gimp.displays_flush()
    elif read_lpe(layer, image) != original:
        write_lpe(layer, original, image)


def effects_dialog(image, layer):
    GimpUi.init("chopgimp_vector")
    objects = objects_mode(image, layer)
    # les objets tels quels : « Annuler » rend à chacun ses propres effets
    before = call("chopgimp-vobjects-get-xml", layer=layer) if objects else None
    before = before.index(1) if before is not None else None
    original = read_lpe(layer, image)
    effects = [dict(e) for e in original]
    # réglages de fond / contour que « Ajouter l'effet » peut modifier
    style = (layer.get_enable_fill(), layer.get_fill_color(), layer.get_enable_stroke())
    others = [l for l in walk_layers(image.get_layers())
              if isinstance(l, Gimp.VectorLayer) and l != layer]

    title = "Effets vivants — " + layer.get_name() + (" (objets sélectionnés)" if objects else "")
    dialog = GimpUi.Dialog(title=title, role="chopgimp-lpe", modal=True)
    dialog.add_button("_Annuler", Gtk.ResponseType.CANCEL)
    dialog.add_button("_OK", Gtk.ResponseType.OK)
    dialog.set_default_size(520, 420)
    box = dialog_box(dialog)

    intro = Gtk.Label(label="Les effets s'appliquent au rendu des objets sélectionnés (tous les objets "
                            "du calque sans sélection) : le chemin reste modifiable nœud par nœud "
                            "(outil Sélection directe, A) et l'effet suit en direct. Aussi dans le "
                            "panneau Aspect (fx).", wrap=True, xalign=0)
    intro.get_style_context().add_class("dim-label")
    box.pack_start(intro, False, False, 0)

    add_row = Gtk.Box(spacing=6)
    combo = Gtk.ComboBoxText()
    for key, label, _, _ in EFFECTS:
        combo.append(key, label)
    combo.set_active(0)
    add_btn = Gtk.Button(label="Ajouter l'effet")
    add_row.pack_start(combo, True, True, 0)
    add_row.pack_start(add_btn, False, False, 0)
    box.pack_start(add_row, False, False, 0)

    scroller = Gtk.ScrolledWindow(vexpand=True, shadow_type=Gtk.ShadowType.IN)
    scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    listbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin=6)
    scroller.add(listbox)
    box.pack_start(scroller, True, True, 0)

    pending = [0]

    def apply_now():
        pending[0] = 0
        write_lpe(layer, effects, image)
        return False

    def changed(*_):
        if pending[0]:
            GLib.source_remove(pending[0])
        pending[0] = GLib.timeout_add(150, apply_now)

    def rebuild():
        for child in listbox.get_children():
            listbox.remove(child)
        for idx, e in enumerate(effects):
            key, label, params, _ = effect_def(e["type"])
            # cadre GIMP : titre = case « effet actif » + boutons d'ordre
            inner = vbox()
            on = Gtk.CheckButton()
            on.add(Gtk.Label(label="<b>%s</b>" % GLib.markup_escape_text(label), use_markup=True))
            on.set_active(e.get("enabled", "1") != "0")
            inner.set_sensitive(on.get_active())
            on.connect("toggled", lambda w, e=e, inner=inner: (
                e.__setitem__("enabled", "1" if w.get_active() else "0"),
                inner.set_sensitive(w.get_active()), changed()))
            header = Gtk.Box(spacing=6)
            header.pack_start(on, True, True, 0)
            tools = Gtk.Box(spacing=2)
            for icon, tip, fn in [("go-up-symbolic", "Monter", lambda i=idx: move(i, -1)),
                                  ("go-down-symbolic", "Descendre", lambda i=idx: move(i, 1)),
                                  ("edit-delete-symbolic", "Supprimer l'effet", lambda i=idx: remove(i))]:
                b = Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.MENU)
                b.set_relief(Gtk.ReliefStyle.NONE)
                b.set_tooltip_text(tip)
                b.connect("clicked", lambda w, fn=fn: fn())
                tools.pack_start(b, False, False, 0)
            header.pack_end(tools, False, False, 0)
            fr = GimpUi.Frame.new(None)
            fr.set_label_widget(header)
            fr.add(inner)
            for pk, plabel, lo, hi, default in params:
                value = e.get(pk, str(default))
                if lo == "layer":
                    w = Gtk.ComboBoxText()
                    w.append("0", "(choisir un calque)")
                    for l in others:
                        w.append(str(l.get_tattoo()), l.get_name())
                    if not w.set_active_id(str(value)):
                        w.set_active(0)
                    w.connect("changed", lambda w, e=e, pk=pk: (e.__setitem__(pk, w.get_active_id() or "0"),
                                                                changed()))
                    w = form_grid([(plabel, w)])
                elif lo is None:
                    w = Gtk.Entry(text=str(value), hexpand=True)
                    w.connect("changed", lambda w, e=e, pk=pk: (e.__setitem__(pk, w.get_text()), changed()))
                    w = form_grid([(plabel, w)])
                else:
                    step = 0.05 if hi <= 1 else 1
                    adj = Gtk.Adjustment(value=float(value), lower=lo, upper=hi,
                                         step_increment=step, page_increment=step * 10)
                    w = spin_scale(adj, plabel, digits=2 if hi <= 1 else 0,
                                   gamma=2.0 if lo >= 0 and hi - lo > 200 else None)
                    w.connect("value-changed",
                              lambda w, e=e, pk=pk: (e.__setitem__(pk, "%g" % w.get_value()), changed()))
                inner.pack_start(w, False, False, 0)
            listbox.pack_start(fr, False, False, 0)
        listbox.show_all()

    def move(i, d):
        j = i + d
        if 0 <= j < len(effects):
            effects[i], effects[j] = effects[j], effects[i]
            rebuild()
            changed()

    def remove(i):
        del effects[i]
        rebuild()
        changed()

    def add(_):
        key = combo.get_active_id()
        _, _, params, shape = EFFECT_BY_KEY[key]
        if objects and shape:
            # l'effet fait une forme pleine : ChopGimp passe le contour en fond
            if pending[0]:
                GLib.source_remove(pending[0])
                apply_now()
            vobjects_command(image, layer, "lpe-add:type=" + key)
            effects[:] = read_lpe(layer, image)
            Gimp.displays_flush()
            rebuild()
            return
        e = {"type": key, "enabled": "1"}
        for pk, _, lo, hi, default in params:
            e[pk] = str(default)
        if shape and layer.get_enable_stroke() and not layer.get_enable_fill():
            # un tracé à épaisseur variable devient une forme pleine
            layer.set_enable_fill(True)
            layer.set_fill_color(layer.get_stroke_color())
            layer.set_enable_stroke(False)
            if "width" in e:
                e["width"] = "%g" % max(1.0, layer.get_stroke_width() * 3)
        effects.append(e)
        rebuild()
        changed()

    add_btn.connect("clicked", add)
    rebuild()
    dialog.show_all()
    resp = dialog.run()
    if pending[0]:
        GLib.source_remove(pending[0])
    if resp != Gtk.ResponseType.OK and not objects:
        layer.set_enable_fill(style[0])
        layer.set_fill_color(style[1])
        layer.set_enable_stroke(style[2])
    if resp == Gtk.ResponseType.OK:
        if read_lpe(layer, image) != effects:
            write_lpe(layer, effects, image)
    else:
        restore_lpe(layer, original, before, image)
    dialog.destroy()


# ─── Déclaration des procédures ─────────────────────────────────────────

PROCS = {}
for name, op in PF_OPS.items():
    PROCS[name] = ({0: "Réunir", 1: "Soustraire la forme du dessus", 2: "Intersection",
                    3: "Exclure le chevauchement", 4: "Diviser"}[op], [PF, PF_L], [])
PROCS.update({
    "chopgimp-contour-offset": ("Décaler…", [CT, CT_L],
                                [("double", "distance", "Distance (px, − pour rétrécir)", -2000, 2000, 6),
                                 ("choice", "join", "Jointure", JOINS, None, 1)]),
    "chopgimp-contour-outline": ("Vectoriser le contour…", [CT, CT_L],
                                 [("double", "width", "Épaisseur (si le calque n'a pas de contour)", 0.1, 2000, 4),
                                  ("choice", "join", "Jointure", JOINS, None, 0),
                                  ("choice", "cap", "Extrémités", CAPS, None, 0)]),
    "chopgimp-contour-simplify": ("Simplifier…", [CT, CT_L],
                                  [("double", "tolerance", "Tolérance (px)", 0.1, 100, 2)]),
    "chopgimp-contour-round": ("Arrondir les coins…", [CT, CT_L],
                               [("double", "radius", "Rayon (px)", 0, 2000, 12)]),
    "chopgimp-contour-reverse": ("Inverser le sens", [CT, CT_L], []),
    "chopgimp-contour-close": ("Fermer les chemins", [CT, CT_L], []),
    "chopgimp-path-effects-dialog": ("Effets vivants…", [TRACE, TRACE_L], []),
})
for name, label in NODE_LABELS.items():
    args = [("double", "radius", "Rayon (px)", 0, 2000, 12)] if name == "chopgimp-nodes-round" else []
    PROCS[name] = (label, [ND], args)


class ChopGimpVector(Gimp.PlugIn):

    def do_query_procedures(self):
        return list(PROCS)

    def do_set_i18n(self, name):
        return False

    def do_create_procedure(self, name):
        label, paths, args = PROCS[name]
        p = Gimp.ImageProcedure.new(self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        p.set_image_types("*")
        p.set_attribution(AUTHOR, AUTHOR, YEAR)
        p.set_menu_label(label)
        for path in paths:
            if path:
                p.add_menu_path(path)
        p.set_documentation(label.rstrip("…"), label.rstrip("…"), name)
        p.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE |
                               Gimp.ProcedureSensitivityMask.DRAWABLES |
                               Gimp.ProcedureSensitivityMask.NO_DRAWABLES)
        for kind, key, nick, lo, hi, default in args:
            if kind == "double":
                p.add_double_argument(key, nick, nick, lo, hi, default, GObject.ParamFlags.READWRITE)
            elif kind == "choice":
                ch = Gimp.Choice.new()
                for i, l in enumerate(lo):
                    ch.add(str(i), i, l, "")
                p.add_choice_argument(key, nick, nick, ch, str(default), GObject.ParamFlags.READWRITE)
        return p

    def run(self, procedure, run_mode, image, drawables, config, data):
        name = procedure.get_name()
        args = PROCS[name][2]

        if run_mode == Gimp.RunMode.INTERACTIVE and args:
            GimpUi.init("chopgimp_vector")
            dialog = GimpUi.ProcedureDialog.new(procedure, config, PROCS[name][0].rstrip("…"))
            dialog.fill(None)
            if not dialog.run():
                dialog.destroy()
                return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, GLib.Error())
            dialog.destroy()

        def A(k):
            v = config.get_property(k)
            return int(v) if isinstance(v, str) and v.isdigit() else v

        image.undo_group_start()
        try:
            if name in PF_OPS:
                msg = pathfinder(image, drawables, PF_OPS[name])
            elif name.startswith("chopgimp-contour-"):
                msg = contour(image, drawables, name, A)
            elif name in NODE_OPS:
                msg = nodes(image, drawables, name, A("radius") if args else 0)
            elif name == "chopgimp-path-effects-dialog":
                layers = vector_layers(drawables)
                if not layers:
                    msg = "Sélectionnez une forme (calque vectoriel)."
                elif run_mode != Gimp.RunMode.INTERACTIVE:
                    msg = None
                else:
                    effects_dialog(image, layers[0])
                    msg = None
            else:
                msg = "Procédure inconnue."
        finally:
            image.undo_group_end()
            Gimp.displays_flush()

        return fail(procedure, msg) if msg else ok(procedure)


if __name__ == "__main__":
    Gimp.main(ChopGimpVector.__gtype__, sys.argv)
