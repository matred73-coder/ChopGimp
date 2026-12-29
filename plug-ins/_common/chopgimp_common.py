# -*- coding: utf-8 -*-
"""
ChopGimp — fonctions communes aux plug-ins (plug-ins/_common).

Ce n'est pas un plug-in : tools/install_data.sh copie ce fichier dans le
dossier de chaque plug-in installé, à côté de son script. Le dossier du
plug-in étant dans sys.path quand GIMP le lance, on l'importe simplement :

    from chopgimp_common import ok, fail, srgb, …

  ok / fail                 valeurs de retour d'une procédure
  srgb                      couleur sRGB (0..1) → Gegl.Color
  pdb_run / pdb_call        lancer une procédure de la PDB
  walk_layers               tous les calques, groupes compris
  parasite_*                parasites (texte, JSON) lus et écrits
  copy_vector_style         style complet d'un calque vectoriel
  remove_layer_and_paths    retirer un calque sans laisser de chemin orphelin
  vobjects_edit_paths       refaire les tracés d'un calque à plusieurs objets
  no_leftovers              rien d'ajouté ne reste si le bloc échoue
  free_path                 nom de fichier libre dans un dossier d'export
"""
import contextlib
import json
import os

import gi
gi.require_version("Gimp", "3.0")
gi.require_version("Gegl", "0.4")
from gi.repository import Gimp, Gegl, GLib


# ─── retour des procédures ──────────────────────────────────────────────

def ok(procedure):
    return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, GLib.Error())


def fail(procedure, msg):
    return procedure.new_return_values(
        Gimp.PDBStatusType.EXECUTION_ERROR,
        GLib.Error.new_literal(GLib.quark_from_string("chopgimp"), msg, 0))


# ─── couleurs ───────────────────────────────────────────────────────────

def srgb(r, g, b, a=1.0):
    """Couleur sRGB (0..1, comme Gdk.RGBA ou Photoshop) → Gegl.Color.
    set_rgba() seul attendrait du RGB linéaire et éclaircirait la couleur :
    on précise l'espace (None = sRGB, valeurs non linéaires)."""
    c = Gegl.Color.new("black")
    c.set_rgba_with_space(r, g, b, a, None)
    return c


# ─── PDB ────────────────────────────────────────────────────────────────

def pdb_run(name, **kw):
    """Lance la procédure name (les listes vont dans des tableaux d'objets,
    ex. paths=[…]). → résultat brut, ou None si la procédure est absente.
    (Gimp.get_pdb() n'est valable qu'une fois le plug-in lancé.)"""
    proc = Gimp.get_pdb().lookup_procedure(name)
    if proc is None:
        return None
    cfg = proc.create_config()
    for k, v in kw.items():
        if isinstance(v, (list, tuple)):
            cfg.set_core_object_array(k, v)
        else:
            cfg.set_property(k, v)
    return proc.run(cfg)


def pdb_call(name, **kw):
    """Comme pdb_run, mais None aussi quand la procédure échoue."""
    res = pdb_run(name, **kw)
    if res is None or res.index(0) != Gimp.PDBStatusType.SUCCESS:
        return None
    return res


# ─── objets vectoriels (4.5.0) ──────────────────────────────────────────
# Les commandes d'objets agissent sur le calque vectoriel sélectionné seul :
# @layer devient le calque sélectionné (l'appelant remet la sélection).

def vobjects_command(image, layer, cmd):
    """chopgimp-vobjects-command sur @layer ; vrai si quelque chose a changé."""
    if layer is not None:
        image.set_selected_layers([layer])
    res = pdb_call("chopgimp-vobjects-command", image=image, command=cmd)
    return bool(res is not None and res.index(1))


def vobjects_query(image, layer, query):
    """chopgimp-vobjects-query sur @layer ; None si indisponible."""
    if layer is not None:
        image.set_selected_layers([layer])
    res = pdb_call("chopgimp-vobjects-query", image=image, query=query)
    return None if res is None else res.index(1)


