# -*- coding: utf-8 -*-
"""
ChopGimp 4.4.0 — mode BD (Filtres > BD, espace de travail BD).

  Nouvelle planche…     formats d'album (franco-belge, comics, manga, A4,
                        A5, strip, webtoon) : une planche = un plan de
                        travail avec fond perdu, marges (zone sûre) en
                        guides, cases prêtes et calques Croquis / Aplats /
                        Encrage / Lettrage
  Cases…                bandes de cases (« 3,2,3 » = 3 cases, puis 2,
                        puis 3) dans la sélection ou dans chaque planche,
                        avec gouttière et trait
  Bulle…                parole, pensée, cri, chuchotement, narration ;
                        queue orientée, texte dans le style de lettrage
  Onomatopée…           grand texte contourné (Bangers)
  Exporter les planches… PDF (une page par planche), CBZ (archive BD),
                        PNG / JPEG par planche, webtoon en tranches

Les styles de lettrage (BD — Dialogue, Cri, Pensée, Narration,
Onomatopée) sont ajoutés au panneau Styles de texte à la première planche.
"""
import math
import os
import shutil
import tempfile
import zipfile

import gi
gi.require_version("Gimp", "3.0")
gi.require_version("GimpUi", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("Gegl", "0.4")
from gi.repository import Gimp, GimpUi, Gegl, GLib, Gio, Gtk

from chopgimp_common import srgb as color, pdb_call, pdb_run, dialog_box, form_grid, free_path

MM = 25.4

# (clé, libellé, largeur mm, hauteur mm, fond perdu mm, marge mm, cases par défaut)
TEMPLATES = [
    ("fb", "Album franco-belge (24 × 32 cm)", 240, 320, 3, 12, "3,3,3,3"),
    ("comics", "Comics US (17 × 26 cm)", 168.3, 260.4, 3, 12, "2,3,2"),
    ("manga", "Manga (B6, 12,8 × 18,2 cm)", 128, 182, 3, 10, "2,1,2"),
    ("a4", "A4 (21 × 29,7 cm)", 210, 297, 3, 10, "3,3,3"),
    ("a5", "A5 (14,8 × 21 cm)", 148, 210, 3, 8, "2,2,2"),
    ("strip", "Strip (paysage 29,7 × 10,5 cm)", 297, 105, 3, 6, "4"),
    ("webtoon", "Webtoon (800 px de large, défilement vertical)", 0, 0, 0, 0, ""),
]
TPL = {t[0]: t for t in TEMPLATES}

LAYOUTS = [("3,3,3", "Gaufrier 3 × 3"), ("3,3,3,3", "4 bandes de 3"), ("2,3,2", "Classique 2-3-2"),
           ("2,2,2", "3 bandes de 2"), ("1,2,1", "Large-2-large"), ("2,1,2", "Manga 2-1-2"),
           ("1", "Pleine page"), ("", "Sans cases")]

STYLES = {
    # nom : (polices essayées, taille en pt à 300 dpi → px calculés, couleur, justification)
    "BD — Dialogue": (["Comic Neue", "Comic Neue Regular", "Sans-serif"], 9, "#000000", 2),
    "BD — Cri": (["Comic Neue Bold", "Comic Neue", "Sans-serif Bold"], 13, "#000000", 2),
    "BD — Pensée": (["Comic Neue Italic", "Comic Neue", "Sans-serif Italic"], 9, "#202020", 2),
    "BD — Narration": (["Comic Neue Bold", "Comic Neue", "Sans-serif"], 8, "#000000", 0),
    "BD — Chuchotement": (["Comic Neue Italic", "Comic Neue", "Sans-serif Italic"], 7, "#404040", 2),
    "BD — Onomatopée": (["Bangers", "Bangers Regular", "Sans-serif Bold"], 36, "#e8401c", 2),
}

BUBBLES = [("parole", "Parole"), ("pensee", "Pensée (nuage)"), ("cri", "Cri (éclat)"),
           ("chuchotement", "Chuchotement (pointillés)"), ("narration", "Narration (cartouche)")]
TAILS = [("bg", "En bas à gauche"), ("bd", "En bas à droite"), ("hg", "En haut à gauche"),
         ("hd", "En haut à droite"), ("g", "À gauche"), ("d", "À droite"), ("none", "Sans queue")]
BUBBLE_STYLE = {"parole": "BD — Dialogue", "pensee": "BD — Pensée", "cri": "BD — Cri",
                "chuchotement": "BD — Chuchotement", "narration": "BD — Narration"}


# ─── outils ─────────────────────────────────────────────────────────────

def font(names):
    for n in names:
        try:
            f = Gimp.Font.get_by_name(n)
        except Exception:
            f = None
        if f is not None:
            return f
    return Gimp.Font.get_by_name("Sans-serif")


def px(mm, dpi):
    return int(round(mm / MM * dpi))


def artboards(image):
    """→ [(x, y, l, h, nom)] des plans de travail."""
    res = pdb_call("chopgimp-artboards-command", image=image, command="list")
    out = []
    if res is not None:
        for line in (res.index(2) or "").splitlines():
            v = line.split(" ", 4)
            if len(v) >= 4:
                out.append((int(v[0]), int(v[1]), int(v[2]), int(v[3]), v[4] if len(v) > 4 else ""))
    return out


def page_rects(image):
    """Zones où poser les cases : les planches (moins fond perdu et marge
    enregistrés), sinon l'image entière (marge de 4 %)."""
    meta = page_meta(image)
    rects = []
    for x, y, w, h, _ in artboards(image):
        b, m = meta.get("bleed", 0), meta.get("margin", 0)
        rects.append((x + b + m, y + b + m, w - 2 * (b + m), h - 2 * (b + m)))
    if not rects:
        w, h = image.get_width(), image.get_height()
        m = int(min(w, h) * 0.04)
        rects.append((m, m, w - 2 * m, h - 2 * m))
    return rects


def page_meta(image):
    p = image.get_parasite("chopgimp-bd")
    meta = {}
    if p is not None:
        try:
            txt = bytes(b & 0xFF for b in p.get_data()).decode()
            for kv in txt.split():
                k, _, v = kv.partition("=")
                meta[k] = int(v)
        except Exception:
            pass
    return meta


def set_page_meta(image, **kw):
    txt = " ".join("%s=%d" % kv for kv in kw.items())
    data = [b if b < 128 else b - 256 for b in txt.encode()]
    image.attach_parasite(Gimp.Parasite.new("chopgimp-bd", Gimp.PARASITE_PERSISTENT, data))


def seed_styles(dpi):
    """Ajoute les styles de lettrage BD au panneau Styles de texte (sans
    toucher aux styles existants)."""
    path = os.path.join(Gimp.directory(), "chopgimp-text-styles")
    kf = GLib.KeyFile()
    try:
        kf.load_from_file(path, GLib.KeyFileFlags.KEEP_COMMENTS)
    except GLib.Error:
        pass
    changed = False
    for name, (fonts, pt, col, justify) in STYLES.items():
        if kf.has_group(name):
            continue
        f = font(fonts)
        kf.set_string(name, "font", f.get_name() if f else "Sans-serif")
        kf.set_double(name, "size", round(pt * dpi / 72.0, 1))
        kf.set_string(name, "color", col)
        kf.set_double(name, "tracking", 0.0)
        kf.set_double(name, "leading", 0.0)
        kf.set_integer(name, "justify", justify)
        changed = True
    if changed:
        try:
            kf.save_to_file(path)
        except GLib.Error:
            pass


def style_text_layer(image, text, style, dpi, parent):
    """Texte à un style de BD, inséré : GIMP ignore les réglages d'un texte
    qui n'est pas encore dans l'image."""
    fonts, pt, col, justify = STYLES[style]
    size = max(8.0, pt * dpi / 72.0)
    tl = Gimp.TextLayer.new(image, text, font(fonts), size, Gimp.Unit.pixel())
    image.insert_layer(tl, parent, 0)
    r, g, b = (int(col[i:i + 2], 16) / 255 for i in (1, 3, 5))
    tl.set_color(color(r, g, b))
    tl.set_justification([Gimp.TextJustification.LEFT, Gimp.TextJustification.RIGHT,
                          Gimp.TextJustification.CENTER, Gimp.TextJustification.FILL][justify])
    return tl


def image_dpi(image):
    _ok, xres, _yres = image.get_resolution()
    return xres if xres and xres > 10 else 300.0


def vector_layer(image, path, name, fill, stroke, width, dash=None):
    vl = Gimp.VectorLayer.new(image, path)
    vl.set_name(name)
    if fill is not None:
        vl.set_enable_fill(True)
        vl.set_fill_color(fill)
    else:
        vl.set_enable_fill(False)
    if stroke is not None:
        vl.set_enable_stroke(True)
        vl.set_stroke_color(stroke)
        vl.set_stroke_width(width)
        if dash:
            try:
                vl.set_stroke_dash_pattern(dash)
            except Exception:
                pass
    else:
        vl.set_enable_stroke(False)
    return vl


def rect_path(image, name, rects):
    path = Gimp.Path.new(image, name)
    for x, y, w, h in rects:
        pts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
        flat = []
        for px_, py_ in pts:
            flat += [px_, py_, px_, py_, px_, py_]
        path.stroke_new_from_points(Gimp.PathStrokeType.BEZIER, flat, True)
    image.insert_path(path, None, -1)
    return path


def poly_path(image, name, polys):
    path = Gimp.Path.new(image, name)
    for pts in polys:
        flat = []
        for px_, py_ in pts:
            flat += [px_, py_, px_, py_, px_, py_]
        path.stroke_new_from_points(Gimp.PathStrokeType.BEZIER, flat, True)
    image.insert_path(path, None, -1)
    return path


def union(image, paths, name):
    res = pdb_call("chopgimp-path-boolean", paths=paths, operation=0)
    out = res.index(1) if res is not None else None
    if out is None:
        return paths[0]
    try:
        image.insert_path(out, None, -1)
    except Exception:
        pass
    for p in paths:
        try:
            image.remove_path(p)
        except Exception:
            pass
    out.set_name(name)
    return out


# ─── cases ──────────────────────────────────────────────────────────────

def panel_rects(area, layout, gutter):
    """« 3,2,3 » → rectangles des cases dans area (x, y, l, h)."""
    x, y, w, h = area
    try:
        rows = [max(1, int(v)) for v in layout.replace(" ", "").split(",") if v]
    except ValueError:
        rows = []
    out = []
    if not rows:
        return out
    rh = (h - (len(rows) - 1) * gutter) / len(rows)
    for r, cols in enumerate(rows):
        cw = (w - (cols - 1) * gutter) / cols
        for c in range(cols):
            out.append((x + c * (cw + gutter), y + r * (rh + gutter), cw, rh))
    return out


def make_panels(image, areas, layout, gutter, border, parent=None):
    """Un groupe « Cases » par zone : une case = un calque vectoriel
    (fond blanc, trait noir), modifiable avec les outils vectoriels (le
    Cutteur découpe une case, avec sa gouttière)."""
    n = 0
    groups = []
    for i, area in enumerate(areas):
        rects = panel_rects(area, layout, gutter)
        if not rects:
            continue
        group = Gimp.GroupLayer.new(image, "Cases" if len(areas) == 1 else "Cases — planche %d" % (i + 1))
        image.insert_layer(group, parent, 0)
        for r in reversed(rects):
            n += 1
            path = rect_path(image, "Case", [r])
            vl = vector_layer(image, path, "Case %d" % (rects.index(r) + 1), color(1, 1, 1),
                              color(0, 0, 0), border)
            image.insert_layer(vl, group, 0)
            vl.refresh()
        groups.append(group)
    return groups


def panels_dialog(image):
    GimpUi.init("chopgimp_atelier")
    dpi = image_dpi(image)
    d = GimpUi.Dialog(title="Cases de BD", role="chopgimp-bd-panels", modal=True)
    d.add_button("_Annuler", Gtk.ResponseType.CANCEL)
    d.add_button("_Créer", Gtk.ResponseType.OK)
    box = dialog_box(d)
    layout = Gtk.ComboBoxText.new_with_entry()
    for k, l in LAYOUTS:
        if k:
            layout.append(k, "%s  (%s)" % (k, l))
    layout.get_child().set_text("2,3,2")
    gutter = Gtk.SpinButton.new_with_range(0, 30, 0.5)
    gutter.set_value(4)
    border = Gtk.SpinButton.new_with_range(0.1, 5, 0.1)
    border.set_digits(1)
    border.set_value(0.6)
    ok_, non_empty, *_ = Gimp.Selection.bounds(image)
    where = Gtk.Label(xalign=0.0)
    where.set_text("Dans la sélection." if non_empty else
                   ("Dans chaque planche (%d)." % len(artboards(image)) if artboards(image)
                    else "Dans toute l'image."))
    where.get_style_context().add_class("dim-label")
    box.pack_start(form_grid([("Cases par bande", layout), ("Gouttière (mm)", gutter),
                              ("Trait (mm)", border)]), False, False, 0)
    hint = Gtk.Label(label="« 3,2,3 » : une bande de 3 cases, une de 2, une de 3.", xalign=0.0)
    hint.get_style_context().add_class("dim-label")
    box.pack_start(hint, False, False, 0)
    box.pack_start(where, False, False, 0)
    d.show_all()
    resp = d.run()
    txt = layout.get_active_id() or layout.get_child().get_text().split(" ")[0]
    g, b = gutter.get_value(), border.get_value()
    d.destroy()
    if resp != Gtk.ResponseType.OK:
        return "cancel"
    return comic_panels(image, txt, px(g, dpi), max(1.0, b / MM * dpi))


def comic_panels(image, layout, gutter, border):
    ok_, non_empty, x1, y1, x2, y2 = Gimp.Selection.bounds(image)
    areas = [(x1, y1, x2 - x1, y2 - y1)] if non_empty else page_rects(image)
    if not panel_rects(areas[0], layout, gutter):
        return "Disposition invalide : par exemple « 3,2,3 »."
    make_panels(image, areas, layout, gutter, border)
    Gimp.Selection.none(image)
    return None


# ─── planche ────────────────────────────────────────────────────────────

def new_page_dialog():
    GimpUi.init("chopgimp_atelier")
    d = GimpUi.Dialog(title="Nouvelle planche de BD", role="chopgimp-bd-page")
    d.add_button("_Annuler", Gtk.ResponseType.CANCEL)
    d.add_button("_Créer", Gtk.ResponseType.OK)
    d.set_default_response(Gtk.ResponseType.OK)
    box = dialog_box(d)

    tpl = Gtk.ComboBoxText()
    for t in TEMPLATES:
        tpl.append(t[0], t[1])
    tpl.set_active_id("fb")
    pages = Gtk.SpinButton.new_with_range(1, 64, 1)
    pages.set_value(1)
    dpi = Gtk.ComboBoxText()
    for v in ("300", "400", "600"):
        dpi.append(v, v + " dpi")
    dpi.set_active_id("600")
    layout = Gtk.ComboBoxText()
    for k, l in LAYOUTS:
        layout.append(k or "-", l)
    layout.set_active_id("3,3,3,3")
    gutter = Gtk.SpinButton.new_with_range(0, 30, 0.5)
    gutter.set_value(4)
    layers = Gtk.CheckButton(label="Calques Croquis, Aplats, Encrage et Lettrage")
    layers.set_active(True)
    webh = Gtk.SpinButton.new_with_range(1280, 40000, 640)
    webh.set_value(12800)
    cover = Gtk.CheckButton(label="Couverture (4e, dos, 1re) au lieu des planches")
    album_pages = Gtk.SpinButton.new_with_range(8, 1000, 2)
    album_pages.set_value(48)
    paper = Gtk.SpinButton.new_with_range(0.04, 0.5, 0.01)
    paper.set_digits(2)
    paper.set_value(0.10)
    hard = Gtk.CheckButton(label="Couverture cartonnée (rabats de 15 mm, dos + 4 mm)")
    hard.set_active(True)

    def on_cover(_w):
        c = cover.get_active()
        for wdg in (album_pages, paper, hard):
            wdg.set_sensitive(c)
        for wdg in (pages, layout, gutter):
            wdg.set_sensitive(not c)
    cover.connect("toggled", on_cover)
    info = Gtk.Label(xalign=0.0)
    info.set_line_wrap(True)
    info.get_style_context().add_class("dim-label")

    def on_tpl(_w):
        t = TPL[tpl.get_active_id()]
        web = t[0] == "webtoon"
        webh.set_sensitive(web)
        dpi.set_sensitive(not web)
        if not web:
            layout.set_active_id(t[6] or "-")
            info.set_text("Fond perdu %g mm (guides au trait de coupe), marge de sécurité "
                          "%g mm (le texte reste dedans). Une planche par plan de travail ; "
                          "plusieurs planches côte à côte." % (t[4], t[5]))
        else:
            layout.set_active_id("-")
            info.set_text("Une seule bande verticale de 800 px ; l'export la découpe en tranches.")
    tpl.connect("changed", on_tpl)
    on_tpl(None)

    box.pack_start(form_grid([("Format", tpl), ("Planches", pages), ("Résolution", dpi),
                              ("Cases", layout), ("Gouttière (mm)", gutter),
                              ("Hauteur webtoon (px)", webh), ("", layers), ("", cover),
                              ("Pages de l'album", album_pages),
                              ("Papier (mm par feuille)", paper), ("", hard)]), False, False, 0)
    box.pack_start(info, False, False, 0)
    d.show_all()
    on_cover(None)
    resp = d.run()
    args = (tpl.get_active_id(), pages.get_value_as_int(), int(dpi.get_active_id()),
            "" if layout.get_active_id() == "-" else layout.get_active_id(),
            gutter.get_value(), layers.get_active(), webh.get_value_as_int())
    if cover.get_active():
        args = ("cover", tpl.get_active_id(), int(dpi.get_active_id()),
                album_pages.get_value_as_int(), paper.get_value(), hard.get_active())
    d.destroy()
    return args if resp == Gtk.ResponseType.OK else None


def new_page(key, count, dpi, layout, gutter_mm, with_layers, web_h, sketch_layer=None):
    t = TPL[key]
    if key == "webtoon":
        dpi, count = 72, 1
        pw, ph, bleed, margin = 800, web_h, 0, 40
    else:
        bleed, margin = px(t[4], dpi), px(t[5], dpi)
        pw, ph = px(t[2], dpi) + 2 * bleed, px(t[3], dpi) + 2 * bleed
    space = 0 if count == 1 else max(bleed * 4, px(15, dpi))
    W, H = count * pw + (count - 1) * space, ph

    image = Gimp.Image.new(W, H, Gimp.ImageBaseType.RGB)
    image.undo_disable()
    image.set_resolution(dpi, dpi)
    paper = Gimp.Layer.new(image, "Papier", W, H, Gimp.ImageType.RGB_IMAGE, 100,
                           Gimp.LayerMode.NORMAL)
    image.insert_layer(paper, None, 0)
    Gimp.context_push()
    Gimp.context_set_background(color(1, 1, 1))
    paper.fill(Gimp.FillType.BACKGROUND)
    Gimp.context_pop()

    areas = []
    for i in range(count):
        x = i * (pw + space)
        name = "Planche %d" % (i + 1) if key != "webtoon" else "Webtoon"
        pdb_call("chopgimp-artboards-command", image=image,
                 command="add:%d:0:%d:%d:%s" % (x, pw, ph, name))
        if bleed:
            # trait de coupe et zone sûre
            for gx in (x + bleed, x + pw - bleed):
                image.add_vguide(gx)
            for gy in (bleed, ph - bleed):
                image.add_hguide(gy)
        for gx in (x + bleed + margin, x + pw - bleed - margin):
            image.add_vguide(gx)
        if key != "webtoon":
            for gy in (bleed + margin, ph - bleed - margin):
                image.add_hguide(gy)
        areas.append((x + bleed + margin, bleed + margin,
                      pw - 2 * (bleed + margin), ph - 2 * (bleed + margin)))
    set_page_meta(image, bleed=bleed, margin=margin, dpi=int(dpi))

    if with_layers:
        flats = Gimp.Layer.new(image, "Aplats", W, H, Gimp.ImageType.RGBA_IMAGE, 100,
                               Gimp.LayerMode.NORMAL)
        image.insert_layer(flats, None, 0)
    if layout:
        make_panels(image, areas, layout, px(gutter_mm, dpi), max(1.0, 0.6 / MM * dpi))
    if with_layers:
        ink = Gimp.Layer.new(image, "Encrage", W, H, Gimp.ImageType.RGBA_IMAGE, 100,
                             Gimp.LayerMode.NORMAL)
        image.insert_layer(ink, None, 0)
        lettering = Gimp.GroupLayer.new(image, "Lettrage")
        image.insert_layer(lettering, None, 0)
        image.set_selected_layers([ink])
        if sketch_layer is not None:
            sketch_layer(image)
            # le croquis sous l'encrage
            sk = image.get_selected_layers()
            if sk:
                image.reorder_item(sk[0], None, image.get_item_position(ink) + 1)
        image.set_selected_layers([ink])
    image.undo_enable()
    seed_styles(dpi)
    try:
        Gimp.Display.new(image)
    except Exception:        # sans interface (tests)
        pass
    return None


# ─── bulles ─────────────────────────────────────────────────────────────

def tail_points(kind, cx, cy, rx, ry):
    """Queue : base sur le bord de la bulle, pointe à l'extérieur."""
    dirs = {"bg": (-0.55, 1), "bd": (0.55, 1), "hg": (-0.55, -1), "hd": (0.55, -1),
            "g": (-1, 0.35), "d": (1, 0.35)}
    if kind not in dirs:
        return None
    dx, dy = dirs[kind]
    if dy in (1, -1):
        bx, by = cx + dx * rx * 0.5, cy + dy * ry * 0.75
        w = rx * 0.14
        tip = (cx + dx * rx * 1.15, cy + dy * ry * 1.85)
        return [(bx - w, by), (bx + w, by), tip]
    bx, by = cx + dx * rx * 0.8, cy + dy * ry * 0.4
    w = ry * 0.16
    tip = (cx + dx * rx * 1.6, cy + dy * ry * 1.3)
    return [(bx, by - w), (bx, by + w), tip]


def lettering_place(image):
    """Où ranger une bulle ou une onomatopée : dans le groupe « Lettrage »
    s'il existe, sinon au-dessus du calque sélectionné, jamais dans une
    autre bulle. → (parent, position)"""
    for l in image.get_layers():
        if isinstance(l, Gimp.GroupLayer) and l.get_name() == "Lettrage":
            return l, 0
    sel = image.get_selected_layers()
    if not sel:
        return None, 0
    item = sel[0]
    parent = item.get_parent()
    while parent is not None and parent.get_name().startswith("Bulle"):
        item, parent = parent, parent.get_parent()
    return parent, image.get_item_position(item)


def balloon(image, kind, tail, text, dpi):
    w, h = image.get_width(), image.get_height()
    ok_, non_empty, x1, y1, x2, y2 = Gimp.Selection.bounds(image)
    if not non_empty:
        bw, bh = min(w, h) * 0.35, min(w, h) * 0.18
        x1, y1 = (w - bw) / 2, h * 0.15
        x2, y2 = x1 + bw, y1 + bh
    cx, cy, rx, ry = (x1 + x2) / 2, (y1 + y2) / 2, (x2 - x1) / 2, (y2 - y1) / 2
    stroke_w = max(2.0, 0.35 / MM * dpi)
    parts = []

    if kind == "narration":
        path = rect_path(image, "Cartouche", [(x1, y1, x2 - x1, y2 - y1)])
        fill = color(1.0, 0.96, 0.78)
    elif kind == "cri":
        # éclat : étoile irrégulière autour de l'ellipse
        n = 18
        pts = []
        for i in range(n * 2):
            a = math.pi * i / n
            k = 1.25 if i % 2 == 0 else 0.92
            k += 0.12 * math.sin(i * 2.7)
            pts.append((cx + rx * k * math.cos(a), cy + ry * k * math.sin(a)))
        parts.append(poly_path(image, "Cri", [pts]))
        fill = color(1, 1, 1)
    elif kind == "pensee":
        # nuage : petits cercles sur le contour de l'ellipse
        n = 11
        core = Gimp.Path.new(image, "Nuage")
        core.bezier_stroke_new_ellipse(cx, cy, rx * 0.92, ry * 0.88, 0.0)
        image.insert_path(core, None, -1)
        parts.append(core)
        for i in range(n):
            a = 2 * math.pi * i / n
            c = Gimp.Path.new(image, "Nuage")
            c.bezier_stroke_new_ellipse(cx + rx * 0.85 * math.cos(a), cy + ry * 0.82 * math.sin(a),
                                        rx * 0.32, ry * 0.36, 0.0)
            image.insert_path(c, None, -1)
            parts.append(c)
        fill = color(1, 1, 1)
    else:
        e = Gimp.Path.new(image, "Bulle")
        e.bezier_stroke_new_ellipse(cx, cy, rx, ry, 0.0)
        image.insert_path(e, None, -1)
        parts.append(e)
        fill = color(1, 1, 1)

    extra = []
    if kind == "pensee" and tail != "none":
        # la queue d'une pensée : trois bulles qui rapetissent
        pts = tail_points(tail, cx, cy, rx, ry)
        if pts:
            (ax, ay), tip = pts[0], pts[2]
            for j, f in enumerate((0.35, 0.65, 0.92)):
                bx, by = ax + (tip[0] - ax) * f, ay + (tip[1] - ay) * f
                r = min(rx, ry) * (0.16 - 0.04 * j)
                c = Gimp.Path.new(image, "Pensée")
                c.bezier_stroke_new_ellipse(bx, by, r, r, 0.0)
                image.insert_path(c, None, -1)
                extra.append(c)
    elif kind != "narration" and tail != "none":
        pts = tail_points(tail, cx, cy, rx, ry)
        if pts:
            parts.append(poly_path(image, "Queue", [pts]))

    if kind != "narration":
        path = union(image, parts, "Bulle") if len(parts) > 1 else parts[0]
    vl = vector_layer(image, path, "Cartouche" if kind == "narration" else "Bulle", fill, color(0, 0, 0),
                      stroke_w * (1.6 if kind == "cri" else 1.0),
                      dash=[2.0, 1.5] if kind == "chuchotement" else None)
    parent, pos = lettering_place(image)
    group = Gimp.GroupLayer.new(image, "Bulle — %s" % (text.split("\n")[0][:24] or "texte"))
    image.insert_layer(group, parent, pos)
    image.insert_layer(vl, group, 0)
    vl.refresh()
    for c in extra:
        ev = vector_layer(image, c, "Pensée", fill, color(0, 0, 0), stroke_w)
        image.insert_layer(ev, group, 1)
        ev.refresh()

    tl = style_text_layer(image, text or "Texte", BUBBLE_STYLE[kind], dpi, group)
    # le texte tient dans la bulle : boîte fixe (70 % de l'ellipse)
    bw = (x2 - x1) * (0.9 if kind == "narration" else 0.7)
    bh = (y2 - y1) * (0.86 if kind == "narration" else 0.62)
    try:
        tl.resize(bw, bh)
    except Exception:
        pass
    tl.set_offsets(int(cx - bw / 2), int(cy - bh / 2))
    Gimp.Selection.none(image)
    image.set_selected_layers([tl])
    return None


def balloon_dialog(image):
    GimpUi.init("chopgimp_atelier")
    d = GimpUi.Dialog(title="Bulle", role="chopgimp-bd-balloon", modal=True)
    d.add_button("_Annuler", Gtk.ResponseType.CANCEL)
    d.add_button("_Créer", Gtk.ResponseType.OK)
    d.set_default_response(Gtk.ResponseType.OK)
    box = dialog_box(d)
    kind = Gtk.ComboBoxText()
    for k, l in BUBBLES:
        kind.append(k, l)
    kind.set_active_id("parole")
    tail = Gtk.ComboBoxText()
    for k, l in TAILS:
        tail.append(k, l)
    tail.set_active_id("bg")
    text = Gtk.TextView()
    text.set_wrap_mode(Gtk.WrapMode.WORD)
    text.get_buffer().set_text("Texte")
    sw = Gtk.ScrolledWindow()
    sw.set_size_request(280, 70)
    sw.add(text)
    hint = Gtk.Label(label="Tracez d'abord une sélection à la taille de la bulle (sinon : au "
                           "centre, en haut). Le texte prend le style de lettrage du type. "
                           "Pour orienter la queue ensuite : outil Sélection directe (A), "
                           "tirez sa pointe.",
                     xalign=0.0)
    hint.set_line_wrap(True)
    hint.get_style_context().add_class("dim-label")
    box.pack_start(form_grid([("Type", kind), ("Queue", tail), ("Texte", sw)]), True, True, 0)
    box.pack_start(hint, False, False, 0)
    d.show_all()
    resp = d.run()
    buf = text.get_buffer()
    args = (kind.get_active_id(), tail.get_active_id(),
            buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False))
    d.destroy()
    if resp != Gtk.ResponseType.OK:
        return "cancel"
    seed_styles(image_dpi(image))
    return balloon(image, *args, image_dpi(image))