def _mat_mul(a, b):
    """b puis a (matrices « a b c d e f » du SVG)."""
    return (a[0] * b[0] + a[2] * b[1], a[1] * b[0] + a[3] * b[1],
            a[0] * b[2] + a[2] * b[3], a[1] * b[2] + a[3] * b[3],
            a[0] * b[4] + a[2] * b[5] + a[4], a[1] * b[4] + a[3] * b[5] + a[5])


def _mat_points(m, pts):
    out = []
    for x, y in zip(pts[0::2], pts[1::2]):
        out += [m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]]
    return out


def _d_strokes(d):
    """« d » du XML des objets (M, C et Z absolus) → [(points de contrôle
    entrée-ancre-sortie, fermé)]. ValueError : autre forme."""
    out = []
    for sub in d.split("M")[1:]:
        closed = sub.rstrip().endswith("Z")
        v = [float(t) for t in sub.replace("Z", " ").replace("C", " ").split()]
        if len(v) < 2 or (len(v) - 2) % 6:
            raise ValueError("tracé inattendu")
        pts = v[:2] + v
        if closed and len(v) > 2:       # la dernière courbe revient au départ
            pts = pts[-4:-2] + pts[2:-4]
        else:
            pts = pts + v[-2:]
        out.append((pts, closed))
    return out


def _strokes_d(strokes):
    out = []
    for pts, closed in strokes:
        num = ["%.9g" % v for v in pts]
        n = len(num) // 6
        s = "M %s %s" % tuple(num[2:4])
        for k in range(1, n):
            s += " C " + " ".join(num[6 * k - 2:6 * k + 4])
        if closed:
            s += " C %s Z" % " ".join(num[-2:] + num[:4])
        out.append(s)
    return " ".join(out)


def vobjects_edit_paths(image, layer, func, local=False):
    """Refait les tracés d'un calque à plusieurs objets, sur place : chaque
    objet garde son style, ses effets et son nom.
    func(chemin inséré, élément XML, forme de découpe ?) → chemin résultat
    (pas inséré), le même chemin (inchangé) ou None (tracé vide : objet
    retiré). Coordonnées de l'image, ou de l'objet avec local.
    → None : calque à un seul objet simple (l'appelant fait comme avant),
    sinon le nombre d'objets restants (0 : rien n'est changé)."""
    import xml.etree.ElementTree as ET
    res = pdb_call("chopgimp-vobjects-get-xml", layer=layer)
    try:
        root = ET.fromstring(res.index(1))
        top = root.find("group")
        paths = list(top.iter("path"))
        if len(paths) < 2 and not any(e.tag in ("lpe", "rfx", "group") or
                                      e.get("type", "color") not in ("color", "none")
                                      for e in top.iter() if e is not top) and \
                all(len(p.findall(k)) < 2 for p in paths for k in ("fill", "stroke")):
            return None
        strokes = {p: _d_strokes(p.get("d") or "") for p in paths}
    except Exception:           # objets indisponibles
        return None
    left = 0

    def edit(parent, m):
        nonlocal left
        kids = parent.findall("path") + parent.findall("group")
        last = [e for e in parent if e.tag in ("path", "group")][-1:]
        for e in kids:
            t = e.get("transform")
            wm = _mat_mul(m, tuple(float(v) for v in t.split())) if t else m
            if e.tag == "group":
                edit(e, wm)
                continue
            clip = parent.get("clip") == "1" and e is last[0]
            k = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0) if local else wm
            det = k[0] * k[3] - k[1] * k[2]
            if abs(det) < 1e-12 or not strokes[e]:
                left += 1
                continue
            src = Gimp.Path.new(image, e.get("name") or "Tracé")
            for pts, closed in strokes[e]:
                src.stroke_new_from_points(Gimp.PathStrokeType.BEZIER, _mat_points(k, pts), closed)
            image.insert_path(src, None, -1)
            new = None
            try:
                new = func(src, e, clip)
                if new is not None and new is not src:
                    image.insert_path(new, None, -1)
                    inv = (k[3] / det, -k[1] / det, -k[2] / det, k[0] / det,
                           (k[2] * k[5] - k[3] * k[4]) / det, (k[1] * k[4] - k[0] * k[5]) / det)
                    done = []
                    for sid in new.get_strokes():
                        _t, pts, closed = new.stroke_get_points(sid)
                        done.append((_mat_points(inv, pts), closed))
                    e.set("d", _strokes_d(done))
            finally:
                image.remove_path(src)
                if new is not None and new is not src:
                    image.remove_path(new)
            if new is None or not e.get("d"):
                if clip:                # sans sa découpe, le groupe montrerait tout
                    e.set("d", _strokes_d(strokes[e]))
                else:
                    parent.remove(e)
                    continue
            e.attrib.pop("d-effective", None)
            left += 1

    edit(top, (1.0, 0.0, 0.0, 1.0, 0.0, 0.0))
    if left:
        for g in top.iter("group"):     # une occurrence modifiée n'en est plus une
            g.attrib.pop("symbol", None)
        res = pdb_call("chopgimp-vobjects-set-xml", layer=layer,
                       xml=ET.tostring(root, encoding="unicode"))
        if res is None or not res.index(1):
            raise RuntimeError("les objets vectoriels n'ont pas pu être remplacés")
    return left


# ─── fichiers ───────────────────────────────────────────────────────────

def free_path(folder, stem, ext):
    """Chemin qui n'existe pas encore : un original n'est jamais écrasé."""
    path, i = os.path.join(folder, "%s.%s" % (stem, ext)), 2
    while os.path.lexists(path):
        path = os.path.join(folder, "%s (%d).%s" % (stem, i, ext))
        i += 1
    return path


# ─── calques ────────────────────────────────────────────────────────────

@contextlib.contextmanager
def no_leftovers(image):
    """Si le bloc échoue, retire les calques et tracés qu'il a ajoutés. Les
    originaux ne doivent être retirés qu'à la fin du bloc."""
    layers = {l.get_id() for l in walk_layers(image.get_layers())}
    paths = {p.get_id() for p in image.get_paths()}
    try:
        yield
    except Exception:
        for l in list(walk_layers(image.get_layers())):
            if l.get_id() not in layers and l.is_valid():
                image.remove_layer(l)
        for p in image.get_paths():
            if p.get_id() not in paths:
                image.remove_path(p)
        raise


def walk_layers(layers):
    """Chaque calque, puis le contenu des groupes (profondeur d'abord)."""
    for l in layers:
        yield l
        if isinstance(l, Gimp.GroupLayer):
            yield from walk_layers(l.get_children())


# ─── parasites ──────────────────────────────────────────────────────────
# Les données d'un parasite sont des octets SIGNÉS pour PyGObject
# (-128..127). Lecture : on accepte aussi des octets 0..255 (anciens
# parasites de chopgimp_fx) — sur le disque, ce sont les mêmes octets.

def parasite_encode(data):
    """str ou bytes → liste d'octets signés pour Gimp.Parasite.new."""
    if isinstance(data, str):
        data = data.encode("utf-8")
    return [b - 256 if b > 127 else b for b in data]


def parasite_decode(par):
    """Gimp.Parasite → bytes."""
    return bytes(b & 255 for b in par.get_data())


def get_parasite_text(item, name):
    """Texte UTF-8 du parasite name de item, ou None."""
    try:
        par = item.get_parasite(name)
    except Exception:
        par = None
    if par is None:
        return None
    try:
        return parasite_decode(par).decode("utf-8")
    except ValueError:
        return None


def set_parasite_text(item, name, text, flags=Gimp.PARASITE_PERSISTENT):
    # flags : 1 = persistant (enregistré dans le XCF), 2 = annulable
    item.attach_parasite(Gimp.Parasite.new(name, flags, parasite_encode(text)))


def get_parasite_json(item, name, default=None):
    text = get_parasite_text(item, name)
    if text is None:
        return default
    try:
        return json.loads(text)
    except ValueError:
        return default


def set_parasite_json(item, name, data, flags=Gimp.PARASITE_PERSISTENT):
    set_parasite_text(item, name, json.dumps(data), flags)


# ─── calques vectoriels ─────────────────────────────────────────────────