# ─── onomatopée ─────────────────────────────────────────────────────────

def onomatopoeia(image, text, size_mm, fill, outline, width_mm):
    dpi = image_dpi(image)
    fonts = STYLES["BD — Onomatopée"][0]
    tl = Gimp.TextLayer.new(image, text, font(fonts), max(12.0, size_mm / MM * dpi),
                            Gimp.Unit.pixel())
    tl.set_name(text)
    parent, pos = lettering_place(image)
    image.insert_layer(tl, parent, pos)     # avant les réglages, sinon ignorés
    tl.set_color(fill)
    try:
        tl.set_outline(Gimp.TextOutline.STROKE_FILL)
        tl.set_outline_color(outline)
        tl.set_outline_width(max(1.0, width_mm / MM * dpi))
        tl.set_outline_join_style(Gimp.JoinStyle.ROUND)
    except Exception:
        pass
    tl.set_letter_spacing(max(1.0, size_mm / MM * dpi * 0.05))
    ok_, non_empty, x1, y1, x2, y2 = Gimp.Selection.bounds(image)
    if non_empty:
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    else:
        cx, cy = image.get_width() / 2, image.get_height() / 3
    tl.set_offsets(int(cx - tl.get_width() / 2), int(cy - tl.get_height() / 2))
    image.set_selected_layers([tl])
    return None