_VECTOR_STYLE = [("get_enable_fill", "set_enable_fill"), ("get_fill_color", "set_fill_color"),
                 ("get_enable_stroke", "set_enable_stroke"), ("get_stroke_color", "set_stroke_color"),
                 ("get_stroke_width", "set_stroke_width"),
                 ("get_stroke_width_unit", "set_stroke_width_unit"),
                 ("get_stroke_cap_style", "set_stroke_cap_style"),
                 ("get_stroke_join_style", "set_stroke_join_style"),
                 ("get_stroke_miter_limit", "set_stroke_miter_limit"),
                 ("get_stroke_dash_pattern", "set_stroke_dash_pattern"),
                 ("get_stroke_dash_offset", "set_stroke_dash_offset")]


def copy_vector_style(src, dst):
    """Fond, contour (couleur, épaisseur, extrémités, angles, tirets),
    opacité et mode de src vers dst (calques vectoriels)."""
    for getter, setter in _VECTOR_STYLE:
        try:
            value = getattr(src, getter)()
            if getter == "get_stroke_dash_pattern" and isinstance(value, tuple):
                value = value[-1]          # (ok, tirets)
            getattr(dst, setter)(value)
        except Exception:
            pass
    dst.set_opacity(src.get_opacity())
    dst.set_mode(src.get_mode())


def vector_paths(layer):
    """Chemins des calques vectoriels de layer (et de ses enfants)."""
    out = []
    if isinstance(layer, Gimp.VectorLayer):
        p = layer.get_path()
        if p is not None:
            out.append(p)
    if isinstance(layer, Gimp.GroupLayer):
        for c in layer.get_children():
            out += vector_paths(c)
    return out


def remove_unused_paths(image, paths):
    """Supprime ces chemins s'ils ne servent plus à aucun calque vectoriel."""
    if not paths:
        return
    used = set()
    for l in image.get_layers():
        used.update(p.get_id() for p in vector_paths(l))
    for p in paths:
        try:
            if p is not None and p.is_valid() and p.get_id() not in used:
                image.remove_path(p)
                used.add(p.get_id())
        except Exception:
            pass


def remove_layer_and_paths(image, layer):
    """Retire le calque et les chemins de ses calques vectoriels : GIMP les
    laisse dans l'image (chemins orphelins), sauf s'ils servent encore à un
    autre calque vectoriel."""
    paths = vector_paths(layer)
    image.remove_layer(layer)
    remove_unused_paths(image, paths)


# ─── dialogues : les widgets de GIMP ────────────────────────────────────
# Mêmes widgets et mêmes marges que les dialogues des filtres de GIMP :
# GimpSpinScale (libellé dans la glissière), GimpColorButton, GimpFrame
# (titre en gras), bordure 12 px, espacement 6 px. GimpUi / Gtk ne sont
# importés qu'à l'appel (les plug-ins sans dialogue ne les chargent pas).

def _ui():
    gi.require_version("GimpUi", "3.0")
    gi.require_version("Gtk", "3.0")
    from gi.repository import GimpUi, Gtk
    return GimpUi, Gtk


def dialog_box(dialog, spacing=6):
    """Boîte verticale principale (bordure 12, espacement 6) placée dans la
    zone de contenu du dialogue, comme dans les dialogues de GIMP."""
    GimpUi, Gtk = _ui()
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)
    box.set_border_width(12)
    dialog.get_content_area().pack_start(box, True, True, 0)
    return box


def vbox(spacing=6):
    GimpUi, Gtk = _ui()
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)


_UNIT_SUFFIX = None


def _has_unit_suffix(GimpUi):
    """GimpSpinScale de ChopGimp : propriété « unit-suffix » (absente dans
    un GIMP classique)."""
    global _UNIT_SUFFIX
    if _UNIT_SUFFIX is None:
        try:
            _UNIT_SUFFIX = any(p.name == "unit-suffix"
                               for p in GimpUi.SpinScale.list_properties())
        except Exception:
            _UNIT_SUFFIX = False
    return _UNIT_SUFFIX


def spin_scale(adj, label, digits=0, limits=None, gamma=None, unit=None):
    """Glissière GIMP (GimpSpinScale) sur l'ajustement adj : le libellé est
    dans la barre. limits=(bas, haut) restreint la plage de la glissière
    (la saisie au clavier garde toute la plage de adj) ; gamma > 1 donne
    plus de précision vers le bas d'une plage large. unit (« px », « % »,
    « ° »…) s'affiche après la valeur ; le libellé peut le porter entre
    parenthèses (« Taille (%) ») : il en est retiré quand l'unité est
    affichée, gardé sinon (GIMP classique)."""
    GimpUi, Gtk = _ui()
    if unit and _has_unit_suffix(GimpUi):
        suffix = " (%s)" % unit
        if label.endswith(suffix):
            label = label[:-len(suffix)]
    else:
        unit = None
    sc = GimpUi.SpinScale.new(adj, label, digits)
    if unit:
        try:
            sc.set_property("unit-suffix", unit)
        except Exception:
            pass
    sc.set_hexpand(True)
    if limits is not None:
        lo = max(limits[0], adj.get_lower())
        hi = min(limits[1], adj.get_upper())
        if lo < hi:
            sc.set_scale_limits(lo, hi)
    if gamma is not None:
        sc.set_gamma(gamma)
    return sc


def color_button(title, rgb, width=60, height=20):
    """Bouton de couleur de GIMP (GimpColorButton) — rgb : sRGB 0..1."""
    GimpUi, Gtk = _ui()
    btn = GimpUi.ColorButton.new(title, width, height, srgb(*rgb[:3]),
                                 GimpUi.ColorAreaType.FLAT)
    return btn


def color_button_rgb(btn):
    """Couleur d'un GimpColorButton → (r, g, b) sRGB 0..1."""
    r, g, b, _a = btn.get_color().get_rgba_with_space(None)
    return (r, g, b)


def labeled(label, widget):
    """Ligne « libellé  widget » (couleur, liste…), libellé aligné à gauche."""
    GimpUi, Gtk = _ui()
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    lab = Gtk.Label(label=label, xalign=0.0)
    lab.set_mnemonic_widget(widget)
    row.pack_start(lab, False, False, 0)
    # bouton de couleur : taille fixe, à droite (comme dans les dialogues de GIMP)
    if isinstance(widget, GimpUi.ColorButton):
        row.pack_end(widget, False, False, 0)
    else:
        row.pack_start(widget, True, True, 0)
    return row


def form_grid(rows):
    """Grille « libellé | widget » alignée (comme gimp_grid_attach_aligned) ;
    rows : [(libellé, widget)] — libellé vide : le widget prend toute la
    ligne (case à cocher…)."""
    GimpUi, Gtk = _ui()
    grid = Gtk.Grid(column_spacing=6, row_spacing=6)
    for i, (label, widget) in enumerate(rows):
        widget.set_hexpand(True)
        if label:
            lab = Gtk.Label(label=label, xalign=0.0)
            lab.set_mnemonic_widget(widget)
            grid.attach(lab, 0, i, 1, 1)
            grid.attach(widget, 1, i, 1, 1)
        else:
            grid.attach(widget, 0, i, 2, 1)
    return grid


def frame(title, child=None):
    """GimpFrame : titre en gras, contenu en retrait (sans cadre dessiné)."""
    GimpUi, Gtk = _ui()
    fr = GimpUi.Frame.new(title)
    if child is not None:
        fr.add(child)
    return fr


def check_frame(label, active, child):
    """GimpFrame dont le titre est une case à cocher : le contenu n'est
    modifiable que si la case est cochée (comme les options d'outils de
    GIMP). → (frame, case)."""
    GimpUi, Gtk = _ui()
    check = Gtk.CheckButton(label=label)
    check.set_active(bool(active))
    fr = GimpUi.Frame.new(None)
    fr.set_label_widget(check)
    fr.add(child)
    child.set_sensitive(bool(active))
    check.connect("toggled", lambda w: child.set_sensitive(w.get_active()))
    return fr, check