def onomatopoeia_dialog(image):
    GimpUi.init("chopgimp_atelier")
    d = GimpUi.Dialog(title="Onomatopée", role="chopgimp-bd-sfx", modal=True)
    d.add_button("_Annuler", Gtk.ResponseType.CANCEL)
    d.add_button("_Créer", Gtk.ResponseType.OK)
    d.set_default_response(Gtk.ResponseType.OK)
    box = dialog_box(d)
    text = Gtk.Entry(text="BOUM !")
    text.set_activates_default(True)
    size = Gtk.SpinButton.new_with_range(3, 200, 1)
    size.set_value(18)
    width = Gtk.SpinButton.new_with_range(0.1, 10, 0.1)
    width.set_digits(1)
    width.set_value(0.8)
    fill = GimpUi.ColorButton.new("Couleur", 60, 20, color(0.91, 0.25, 0.11), GimpUi.ColorAreaType.FLAT)
    outline = GimpUi.ColorButton.new("Contour", 60, 20, color(0, 0, 0), GimpUi.ColorAreaType.FLAT)
    box.pack_start(form_grid([("Texte", text), ("Hauteur (mm)", size), ("Couleur", fill),
                              ("Contour", outline), ("Épaisseur du contour (mm)", width)]),
                   False, False, 0)
    d.show_all()
    resp = d.run()
    args = (text.get_text(), size.get_value(), fill.get_color(), outline.get_color(), width.get_value())
    d.destroy()
    if resp != Gtk.ResponseType.OK or not args[0].strip():
        return "cancel"
    return onomatopoeia(image, *args)


# ─── export ─────────────────────────────────────────────────────────────

EXPORTS = [("pdf", "PDF (une page par planche)"), ("cbz", "CBZ (archive de BD, une image par planche)"),
           ("png", "PNG (un fichier par planche)"), ("jpg", "JPEG (un fichier par planche)"),
           ("webtoon", "Webtoon (tranches JPEG)")]


def export_boards(image, boards, tmp, ext):
    """Un fichier par planche dans le dossier vide @tmp. → [nom de fichier],
    dans l'ordre des planches. RuntimeError : une planche a échoué."""
    out = []
    for i, b in enumerate(boards):
        res = pdb_call("chopgimp-artboards-command", image=image,
                       command="export|%s|%s||%d" % (tmp, ext, i + 1))
        new = [f for f in os.listdir(tmp) if not f.startswith(".")]
        if res is None or not res.index(1) or len(new) != 1:
            raise RuntimeError("L'export de la planche « %s » a échoué." % (b[4] or i + 1))
        # rangé à part : deux planches de même nom ne se remplacent pas
        os.rename(os.path.join(tmp, new[0]), os.path.join(tmp, ".%d" % i))
        out.append(new[0])
        Gimp.progress_update((i + 1) / len(boards))
    return out


def export_pages(image, fmt, path, slice_h, written=None):
    """→ message d'erreur, ou None. @written reçoit les fichiers écrits : un
    fichier déjà là n'est jamais remplacé (« nom (2) »)."""
    written = [] if written is None else written
    try:
        return _export_pages(image, fmt, path, slice_h, written)
    except (OSError, RuntimeError, GLib.Error) as e:
        msg = getattr(e, "message", None) or getattr(e, "strerror", None) or str(e)
        if written:
            msg += "\n%d fichier(s) déjà écrit(s) dans %s." % (len(written), os.path.dirname(path))
        return "Export des planches : %s" % msg


def _export_pages(image, fmt, path, slice_h, written):
    boards = artboards(image)
    folder, base = os.path.dirname(path), os.path.splitext(os.path.basename(path))[0]
    if fmt == "pdf":
        if not boards:
            return "Aucune planche (plan de travail) dans l'image."
        out = free_path(folder, base, "pdf")
        res = pdb_run("file-pdf-export", run_mode=Gimp.RunMode.NONINTERACTIVE, image=image,
                      file=Gio.File.new_for_path(out), artboards="pages")
        if res is None or res.index(0) != Gimp.PDBStatusType.SUCCESS:
            if os.path.exists(out):     # fichier incomplet
                os.remove(out)
            return "L'export PDF a échoué."
        written.append(out)
        return None
    if fmt in ("png", "jpg"):
        if not boards:
            return "Aucune planche (plan de travail) dans l'image."
        tmp = tempfile.mkdtemp(prefix=".chopgimp-", dir=folder)
        try:
            used = set()
            for i, f in enumerate(export_boards(image, boards, tmp, fmt)):
                stem = name = "%s-%s" % (base, os.path.splitext(f)[0])
                n = 2
                while name in used:
                    name, n = "%s-%d" % (stem, n), n + 1
                used.add(name)
                out = free_path(folder, name, fmt)
                os.rename(os.path.join(tmp, ".%d" % i), out)
                written.append(out)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        return None
    if fmt == "cbz":
        if not boards:
            return "Aucune planche (plan de travail) dans l'image."
        tmp = tempfile.mkdtemp(prefix=".chopgimp-", dir=folder)
        try:
            files = export_boards(image, boards, tmp, "jpg")
            part = os.path.join(tmp, "cbz")
            with zipfile.ZipFile(part, "w", zipfile.ZIP_STORED) as z:
                for i in range(len(files)):     # dans l'ordre des planches
                    z.write(os.path.join(tmp, ".%d" % i), "%03d.jpg" % (i + 1))
                z.writestr("ComicInfo.xml",
                           '<?xml version="1.0" encoding="utf-8"?>\n<ComicInfo>\n  <Title>%s</Title>\n'
                           '  <PageCount>%d</PageCount>\n</ComicInfo>\n'
                           % (GLib.markup_escape_text(base, -1), len(files)))
            out = free_path(folder, base, "cbz")
            os.rename(part, out)
            written.append(out)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        return None
    # webtoon : l'image aplatie, en tranches
    dup = image.duplicate()
    try:
        dup.undo_disable()
        for l in dup.get_layers():
            if l.get_parasite("chopgimp-sketch") is not None:
                l.set_visible(False)
        flat = dup.flatten()
        W, H = dup.get_width(), dup.get_height()
        n, count = 0, -(-H // slice_h)
        # un même nom libre pour toutes les tranches : la suite reste complète
        stem, k = base, 2
        while any(os.path.lexists(os.path.join(folder, "%s_%03d.jpg" % (stem, i + 1)))
                  for i in range(count)):
            stem, k = "%s (%d)" % (base, k), k + 1
        for y in range(0, H, slice_h):
            h = min(slice_h, H - y)
            part = Gimp.Image.new(W, h, Gimp.ImageBaseType.RGB)
            layer = Gimp.Layer.new_from_drawable(flat, part)
            part.insert_layer(layer, None, 0)
            layer.set_offsets(0, -y)
            part.flatten()
            n += 1
            out = os.path.join(folder, "%s_%03d.jpg" % (stem, n))
            try:
                if not Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, part,
                                      Gio.File.new_for_path(out), None):
                    raise RuntimeError("la tranche %d n'a pas pu être écrite." % n)
            finally:
                part.delete()
            written.append(out)
            Gimp.progress_update(min(1.0, (y + h) / H))
    finally:
        dup.delete()
    return None


def export_dialog(image):
    GimpUi.init("chopgimp_atelier")
    d = GimpUi.Dialog(title="Exporter les planches", role="chopgimp-bd-export")
    d.add_button("_Annuler", Gtk.ResponseType.CANCEL)
    d.add_button("_Exporter", Gtk.ResponseType.OK)
    d.set_default_response(Gtk.ResponseType.OK)
    box = dialog_box(d)
    fmt = Gtk.ComboBoxText()
    for k, l in EXPORTS:
        fmt.append(k, l)
    fmt.set_active_id("pdf")
    f = image.get_file()
    base = os.path.splitext(f.get_basename())[0] if f else "planches"
    folder = f.get_parent().get_path() if f and f.get_parent() else GLib.get_home_dir()
    name = Gtk.Entry(text=base)
    where = Gtk.FileChooserButton(title="Dossier", action=Gtk.FileChooserAction.SELECT_FOLDER)
    where.set_current_folder(folder)
    slice_h = Gtk.SpinButton.new_with_range(400, 5000, 80)
    slice_h.set_value(1280)
    n = len(artboards(image))
    info = Gtk.Label(label="%d planche(s). Les calques de croquis ne sont pas exportés." % n, xalign=0.0)
    info.get_style_context().add_class("dim-label")
    fmt.connect("changed", lambda _w: slice_h.set_sensitive(fmt.get_active_id() == "webtoon"))
    slice_h.set_sensitive(False)
    box.pack_start(form_grid([("Format", fmt), ("Nom", name), ("Dossier", where),
                              ("Hauteur des tranches (px)", slice_h)]), False, False, 0)
    box.pack_start(info, False, False, 0)
    d.show_all()
    resp = d.run()
    args = (fmt.get_active_id(), os.path.join(where.get_filename() or folder, name.get_text() or base),
            slice_h.get_value_as_int())
    d.destroy()
    if resp != Gtk.ResponseType.OK:
        return "cancel"
    Gimp.progress_init("Export des planches")
    written = []
    msg = export_pages(image, *args, written)
    if not msg:
        names = [os.path.basename(f) for f in written]
        Gimp.message("Planches exportées dans %s :\n%s%s"
                     % (os.path.dirname(args[1]), "\n".join(names[:12]),
                        "\n… (%d fichiers)" % len(names) if len(names) > 12 else ""))
    return msg


# ─── perspective dans une case (B21) ────────────────────────────────────

def case_area(image):
    """La sélection, sinon la case sélectionnée (calque « Case … »), sinon
    None (toute l'image)."""
    ok_, non_empty, x1, y1, x2, y2 = Gimp.Selection.bounds(image)
    if non_empty:
        return (x1, y1, x2 - x1, y2 - y1)
    for l in image.get_selected_layers():
        if l.get_name().startswith("Case"):
            _ok, x, y = l.get_offsets()
            return (x, y, l.get_width(), l.get_height())
    return None


# ─── ordre de lecture des bulles (B20) ──────────────────────────────────

ORDER_GROUP = "Ordre de lecture (non exporté)"


def _all_layers(layers):
    for l in layers:
        yield l
        if isinstance(l, Gimp.GroupLayer):
            yield from _all_layers(l.get_children())


def _bounds(l):
    _ok, x, y = l.get_offsets()
    return (x, y, l.get_width(), l.get_height())


def _rows(rects, key_y, key_h, tol=0.5):
    """Range en bandes les rectangles qui se chevauchent verticalement."""
    rows = []
    for r in sorted(rects, key=key_y):
        for row in rows:
            y0 = min(key_y(o) for o in row)
            y1 = max(key_y(o) + key_h(o) for o in row)
            overlap = min(y1, key_y(r) + key_h(r)) - max(y0, key_y(r))
            if overlap > tol * min(key_h(r), y1 - y0):
                row.append(r)
                break
        else:
            rows.append([r])
    return rows


def reading_order(image, manga=False, show=True):
    """Numérote les bulles dans l'ordre de lecture : planche par planche,
    case par case (bandes de haut en bas, de gauche à droite — de droite à
    gauche en manga), puis dans la case. → message."""
    # retirer les anciens numéros
    for l in list(image.get_layers()):
        if l.get_name() == ORDER_GROUP:
            image.remove_layer(l)
    if not show:
        return "Numéros retirés."

    balloons = [l for l in _all_layers(image.get_layers())
                if isinstance(l, Gimp.GroupLayer) and l.get_name().startswith("Bulle")]
    if not balloons:
        return "Aucune bulle (créées par BD > Bulle…) dans l'image."
    cases = [l for l in _all_layers(image.get_layers())
             if l.get_name().startswith("Case") and not isinstance(l, Gimp.GroupLayer)]
    pages = artboards(image) or [(0, 0, image.get_width(), image.get_height(), "")]
    sign = -1 if manga else 1

    def page_of(cx, cy):
        for i, (x, y, w, h, _n) in enumerate(pages):
            if x <= cx < x + w and y <= cy < y + h:
                return i
        return len(pages)

    # l'ordre des cases de chaque planche
    case_rank = {}
    for pi in range(len(pages) + 1):
        mine = [c for c in cases if page_of(*_center(_bounds(c))) == pi]
        rank = 0
        for row in _rows([_bounds(c) + (c,) for c in mine], lambda r: r[1], lambda r: r[3]):
            for r in sorted(row, key=lambda r: sign * r[0]):
                case_rank[r[4]] = rank
                rank += 1

    def key(b):
        bx, by, bw, bh = _bounds(b)
        cx, cy = bx + bw / 2, by + bh / 2
        pi = page_of(cx, cy)
        inside = [c for c in cases if _inside(_bounds(c), cx, cy)]
        cr = min((case_rank.get(c, 999) for c in inside), default=999)
        return (pi, cr, round(by / max(1, bh * 0.6)), sign * bx)

    ordered = sorted(balloons, key=key)
    outside = [b for b in ordered if key(b)[1] == 999 and cases]

    group = Gimp.GroupLayer.new(image, ORDER_GROUP)
    image.insert_layer(group, None, 0)
    group.attach_parasite(Gimp.Parasite.new("chopgimp-sketch", Gimp.PARASITE_PERSISTENT, [1]))
    dpi = image_dpi(image)
    size = max(14.0, 4.0 / MM * dpi)
    for i, b in enumerate(ordered):
        bx, by, _bw, _bh = _bounds(b)
        tl = Gimp.TextLayer.new(image, str(i + 1), font(["Sans-serif Bold"]), size, Gimp.Unit.pixel())
        image.insert_layer(tl, group, 0)
        tl.set_color(color(1, 1, 1) if b not in outside else color(1, 1, 0.2))
        try:
            tl.set_outline(Gimp.TextOutline.STROKE_FILL)
            tl.set_outline_color(color(0.85, 0.1, 0.1))
            tl.set_outline_width(max(2.0, size * 0.18))
        except Exception:
            pass
        tl.set_offsets(int(bx - size * 0.4), int(by - size * 0.4))
    msg = "%d bulle(s) numérotée(s) dans l'ordre de lecture%s." % (
        len(ordered), " (manga : de droite à gauche)" if manga else "")
    if outside:
        msg += " %d bulle(s) hors des cases (numéros jaunes)." % len(outside)
    return msg


def _center(r):
    return (r[0] + r[2] / 2, r[1] + r[3] / 2)


def _inside(r, x, y):
    return r[0] <= x < r[0] + r[2] and r[1] <= y < r[1] + r[3]


def reading_order_dialog(image):
    GimpUi.init("chopgimp_atelier")
    d = GimpUi.Dialog(title="Ordre de lecture des bulles", role="chopgimp-bd-order", modal=True)
    d.add_button("Retirer les numéros", 1)
    d.add_button("_Annuler", Gtk.ResponseType.CANCEL)
    d.add_button("_Numéroter", Gtk.ResponseType.OK)
    d.set_default_response(Gtk.ResponseType.OK)
    box = dialog_box(d)
    sens = Gtk.ComboBoxText()
    sens.append("lr", "De gauche à droite (BD, comics)")
    sens.append("rl", "De droite à gauche (manga)")
    sens.set_active_id("lr")
    box.pack_start(form_grid([("Sens", sens)]), False, False, 0)
    hint = Gtk.Label(label="Les numéros (calque non exporté) montrent l'ordre dans lequel les "
                           "bulles seront lues ; déplacez une bulle si l'ordre ne convient pas, "
                           "puis numérotez à nouveau.", xalign=0.0)
    hint.set_line_wrap(True)
    hint.get_style_context().add_class("dim-label")
    box.pack_start(hint, False, False, 0)
    d.show_all()
    resp = d.run()
    manga = sens.get_active_id() == "rl"
    d.destroy()
    if resp == 1:
        return reading_order(image, show=False)
    if resp != Gtk.ResponseType.OK:
        return "cancel"
    return reading_order(image, manga)


# ─── couverture (B22) ───────────────────────────────────────────────────

def new_cover(key, dpi, pages, paper_mm, hardcover, sketch_layer=None):
    """Couverture à plat : 4e de couverture, dos, 1re (une seule page avec
    fond perdu, plis et zones sûres)."""
    t = TPL[key]
    if key == "webtoon":
        return "Pas de couverture imprimée pour un webtoon."
    bleed, margin = px(t[4], dpi), px(t[5], dpi)
    tw, th = px(t[2], dpi), px(t[3], dpi)
    spine_mm = pages / 2.0 * paper_mm + (4.0 if hardcover else 0.0)
    spine = max(1, px(spine_mm, dpi))
    turn = px(15, dpi) if hardcover else 0          # rabats du carton
    W = 2 * (tw + bleed + turn) + spine
    H = th + 2 * (bleed + turn)

    image = Gimp.Image.new(W, H, Gimp.ImageBaseType.RGB)
    image.undo_disable()
    image.set_resolution(dpi, dpi)
    paper = Gimp.Layer.new(image, "Papier", W, H, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
    image.insert_layer(paper, None, 0)
    Gimp.context_push()
    Gimp.context_set_background(color(1, 1, 1))
    paper.fill(Gimp.FillType.BACKGROUND)
    Gimp.context_pop()
    pdb_call("chopgimp-artboards-command", image=image, command="add:0:0:%d:%d:Couverture" % (W, H))

    o = bleed + turn
    back_x, spine_x, front_x = o, o + tw, o + tw + spine
    for gx in (o, spine_x, front_x, front_x + tw):
        image.add_vguide(gx)
    for gy in (o, o + th):
        image.add_hguide(gy)
    for fx in (back_x, front_x):
        for gx in (fx + margin, fx + tw - margin):
            image.add_vguide(gx)
    for gy in (o + margin, o + th - margin):
        image.add_hguide(gy)
    set_page_meta(image, bleed=bleed, margin=margin, dpi=int(dpi), spine=spine)

    illus = Gimp.Layer.new(image, "Illustration", W, H, Gimp.ImageType.RGBA_IMAGE, 100,
                           Gimp.LayerMode.NORMAL)
    image.insert_layer(illus, None, 0)
    lettering = Gimp.GroupLayer.new(image, "Titres")
    image.insert_layer(lettering, None, 0)
    for text, x, y, pt in (("TITRE", front_x + margin, o + margin, 40),
                           ("Auteur", front_x + margin, o + margin + px(22, dpi), 16),
                           ("Résumé de l'album…", back_x + margin, o + margin, 11)):
        tl = Gimp.TextLayer.new(image, text, font(STYLES["BD — Onomatopée"][0] if pt == 40
                                                  else STYLES["BD — Dialogue"][0]),
                                pt * dpi / 72.0, Gimp.Unit.pixel())
        image.insert_layer(tl, lettering, 0)
        tl.set_offsets(int(x), int(y))
    if sketch_layer is not None:
        image.set_selected_layers([illus])
        sketch_layer(image)
    image.set_selected_layers([illus])
    image.undo_enable()
    try:
        Gimp.Display.new(image)
    except Exception:        # sans interface (tests)
        pass
    return None


# ─── chemin de fer (B23) ────────────────────────────────────────────────

def _thumbs(image, boards, size=160):
    """Une vignette (GdkPixbuf) par planche, depuis l'image visible."""
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    tmp = Gimp.Image.new(image.get_width(), image.get_height(), Gimp.ImageBaseType.RGB)
    vis = Gimp.Layer.new_from_visible(image, tmp, "visible")
    tmp.insert_layer(vis, None, 0)
    buf = vis.get_buffer()
    out = []
    for x, y, w, h, _n in boards:
        sc = size / max(w, h)
        tw, th = max(1, int(w * sc)), max(1, int(h * sc))
        data = buf.get(Gegl.Rectangle.new(int(x * sc), int(y * sc), tw, th), sc,
                       "R'G'B'A u8", Gegl.AbyssPolicy.NONE)
        out.append(GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(bytes(data)),
                                                   GdkPixbuf.Colorspace.RGB, True, 8, tw, th, tw * 4))
    tmp.delete()
    return out


def reorder_pages(image, order):
    """order[i] = l'ancienne planche qui va à la place i. Le contenu de
    chaque calque suit : déplacé s'il tient dans une planche, sinon les
    zones des planches sont permutées dans ses pixels."""
    boards = artboards(image)
    if sorted(order) != list(range(len(boards))) or order == list(range(len(boards))):
        return None
    dest_of = {old: new for new, old in enumerate(order)}
    rects = [(x, y, w, h) for x, y, w, h, _n in boards]
    same = len({(w, h) for _x, _y, w, h in rects}) == 1
    skipped = []

    def page_of_rect(r):
        x, y, w, h = r
        for i, (bx, by, bw, bh) in enumerate(rects):
            if x >= bx - 2 and y >= by - 2 and x + w <= bx + bw + 2 and y + h <= by + bh + 2:
                return i
        return None

    leaves = [l for l in _all_layers(image.get_layers()) if not isinstance(l, Gimp.GroupLayer)]
    for l in leaves:
        r = _bounds(l)
        pi = page_of_rect(r)
        if pi is not None:
            nx, ny = rects[dest_of[pi]][0], rects[dest_of[pi]][1]
            l.transform_translate(nx - rects[pi][0], ny - rects[pi][1])
            continue
        # un calque sur plusieurs planches : ses pixels sont permutés
        if not same or isinstance(l, (Gimp.TextLayer, Gimp.VectorLayer)):
            skipped.append(l.get_name())
            continue
        _ok, lx, ly = l.get_offsets()
        src = l.get_buffer()
        shadow = l.get_shadow_buffer()
        whole = Gegl.Rectangle.new(0, 0, l.get_width(), l.get_height())
        src.copy(whole, Gegl.AbyssPolicy.NONE, shadow, whole)
        # de tampon à tampon : rien ne passe par la mémoire du greffon
        for old, (x, y, w, h) in enumerate(rects):
            nx, ny, _w, _h = rects[dest_of[old]]
            src.copy(Gegl.Rectangle.new(x - lx, y - ly, w, h), Gegl.AbyssPolicy.NONE,
                     shadow, Gegl.Rectangle.new(nx - lx, ny - ly, w, h))
        shadow.flush()
        l.merge_shadow(True)
        l.update(0, 0, l.get_width(), l.get_height())
    msg = "Planches réordonnées."
    if skipped:
        msg += " Non déplacés (sur plusieurs planches) : %s." % ", ".join(skipped[:8])
    return msg


def pages_dialog(image):
    """Chemin de fer : les planches en vignettes ; glisser pour réordonner."""
    GimpUi.init("chopgimp_atelier")
    boards = artboards(image)
    if len(boards) < 2:
        return "Il faut au moins deux planches (plans de travail)."
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    d = GimpUi.Dialog(title="Chemin de fer", role="chopgimp-bd-pages")
    d.add_button("_Annuler", Gtk.ResponseType.CANCEL)
    d.add_button("_Appliquer l'ordre", Gtk.ResponseType.OK)
    d.set_default_size(820, 560)
    box = dialog_box(d)
    store = Gtk.ListStore(GdkPixbuf.Pixbuf, str, int)
    for i, (pb, b) in enumerate(zip(_thumbs(image, boards), boards)):
        store.append([pb, "%d · %s" % (i + 1, b[4] or "Planche"), i])
    view = Gtk.IconView.new_with_model(store)
    view.set_pixbuf_column(0)
    view.set_text_column(1)
    view.set_reorderable(True)
    view.set_item_width(170)
    sw = Gtk.ScrolledWindow()
    sw.add(view)
    box.pack_start(sw, True, True, 0)
    hint = Gtk.Label(label="Glissez les vignettes pour changer l'ordre des planches ; le contenu "
                           "suit (calques, textes, cases, bulles).", xalign=0.0)
    hint.get_style_context().add_class("dim-label")
    box.pack_start(hint, False, False, 0)
    d.show_all()
    resp = d.run()
    order = [row[2] for row in store]
    d.destroy()
    if resp != Gtk.ResponseType.OK:
        return "cancel"
    image.undo_group_start()
    try:
        msg = reorder_pages(image, order)
    finally:
        image.undo_group_end()
    if msg:
        Gimp.message(msg)
    return None
