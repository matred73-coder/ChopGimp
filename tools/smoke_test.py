"""
ChopGimp — test de fonctionnement exécuté DANS le paquet Flatpak :
  flatpak run --command=gimp-console-3.2 <app-id> -i --batch-interpreter=python-fu-eval \
      -b 'exec(open("tools/smoke_test.py").read())'
Résultats : <SMOKE_OUT> (une ligne « OK|ÉCHEC  test  détail » par test).
"""
import functools
import json
import math
import os
import sys
import re
import traceback
import time
import zlib

from gi.repository import Gimp, Gegl, Gio, GLib

OUT = os.environ.get("SMOKE_OUT", "/tmp/chopgimp-smoke.txt")
TMP = os.environ.get("SMOKE_TMP", "/tmp/chopgimp-smoke")
os.makedirs(TMP, exist_ok=True)
pdb = Gimp.get_pdb()
results = []


def report(ok, name, detail=""):
    results.append("%s  %s  %s" % ("OK    " if ok else "ÉCHEC ", name, detail))
    # 4.0.0 : repère dans le journal (relie un avertissement à son test)
    sys.stderr.write("[smoke] %s %s\n" % ("OK" if ok else "ÉCHEC", name))
    sys.stderr.flush()


def run(proc, **kw):
    p = pdb.lookup_procedure(proc)
    cfg = p.create_config()
    for k, v in kw.items():
        if k == "drawables":
            cfg.set_core_object_array(k, v)
        else:
            cfg.set_property(k, v)
    res = p.run(cfg)
    return res


def color(r, g, b):
    c = Gegl.Color.new("black")
    c.set_rgba(r, g, b, 1.0)
    return c


def test_image():
    img = Gimp.Image.new(400, 300, Gimp.ImageBaseType.RGB)
    bg = Gimp.Layer.new(img, "Fond", 400, 300, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
    img.insert_layer(bg, None, 0)
    Gimp.context_set_foreground(color(0.2, 0.4, 0.8))
    bg.edit_fill(Gimp.FillType.FOREGROUND)
    grp = Gimp.GroupLayer.new(img, "Groupe")
    img.insert_layer(grp, None, 0)
    a = Gimp.Layer.new(img, "Rouge", 400, 300, Gimp.ImageType.RGBA_IMAGE, 80, Gimp.LayerMode.MULTIPLY)
    img.insert_layer(a, grp, 0)
    a.fill(Gimp.FillType.TRANSPARENT)
    img.select_rectangle(Gimp.ChannelOps.REPLACE, 50, 50, 200, 150)
    Gimp.context_set_foreground(color(0.9, 0.1, 0.1))
    a.edit_fill(Gimp.FillType.FOREGROUND)
    Gimp.Selection.none(img)
    mask = a.create_mask(Gimp.AddMaskType.WHITE)
    a.add_mask(mask)
    return img


def count_layers(items):
    n = 0
    for it in items:
        n += 1
        if it.is_group():
            n += count_layers(it.get_children())
    return n


# 4.1.0 : aides communes des tests vectoriels (autrefois recopiées dans
# chaque section)
def vxml(layer):
    """XML des objets d'un calque vectoriel ("" en cas d'échec)."""
    r = run("chopgimp-vobjects-get-xml", layer=layer)
    return r.index(1) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else ""


def vcmd(image, c):
    """Commande d'objets vectoriels ; vrai si elle a réussi et agi."""
    r = run("chopgimp-vobjects-command", image=image, command=c)
    return bool(r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and r.index(1))


def layer_bytes(layer):
    """Décalage, taille et pixels R'G'B'A u8 d'un calque (comparaison exacte)."""
    b = layer.get_buffer()
    e = b.get_extent()
    return (layer.get_offsets()[1:], e.width, e.height,
            bytes(b.get(e, 1.0, "R'G'B'A u8", Gegl.AbyssPolicy.NONE)))


def rgba_at(l, x, y):
    """Pixel (0-255) d'un calque en coordonnées de l'image."""
    x0, y0 = l.get_offsets()[1:]
    return tuple(round(c * 255) for c in l.get_pixel(x - x0, y - y0).get_rgba_with_space(None))


def alpha_at(layer, x, y):
    """Alpha (0-255) d'un calque en coordonnées de l'image, 0 hors du calque."""
    ox, oy = layer.get_offsets()[1:]
    if x < ox or y < oy or x >= ox + layer.get_width() or y >= oy + layer.get_height():
        return 0
    b = layer.get_buffer()
    return bytes(b.get(Gegl.Rectangle.new(x - ox, y - oy, 1, 1), 1.0,
                       "R'G'B'A u8", Gegl.AbyssPolicy.NONE))[3]


def square(x, y, s):
    return ([(x, y), (x + s, y), (x + s, y + s), (x, y + s)], True)


def scene(w, h, shapes, fill=True, stroke=True, sw=2):
    """Image avec un calque vectoriel fait de @shapes, séparé en objets."""
    im = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    pa = Gimp.Path.new(im, "Formes")
    im.insert_path(pa, None, 0)
    for pts, closed in shapes:
        st = pa.bezier_stroke_new_moveto(*pts[0])
        for x, y in pts[1:]:
            pa.bezier_stroke_lineto(st, x, y)
        if closed:
            pa.stroke_close(st)
    vl = Gimp.VectorLayer.new(im, pa)
    im.insert_layer(vl, None, 0)
    vl.set_enable_fill(fill); vl.set_enable_stroke(stroke); vl.set_stroke_width(sw)
    vl.refresh()
    im.set_selected_layers([vl])
    c = functools.partial(vcmd, im)
    c("split-new")
    return im, vl, c


def all_layers(ls):
    for l in ls:
        yield l
        if isinstance(l, Gimp.GroupLayer):
            yield from all_layers(l.get_children())


try:
    # 1. PSD : export puis réimport (calques, groupe, masque, mode, opacité)
    img = test_image()
    psd = Gio.File.new_for_path(os.path.join(TMP, "test.psd"))
    res = run("file-psd-export", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": img, "file": psd})
    report(res.index(0) == Gimp.PDBStatusType.SUCCESS, "Export PSD", psd.get_path())
    img2 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, psd)
    top = img2.get_layers()
    grp = [l for l in top if l.is_group()]
    report(len(grp) == 1, "PSD : groupe de calques conservé", "%d groupe(s)" % len(grp))
    report(count_layers(top) == 3, "PSD : nombre de calques", "%d (attendu 3)" % count_layers(top))
    if grp:
        child = grp[0].get_children()[0]
        report(child.get_mask() is not None, "PSD : masque de fusion conservé")
        report(child.get_mode() == Gimp.LayerMode.MULTIPLY, "PSD : mode de fusion conservé",
               str(child.get_mode()))
        report(abs(child.get_opacity() - 80) < 1, "PSD : opacité conservée", "%.0f %%" % child.get_opacity())

    # 2. PDF : export puis réimport
    pdf = Gio.File.new_for_path(os.path.join(TMP, "test.pdf"))
    res = run("file-pdf-export", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": img, "file": pdf})
    report(res.index(0) == Gimp.PDBStatusType.SUCCESS, "Export PDF", pdf.get_path())
    img3 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, pdf)
    report(img3 is not None and len(img3.get_layers()) >= 1, "Import PDF",
           "%dx%d, %d page(s)" % (img3.get_width(), img3.get_height(), len(img3.get_layers())))

    # 3. Fonctions de calques façon Photoshop (plug-in photogimp_ps)
    for proc in ["photogimp-style-stroke", "photogimp-style-outer-glow", "photogimp-style-inner-shadow",
                 "photogimp-adj-curves", "photogimp-adj-hue-saturation", "photogimp-clipping-toggle",
                 "photogimp-stamp-visible", "photogimp-style-clear"]:
        im = test_image()
        lay = [l for l in im.get_layers() if l.is_group()][0].get_children()[0]
        if proc == "photogimp-clipping-toggle":
            # calque posé sur un autre (cas d'usage réel de l'écrêtage)
            lay = Gimp.Layer.new(im, "Texture", 400, 300, Gimp.ImageType.RGBA_IMAGE, 100,
                                 Gimp.LayerMode.NORMAL)
            im.insert_layer(lay, None, 0)
        im.set_selected_layers([lay])
        try:
            r = run(proc, **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im, "drawables": [lay]})
            ok_ = r.index(0) == Gimp.PDBStatusType.SUCCESS
            detail = ""
            if proc == "photogimp-clipping-toggle" and ok_:
                ok_ = lay.get_composite_mode() == Gimp.LayerCompositeMode.CLIP_TO_BACKDROP
                detail = "groupe « %s »" % lay.get_parent().get_name() if lay.get_parent() else ""
            report(ok_, "Calques : " + proc, detail)
        except Exception as e:
            report(False, "Calques : " + proc, repr(e)[:120])

    # 3b. Formes : un calque vectoriel à 2 formes → 2 calques vectoriels
    try:
        im = Gimp.Image.new(400, 300, Gimp.ImageBaseType.RGB)
        bg = Gimp.Layer.new(im, "Fond", 400, 300, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(bg, None, 0)
        path = Gimp.Path.new(im, "Formes")
        im.insert_path(path, None, 0)
        path.bezier_stroke_new_ellipse(100, 150, 50, 40, 0)
        path.bezier_stroke_new_ellipse(280, 150, 60, 50, 0)
        vl = Gimp.VectorLayer.new(im, path)
        im.insert_layer(vl, None, 0)
        vl.set_enable_fill(True)
        vl.set_fill_color(color(0.9, 0.2, 0.2))
        vl.refresh()
        r = run("photogimp-split-shapes", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                             "drawables": [vl]})
        vls = [l for l in im.get_layers() if isinstance(l, Gimp.VectorLayer)]
        ok_ = r.index(0) == Gimp.PDBStatusType.SUCCESS and len(vls) == 2
        same = ok_ and all(l.get_enable_fill() for l in vls)
        report(ok_ and same, "Formes : séparer les formes", "%d calque(s) vectoriel(s)" % len(vls))
    except Exception as e:
        report(False, "Formes : séparer les formes", repr(e)[:160])

    # 3c. Remplir d'après le contenu (Resynthesizer) : un carré rouge sur un
    #     dégradé doit disparaître
    try:
        im = Gimp.Image.new(300, 200, Gimp.ImageBaseType.RGB)
        bg = Gimp.Layer.new(im, "Fond", 300, 200, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(bg, None, 0)
        Gimp.context_set_foreground(color(0.2, 0.5, 0.3))
        Gimp.context_set_background(color(0.6, 0.8, 0.5))
        bg.edit_gradient_fill(Gimp.GradientType.LINEAR, 0, False, 1, 0, True, 0, 0, 300, 200)
        im.select_rectangle(Gimp.ChannelOps.REPLACE, 130, 80, 40, 40)
        Gimp.context_set_foreground(color(1.0, 0.0, 0.0))
        bg.edit_fill(Gimp.FillType.FOREGROUND)
        r = run("chopgimp-content-aware-fill", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                                  "drawables": [bg]})
        px = bg.get_pixel(150, 100).get_rgba()
        reddish = px[0] > 0.8 and px[1] < 0.2
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and not reddish,
               "Remplir d'après le contenu", "pixel central %.2f %.2f %.2f" % (px[0], px[1], px[2]))
    except Exception as e:
        report(False, "Remplir d'après le contenu", repr(e)[:160])

    # 3d. Effets de forme et style de calque (plug-in chopgimp_fx)
    for proc in ["chopgimp-fx-zigzag", "chopgimp-fx-wave", "chopgimp-fx-width",
                 "chopgimp-fx-stroke-outside", "chopgimp-layer-style", "chopgimp-fx-gradient-overlay"]:
        try:
            im = Gimp.Image.new(300, 200, Gimp.ImageBaseType.RGB)
            bg = Gimp.Layer.new(im, "Fond", 300, 200, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
            im.insert_layer(bg, None, 0)
            path = Gimp.Path.new(im, "Forme")
            im.insert_path(path, None, 0)
            path.bezier_stroke_new_ellipse(150, 100, 60, 40, 0)
            vl = Gimp.VectorLayer.new(im, path)
            im.insert_layer(vl, None, 0)
            vl.set_enable_fill(True); vl.set_enable_stroke(True); vl.set_stroke_width(4)
            vl.refresh()
            r = run(proc, **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im, "drawables": [vl]})
            report(r.index(0) == Gimp.PDBStatusType.SUCCESS, "Effets : " + proc)
        except Exception as e:
            report(False, "Effets : " + proc, repr(e)[:160])

    # 3e. Effets dynamiques : modifier / supprimer l'effet (parasite chopgimp-fx)
    def shape_image():
        im = Gimp.Image.new(300, 200, Gimp.ImageBaseType.RGB)
        bg = Gimp.Layer.new(im, "Fond", 300, 200, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(bg, None, 0)
        path = Gimp.Path.new(im, "Forme")
        im.insert_path(path, None, 0)
        path.bezier_stroke_new_ellipse(150, 100, 60, 40, 0)
        vl = Gimp.VectorLayer.new(im, path)
        im.insert_layer(vl, None, 0)
        vl.set_enable_fill(True); vl.set_enable_stroke(True); vl.set_stroke_width(4)
        vl.refresh()
        return im, vl

    def nonint(proc, im, d, **kw):
        return run(proc, **dict({"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im, "drawables": [d]}, **kw))

    def fx_of(item):
        par = item.get_parasite("chopgimp-fx")
        return par is not None

    # 4.5.0 : Zigzag, Position du contour, Flèches = effets vivants des objets
    # (le calque n'est plus reconstruit, pas de parasite chopgimp-fx)
    for proc, mark in [("chopgimp-fx-zigzag", "type=zigzag"), ("chopgimp-fx-stroke-outside", 'align="outside"'),
                       ("chopgimp-fx-arrows", "arrow-end=")]:
        name = "4.5.0 Effet vivant par objet : " + proc.replace("chopgimp-fx-", "")
        try:
            im, vl = shape_image()
            if proc == "chopgimp-fx-arrows":
                p2 = Gimp.Path.new(im, "Trait")
                im.insert_path(p2, None, 0)
                p2.stroke_new_from_points(Gimp.PathStrokeType.BEZIER,
                                          [20, 20, 20, 20, 20, 20, 250, 150, 250, 150, 250, 150], False)
                im.remove_layer(vl)
                vl = Gimp.VectorLayer.new(im, p2)
                im.insert_layer(vl, None, 0)
                vl.set_enable_stroke(True); vl.set_stroke_width(4); vl.refresh()
            n0 = len(im.get_layers())
            r1 = nonint(proc, im, vl)
            x = vxml(vl)
            okk = (r1.index(0) == Gimp.PDBStatusType.SUCCESS and vl.is_valid() and len(im.get_layers()) == n0
                   and im.get_selected_layers()[0] == vl and not fx_of(vl) and mark in x)
            report(okk, name, "couches %d→%d, %s" % (n0, len(im.get_layers()), mark in x))
        except Exception as e:
            report(False, name, repr(e)[:160])

    # 4.5.0 : un effet d'un ancien fichier (parasite chopgimp-fx, calque
    # reconstruit) reste modifiable : la forme d'origine revient avec l'effet vivant
    try:
        im, vl = shape_image()
        strokes = []
        for sid in vl.get_path().get_strokes():
            t, pts, closed = vl.get_path().stroke_get_points(sid)
            strokes.append([int(t), list(pts), bool(closed)])
        src = {"name": "Forme", "strokes": strokes, "fill": True, "fill-color": [1, 1, 1, 1],
               "stroke": True, "stroke-color": [0, 0, 0, 1], "stroke-width": 4}
        old = {"proc": "chopgimp-fx-zigzag", "args": {"size": 6, "ridges": 20, "smooth": False}, "src": src}
        vl.attach_parasite(Gimp.Parasite.new("chopgimp-fx", 3, json.dumps(old).encode()))
        r2 = nonint("chopgimp-fx-edit", im, vl)
        res = im.get_selected_layers()[0]
        x = vxml(res)
        report(r2.index(0) == Gimp.PDBStatusType.SUCCESS and res != vl and "type=zigzag" in x
               and not fx_of(res) and len(im.get_layers()) == 2,
               "4.5.0 Ancien effet (chopgimp-fx) modifié : forme d'origine + effet vivant",
               "%s %d" % ("type=zigzag" in x, len(im.get_layers())))
    except Exception as e:
        report(False, "4.5.0 Ancien effet (chopgimp-fx) modifié", repr(e)[:160])

    for proc in ["chopgimp-fx-brush-stroke", "chopgimp-fx-gradient-overlay"]:
        name = "Effet dynamique : " + proc.replace("chopgimp-fx-", "")
        try:
            im, vl = shape_image()
            if proc == "chopgimp-fx-arrows":       # les flèches s'appliquent aux traits ouverts
                p2 = Gimp.Path.new(im, "Trait")
                im.insert_path(p2, None, 0)
                p2.stroke_new_from_points(Gimp.PathStrokeType.BEZIER,
                                          [20, 20, 20, 20, 20, 20, 250, 150, 250, 150, 250, 150], False)
                im.remove_layer(vl)
                vl = Gimp.VectorLayer.new(im, p2)
                im.insert_layer(vl, None, 0)
                vl.set_enable_stroke(True); vl.set_stroke_width(4); vl.refresh()
            im.select_rectangle(Gimp.ChannelOps.REPLACE, 10, 10, 50, 40)
            n0 = len(im.get_layers())
            r1 = nonint(proc, im, vl)
            res = im.get_selected_layers()[0]
            r2 = nonint("chopgimp-fx-edit", im, res)
            res2 = im.get_selected_layers()[0]
            kept = fx_of(res2)
            r3 = nonint("chopgimp-fx-remove", im, res2)
            back = im.get_selected_layers()[0]
            sel = Gimp.Selection.bounds(im)
            okk = (r1.index(0) == r2.index(0) == r3.index(0) == Gimp.PDBStatusType.SUCCESS and kept
                   and not fx_of(back) and len(im.get_layers()) == n0
                   and isinstance(back, Gimp.VectorLayer)
                   and sel[1] and (sel[2], sel[3], sel[4], sel[5]) == (10, 10, 60, 50))
            report(okk, name, "couches %d→%d, sélection %r" % (n0, len(im.get_layers()), tuple(sel)[1:]))
        except Exception as e:
            report(False, name, repr(e)[:160])

    try:
        im, vl = shape_image()
        nonint("chopgimp-layer-style", im, vl)
        has_style = vl.get_parasite("chopgimp-style") is not None and \
            any(f.get_name().startswith("Style : ") for f in (vl.get_filters() or []))
        nonint("chopgimp-fx-remove", im, vl)
        gone = not any(f.get_name().startswith("Style : ") for f in (vl.get_filters() or []))
        report(has_style and gone, "Style de calque mémorisé puis supprimé")
    except Exception as e:
        report(False, "Style de calque mémorisé puis supprimé", repr(e)[:160])

    try:
        sc = open(os.path.join(Gimp.sysconf_directory(), "shortcutsrc")).read()
        report('"tools-spot-heal" "j"' in sc or '(action "tools-spot-heal" "j")' in sc,
               "Correcteur localisé sur J", "")
    except Exception as e:
        report(False, "Correcteur localisé sur J", repr(e)[:160])

    # 3f. Outils vectoriels (moteur d'Inkscape, procédures chopgimp-path-*)
    def vrun(name, **kw):
        p = pdb.lookup_procedure(name)
        if p is None:
            return None
        c = p.create_config()
        for k, v in kw.items():
            if k == "paths":
                c.set_core_object_array(k, v)
            else:
                c.set_property(k, v)
        return p.run(c)

    def vinfo(path):
        r = vrun("chopgimp-path-info", path=path)
        return r.index(1), r.index(2)

    try:
        import math
        im = Gimp.Image.new(400, 400, Gimp.ImageBaseType.RGB)
        a = Gimp.Path.new(im, "a"); im.insert_path(a, None, 0); a.bezier_stroke_new_ellipse(150, 200, 80, 80, 0)
        b = Gimp.Path.new(im, "b"); im.insert_path(b, None, 0); b.bezier_stroke_new_ellipse(250, 200, 80, 80, 0)
        sq = Gimp.Path.new(im, "sq"); im.insert_path(sq, None, 0)
        sq.stroke_new_from_points(Gimp.PathStrokeType.BEZIER,
                                  [100, 100] * 3 + [200, 100] * 3 + [200, 200] * 3 + [100, 200] * 3, True)
        A = vinfo(a)[1]
        areas = {}
        for op, nm in enumerate(["union", "soustraction", "intersection", "exclusion"]):
            r = vrun("chopgimp-path-boolean", paths=[a, b], operation=op)
            p = r.index(1); im.insert_path(p, None, 0)
            areas[nm] = vinfo(p)[1]
        inter = areas["intersection"]
        okk = (abs(areas["union"] - (2 * A - inter)) < 0.01 * A and
               abs(areas["soustraction"] - (A - inter)) < 0.01 * A and
               abs(areas["exclusion"] - (2 * A - 2 * inter)) < 0.01 * A and inter > 0)
        report(okk, "Vectoriel : Pathfinder (aires)", " ".join("%s=%.0f" % kv for kv in areas.items()))

        r = vrun("chopgimp-path-divide", paths=[a, b])
        report(r.index(1) == 3, "Vectoriel : Diviser", "%d morceaux" % r.index(1))

        res = {}
        for d in (10, -10):
            p = vrun("chopgimp-path-offset", path=sq, distance=d, join=0).index(1); im.insert_path(p, None, 0)
            res[d] = vinfo(p)[1]
        report(abs(res[10] - 120 * 120) < 150 and abs(res[-10] - 80 * 80) < 0.04 * 6400,
               "Vectoriel : décaler ±10 px", "aires %.0f / %.0f" % (res[10], res[-10]))

        p = vrun("chopgimp-path-outline", path=sq, width=10, join=0, cap=0).index(1); im.insert_path(p, None, 0)
        report(abs(vinfo(p)[1] - (110 * 110 - 90 * 90)) < 150, "Vectoriel : vectoriser le contour",
               "aire %.0f" % vinfo(p)[1])

        p = vrun("chopgimp-path-round-corners", path=sq, radius=20, **{"selected-only": False}).index(1)
        im.insert_path(p, None, 0)
        expect = 100 * 100 - (4 - math.pi) * 20 * 20
        report(abs(vinfo(p)[1] - expect) < 100, "Vectoriel : arrondir les coins", "aire %.0f" % vinfo(p)[1])

        p = vrun("chopgimp-path-simplify", path=a, tolerance=2.0).index(1); im.insert_path(p, None, 0)
        report(abs(vinfo(p)[1] - A) < 0.02 * A, "Vectoriel : simplifier", "%r" % (vinfo(p),))

        # nœuds : tout sélectionner puis rendre angulaires (lignes droites)
        n = Gimp.Path.new(im, "n"); im.insert_path(n, None, 0); n.bezier_stroke_new_ellipse(200, 200, 50, 50, 0)
        vrun("chopgimp-path-nodes", path=n, operation=18, value=0.0)
        vrun("chopgimp-path-nodes", path=n, operation=0, value=0.0)
        report(abs(vinfo(n)[1] - 2 * 50 * 50) < 20, "Vectoriel : nœuds angulaires", "aire %.0f" % vinfo(n)[1])

        # effet vivant : le rendu suit le chemin source
        vl = Gimp.VectorLayer.new(im, sq)
        im.insert_layer(vl, None, 0)
        vl.set_enable_fill(True); vl.refresh()
        w0 = vl.get_width()
        vl.attach_parasite(Gimp.Parasite.new("chopgimp-lpe", 3, list(b"[0]\ntype=offset\ndistance=20\n")))
        vl.refresh()
        w1 = vl.get_width()
        report(w1 >= w0 + 39, "Vectoriel : effet vivant (décalage)", "largeur %d → %d" % (w0, w1))
        for spec in ["taper\nwidth=20", "powerstroke\nwidths=0:2,0.5:30,1:2", "zigzag\nsize=8\nridges=20",
                     "wave\nsize=6", "envelope\ntl-x=30", "bend\nangle=90", "twist", "pucker", "round\nradius=15"]:
            r = vrun("chopgimp-path-effects", path=sq, spec="[0]\ntype=" + spec + "\n")
            if r.index(0) != Gimp.PDBStatusType.SUCCESS or not r.index(1):
                report(False, "Vectoriel : effet " + spec.split("\n")[0])
                break
        else:
            report(True, "Vectoriel : 9 effets de chemin calculés")
    except Exception as e:
        report(False, "Vectoriel", repr(e)[:200])

    # 3g. Texte : balises ChopGimp (Pango) et vectorisation
    try:
        im = Gimp.Image.new(800, 300, Gimp.ImageBaseType.RGB)
        bg = Gimp.Layer.new(im, "Fond", 800, 300, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(bg, None, 0)
        font = Gimp.Font.get_by_name("Sans-serif") or Gimp.context_get_font()

        def width_of(markup):
            t = Gimp.TextLayer.new(im, "x", font, 40.0, Gimp.Unit.pixel())
            im.insert_layer(t, None, 0)
            t.set_markup(markup)
            w = t.get_width()
            im.remove_layer(t)
            return w

        plain = width_of("<markup>Bonjour Monde</markup>")
        caps = width_of('<markup><span text_transform="uppercase">Bonjour Monde</span></markup>')
        sup = width_of('<markup>Bonjour <span baseline_shift="superscript">'
                       '<span font_scale="superscript">Monde</span></span></markup>')
        report(caps > plain and sup < plain, "Texte : capitales et exposant (balises Pango)",
               "largeurs %d / %d / %d" % (plain, caps, sup))

        t = Gimp.TextLayer.new(im, "Abc", font, 80.0, Gimp.Unit.pixel())
        im.insert_layer(t, None, 0)
        t.set_color(color(0.8, 0.1, 0.1))
        r = run("chopgimp-text-outline", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                            "drawables": [t]})
        sel = im.get_selected_layers()
        vl = sel[0] if sel else None
        okk = (r.index(0) == Gimp.PDBStatusType.SUCCESS and isinstance(vl, Gimp.VectorLayer) and
               vl.get_fill_color().get_rgba()[0] > 0.7 and len(vl.get_path().get_strokes()) >= 4)
        report(okk, "Texte : vectoriser (Ctrl+Maj+O)",
               "%d contours" % (len(vl.get_path().get_strokes()) if vl else 0))

        t = Gimp.TextLayer.new(im, "Abc", font, 80.0, Gimp.Unit.pixel())
        im.insert_layer(t, None, 0)
        r = run("chopgimp-text-outline-letters", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                                    "drawables": [t]})
        grp = im.get_selected_layers()[0]
        n = len(grp.get_children()) if isinstance(grp, Gimp.GroupLayer) else 0
        report(n == 3, "Texte : vectoriser lettre par lettre", "%d lettres" % n)
    except Exception as e:
        report(False, "Texte", repr(e)[:200])

    # 3h. Texte : déformation, texte sur tracé / dans une forme, transformations
    try:
        im = Gimp.Image.new(1000, 700, Gimp.ImageBaseType.RGB)
        bg = Gimp.Layer.new(im, "Fond", 1000, 700, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(bg, None, 0)
        font = Gimp.Font.get_by_name("Sans-serif") or Gimp.context_get_font()

        def fx(layer, spec):
            return run("chopgimp-text-fx-set", layer=layer, spec=spec, **{"push-undo": True})

        t = Gimp.TextLayer.new(im, "Bonjour ChopGimp", font, 60.0, Gimp.Unit.pixel())
        im.insert_layer(t, None, 0)
        t.set_offsets(100, 100)
        h0, off0 = t.get_height(), t.get_offsets()[1:]
        fx(t, "warp=arc;bend=50")
        h1 = t.get_height()
        okk = (h1 > h0 * 1.3 and isinstance(t, Gimp.TextLayer) and
               run("chopgimp-text-fx-get", layer=t).index(1).startswith("warp=arc"))
        fx(t, "")
        report(okk and t.get_height() == h0 and t.get_offsets()[1:] == off0,
               "Texte : déformation « arc » (texte modifiable, retour exact)",
               "hauteur %d → %d" % (h0, h1))

        styles = ["arc-lower", "arc-upper", "arch", "bulge", "shell-lower", "shell-upper", "flag",
                  "wave", "fish", "rise", "fisheye", "inflate", "squeeze", "twist"]
        bad = []
        for st in styles:
            fx(t, "warp=%s;bend=60;hdist=10;vdist=-10" % st)
            if t.get_width() < 50 or t.get_height() < 20:
                bad.append(st)
        fx(t, "")
        report(not bad, "Texte : 15 styles de déformation rendus", " ".join(bad))

        path = Gimp.Path.new(im, "courbe")
        im.insert_path(path, None, 0)
        sid = path.bezier_stroke_new_moveto(100, 600)
        path.bezier_stroke_cubicto(sid, 300, 300, 700, 300, 900, 600)
        fx(t, "path=%d;start=0;flip=0;shift=0" % path.get_tattoo())
        x, y = t.get_offsets()[1:]
        okk = t.get_height() > 150 and 50 < x < 200 and 250 < y < 450
        report(okk, "Texte : texte sur tracé", "%dx%d @ %d,%d" % (t.get_width(), t.get_height(), x, y))
        fx(t, "")

        ell = Gimp.Path.new(im, "forme")
        im.insert_path(ell, None, 0)
        ell.bezier_stroke_new_ellipse(500, 350, 250, 200, 0)
        t2 = Gimp.TextLayer.new(im, "Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do "
                                    "eiusmod tempor incididunt ut labore et dolore magna aliqua.",
                                font, 24.0, Gimp.Unit.pixel())
        im.insert_layer(t2, None, 0)
        fx(t2, "shape=%d;inset=4" % ell.get_tattoo())
        x, y = t2.get_offsets()[1:]
        okk = t2.get_width() <= 500 and 250 <= x and x + t2.get_width() <= 760 and t2.get_height() > 60
        report(okk, "Texte : texte dans une forme",
               "%dx%d @ %d,%d" % (t2.get_width(), t2.get_height(), x, y))

        t3 = Gimp.TextLayer.new(im, "Rotation", font, 50.0, Gimp.Unit.pixel())
        im.insert_layer(t3, None, 0)
        t3.set_offsets(300, 300)
        w0, h0 = t3.get_width(), t3.get_height()
        t3.transform_rotate(0.6, True, 0, 0)
        okk = isinstance(t3, Gimp.TextLayer) and t3.get_text() == "Rotation" and t3.get_height() > h0 * 1.5
        t3.transform_scale(300, 300, 700, 500)
        report(okk and abs(t3.get_width() - 400) <= 8,
               "Texte : rotation / mise à l'échelle sans pixelliser",
               "%dx%d → %dx%d" % (w0, h0, t3.get_width(), t3.get_height()))

        fx(t, "warp=flag;bend=40")
        xcf = os.path.join(TMP, "texte-fx.xcf")
        os.makedirs(TMP, exist_ok=True)
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(xcf), None)
        im2 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(xcf))
        specs = [run("chopgimp-text-fx-get", layer=l).index(1)
                 for l in im2.get_layers() if isinstance(l, Gimp.TextLayer)]
        report(any(sp.startswith("warp=flag") for sp in specs) and
               any(sp.startswith("shape=") for sp in specs),
               "Texte : effets conservés dans le XCF", " | ".join(specs))
    except Exception as e:
        report(False, "Texte (effets)", repr(e)[:200])

    # 3 bis. Import PSD avancé (plug-in chopgimp_psd) sur le PSD de test
    try:
        import runpy
        repo = os.environ.get("SMOKE_REPO", os.path.expanduser("~/DOCKER/photogimp-pro"))
        psd_path = os.path.join(TMP, "test.psd")
        runpy.run_path(os.path.join(repo, "tools", "fixtures", "make_psd.py"))["write"](psd_path)
        im = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(psd_path))
        def walk_all(ls):
            for l in ls:
                yield l
                if isinstance(l, Gimp.GroupLayer) and not l.get_name().startswith("⟲"):
                    yield from walk_all(l.get_children())
        top = {l.get_name(): l for l in walk_all(im.get_layers())}
        texts = [l for l in top.values() if isinstance(l, Gimp.TextLayer)]
        report(len(texts) == 3, "PSD : 3 textes modifiables", ", ".join(sorted(l.get_name() for l in texts)))
        titre = top.get("Titre")
        report(isinstance(titre, Gimp.TextLayer) and "Bonjour" in (titre.get_markup() or "") and
               "DejaVu Sans Bold" in titre.get_font().get_name() and abs(titre.get_font_size()[0] - 48) < 0.5,
               "PSD : texte à 2 styles (police, taille, balises)",
               titre.get_font().get_name() if titre else "absent")
        para = top.get("Paragraphe")
        spec = run("chopgimp-text-fx-get", layer=para).index(1) if isinstance(para, Gimp.TextLayer) else ""
        report((spec or "").startswith("warp=arc"), "PSD : déformation Arc reprise", spec or "")
        rect = top.get("Rectangle")
        report(isinstance(rect, Gimp.VectorLayer) and rect.get_enable_stroke() and
               abs(rect.get_stroke_width() - 4) < 0.1, "PSD : forme → calque vectoriel avec contour",
               type(rect).__name__)
        photo = top.get("Photo masquée")
        report(photo is not None and photo.get_mask() is not None and
               any(p.get_name().startswith("Masque vectoriel") for p in im.get_paths()),
               "PSD : masque vectoriel → masque + chemin")
        # 3.31.0 (lot 4b) : les effets deviennent les filtres de la fenêtre
        # Style de calque (nommés comme elle), plus des « Style : … » de chopgimp_fx
        styles = ("Ombre portée", "Contour", "Incrustation couleur")
        fx = [f.get_name() for f in (top["Effets"].get_filters() or []) if f.get_name() in styles] if "Effets" in top else []
        report(len(fx) == 3, "PSD : effets lfx2 → styles ChopGimp", ", ".join(fx))
        orig = [l for l in im.get_layers() if l.get_name().startswith("⟲")]
        report(len(orig) == 1 and not orig[0].get_visible() and len(orig[0].get_children()) == 10,
               "PSD : originaux gardés dans un groupe masqué",
               str(len(orig[0].get_children())) if orig else "absent")
        ops = {n: [f.get_operation_name() for f in (l.get_filters() or [])] for n, l in top.items()}
        report("gimp:levels" in ops.get("◐ Niveaux", []) and "gimp:curves" in ops.get("◐ Courbes", []) and
               "gimp:hue-saturation" in ops.get("◐ Teinte", []),
               "PSD : réglages Niveaux, Courbes, Teinte → filtres modifiables")
        report("gimp:brightness-contrast" in ops.get("Effets", []),
               "PSD : réglage écrêté → filtre sur le calque de base")
        fill = top.get("Remplissage")
        report(isinstance(fill, Gimp.VectorLayer) and abs(fill.get_opacity() - 30.2) < 1,
               "PSD : calque de remplissage → calque vectoriel")
        logo = top.get("Logo")
        report(isinstance(logo, Gimp.LinkLayer) and logo.get_offsets()[1:] == (20, 520),
               "PSD : objet dynamique → calque lié placé",
               str(logo.get_offsets()[1:]) if logo else "absent")
        # aller-retour : export PSD (formes + textes modifiables) puis réimport
        out_psd = os.path.join(TMP, "aller-retour.psd")
        ep = pdb.lookup_procedure("file-psd-export")
        ecfg = ep.create_config()
        ecfg.set_property("run-mode", Gimp.RunMode.NONINTERACTIVE)
        ecfg.set_property("image", im)
        ecfg.set_property("file", Gio.File.new_for_path(out_psd))
        ecfg.set_property("editable-shapes", True)
        ecfg.set_property("editable-text", True)
        ep.run(ecfg)
        im2 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(out_psd))
        all2 = {l.get_name(): l for l in walk_all(im2.get_layers())}
        report(isinstance(all2.get("Rectangle"), Gimp.VectorLayer) and
               all2["Rectangle"].get_enable_stroke(),
               "PSD : aller-retour, forme toujours vectorielle", type(all2.get("Rectangle")).__name__)
        report(isinstance(all2.get("Police absente"), Gimp.TextLayer) and
               all2["Police absente"].get_text() == "Police absente",
               "PSD : aller-retour, texte toujours modifiable", type(all2.get("Police absente")).__name__)
        par = im.get_parasite("chopgimp-psd-report")
        txt = bytes(b & 255 for b in par.get_data()).decode() if par else ""
        report("FooBarSans-Regular" in txt, "PSD : police absente signalée dans le rapport")
    except Exception as e:
        report(False, "Import PSD", repr(e)[:200])

    # 3 ter. Import vectoriel PDF / SVG / EPS (plug-in chopgimp_pdf)
    try:
        import runpy
        repo = os.environ.get("SMOKE_REPO", os.path.expanduser("~/DOCKER/photogimp-pro"))
        vdir = os.path.join(TMP, "vectoriel")
        runpy.run_path(os.path.join(repo, "tools", "fixtures", "make_vector.py"))["write"](vdir)
        runpy.run_path(os.path.join(repo, "tools", "fixtures", "make_pdf.py"))["write"](
            os.path.join(vdir, "test.pdf"))

        def load_v(name):
            im = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(os.path.join(vdir, name)))
            return im, list(all_layers(im.get_layers()))

        def n_objects(layers):
            return sum(vxml(l).count("<path ") for l in layers if isinstance(l, Gimp.VectorLayer))

        im, ls = load_v("test.pdf")
        by = {l.get_name(): l for l in ls}
        vec = [l for l in ls if isinstance(l, Gimp.VectorLayer)]
        report(n_objects(vec) >= 3 and "Bleu" in by and by["Bleu"].get_visible() and
               "Vert" in by and not by["Vert"].get_visible(),
               "PDF : calques OCG, un calque vectoriel à objets par calque",
               "%d calques, %d objets" % (len(vec), n_objects(vec)))
        report(isinstance(by.get("Bonjour PDF"), Gimp.TextLayer), "PDF : texte modifiable")
        report(any(n.startswith("Image ") for n in by) and
               any('type="linear"' in vxml(l) for l in vec),
               "PDF : image placée et dégradé vectoriel")
        im, ls = load_v("test.svg")
        by = {l.get_name(): l for l in ls}
        report("Fond" in by and "Dessin" in by and "Caché" in by and not by["Caché"].get_visible() and
               isinstance(by.get("Salut SVG"), Gimp.TextLayer),
               "SVG : calques Inkscape et texte modifiable")
        im, ls = load_v("test.eps")
        by = {l.get_name(): l for l in ls}
        report(isinstance(by.get("Bonjour EPS"), Gimp.TextLayer) and n_objects(ls) >= 2,
               "EPS : formes vectorielles et texte (Ghostscript)")
        # aller-retour SVG : export (calques Inkscape, noms, masqués) puis réimport
        im, ls = load_v("test.svg")
        report(not any(isinstance(l, Gimp.VectorLayer) and "aa0000" in l.get_name() for l in ls),
               "SVG : texte sans doublon en tracés")
        out_svg = os.path.join(vdir, "aller-retour.svg")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(out_svg), None)
        txt = open(out_svg, encoding="utf-8").read()
        import re as _re
        report(not _re.search(r'="-?\d+,\d', txt) and 'inkscape:groupmode="layer"' in txt and
               'inkscape:label="Caché"' in txt and "<text" in txt,
               "SVG : export valide (nombres, calques Inkscape, calque masqué, texte)")
        im2 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(out_svg))
        by2 = {l.get_name(): l for l in all_layers(im2.get_layers())}
        report("Fond" in by2 and "Caché" in by2 and not by2["Caché"].get_visible() and
               any(isinstance(l, Gimp.TextLayer) for l in by2.values()),
               "SVG : aller-retour (groupes, visibilité, texte)")
        # 3.27.2 (lot V4) : aller-retour des objets (groupes, découpes,
        # dégradés, transformations) : même arbre d'objets après réimport
        import sys as _sys
        _sys.path.insert(0, os.path.join(repo, "tools", "dev"))
        tsv = runpy.run_path(os.path.join(repo, "tools", "dev", "test_svg_vobjects.py"))
        with open(os.path.join(vdir, "objets.svg"), "w", encoding="utf-8") as f:
            f.write(tsv["TEST_SVG"])
        V = tsv["V"]

        def obj_sig(layers):
            out = []
            for l in layers:
                if isinstance(l, Gimp.VectorLayer):
                    out.append((l.get_name(), tuple(tsv["node_sig"](n) for n in V.from_xml(vxml(l)))))
            return out

        im, ls = load_v("objets.svg")
        sig1 = obj_sig(ls)
        dessin = dict(sig1).get("Dessin") or ()
        report(len(sig1) >= 2 and len(dessin) == 3 and dessin[0][0] == "G" and dessin[0][2],
               "SVG : objets, groupes et masque d'écrêtage dans un calque", "%d calques" % len(sig1))
        out2 = os.path.join(vdir, "objets-export.svg")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(out2), None)
        txt2 = open(out2, encoding="utf-8").read()
        report("<linearGradient" in txt2 and "<radialGradient" in txt2 and "clip-path=" in txt2 and
               'inkscape:label="Soleil"' in txt2,
               "SVG : export des objets (dégradés, découpes, noms)")
        im2, ls2 = load_v("objets-export.svg")
        sig2 = obj_sig(ls2)
        d = tsv["diff"](sig1, sig2)
        report(not d, "SVG : aller-retour des objets, même structure", "; ".join(d[:3]))
        res = run("file-chopgimp-svg-load-thumb", file=Gio.File.new_for_path(os.path.join(vdir, "test.svg")),
                  **{"thumb-size": 128})
        report(res is not None and res.index(0) == Gimp.PDBStatusType.SUCCESS and res.index(2) == 400,
               "SVG : vignette (fenêtre d'ouverture)")
    except Exception as e:
        report(False, "Import vectoriel", repr(e)[:200])

    # 3 quater. Objet dynamique : calques → XCF lié
    try:
        im = test_image()
        grp = [l for l in im.get_layers() if isinstance(l, Gimp.GroupLayer)][0]
        red = grp.get_children()[0]
        red.set_offsets(30, 40)
        r = run("chopgimp-smart-convert", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                             "drawables": [red]})
        links = [l for l in grp.get_children() if isinstance(l, Gimp.LinkLayer)]
        ok_ = (r.index(0) == Gimp.PDBStatusType.SUCCESS and len(links) == 1 and
               links[0].get_offsets()[1:] == (30, 40) and links[0].get_file().query_exists(None))
        report(ok_, "Objet dynamique : conversion en calque lié (XCF)",
               links[0].get_file().get_path() if links else str(r.index(0)))
    except Exception as e:
        report(False, "Objet dynamique", repr(e)[:200])

    # 3 quinquies. Base I : recadrage en perspective, redresser, Liquid Rescale
    try:
        def path_img(points):
            im = Gimp.Image.new(400, 300, Gimp.ImageBaseType.RGB)
            l = Gimp.Layer.new(im, "Fond", 400, 300, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
            im.insert_layer(l, None, 0)
            l.fill(Gimp.FillType.WHITE)
            p = Gimp.Path.new(im, "Repères")
            flat = []
            for x, y in points:
                flat += [x, y, x, y, x, y]
            p.stroke_new_from_points(Gimp.PathStrokeType.BEZIER, flat, False)
            im.insert_path(p, None, 0)
            im.set_selected_paths([p])
            return im, l

        im, l = path_img([(50, 40), (350, 60), (330, 260), (70, 240)])
        r = run("chopgimp-perspective-crop", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                                "drawables": [l]})
        # côtés moyens : (300,7 + 260,8) / 2 ≈ 281 et (200,9 + 200,6) / 2 ≈ 201
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and abs(im.get_width() - 281) <= 2 and
               abs(im.get_height() - 201) <= 2, "Recadrage en perspective (4 points)",
               "%dx%d" % (im.get_width(), im.get_height()))
        im, l = path_img([(20, 100), (380, 130)])
        r = run("chopgimp-straighten", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                          "drawables": [l]})
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and 300 < im.get_width() < 400 and
               im.get_height() < 300, "Redresser (2 points)", "%dx%d" % (im.get_width(), im.get_height()))
        im, l = path_img([(0, 0), (1, 1)])
        r = run("chopgimp-liquid-rescale", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                              "drawables": [l], "width-factor": 0.5, "height-factor": 1.0,
                                              "protect-selection": False})
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and im.get_width() == 200 and l.get_width() == 200,
               "Mise à l'échelle selon le contenu (liblqr)", "%dx%d" % (im.get_width(), im.get_height()))
    except Exception as e:
        report(False, "Base I", repr(e)[:200])

    # 3 sexies. Base II : calques de remplissage, instantané
    try:
        im = test_image()

        n0 = len(list(all_layers(im.get_layers())))
        r1 = run("chopgimp-fill-color", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                           "drawables": []})
        r2 = run("chopgimp-fill-pattern", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                             "drawables": []})
        kinds = [type(l).__name__ for l in all_layers(im.get_layers())]
        report(r1.index(0) == Gimp.PDBStatusType.SUCCESS and r2.index(0) == Gimp.PDBStatusType.SUCCESS and
               len(kinds) == n0 + 2 and "VectorLayer" in kinds,
               "Calques de remplissage (couleur unie, motif)", ", ".join(kinds))
        before = len(Gimp.get_images())
        r = run("chopgimp-snapshot-new", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                            "drawables": []})
        snaps = [i for i in Gimp.get_images() if i.get_parasite("chopgimp-snapshot-of")]
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and len(Gimp.get_images()) == before + 1 and
               snaps and len(snaps[0].get_layers()) == len(im.get_layers()),
               "Instantané (copie de l'image)")
        report(snaps and snaps[0].get_file() is None,
               "Instantané : aucun fichier dans /tmp (Ctrl+S demande où enregistrer)")
    except Exception as e:
        report(False, "Base II", repr(e)[:200])

    # 3 septies. Base III : génération de ressources (manuelle et à l'enregistrement)
    try:
        im = test_image()
        red = [l for l in im.get_layers() if isinstance(l, Gimp.GroupLayer)][0].get_children()[0]
        red.set_name("logo.png, vignette.jpg 50%")
        xcf = os.path.join(TMP, "ressources.xcf")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(xcf), None)
        res_dir = os.path.join(TMP, "ressources-ressources")
        r = run("chopgimp-generate-assets", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                               "drawables": []})
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and
               os.path.exists(os.path.join(res_dir, "logo.png")) and
               os.path.exists(os.path.join(res_dir, "vignette.jpg")),
               "Génération de ressources (calques nommés comme des fichiers)")
        red.set_name("../fuite.png, sous/dossier.png")
        run("chopgimp-generate-assets", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                           "drawables": []})
        report(not os.path.exists(os.path.join(TMP, "fuite.png")) and
               os.path.exists(os.path.join(res_dir, "sous", "dossier.png")),
               "Génération de ressources : rien hors du dossier")
        # (la génération à chaque enregistrement passe par l'enregistrement de
        # l'interface, Ctrl+S : vérifiée au banc graphique, pas ici)
    except Exception as e:
        report(False, "Base III", repr(e)[:200])

    # 3 octies. IA locale (modèles u2netp et super-résolution copiés par le lanceur)
    try:
        im = Gimp.Image.new(160, 120, Gimp.ImageBaseType.RGB)
        bg = Gimp.Layer.new(im, "Photo", 160, 120, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(bg, None, 0)
        Gimp.context_set_foreground(color(0.2, 0.4, 0.9))
        bg.edit_fill(Gimp.FillType.FOREGROUND)
        im.select_ellipse(Gimp.ChannelOps.REPLACE, 50, 25, 60, 70)
        Gimp.context_set_foreground(color(0.95, 0.75, 0.6))
        bg.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(im)
        r = run("chopgimp-ia-remove-background", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                                    "drawables": [bg]})
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and bg.get_mask() is not None,
               "IA : supprimer l'arrière-plan (masque)", str(r.index(1)) if r.length() > 1 else "")
        r = run("chopgimp-ia-select-subject", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                                 "drawables": [bg]})
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and not Gimp.Selection.is_empty(im),
               "IA : sélection du sujet")
        before = {i.get_id() for i in Gimp.get_images()}
        r = run("chopgimp-ia-upscale", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                          "drawables": [bg], "factor": 2})
        new = [i for i in Gimp.get_images() if i.get_id() not in before]
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and new and
               (new[0].get_width(), new[0].get_height()) == (320, 240),
               "IA : agrandissement ×2 (super-résolution)",
               "%dx%d" % (new[0].get_width(), new[0].get_height()) if new else str(r.index(1)))
    except Exception as e:
        report(False, "IA locale", repr(e)[:200])

    # 3 nonies. Atelier / BD (plug-in chopgimp_atelier, valeurs par défaut)
    try:
        im = Gimp.Image.new(600, 400, Gimp.ImageBaseType.RGB)
        bg = Gimp.Layer.new(im, "Fond", 600, 400, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(bg, None, 0)
        bg.fill(Gimp.FillType.WHITE)
        ink = Gimp.Layer.new(im, "Encrage", 600, 400, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(ink, None, 0)
        ink.fill(Gimp.FillType.TRANSPARENT)
        Gimp.context_set_foreground(color(0, 0, 0))
        for x, y, w, h in ((40, 40, 200, 150), (300, 60, 220, 260)):
            im.select_rectangle(Gimp.ChannelOps.REPLACE, x, y, w, h)
            im.select_rectangle(Gimp.ChannelOps.SUBTRACT, x + 6, y + 6, w - 12, h - 12)
            ink.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(im)

        def at(proc, drawables=None):
            return run(proc, **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                "drawables": drawables if drawables is not None else [ink]})

        def names():
            out = []
            def w_(ls):
                for l in ls:
                    out.append(l)
                    if isinstance(l, Gimp.GroupLayer):
                        w_(l.get_children())
            w_(im.get_layers())
            return out

        r = at("chopgimp-flats")
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and any(l.get_name() == "Aplats" for l in names()),
               "Atelier : aplats sous l'encrage", str(r.index(1)) if r.length() > 1 else "")
        at("chopgimp-sketch-layer")
        sk = [l for l in names() if l.get_parasite("chopgimp-sketch")]
        report(len(sk) == 1 and len(sk[0].get_filters() or []) == 1, "Atelier : calque de croquis bleu")
        at("chopgimp-comic-panels")
        cases = [l for l in names() if l.get_name().startswith("Case ")]
        report(len(cases) == 6 and all(isinstance(l, Gimp.VectorLayer) for l in cases),
               "Atelier : cases de BD (3 × 2)", str(len(cases)))
        r = at("chopgimp-comic-balloon")
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and any(l.get_name() == "Bulle" for l in names()) and
               any(isinstance(l, Gimp.TextLayer) for l in names()), "Atelier : bulle + texte")
        at("chopgimp-speed-lines")
        at("chopgimp-focus-lines")
        at("chopgimp-perspective-guides")
        nm = [l.get_name() for l in names()]
        report("Lignes de vitesse" in nm and "Lignes concentriques" in nm and
               any(n.startswith("⟂ Perspective") for n in nm),
               "Atelier : lignes de vitesse, concentriques, perspective")
        at("chopgimp-screentone", [bg])
        report(any(f.get_operation_name() == "gegl:newsprint" for f in (bg.get_filters() or [])),
               "Atelier : trame non destructive")
        case1 = [l for l in names() if l.get_name() == "Case 1"][0]
        _, cx, cy = case1.get_offsets()
        im.select_rectangle(Gimp.ChannelOps.REPLACE, cx, cy, 30, 30)
        r = at("chopgimp-vector-eraser", [case1])
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and
               len([l for l in names() if l.get_name() == "Case 1"]) == 1,
               "Atelier : gomme vectorielle",
               "%s n=%d %s" % (r.index(0), len([l for l in names() if l.get_name() == "Case 1"]),
                               str(r.index(1)) if r.length() > 1 else ""))
    except Exception as e:
        report(False, "Atelier", repr(e)[:200])

    # 3 decies. Filtre Contour (chopgimp:stroke), non destructif
    try:
        def contour_img(props):
            im = Gimp.Image.new(200, 200, Gimp.ImageBaseType.RGB)
            l = Gimp.Layer.new(im, "Objet", 200, 200, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
            im.insert_layer(l, None, 0)
            l.fill(Gimp.FillType.TRANSPARENT)
            Gimp.context_set_foreground(color(1.0, 0.0, 0.0))
            im.select_rectangle(Gimp.ChannelOps.REPLACE, 50, 50, 100, 100)
            l.edit_fill(Gimp.FillType.FOREGROUND)
            Gimp.Selection.none(im)
            f = Gimp.DrawableFilter.new(l, "chopgimp:stroke", "Contour")
            cfg = f.get_config()
            for k, v in props.items():
                cfg.set_property(k, v)
            f.update()
            l.append_filter(f)
            l.merge_filters()
            return im, l

        im, l = contour_img({"width": 6.0})
        out = rgba_at(l, 47, 100); inn = rgba_at(l, 53, 100); far = rgba_at(l, 30, 100)
        report(out[3] > 200 and out[0] < 60 and inn[0] > 200 and far[3] == 0,
               "Contour : extérieur noir autour de l'objet", "%s %s %s" % (out, inn, far))
        im.delete()
        im, l = contour_img({"width": 6.0, "position": 2})
        out = rgba_at(l, 47, 100); inn = rgba_at(l, 53, 100); mid = rgba_at(l, 100, 100)
        report(out[3] == 0 and inn[0] < 60 and inn[3] > 200 and mid[0] > 200,
               "Contour : intérieur", "%s %s %s" % (out, inn, mid))
        im.delete()
        im, l = contour_img({"width": 4.0, "dash-preset": 2})
        alphas = [rgba_at(l, 47, y)[3] for y in range(55, 145)]
        report(min(alphas) < 40 and max(alphas) > 200, "Contour : pointillés", str(alphas[:12]))
        im.delete()
    except Exception as e:
        report(False, "Contour", repr(e)[:200])

    # 3.27.3 (lot V5, V6 point 4) : Vectoriser, vectorisation dynamique
    try:
        def trace(drawable, options, sel=False, live=True):
            r = run("chopgimp-image-trace", drawable=drawable, options=options,
                    **{"selection-only": sel, "live": live})
            ok = r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS
            return r.index(1) if ok else None

        def trace_cmd(layer, cmd):
            r = run("chopgimp-image-trace-command", layer=layer, command=cmd)
            return (r.index(1), r.index(2)) if r is not None else (False, "")

        # logo noir et blanc : un disque et un carré noirs sur blanc
        im = Gimp.Image.new(300, 200, Gimp.ImageBaseType.RGB)
        logo = Gimp.Layer.new(im, "Logo", 300, 200, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(logo, None, 0)
        Gimp.context_set_background(color(1, 1, 1))
        logo.fill(Gimp.FillType.BACKGROUND)
        Gimp.context_set_foreground(color(0, 0, 0))
        im.select_ellipse(Gimp.ChannelOps.REPLACE, 20, 30, 120, 120)
        logo.edit_fill(Gimp.FillType.FOREGROUND)
        im.select_rectangle(Gimp.ChannelOps.REPLACE, 180, 50, 90, 90)
        logo.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(im)
        vl = trace(logo, "bw-logo")
        x = vxml(vl) if vl else ""
        report(vl is not None and isinstance(vl, Gimp.VectorLayer) and x.count("<path ") >= 2 and
               vl.get_parasite("chopgimp-trace") is not None,
               "Vectoriser : logo noir et blanc → calque vectoriel à objets, dynamique",
               "%s, %d objets" % (vl.get_name() if vl else "-", x.count("<path ")))
        # couleur : trois bandes de couleur → au moins 3 objets, groupés par couleur
        im2 = Gimp.Image.new(240, 120, Gimp.ImageBaseType.RGB)
        col = Gimp.Layer.new(im2, "Bandes", 240, 120, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im2.insert_layer(col, None, 0)
        for i, c in enumerate([(0.9, 0.1, 0.1), (0.1, 0.7, 0.2), (0.1, 0.2, 0.9)]):
            im2.select_rectangle(Gimp.ChannelOps.REPLACE, i * 80, 0, 80, 120)
            Gimp.context_set_foreground(color(*c))
            col.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(im2)
        cl = trace(col, "6-colors;ignore-white=0")
        cx = vxml(cl) if cl else ""
        report(cl is not None and cx.count("<path ") >= 3 and cx.count("<group ") >= 3,
               "Vectoriser : image en couleurs → objets groupés par couleur",
               "%d objets, %d groupes" % (cx.count("<path "), cx.count("<group ")))
        # sélection seulement : le carré seul
        im.select_rectangle(Gimp.ChannelOps.REPLACE, 170, 40, 110, 110)
        sl = trace(logo, "bw-logo", sel=True, live=False)
        sx = vxml(sl) if sl else ""
        Gimp.Selection.none(im)
        report(sl is not None and sx.count("<path ") == 1 and sl.get_parasite("chopgimp-trace") is None,
               "Vectoriser : sélection seulement, sans vectorisation dynamique",
               "%d objets" % sx.count("<path "))
        if vl:
            done, opts = trace_cmd(vl, "options")
            report(done and "threshold" in opts, "Vectorisation dynamique : options relues", opts[:120])
            done, ed = trace_cmd(vl, "edited")
            report(done and ed == "0", "Vectorisation dynamique : objets non modifiés", ed)
            # revectoriser avec d'autres réglages : même calque, parasite à jour
            done, _ = trace_cmd(vl, "retrace:noise=2")
            done2, opts2 = trace_cmd(vl, "options")
            report(done and "noise=2" in opts2.replace(" ", ""), "Vectorisation dynamique : revectoriser",
                   opts2[:120])
            # XCF : le parasite survit, les objets aussi
            xcf = os.path.join(TMP, "vectoriser.xcf")
            Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(xcf), None)
            imx = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(xcf))
            vx = [l for l in imx.get_layers() if isinstance(l, Gimp.VectorLayer) and
                  l.get_parasite("chopgimp-trace") is not None]
            okx = len(vx) == 1 and vxml(vx[0]).count("<path ") >= 2
            report(okx and trace_cmd(vx[0], "edited") == (True, "0"),
                   "Vectorisation dynamique : aller-retour XCF",
                   "%d calques dynamiques" % len(vx))
            # dupliquer garde la vectorisation dynamique
            dup = vl.copy()
            im.insert_layer(dup, None, 0)
            report(dup.get_parasite("chopgimp-trace") is not None,
                   "Vectorisation dynamique : gardée par la copie du calque")
            # décomposer : le parasite part, les objets restent
            n = vxml(vl).count("<path ")
            done, _ = trace_cmd(vl, "expand")
            report(done and vl.get_parasite("chopgimp-trace") is None and
                   vxml(vl).count("<path ") == n,
                   "Vectorisation dynamique : Décomposer", "%d objets" % n)
            imx.delete()
        im.delete()
        im2.delete()
    except Exception:
        report(False, "Vectoriser", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.27.5 : jointures, pixel art agrandi, allègement, vectorisation dynamique qui suit le calque
    try:
        import re, math

        def coords(layer):
            x = vxml(layer)
            nums = []
            for d in re.findall(r' d="([^"]*)"', x):
                nums += [float(v) for v in re.findall(r'-?[0-9.]+(?:e-?[0-9]+)?', d)]
            xs, ys = nums[0::2], nums[1::2]
            return (min(xs), min(ys), max(xs), max(ys)) if xs else (0, 0, 0, 0)

        def anchors(layer):
            return sum(d.count("C") + d.count("M") for d in re.findall(r' d="([^"]*)"', vxml(layer)))

        def near(a, b, tol=1.5):
            return all(abs(u - v) <= tol for u, v in zip(a, b))

        def pxa(l, x, y):
            ok_, x0, y0 = l.get_offsets()
            return round(l.get_pixel(x - x0, y - y0).get_rgba_with_space(None)[3] * 255)

        # jointures : un disque rouge sur fond bleu, en mode adjacent (pas de liseré transparent)
        Gimp.context_set_antialias(True)
        ims = Gimp.Image.new(200, 200, Gimp.ImageBaseType.RGB)
        ls_ = Gimp.Layer.new(ims, "Disque", 200, 200, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        ims.insert_layer(ls_, None, 0)
        Gimp.context_set_background(color(0.1, 0.2, 0.9)); ls_.fill(Gimp.FillType.BACKGROUND)
        ims.select_ellipse(Gimp.ChannelOps.REPLACE, 40, 40, 120, 120)
        Gimp.context_set_foreground(color(0.9, 0.1, 0.1)); ls_.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(ims)
        mins = {}
        for seams in (1, 0):
            v = trace(ls_, "6-colors;ignore-white=0;method=abutting;seams=%d" % seams, live=False)
            if v:
                mins[seams] = min(pxa(v, round(100 + 60 * math.cos(a / 57.3)), round(100 + 60 * math.sin(a / 57.3)))
                                  for a in range(0, 360, 3))
                ims.remove_layer(v)
        report(mins.get(1, 0) >= 250, "Vectoriser : pas de liseré entre formes adjacentes",
               "alpha min. sur le bord %s (sans « jointures » : %s)" % (mins.get(1), mins.get(0)))
        ims.delete()

        # pixel art agrandi 8× (1280 × 960 : plus d'1 Mpx) : tracé à sa vraie taille
        Gimp.context_set_antialias(False)
        Gimp.context_set_interpolation(Gimp.InterpolationType.NONE)
        imp = Gimp.Image.new(160, 120, Gimp.ImageBaseType.RGB)
        lp = Gimp.Layer.new(imp, "Pixel", 160, 120, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imp.insert_layer(lp, None, 0)
        Gimp.context_set_background(color(1, 1, 1)); lp.fill(Gimp.FillType.BACKGROUND)
        for i, (c, r) in enumerate([((0.9, 0.2, 0.1), (10, 10, 40, 30)), ((0.1, 0.6, 0.2), (60, 20, 50, 50)),
                                    ((0.2, 0.2, 0.8), (30, 70, 90, 30))]):
            imp.select_ellipse(Gimp.ChannelOps.REPLACE, *r)
            Gimp.context_set_foreground(color(*c)); lp.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(imp)
        imp.scale(1280, 960)
        t0 = time.time()
        vp = trace(lp, "pixel-art", live=False)
        dt = time.time() - t0
        b = coords(vp) if vp else (0, 0, 0, 0)
        report(vp is not None and b[2] <= 1280.01 and b[3] <= 960.01 and b[2] > 1000,
               "Vectoriser : pixel art agrandi 8× tracé à sa taille d'origine",
               "%.1f s, %d objets, cadre %s" % (dt, vxml(vp).count("<path ") if vp else 0,
                                                 tuple(round(v) for v in b)))
        # une grande image qui n'est pas du pixel art : refus clair, qui propose potrace
        lp2 = Gimp.Layer.new(imp, "Dégradé", 1280, 960, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imp.insert_layer(lp2, None, 0)
        Gimp.context_set_foreground(color(0, 0, 0)); Gimp.context_set_background(color(1, 1, 1))
        lp2.edit_gradient_fill(Gimp.GradientType.LINEAR, 0, False, 1, 0.0, True, 0, 0, 1280, 960)
        r = run("chopgimp-image-trace", drawable=lp2, options="pixel-art", **{"selection-only": False, "live": False})
        msg = r.index(1) if r is not None and r.index(0) != Gimp.PDBStatusType.SUCCESS else ""
        report(isinstance(msg, str) and "potrace" in msg, "Vectoriser : pixel art trop grand → message clair",
               str(msg)[:120])
        imp.delete()
        Gimp.context_set_antialias(True)
        Gimp.context_set_interpolation(Gimp.InterpolationType.CUBIC)

        # allègement : 1500 petites taches de couleur en haute fidélité
        import random
        random.seed(7)
        iml = Gimp.Image.new(1200, 900, Gimp.ImageBaseType.RGB)
        ll = Gimp.Layer.new(iml, "Taches", 1200, 900, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        iml.insert_layer(ll, None, 0)
        Gimp.context_set_background(color(0.5, 0.5, 0.5)); ll.fill(Gimp.FillType.BACKGROUND)
        for i in range(3500):
            iml.select_ellipse(Gimp.ChannelOps.REPLACE, random.randint(-10, 1190), random.randint(-10, 890),
                               random.randint(3, 40), random.randint(3, 40))
            Gimp.context_set_foreground(color(random.random(), random.random(), random.random()))
            ll.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(iml)
        res = {}
        for lighten in (0, 1):
            t0 = time.time()
            v = trace(ll, "photo-high;lighten=%d" % lighten, live=False)
            t1 = time.time()
            if v:
                v.transform_translate(3, 0)          # fluidité : un déplacement
                t2 = time.time()
                res[lighten] = (anchors(v), t1 - t0, t2 - t1)
                iml.remove_layer(v)
        a0, a1 = res.get(0, (0, 0, 0)), res.get(1, (0, 0, 0))
        report(a0[0] > 150000 and 0 < a1[0] < a0[0],
               "Vectoriser : « Alléger les résultats lourds »",
               "%d → %d points d'ancrage ; tracé %.1f → %.1f s ; déplacement %.2f → %.2f s" %
               (a0[0], a1[0], a0[1], a1[1], a0[2], a1[2]))
        iml.delete()

        # vectorisation dynamique : suit l'échelle, le déplacement, le retournement et le recadrage
        imt = Gimp.Image.new(300, 200, Gimp.ImageBaseType.RGB)
        lt = Gimp.Layer.new(imt, "Logo", 300, 200, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imt.insert_layer(lt, None, 0)
        Gimp.context_set_background(color(1, 1, 1)); lt.fill(Gimp.FillType.BACKGROUND)
        Gimp.context_set_foreground(color(0, 0, 0))
        imt.select_ellipse(Gimp.ChannelOps.REPLACE, 20, 30, 120, 120); lt.edit_fill(Gimp.FillType.FOREGROUND)
        imt.select_rectangle(Gimp.ChannelOps.REPLACE, 180, 50, 90, 90); lt.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(imt)
        vt = trace(lt, "bw-logo")
        if vt:
            steps = []
            def check(name, expect):
                b1 = coords(vt)
                ed = trace_cmd(vt, "edited")[1]
                done, _ = trace_cmd(vt, "retrace")
                b2 = coords(vt)
                ed2 = trace_cmd(vt, "edited")[1]
                ok = near(b1, expect) and near(b2, expect) and ed == "0" and ed2 == "0" and done
                steps.append(ok)
                report(ok, "Vectorisation dynamique : suit « %s »" % name,
                       "attendu %s, objets %s, revectorisé %s, modifié %s/%s" %
                       (tuple(round(v) for v in expect), tuple(round(v) for v in b1),
                        tuple(round(v) for v in b2), ed, ed2))
            b0 = coords(vt)
            imt.scale(600, 400)
            check("Mettre l'image à l'échelle", tuple(v * 2 for v in b0))
            b0 = coords(vt)
            vt.transform_translate(10, 5)
            check("déplacer le calque", (b0[0] + 10, b0[1] + 5, b0[2] + 10, b0[3] + 5))
            b0 = coords(vt)
            imt.flip(Gimp.OrientationType.HORIZONTAL)
            check("Retourner l'image", (600 - b0[2], b0[1], 600 - b0[0], b0[3]))
            b0 = coords(vt)
            imt.crop(500, 380, 40, 10)
            check("Recadrer l'image", (b0[0] - 40, b0[1] - 10, b0[2] - 40, b0[3] - 10))
            # aller-retour XCF après transformations : toujours « non modifié »
            xcft = os.path.join(TMP, "vectoriser-transforme.xcf")
            Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, imt, Gio.File.new_for_path(xcft), None)
            imx2 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(xcft))
            vx2 = [l for l in imx2.get_layers() if l.get_parasite("chopgimp-trace") is not None]
            report(len(vx2) == 1 and trace_cmd(vx2[0], "edited")[1] == "0" and
                   vx2[0].get_parasite("chopgimp-trace-matrix") is not None,
                   "Vectorisation dynamique : transformée, aller-retour XCF",
                   "modifié %s" % (trace_cmd(vx2[0], "edited")[1] if vx2 else "-"))
            imx2.delete()
            # en couleurs (couleurs non exactes en flottant), mise à l'échelle 3/4, XCF
            imc = Gimp.Image.new(240, 160, Gimp.ImageBaseType.RGB)
            lc = Gimp.Layer.new(imc, "Couleurs", 240, 160, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
            imc.insert_layer(lc, None, 0)
            Gimp.context_set_background(color(0.55, 0.62, 0.23)); lc.fill(Gimp.FillType.BACKGROUND)
            imc.select_ellipse(Gimp.ChannelOps.REPLACE, 30, 30, 100, 90)
            Gimp.context_set_foreground(color(0.31, 0.12, 0.67)); lc.edit_fill(Gimp.FillType.FOREGROUND)
            Gimp.Selection.none(imc)
            vc = trace(lc, "6-colors;ignore-white=0")
            imc.scale(180, 120)
            xcfc = os.path.join(TMP, "vectoriser-couleurs.xcf")
            Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, imc, Gio.File.new_for_path(xcfc), None)
            imx3 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(xcfc))
            vx3 = [l for l in imx3.get_layers() if l.get_parasite("chopgimp-trace") is not None]
            report(vc is not None and len(vx3) == 1 and trace_cmd(vx3[0], "edited")[1] == "0",
                   "Vectorisation dynamique : couleurs, mise à l'échelle 3/4, aller-retour XCF",
                   "modifié %s" % (trace_cmd(vx3[0], "edited")[1] if vx3 else "-"))
            imx3.delete()
            imc.delete()
            # une vraie modification reste détectée
            x = vxml(vt)
            run("chopgimp-vobjects-set-xml", layer=vt, xml=x.replace('color="0 0 0 1"', 'color="1 0 0 1"', 1))
            report(trace_cmd(vt, "edited")[1] == "1", "Vectorisation dynamique : modification détectée après transformations")
        imt.delete()
    except Exception:
        report(False, "Vectoriser 3.27.5", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.27.6 : outil Largeur (profils asymétriques, enregistrés), Distorsion d'objets,
    # filet anti-jointures qui suit le fond, vectorisation dynamique déplacée par l'outil Chemin
    try:
        import re

        def alpha_sum(layer):
            buf = layer.get_buffer()
            rect = buf.get_extent()
            data = buf.get(rect, 1.0, "A u8", Gegl.AbyssPolicy.NONE)
            return sum(data) / 255.0

        imw = Gimp.Image.new(400, 300, Gimp.ImageBaseType.RGB)
        bgw = Gimp.Layer.new(imw, "Fond", 400, 300, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imw.insert_layer(bgw, None, 0)
        pw = Gimp.Path.new(imw, "Deux")
        imw.insert_path(pw, None, 0)
        pw.bezier_stroke_new_ellipse(100, 150, 50, 40, 0)
        pw.bezier_stroke_new_ellipse(280, 150, 60, 50, 0)
        vw = Gimp.VectorLayer.new(imw, pw)
        imw.insert_layer(vw, None, 0)
        vw.set_enable_fill(False); vw.set_enable_stroke(True); vw.set_stroke_width(8)
        vw.refresh()
        imw.set_selected_layers([vw])

        ocmd = functools.partial(vcmd, imw)

        ocmd("split-new")
        ocmd("select-all")
        a_uni = alpha_sum(vw)
        ok_sym = ocmd("width-profile:0:1,0.5:3,1:1")
        a_sym = alpha_sum(vw)
        ok_asym = ocmd("width-profile:0:1,0.5:3/0.5,1:1")
        a_asym = alpha_sum(vw)
        x = vxml(vw)
        report(ok_sym and ok_asym and 'profile="0:1,0.5:3/0.5,1:1"' in x and a_uni < a_asym < a_sym,
               "Outil Largeur : profil asymétrique (un côté plus large)",
               "encre uniforme %d, asymétrique %d, symétrique %d" % (a_uni, a_asym, a_sym))
        ok_save = ocmd("save-profile:Test smoke")
        pf = os.path.join(Gimp.directory(), "chopgimp-width-profiles")
        txt = open(pf).read() if os.path.exists(pf) else ""
        report(ok_save and "Test smoke=0:1,0.5:3/0.5,1:1" in txt, "Outil Largeur : profil enregistré",
               txt.strip()[:80])
        ocmd("width-profile:uniform")

        # Déformation : les 15 styles, la distorsion reste modifiable et part dans le XML aplati
        styles = ["arc", "arc-lower", "arc-upper", "arch", "bulge", "shell-lower", "shell-upper", "flag",
                  "wave", "fish", "rise", "fisheye", "inflate", "squeeze", "twist"]
        b0 = (vw.get_offsets()[1:], vw.get_width(), vw.get_height())
        changed = []
        for st in styles:
            if ocmd("distort-warp:%s:60:0:0:0" % st):
                changed.append(alpha_sum(vw) != a_uni or
                               (vw.get_offsets()[1:], vw.get_width(), vw.get_height()) != b0)
            ocmd("distort-release")
        report(len(changed) == 15 and all(changed), "Distorsion : 15 déformations",
               "%d/%d appliquées et visibles" % (sum(changed), len(changed)))
        ocmd("distort-warp:arc:50:20:0:1")
        x = vxml(vw)
        report("type=distort" in x and "d-effective=" in x and "vertical=1" in x,
               "Distorsion : gardée dans les objets (modifiable), tracé aplati pour l'export")
        ocmd("distort-release")

        # Enveloppe à maille : un point tiré vers la gauche agrandit le calque
        w0, ox0 = vw.get_width(), vw.get_offsets()[1]
        ok_m = ocmd("distort-mesh:2:3") and ocmd("distort-mesh-point:0:-0.3:0")
        report(ok_m and vw.get_offsets()[1] < ox0 - 20, "Distorsion : enveloppe à maille, point déplacé",
               "x %d → %d" % (ox0, vw.get_offsets()[1]))
        ocmd("distort-release")
        # Distorsion libre : coin haut droit tiré vers la droite
        ok_f = ocmd("distort-free") and ocmd("distort-mesh-point:1:0.3:0")
        report(ok_f and vw.get_width() > w0 + 20, "Distorsion libre : 4 coins",
               "largeur %d → %d" % (w0, vw.get_width()))
        # XCF : la distorsion survit
        xcfw = os.path.join(TMP, "distorsion.xcf")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, imw, Gio.File.new_for_path(xcfw), None)
        imwx = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(xcfw))
        vwx = [l for l in imwx.get_layers() if isinstance(l, Gimp.VectorLayer)]
        report(len(vwx) == 1 and "type=distort" in vxml(vwx[0]) and vwx[0].get_width() == vw.get_width(),
               "Distorsion : aller-retour XCF", "largeur %s" % (vwx[0].get_width() if vwx else "-"))
        imwx.delete()
        # Décomposer : la forme distordue devient le tracé, plus d'effet
        wd = vw.get_width()
        ok_e = ocmd("distort-expand")
        x = vxml(vw)
        report(ok_e and "distort" not in x and abs(vw.get_width() - wd) <= 2 and x.count("<path ") == 2,
               "Distorsion : Décomposer", "largeur %d → %d" % (wd, vw.get_width()))
        # d'après l'objet du dessus : 2 objets → 1 objet dans l'enveloppe du second
        ocmd("select-all")
        ok_t = ocmd("distort-top")
        x = vxml(vw)
        report(ok_t and x.count("<path ") == 1 and "mode=mesh" in x,
               "Distorsion : créer d'après l'objet du dessus", "%d objet(s)" % x.count("<path "))
        imw.delete()

        # pixel art : le filet anti-jointures suit le fond
        imp = Gimp.Image.new(16, 16, Gimp.ImageBaseType.RGB)
        lp = Gimp.Layer.new(imp, "Pixels", 16, 16, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imp.insert_layer(lp, None, 0)
        Gimp.context_set_background(color(1, 1, 1)); lp.fill(Gimp.FillType.BACKGROUND)
        imp.select_rectangle(Gimp.ChannelOps.REPLACE, 4, 4, 6, 6)
        Gimp.context_set_foreground(color(1, 0, 0)); lp.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(imp)
        r = run("chopgimp-image-trace", drawable=lp, options="pixel-art;ignore-white=0",
                **{"selection-only": False, "live": False})
        vp = r.index(1) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else None
        x = vxml(vp) if vp else ""
        # le fond rouge seul passe au vert (comme dans le panneau Aspect)
        m = re.search(r'<fill type="color" color="1 0 0 1"/>', x)
        x2 = x[:m.start()] + '<fill type="color" color="0 1 0 1"/>' + x[m.end():] if m else x
        if vp:
            run("chopgimp-vobjects-set-xml", layer=vp, xml=x2)
        x3 = vxml(vp) if vp else ""
        report("follow-fill" in x and m is not None and
               re.search(r'<stroke type="color" color="0 1 0 1"[^>]*follow-fill', x3) is not None,
               "Vectoriser : le filet anti-jointures suit le fond", "%d objets" % x.count("<path "))
        imp.delete()

        # vectorisation dynamique : objets déplacés ensemble (outil Chemin), sans la matrice
        imv = Gimp.Image.new(300, 200, Gimp.ImageBaseType.RGB)
        lv = Gimp.Layer.new(imv, "Logo", 300, 200, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imv.insert_layer(lv, None, 0)
        Gimp.context_set_background(color(1, 1, 1)); lv.fill(Gimp.FillType.BACKGROUND)
        Gimp.context_set_foreground(color(0, 0, 0))
        imv.select_ellipse(Gimp.ChannelOps.REPLACE, 20, 30, 120, 120); lv.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(imv)
        r = run("chopgimp-image-trace", drawable=lv, options="bw-logo", **{"selection-only": False, "live": True})
        vv = r.index(1) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else None
        if vv:
            def box(layer):
                nums = []
                for d in re.findall(r' d="([^"]*)"', vxml(layer)):
                    nums += [float(v) for v in re.findall(r'-?[0-9.]+(?:e-?[0-9]+)?', d)]
                return (min(nums[0::2]), min(nums[1::2]), max(nums[0::2]), max(nums[1::2]))

            def shift(m):
                vals = [float(v) for v in re.findall(r'-?[0-9.]+(?:e-?[0-9]+)?', m.group(1))]
                out, k = [], 0
                def rep(mm):
                    nonlocal k
                    v = float(mm.group(0)) + (12 if k % 2 == 0 else 7)
                    k += 1
                    return repr(v)
                return ' d="%s"' % re.sub(r'-?[0-9.]+(?:e-?[0-9]+)?', rep, m.group(1))

            b1 = box(vv)
            run("chopgimp-vobjects-set-xml", layer=vv, xml=re.sub(r' d="([^"]*)"', shift, vxml(vv)))
            r1 = run("chopgimp-image-trace-command", layer=vv, command="edited")
            ed = r1.index(2) if r1 is not None else "?"
            run("chopgimp-image-trace-command", layer=vv, command="retrace")
            b2 = box(vv)
            okv = ed == "0" and all(abs(b2[i] - b1[i] - (12 if i % 2 == 0 else 7)) <= 1.5 for i in range(4))
            report(okv, "Vectorisation dynamique : suit un déplacement des objets (outil Chemin)",
                   "modifié %s, %s → %s" % (ed, tuple(round(v) for v in b1), tuple(round(v) for v in b2)))
        else:
            report(False, "Vectorisation dynamique : suit un déplacement des objets (outil Chemin)", "pas de tracé")
        imv.delete()
    except Exception:
        report(False, "3.27.6", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.28.1 : Peinture dynamique et Symboles
    try:
        import re

        iml = Gimp.Image.new(300, 300, Gimp.ImageBaseType.RGB)
        bgl = Gimp.Layer.new(iml, "Fond", 300, 300, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        iml.insert_layer(bgl, None, 0)
        pl = Gimp.Path.new(iml, "Croix")
        iml.insert_path(pl, None, 0)
        s0 = pl.bezier_stroke_new_moveto(50, 50)
        for x, y in [(250, 50), (250, 250), (50, 250)]:
            pl.bezier_stroke_lineto(s0, x, y)
        pl.stroke_close(s0)
        s1 = pl.bezier_stroke_new_moveto(50, 150); pl.bezier_stroke_lineto(s1, 250, 150)
        s2 = pl.bezier_stroke_new_moveto(150, 50); pl.bezier_stroke_lineto(s2, 150, 250)
        vl2 = Gimp.VectorLayer.new(iml, pl)
        iml.insert_layer(vl2, None, 0)
        vl2.set_enable_fill(False); vl2.set_enable_stroke(True); vl2.set_stroke_width(2)
        vl2.refresh()
        iml.set_selected_layers([vl2])

        lcmd = functools.partial(vcmd, iml)

        lcmd("split-new"); lcmd("select-all")
        ok_mk = lcmd("livepaint-make")
        x = vxml(vl2)
        nf = x.count('livepaint="face"')
        report(ok_mk and 'livepaint="group' in x and nf == 4 and x.count('livepaint="edge') >= 8,
               "Peinture dynamique : 4 zones et les segments d'un rectangle coupé par une croix",
               "%d zones, %d segments" % (nf, x.count('livepaint="edge')))
        ok_f = lcmd("livepaint-fill:100:100:#ff0000")
        p1 = rgba_at(vl2, 100, 100); p2 = rgba_at(vl2, 200, 100)
        report(ok_f and p1[:3] == (255, 0, 0) and p1[3] == 255 and p2[3] == 0,
               "Peinture dynamique : le pot remplit une seule zone", "%s / %s" % (p1, p2))
        ok_s = lcmd("livepaint-stroke:150:100:#0000ff")
        report(ok_s and 'color="0 0 1 1"' in vxml(vl2), "Peinture dynamique : peindre un segment")

        # la ligne verticale bouge (-30 px) : les zones suivent, le rouge reste à sa zone
        x = vxml(vl2)
        src = x.index('livepaint="sources"')
        # le sous-chemin vertical x = 150 passe à x = 120 (dans le groupe masqué des tracés)
        def mv(m):
            d = m.group(0)
            return re.sub(r'M 150 50 C 150 50 150 250 150 250', 'M 120 50 C 120 50 120 250 120 250', d)
        x2 = x[:src] + re.sub(r' d="[^"]*"', mv, x[src:])
        report(x2 != x, "Peinture dynamique : tracé vertical trouvé pour le déplacer")
        run("chopgimp-vobjects-set-xml", layer=vl2, xml=x2)
        x3 = vxml(vl2)
        q1 = rgba_at(vl2, 80, 100); q2 = rgba_at(vl2, 135, 100)
        report(x3.count('livepaint="face"') == 4 and q1[:3] == (255, 0, 0) and q1[3] == 255 and q2[3] == 0,
               "Peinture dynamique : les zones suivent un tracé déplacé", "%s / %s" % (q1, q2))
        # un objet dessiné dans le groupe reste quand les zones sont refaites
        x4 = x3.replace("M 120 50 C 120 50 120 250 120 250", "M 150 50 C 150 50 150 250 150 250")
        own = re.search(r'<path [^>]*livepaint="face"[^>]*>.*?</path>', x3, re.S)
        extra = re.sub(r' id="[^"]*"', "", own.group(0)).replace(' livepaint="face"', "") if own else ""
        extra = re.sub(r' name="[^"]*"', ' name="Ajout"', extra)
        x4 = x4.replace(own.group(0), extra + own.group(0), 1) if own else x4
        run("chopgimp-vobjects-set-xml", layer=vl2, xml=x4)
        x5 = vxml(vl2)
        report(x4 != x3 and 'name="Ajout"' in x4 and x5.count('name="Ajout"') == 1 and
               x5.count('livepaint="face"') == 4,
               "Peinture dynamique : un objet ajouté au groupe est gardé",
               "%d ajout, %d zones" % (x5.count('name="Ajout"'), x5.count('livepaint="face"')))
        run("chopgimp-vobjects-set-xml", layer=vl2, xml=x3)
        lcmd("livepaint-select:80:100")
        ok_g = lcmd("livepaint-gap:5")
        report(ok_g and "gap=5" in vxml(vl2), "Peinture dynamique : options d'écarts")

        xcf = os.path.join(TMP, "peinture-dynamique.xcf")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, iml, Gio.File.new_for_path(xcf), None)
        imx = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(xcf))
        vx = [l for l in imx.get_layers() if l.is_vector_layer()]
        xx = vxml(vx[0]) if vx else ""
        report(xx.count('livepaint="face"') == 4 and 'color="1 0 0 1"' in xx,
               "Peinture dynamique : aller-retour XCF")
        imx.delete()

        lcmd("livepaint-select:80:100")
        ok_e = lcmd("livepaint-expand")
        xe = vxml(vl2)
        report(ok_e and "livepaint" not in xe and 'color="1 0 0 1"' in xe,
               "Peinture dynamique : décomposer", "%d objets" % xe.count("<path "))
        iml.delete()

        # Symboles
        ims = Gimp.Image.new(400, 300, Gimp.ImageBaseType.RGB)
        bgs = Gimp.Layer.new(ims, "Fond", 400, 300, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        ims.insert_layer(bgs, None, 0)
        ps = Gimp.Path.new(ims, "Fleur")
        ims.insert_path(ps, None, 0)
        ps.bezier_stroke_new_ellipse(60, 60, 30, 20, 0)
        ps.bezier_stroke_new_ellipse(120, 60, 20, 30, 0)
        vs = Gimp.VectorLayer.new(ims, ps)
        ims.insert_layer(vs, None, 0)
        vs.set_enable_fill(True); vs.set_enable_stroke(False)
        vs.refresh()
        ims.set_selected_layers([vs])

        scmd = functools.partial(vcmd, ims)

        scmd("split-new"); scmd("select-all")
        ok_n = scmd("symbol-new:Fleur")
        par = ims.get_parasite("chopgimp-symbols")
        ptxt = bytes(par.get_data()).decode() if par else ""
        report(ok_n and 'name="Fleur"' in ptxt and 'symbol="s1"' in vxml(vs),
               "Symboles : nouveau symbole (définition dans l'image, première occurrence)")
        ok_p = scmd("symbol-place:s1")
        xs = vxml(vs)
        report(ok_p and xs.count('symbol="s1"') == 2, "Symboles : placer une occurrence",
               "%d occurrence(s)" % xs.count('symbol="s1"'))
        # modifier une occurrence hors de « Modifier le symbole » : elle seule quitte le symbole
        m = re.search(r'<fill type="color" color="[^"]*"', xs)
        xs_out = xs[:m.start()] + '<fill type="color" color="0 0 1 1"' + xs[m.end():] if m else xs
        run("chopgimp-vobjects-set-xml", layer=vs, xml=xs_out)
        xo = vxml(vs)
        report(xo.count('symbol="s1"') == 1 and xo.count('color="0 0 1 1"') == 1,
               "Symboles : une occurrence modifiée hors du mode « Modifier le symbole » quitte le symbole",
               "%d occurrence(s)" % xo.count('symbol="s1"'))
        run("chopgimp-vobjects-set-xml", layer=vs, xml=xs)
        # dans « Modifier le symbole » (occurrence ouverte, ses objets sélectionnés) : un
        # alignement de ses objets change le symbole et l'autre occurrence suit
        par = ims.get_parasite("chopgimp-symbols")
        p_before = bytes(par.get_data()).decode() if par else ""
        ok_ed = scmd("symbol-edit:s1")
        ok_al = scmd("align-left")
        xs3 = vxml(vs)
        par = ims.get_parasite("chopgimp-symbols")
        ptxt = bytes(par.get_data()).decode() if par else ""
        occs = re.findall(r'<group [^>]*symbol="s1"[^>]*>(.*?)</group>', xs3, re.S)
        occs = [re.sub(r' id="[0-9]+"', "", o) for o in occs]
        report(ok_ed and ok_al and len(occs) == 2 and occs[0] == occs[1] and ptxt != p_before,
               "Symboles : modifier le symbole met à jour toutes les occurrences",
               "%d occurrence(s), symbole %s" % (len(occs), "modifié" if ptxt != p_before else "inchangé"))
        xcf = os.path.join(TMP, "symboles.xcf")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, ims, Gio.File.new_for_path(xcf), None)
        imx = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(xcf))
        px2 = imx.get_parasite("chopgimp-symbols")
        vx = [l for l in imx.get_layers() if l.is_vector_layer()]
        report(px2 is not None and vx and vxml(vx[0]).count('symbol="s1"') == 2,
               "Symboles : aller-retour XCF")
        imx.delete()
        run("chopgimp-vobjects-set-xml", layer=vs, xml=vxml(vs))   # sort de l'occurrence ouverte
        scmd("select-all")
        ok_b = scmd("symbol-break")
        report(ok_b and vxml(vs).count('symbol="s1"') == 0, "Symboles : rompre le lien")
        # import SVG : <symbol> / <use> → symbole et occurrences
        svgp = os.path.join(TMP, "symboles.svg")
        open(svgp, "w").write('<svg xmlns="http://www.w3.org/2000/svg" '
                              'xmlns:xlink="http://www.w3.org/1999/xlink" width="200" height="100">'
                              '<defs><symbol id="carre"><rect x="0" y="0" width="30" height="30" '
                              'fill="#00ff00"/></symbol></defs>'
                              '<use xlink:href="#carre" x="10" y="10"/>'
                              '<use xlink:href="#carre" x="120" y="40"/></svg>')
        imsv = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(svgp))
        psv = imsv.get_parasite("chopgimp-symbols")
        tsv = bytes(psv.get_data()).decode() if psv else ""
        vsv = [l for l in imsv.get_layers() if l.is_vector_layer()]
        nsv = sum(vxml(l).count('symbol="svg-carre"') for l in vsv)
        report('id="svg-carre"' in tsv and nsv == 2, "Symboles : import SVG <symbol> / <use>",
               "%d occurrence(s)" % nsv)
        imsv.delete()
        ok_d = scmd("symbol-delete:s1")
        par = ims.get_parasite("chopgimp-symbols")
        ptxt = bytes(par.get_data()).decode() if par else ""
        report(ok_d and "<symbol " not in ptxt, "Symboles : supprimer")
        ims.delete()
    except Exception:
        report(False, "3.28.1", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.28.2 : petits défauts (contours à l'échelle, sélection d'objets
    # dans le XCF, convertir en maille, décomposer seulement la
    # distorsion, ombre en mode Produit pixellisée en calque)
    try:
        import re

        im3 = Gimp.Image.new(300, 300, Gimp.ImageBaseType.RGB)
        bg3 = Gimp.Layer.new(im3, "Fond", 300, 300, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im3.insert_layer(bg3, None, 0)
        p3 = Gimp.Path.new(im3, "Rect")
        im3.insert_path(p3, None, 0)
        s3 = p3.bezier_stroke_new_moveto(50, 50)
        for x, y in [(150, 50), (150, 150), (50, 150)]:
            p3.bezier_stroke_lineto(s3, x, y)
        p3.stroke_close(s3)
        vl3 = Gimp.VectorLayer.new(im3, p3)
        im3.insert_layer(vl3, None, 0)
        vl3.set_enable_fill(True); vl3.set_enable_stroke(True); vl3.set_stroke_width(4)
        vl3.refresh()
        im3.set_selected_layers([vl3])

        c3 = functools.partial(vcmd, im3)

        c3("split-new"); c3("select-all")
        ws = lambda: [float(v) for v in re.findall(r'<stroke[^>]*?\swidth="([0-9.]+)"', vxml(vl3))]
        w0 = ws()
        c3("scale-strokes:0"); ok_sc = c3("scale-objects:2")
        w1 = ws()
        c3("scale-strokes:1"); c3("scale-objects:0.5")
        w2 = ws()
        report(ok_sc and w0 and w1 and abs(w1[0] - w0[0] / 2) < 1e-6 and abs(w2[0] - w1[0]) < 1e-6,
               "Contours à l'échelle : option décochée, épaisseur conservée",
               "%s → %s → %s" % (w0[:1], w1[:1], w2[:1]))

        # sélection d'objets gardée par le XCF
        x3p = os.path.join(TMP, "sel328.xcf")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im3, Gio.File.new_for_path(x3p), None)
        im3b = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(x3p))
        lb = [l for l in im3b.get_layers() if l.is_vector_layer()][0]
        pb = lb.get_parasite("chopgimp-vobjects")
        tb = bytes(pb.get_data()).decode() if pb else ""
        msel = re.search(r'selection="([0-9 ]*)"', tb)
        report(bool(msel and msel.group(1).strip()), "Sélection d'objets gardée par le XCF",
               msel.group(0) if msel else "aucune")
        im3b.delete()

        # Déformation → Convertir en maille
        c3("select-all")
        ok_w = c3("distort-warp:arc:50")
        ok_m = c3("distort-to-mesh")
        xm = vxml(vl3)
        report(ok_w and ok_m and "mode=mesh" in xm and "mode=warp" not in xm,
               "Convertir la déformation en maille")

        # Décomposer : la distorsion seulement, les autres effets restent
        c3("distort-release")
        o_lpe = run("chopgimp-vobjects-command", image=im3, command="distort-warp:flag:40")
        xs = vxml(vl3)
        # un effet vivant ajouté à la main (zigzag) sous la distorsion
        xs2 = xs.replace("<lpe>", "<lpe>[9]\ntype=roughen\nsize=2\nseed=1\n", 1)
        ok_set = run("chopgimp-vobjects-set-xml", layer=vl3, xml=xs2) if xs2 != xs else None
        c3("select-all")
        ok_e = c3("distort-expand")
        xe = vxml(vl3)
        report(ok_e and "distort" not in xe and ("roughen" in xe or xs2 == xs),
               "Décomposer : seulement la distorsion",
               "effet restant : %s" % ("roughen" in xe))
        im3.delete()

        # Ombre portée en mode Produit : pixelliser → un calque en Produit
        im4 = Gimp.Image.new(200, 200, Gimp.ImageBaseType.RGB)
        b4 = Gimp.Layer.new(im4, "Fond", 200, 200, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im4.insert_layer(b4, None, 0)
        l4 = Gimp.Layer.new(im4, "Forme", 200, 200, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im4.insert_layer(l4, None, 0)
        l4.fill(Gimp.FillType.TRANSPARENT)
        im4.select_rectangle(Gimp.ChannelOps.REPLACE, 60, 60, 60, 60)
        Gimp.context_set_foreground(Gegl.Color.new("red"))
        l4.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(im4)
        f4 = Gimp.DrawableFilter.new(l4, "gegl:dropshadow", "Ombre portée")
        cf = f4.get_config()
        cf.set_property("x", 10.0); cf.set_property("y", 10.0)
        try:
            cf.set_property("blend-mode", "multiply")
        except Exception:
            pass
        f4.set_blend_mode(Gimp.LayerMode.REPLACE)
        f4.update()
        l4.append_filter(f4)
        l4.merge_filters()
        modes = [(l.get_name(), l.get_mode()) for l in im4.get_layers()]
        report(len(modes) == 3 and any(m == Gimp.LayerMode.MULTIPLY for _, m in modes),
               "Pixelliser : l'ombre en Produit devient un calque en Produit",
               ", ".join("%s/%s" % (n, m.value_nick if hasattr(m, "value_nick") else m) for n, m in modes))
        im4.delete()
    except Exception:
        report(False, "3.28.2", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.28.3 : croix de la brosse, Sélection rapide, Lasso magnétique,
    # boîte à outils par familles
    try:
        try:
            v = Gimp.gimprc_query("brush-crosshair")
        except Exception as e:
            v = "erreur : %s" % e
        report(str(v).strip() in ("0", "always"),
               "Croix au centre de la brosse : Toujours par défaut", "valeur : %s" % v)
        # l'opération doit exister dans le cœur de GIMP (outil enregistré
        # seulement si gegl_has_operation) : un filtre inconnu est refusé
        imq = Gimp.Image.new(64, 64, Gimp.ImageBaseType.RGB)
        lq = Gimp.Layer.new(imq, "q", 64, 64, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imq.insert_layer(lq, None, 0)
        try:
            fq = Gimp.DrawableFilter.new(lq, "gegl:paint-select", "test")
            okq = fq is not None
        except Exception as e:
            okq = False
        imq.delete()
        report(okq, "Sélection rapide : opération gegl:paint-select présente")
        rc = open(os.path.join(Gimp.sysconf_directory(), "toolrc")).read()
        order = [rc.find('"gimp-%s-tool"' % t) for t in
                 ("move", "magnetic-lasso", "paint-select", "paintbrush", "eraser",
                  "heal", "clone", "path", "shape", "live-paint-bucket", "width", "zoom")]
        report(all(p >= 0 for p in order) and order == sorted(order),
               "Boîte à outils par familles (Lasso magnétique, Sélection rapide, Gomme sous le pinceau…)",
               "positions : %s" % order)
        report('(active-tool "gimp-magnetic-lasso-tool")' in rc,
               "Lasso magnétique : outil affiché du groupe L")
    except Exception:
        report(False, "3.28.3", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.29.0 (vectoriel « complet », blocs 1 et 2) : angles dynamiques,
    # Ciseaux, Jonction, Cutter, objet clé, Aligner sur, Répéter la
    # transformation, Transformer chaque, panneau Transformation
    try:
        import re

        im9 = Gimp.Image.new(320, 320, Gimp.ImageBaseType.RGB)
        b9 = Gimp.Layer.new(im9, "Fond", 320, 320, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im9.insert_layer(b9, None, 0)
        p9 = Gimp.Path.new(im9, "Formes")
        im9.insert_path(p9, None, 0)
        for pts9, closed in [([(50, 50), (150, 50), (150, 150), (50, 150)], True),
                             ([(200, 50), (280, 50), (280, 130), (200, 130)], True),
                             ([(20, 250), (100, 250)], False),
                             ([(103, 250), (180, 250)], False)]:
            st9 = p9.bezier_stroke_new_moveto(*pts9[0])
            for x, y in pts9[1:]:
                p9.bezier_stroke_lineto(st9, x, y)
            if closed:
                p9.stroke_close(st9)
        vl9 = Gimp.VectorLayer.new(im9, p9)
        im9.insert_layer(vl9, None, 0)
        vl9.set_enable_fill(True); vl9.set_enable_stroke(True); vl9.set_stroke_width(2)
        vl9.refresh()
        im9.set_selected_layers([vl9])

        c9 = functools.partial(vcmd, im9)

        n9 = lambda: vxml(vl9).count("<path ")
        c9("split-new")
        n0 = n9()

        c9("select-all")
        ok_c = c9("corners:8:round")
        x_c = vxml(vl9)
        ok_c0 = c9("corners:0")
        report(ok_c and "type=corners" in x_c and "type=corners" not in vxml(vl9),
               "Angles dynamiques : ajoutés puis retirés", "%d objets" % n0)

        ok_cut = c9("cut-at:60:250")
        n_cut = n9()
        ok_join = c9("join-at:101.5:250:6")
        n_join = n9()
        report(ok_cut and n_cut == n0 + 1 and ok_join and n_join == n0,
               "Ciseaux puis Jonction", "%d → %d → %d objets" % (n0, n_cut, n_join))

        c9("select-none")
        ok_k = c9("knife:100:30:100:170")
        report(ok_k and n9() == n0 + 1, "Cutter : le carré tranché en deux", "%d objets" % n9())

        c9("select-all")
        ok_key = c9("key:0")
        ok_al = c9("align-left")
        ok_to = c9("align-to:artboard") and c9("key-none") and c9("align-top")
        c9("align-to:selection")
        report(ok_key and ok_al and ok_to, "Objet clé et « Aligner sur le plan de travail »")

        c9("select-all")
        n_sel = n9()
        ok_rec = c9("transform-record:1:0:0:1:10:0:1")
        ok_again = c9("transform-again")
        report(ok_rec and ok_again and n9() == 2 * n_sel,
               "Répéter la transformation (copie)", "%d → %d objets" % (n_sel, n9()))

        ok_each = c9("transform-each:150:150:0:0:30:0:0:4:1")
        report(ok_each and n9() > 2 * n_sel, "Transformer chaque (copie)", "%d objets" % n9())

        c9("select-all")
        ok_box = c9("box:0:10:10:120:120:15:0")
        ok_flip = c9("flip-h:4")
        report(ok_box and ok_flip, "Panneau Transformation : taille, angle, retournement")
        im9.delete()

        sysconf = Gimp.sysconf_directory()
        toolrc = os.path.join(sysconf, "toolrc")
        tr = open(toolrc).read() if os.path.exists(toolrc) else ""
        report(all(t in tr for t in ["gimp-curvature-tool", "gimp-vpencil-tool", "gimp-vsmooth-tool",
                                     "gimp-vscissors-tool", "gimp-vknife-tool", "gimp-vjoin-tool"]),
               "Outils Courbure, Crayon, Lissage, Ciseaux, Cutter, Jonction dans la boîte à outils")
    except Exception:
        report(False, "3.29.0", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.29.1 (vectoriel « complet », bloc 3 « couleur et matière ») :
    # Transition, filet de dégradé, dégradé libre, dégradé du contour,
    # masque d'opacité, motifs vectoriels
    try:
        im10 = Gimp.Image.new(400, 300, Gimp.ImageBaseType.RGB)
        b10 = Gimp.Layer.new(im10, "Fond", 400, 300, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im10.insert_layer(b10, None, 0)
        p10 = Gimp.Path.new(im10, "Formes")
        im10.insert_path(p10, None, 0)
        for pts10 in [[(20, 20), (80, 20), (80, 80), (20, 80)],
                      [(300, 20), (380, 20), (380, 100), (300, 100)],
                      [(20, 180), (140, 180), (140, 280), (20, 280)],
                      [(60, 200), (200, 200), (200, 260), (60, 260)]]:
            st10 = p10.bezier_stroke_new_moveto(*pts10[0])
            for x, y in pts10[1:]:
                p10.bezier_stroke_lineto(st10, x, y)
            p10.stroke_close(st10)
        vl10 = Gimp.VectorLayer.new(im10, p10)
        im10.insert_layer(vl10, None, 0)
        vl10.set_enable_fill(True); vl10.set_enable_stroke(True); vl10.set_stroke_width(2)
        vl10.refresh()
        im10.set_selected_layers([vl10])

        c10 = functools.partial(vcmd, im10)

        c10("split-new")

        # Transition entre les quatre carrés (objets clés, dans l'ordre)
        ok_s = c10("select-at:50:50")
        c10("select-all")
        n_all = vxml(vl10).count("<path ")
        ok_b = c10("blend-make")
        x_b = vxml(vl10)
        ok_st = c10("blend-steps:5")
        x_s = vxml(vl10)
        report(ok_s and ok_b and 'blend="blend' in x_b and ok_st and
               x_s.count('blend="step"') == 5 * (n_all - 1),
               "Transition : étapes générées puis 5 étapes par paire",
               "%d objets clés, %d étapes" % (n_all, x_s.count('blend="step"')))
        ok_rv = c10("blend-reverse")
        ok_ex = c10("blend-expand")
        x_e = vxml(vl10)
        report(ok_rv and ok_ex and "blend=" not in x_e and x_e.count("<path ") == n_all + 5 * (n_all - 1),
               "Transition : inverser puis décomposer", "%d objets" % x_e.count("<path "))
        im10.delete()

        # Filet, dégradé libre, dégradé du contour, masque d'opacité, motif
        im11 = Gimp.Image.new(400, 300, Gimp.ImageBaseType.RGB)
        b11 = Gimp.Layer.new(im11, "Fond", 400, 300, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im11.insert_layer(b11, None, 0)
        p11 = Gimp.Path.new(im11, "Formes")
        im11.insert_path(p11, None, 0)
        for pts11 in [[(20, 20), (120, 20), (120, 120), (20, 120)],
                      [(60, 60), (180, 60), (180, 180), (60, 180)],
                      [(250, 20), (380, 20), (380, 150), (250, 150)],
                      [(250, 200), (300, 200), (300, 250), (250, 250)]]:
            st11 = p11.bezier_stroke_new_moveto(*pts11[0])
            for x, y in pts11[1:]:
                p11.bezier_stroke_lineto(st11, x, y)
            p11.stroke_close(st11)
        vl11 = Gimp.VectorLayer.new(im11, p11)
        im11.insert_layer(vl11, None, 0)
        vl11.set_enable_fill(True); vl11.set_enable_stroke(True); vl11.set_stroke_width(3)
        vl11.refresh()
        im11.set_selected_layers([vl11])

        c11 = functools.partial(vcmd, im11)

        c11("split-new")

        ok_sel = c11("select-at:300:80")
        ok_m = c11("mesh-make:2:3:1:0.8")
        ok_mi = c11("mesh-insert:0.5:0.5:#ff0000")
        x_m = vxml(vl11)
        report(ok_sel and ok_m and 'type="mesh"' in x_m and ok_mi and 'material="3 4;' in x_m,
               "Filet de dégradé : créé (2 × 3) puis une rangée et une colonne ajoutées")

        c11("select-at:275:225")
        ok_f = c11("freeform-make")
        ok_g = c11("stroke-gradient:1")
        x_f = vxml(vl11)
        report(ok_f and 'type="freeform"' in x_f and ok_g and 'stroke-gradient="1"' in x_f,
               "Dégradé libre et dégradé le long du contour")

        # masque d'opacité : les deux carrés qui se chevauchent
        c11("select-none")
        c11("select-all")
        ok_om = c11("opmask-make")
        x_o = vxml(vl11)
        ok_ot = c11("opmask-toggle:4")
        x_o2 = vxml(vl11)
        ok_or = c11("opmask-release")
        report(ok_om and 'opmask="3"' in x_o and ok_ot and 'opmask="7"' in x_o2 and ok_or and
               "opmask=" not in vxml(vl11),
               "Masque d'opacité : créé (découpe), inversé, libéré")

        # motif : le petit carré devient un motif, appliqué au grand
        c11("select-at:275:225")
        ok_pm = c11("pattern-make:Damier")
        c11("select-at:300:80")
        ok_pa = c11("pattern-apply:Damier")
        ok_pt = c11("pattern-type:hex")
        x_p = vxml(vl11)
        report(ok_pm and ok_pa and 'type="vpattern"' in x_p and ok_pt and "type=hex" in x_p,
               "Motif vectoriel : créé, appliqué, pavage hexagonal")

        # rendu : le calque n'est pas vide après tout ça
        vl11.refresh() if hasattr(vl11, "refresh") else None
        report(vl11.get_width() > 0 and vl11.get_height() > 0, "Rendu des matières (calque non vide)")
        im11.delete()

        # finition 3.29.1 : transition qui suit un tracé de base, Cutter
        # sur un tracé ouvert
        import re as re12
        im12 = Gimp.Image.new(400, 300, Gimp.ImageBaseType.RGB)
        b12 = Gimp.Layer.new(im12, "Fond", 400, 300, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im12.insert_layer(b12, None, 0)
        p12 = Gimp.Path.new(im12, "Formes")
        im12.insert_path(p12, None, 0)
        for pts12, closed12 in [([(20, 100), (60, 100), (60, 140), (20, 140)], True),
                                ([(320, 100), (360, 100), (360, 140), (320, 140)], True),
                                ([(40, 120), (190, 20), (340, 120)], False)]:
            st12 = p12.bezier_stroke_new_moveto(*pts12[0])
            for x, y in pts12[1:]:
                p12.bezier_stroke_lineto(st12, x, y)
            if closed12:
                p12.stroke_close(st12)
        vl12 = Gimp.VectorLayer.new(im12, p12)
        im12.insert_layer(vl12, None, 0)
        vl12.set_enable_fill(True); vl12.set_enable_stroke(True); vl12.set_stroke_width(2)
        vl12.refresh()
        im12.set_selected_layers([vl12])

        c12 = functools.partial(vcmd, im12)

        c12("split-new")
        ok12 = c12("select-at:25:105") and c12("select-add-at:355:105") and c12("blend-make")
        c12("blend-steps:3")
        ok12s = c12("select-at:25:105") and c12("select-add-at:190:20") and c12("blend-spine")
        x12 = vxml(vl12)
        ys12 = []
        for blk in re12.findall(r'blend="step"[^>]*d="([^"]*)"', x12):
            nums = [float(t) for t in re12.findall(r'-?[0-9.]+', blk)]
            ys12 += nums[1::2]
        report(ok12 and ok12s and "spine=" in x12 and ys12 and min(ys12) < 80,
               "Transition : remplacer le tracé de base (les étapes suivent la courbe)",
               "y min des étapes : %s" % (min(ys12) if ys12 else "—"))
        im12.delete()

        im13 = Gimp.Image.new(300, 300, Gimp.ImageBaseType.RGB)
        b13 = Gimp.Layer.new(im13, "Fond", 300, 300, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im13.insert_layer(b13, None, 0)
        p13 = Gimp.Path.new(im13, "Trait")
        im13.insert_path(p13, None, 0)
        st13 = p13.bezier_stroke_new_moveto(20, 150)
        p13.bezier_stroke_lineto(st13, 280, 150)
        vl13 = Gimp.VectorLayer.new(im13, p13)
        im13.insert_layer(vl13, None, 0)
        vl13.set_enable_fill(False); vl13.set_enable_stroke(True); vl13.set_stroke_width(4)
        vl13.refresh()
        im13.set_selected_layers([vl13])
        run("chopgimp-vobjects-command", image=im13, command="split-new")
        run("chopgimp-vobjects-command", image=im13, command="select-all")
        r13 = run("chopgimp-vobjects-command", image=im13, command="knife:150:50:150:250")
        x13 = vxml(vl13)
        report(r13 is not None and r13.index(0) == Gimp.PDBStatusType.SUCCESS and
               x13.count("<path ") == 2,
               "Cutter : un tracé ouvert tranché en deux", "%d objets" % x13.count("<path "))
        im13.delete()

        sysconf = Gimp.sysconf_directory()
        toolrc = os.path.join(sysconf, "toolrc")
        tr = open(toolrc).read() if os.path.exists(toolrc) else ""
        report("gimp-vmesh-tool" in tr and "gimp-vblend-tool" in tr,
               "Outils Filet et Transition dans la boîte à outils")
    except Exception:
        report(False, "3.29.1", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.29.2 (vectoriel rapide) : glisser par caches, annulation par copie
    # de l'arbre, ouverture XCF sans rendu de l'ancien tracé ; le rendu
    # doit rester identique au pixel près
    try:
        import random as _r

        imf = Gimp.Image.new(400, 400, Gimp.ImageBaseType.RGB)
        pf = Gimp.Path.new(imf, "Formes")
        imf.insert_path(pf, None, 0)
        rnd = _r.Random(3)
        for i in range(40):
            x, y = rnd.uniform(10, 300), rnd.uniform(10, 300)
            sid = pf.bezier_stroke_new_moveto(x, y)
            pf.bezier_stroke_lineto(sid, x + rnd.uniform(10, 80), y + rnd.uniform(-5, 5))
            pf.bezier_stroke_lineto(sid, x + rnd.uniform(0, 40), y + rnd.uniform(10, 80))
            pf.stroke_close(sid)
        vf = Gimp.VectorLayer.new(imf, pf)
        imf.insert_layer(vf, None, 0)
        vf.refresh()
        imf.set_selected_layers([vf])
        vcmd(imf, "split-new")
        p0 = layer_bytes(vf)
        vcmd(imf, "select-all")
        moved = vcmd(imf, "drag-sim:1.3:0.7:30")
        p1 = layer_bytes(vf)
        x1 = vxml(vf)
        u = vcmd(imf, "bench-undo")
        p2 = layer_bytes(vf)
        report(u and p2 == p0, "3.29.2 annuler (copie de l'arbre) : pixels d'origine",
               "annulé=%s" % u)
        rr = vcmd(imf, "bench-redo")
        p3 = layer_bytes(vf)
        report(rr and p3 == p1, "3.29.2 rétablir : pixels après le glisser", "rétabli=%s" % rr)
        run("chopgimp-vobjects-set-xml", layer=vf, xml=x1)
        p1b = layer_bytes(vf)
        report(moved and p1 == p1b and p1 != p0,
               "3.29.2 glisser par caches : rendu final identique à un rendu complet",
               "déplacé=%s identique=%s" % (moved, p1 == p1b))
        pathf = os.path.join(TMP, "perf-3292.xcf")
        os.makedirs(TMP, exist_ok=True)
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, imf, Gio.File.new_for_path(pathf), None)
        imf2 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(pathf))
        lf2 = [l for l in imf2.get_layers() if l.get_name() == vf.get_name()]
        report(bool(lf2) and layer_bytes(lf2[0]) == p3 and vxml(lf2[0]).count("<path") == x1.count("<path"),
               "3.29.2 XCF rouvert sans rendu de l'ancien tracé : mêmes pixels, mêmes objets")
        imf2.delete()
        imf.delete()
    except Exception:
        report(False, "3.29.2", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.29.3 : nettoyage et sélection par couleur (Illustrator)
    try:
        im14 = Gimp.Image.new(300, 300, Gimp.ImageBaseType.RGB)
        b14 = Gimp.Layer.new(im14, "Fond", 300, 300, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im14.insert_layer(b14, None, 0)
        p14 = Gimp.Path.new(im14, "Formes")
        im14.insert_path(p14, None, 0)
        for x0, y0, w in ((20, 20, 80), (120, 20, 80), (20, 150, 80), (250, 250, 4)):
            st = p14.bezier_stroke_new_moveto(x0, y0)
            for x, y in ((x0 + w, y0), (x0 + w, y0 + w), (x0, y0 + w)):
                p14.bezier_stroke_lineto(st, x, y)
            p14.stroke_close(st)
        vl14 = Gimp.VectorLayer.new(im14, p14)
        im14.insert_layer(vl14, None, 0)
        vl14.set_enable_fill(True); vl14.set_enable_stroke(False)
        vl14.refresh()
        im14.set_selected_layers([vl14])
        run("chopgimp-vobjects-command", image=im14, command="split-new")

        n0 = vxml(vl14).count("<path ")
        r = run("chopgimp-vobjects-command", image=im14, command="delete-smaller:100")
        n1 = vxml(vl14).count("<path ")
        report(r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and n0 == 4 and n1 == 3,
               "Supprimer les petits objets (côté < 10 px)", "%d → %d objets" % (n0, n1))
        run("chopgimp-vobjects-command", image=im14, command="select-at:60:60")
        r = run("chopgimp-vobjects-command", image=im14, command="select-same-fill")
        report(r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS,
               "Sélectionner > Même couleur de fond")
        r = run("chopgimp-vobjects-command", image=im14, command="select-next-above")
        report(r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS,
               "Objet suivant dessus (Ctrl+Alt+])")
        r = run("chopgimp-vobjects-command", image=im14, command="simplify:1.5")
        report(r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and
               vxml(vl14).count("<path ") == 3, "Simplifier (sans perte d'objet)")
        r = run("chopgimp-vobjects-command", image=im14, command="fill-holes:100")
        report(r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS,
               "Remplir les petits trous")
        # 3.29.3 (suite) : aperçu de Simplifier annulé, Couleurs du dessin
        import re
        x_before = vxml(vl14)
        r = run("chopgimp-vobjects-command", image=im14, command="simplify-preview:30")
        report(r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and vxml(vl14) == x_before,
               "Simplifier : aperçu en direct puis Annuler (tracés d'origine rendus)")
        xr = re.sub(r'<fill type="color" color="[^"]*"', '<fill type="color" color="1 0 0 1"', vxml(vl14))
        run("chopgimp-vobjects-set-xml", layer=vl14, xml=xr)
        r = run("chopgimp-vobjects-command", image=im14, command="replace-color:ff0000ff:00ff00")
        xr2 = vxml(vl14)
        report(r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and r.index(1) and
               'color="0 1 0 1"' in xr2 and 'color="1 0 0 1"' not in xr2,
               "Couleurs du dessin : une couleur remplacée partout")
        r = run("chopgimp-vobjects-command", image=im14, command="merge-same-color")
        n2 = vxml(vl14).count("<path ")
        report(r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and n2 == 1,
               "Fusionner les formes de même couleur", "%d objet(s)" % n2)
        im14.delete()

        # filet : tangentes (lignes courbes) et export SVG en <meshgradient>
        im15 = Gimp.Image.new(200, 200, Gimp.ImageBaseType.RGB)
        p15 = Gimp.Path.new(im15, "Carré")
        im15.insert_path(p15, None, 0)
        st = p15.bezier_stroke_new_moveto(20, 20)
        for x, y in ((180, 20), (180, 180), (20, 180)):
            p15.bezier_stroke_lineto(st, x, y)
        p15.stroke_close(st)
        st = p15.bezier_stroke_new_moveto(185, 185)
        for x, y in ((195, 185), (195, 195), (185, 195)):
            p15.bezier_stroke_lineto(st, x, y)
        p15.stroke_close(st)
        vl15 = Gimp.VectorLayer.new(im15, p15)
        im15.insert_layer(vl15, None, 0)
        vl15.set_enable_fill(True); vl15.set_enable_stroke(False)
        vl15.refresh()
        im15.set_selected_layers([vl15])

        c15 = functools.partial(vcmd, im15)

        def px15():
            b = vl15.get_buffer()
            e = b.get_extent()
            return bytes(b.get(e, 1.0, "R'G'B'A u8", Gegl.AbyssPolicy.NONE))

        c15("split-new")
        c15("select-at:100:100")
        c15("mesh-make:2:2:1:0.9")
        x15 = run("chopgimp-vobjects-get-xml", layer=vl15).index(1)
        m15 = re.search(r'material="([^"]*)"', x15)
        ok_t = False
        if m15:
            nodes = m15.group(1).split(";")
            if len(nodes) == 10:
                # nœud central rouge : la courbure des lignes se voit
                nodes[5] = ",".join(nodes[5].split(",")[:2] + ["#ff0000ff"])
                x15a = x15.replace(m15.group(1), ";".join(nodes))
                run("chopgimp-vobjects-set-xml", layer=vl15, xml=x15a)
                q0 = px15()
                x15, m15 = x15a, re.search(r'material="([^"]*)"', x15a)
                nodes[5] = ",".join(nodes[5].split(",")[:3] + ["0.15", "0.1", "0", "0"])
                x15b = x15.replace(m15.group(1), ";".join(nodes))
                run("chopgimp-vobjects-set-xml", layer=vl15, xml=x15b)
                x15c = run("chopgimp-vobjects-get-xml", layer=vl15).index(1)
                ok_t = px15() != q0 and ",0.15,0.1,0,0" in x15c
        report(ok_t, "Filet : tangentes d'un nœud (lignes courbes, gardées dans le XML)")
        out15 = os.path.join(TMP, "filet-3293.svg")
        os.makedirs(TMP, exist_ok=True)
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im15, Gio.File.new_for_path(out15), None)
        t15 = open(out15, encoding="utf-8").read()
        report("<meshgradient" in t15 and t15.count("<meshpatch>") == 4 and "url(#" in t15,
               "Export SVG du filet en <meshgradient> (couleur de repli)",
               "%d meshpatch" % t15.count("<meshpatch>"))
        im15.delete()

        tr = open(os.path.join(Gimp.sysconf_directory(), "toolrc")).read()
        # 4.3.0 : 7 cases (tracer, forme, construire et colorier, modifier
        # les tracés, plan de travail et perspective, texte)
        pos = [tr.find('"gimp-%s-tool"' % t) for t in ("direct-select", "path", "vpencil", "shape",
                                                       "shape-builder", "vmesh", "width", "vscissors",
                                                       "artboard", "perspective-grid", "text")]
        report(all(p >= 0 for p in pos) and pos == sorted(pos) and
               '"gimp-cage-tool"\n            (icon-name "gimp-tool-cage")\n            (visible no)' in tr,
               "Boîte à outils : bloc vectoriel rangé par intention, outils rares masqués",
               "positions : %s" % pos)
    except Exception:
        report(False, "3.29.3", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.29.5 : finitions vectorielles (objet clé automatique, transitions
    # de groupes / orientées / tracé de base, dégradé libre en lignes,
    # dégradé en travers d'un contour à profil, peinture dynamique incrémentale)
    try:
        import re as re16

        def pixels16(layer):
            b = layer.get_buffer()
            return bytes(b.get(b.get_extent(), 1.0, "R'G'B'A u8", Gegl.AbyssPolicy.NONE))

        # objet clé automatique : « Aligner sur : l'objet clé » sans objet
        # clé = l'objet du dessus (ici le second carré, à x = 100)
        im, vl, c = scene(300, 200, [square(20, 20, 40), square(100, 100, 60)])
        c("select-all"); c("key-none"); c("align-to:key")
        ok_al = c("align-left")
        c("align-to:selection")
        report(ok_al and alpha_at(vl, 30, 40) == 0 and alpha_at(vl, 110, 40) > 0,
               "Aligner sur l'objet clé sans objet clé : l'objet du dessus sert de clé",
               "alpha (30,40)=%d (110,40)=%d" % (alpha_at(vl, 30, 40), alpha_at(vl, 110, 40)))
        im.delete()

        # transition entre deux groupes (2 formes chacun) : étapes = groupes
        im, vl, c = scene(400, 300, [square(20, 20, 30), square(60, 20, 30),
                                       square(300, 200, 30), square(340, 200, 30)])
        c("select-at:35:35"); c("select-add-at:75:35"); c("group")
        c("select-at:315:215"); c("select-add-at:355:215"); c("group")
        c("select-at:35:35"); c("select-add-at:315:215")
        ok_bm = c("blend-make")
        ok_bs = c("blend-steps:3")
        x = vxml(vl)
        steps = re16.findall(r'<group [^>]*blend="step"', x)
        report(ok_bm and ok_bs and len(steps) == 3 and x.count("<path ") == 4 + 3 * 2,
               "Transition : un groupe sert d'objet clé (étapes = groupes interpolés)",
               "%d étapes-groupes, %d tracés" % (len(steps), x.count("<path ")))
        im.delete()

        # tracé de base : les objets clés vont sur le tracé ; orienter le
        # long du tracé fait tourner les étapes
        im, vl, c = scene(400, 300, [square(20, 100, 40), square(320, 100, 40),
                                       ([(100, 250), (200, 60), (300, 250)], False)])
        c("select-at:25:105"); c("select-add-at:355:105"); c("blend-make")
        c("blend-steps:3")
        c("select-at:25:105"); c("select-add-at:200:60")
        ok_sp = c("blend-spine")
        a_old, a_new = alpha_at(vl, 40, 120), alpha_at(vl, 100, 250)
        report(ok_sp and a_old == 0 and a_new > 0,
               "Transition : le tracé de base déplace les objets clés",
               "alpha ancien centre %d, début du tracé %d" % (a_old, a_new))
        c("select-at:100:250")
        x0 = vxml(vl)
        ok_or = c("blend-steps:3:1")
        x1 = vxml(vl)
        d0 = re16.findall(r'blend="step"[^>]*d="([^"]*)"', x0)
        d1 = re16.findall(r'blend="step"[^>]*d="([^"]*)"', x1)
        report(ok_or and "orient=path" in x1 and len(d1) == 3 and d0 != d1,
               "Transition : « orienter le long du tracé » fait tourner les étapes")
        im.delete()

        # dégradé libre : mode Lignes (couleurs le long de la ligne)
        im, vl, c = scene(200, 200, [square(20, 20, 160)], stroke=False)
        c("select-all"); c("freeform-make")
        x = vxml(vl)
        pts = "points;0.1,0.5,#ff0000ff;0.9,0.5,#0000ffff;0.5,0.15,#00ff00ff"
        xa = re16.sub(r'material="points[^"]*"', 'material="%s"' % pts, x)
        run("chopgimp-vobjects-set-xml", layer=vl, xml=xa)
        qa = pixels16(vl)
        xb = re16.sub(r'material="points[^"]*"', 'material="%s"' % pts.replace("#0000ffff", "#0000ffff,l"), x)
        run("chopgimp-vobjects-set-xml", layer=vl, xml=xb)
        qb = pixels16(vl)
        report("#0000ffff,l" in vxml(vl) and qa != qb,
               "Dégradé libre : mode Lignes (gardé dans le XML, rendu différent)")
        im.delete()

        # dégradé en travers d'un contour à profil : épaisseur locale
        im, vl, c = scene(300, 120, [([(20, 60), (280, 60)], False)], fill=False, sw=40)
        c("select-all"); c("stroke-gradient:2"); c("width-profile:taper-end")
        x = vxml(vl)
        m = re16.search(r'<stroke ([^>]*?)/>', x)
        ok_x = False
        if m:
            attrs = re16.sub(r'(type|color)="[^"]*"\s*', '', m.group(1))
            xs = x.replace(m.group(0), '<stroke type="linear" x1="0" y1="0" x2="1" y2="0" %s>'
                           '<stop offset="0" color="0 0 0 1"/><stop offset="1" color="1 1 1 1"/>'
                           '</stroke>' % attrs)
            run("chopgimp-vobjects-set-xml", layer=vl, xml=xs)
            # à x = 150 (~20 px d'épaisseur sur 40), le dégradé suivant
            # l'épaisseur locale va du blanc au noir (écart ~230) ; sur la
            # largeur nominale il n'en couvrirait que la moitié (~120)
            b = vl.get_buffer()
            ox, oy = vl.get_offsets()[1:]
            col = bytes(b.get(Gegl.Rectangle.new(150 - ox, 30 - oy, 1, 60), 1.0,
                              "R'G'B'A u8", Gegl.AbyssPolicy.NONE))
            lum = [col[i] for i in range(0, len(col), 4) if col[i + 3] > 200]
            spread = (max(lum) - min(lum)) if lum else 0
            ok_x = 'stroke-gradient="2"' in xs and spread > 200
        report(ok_x, "Dégradé en travers d'un contour à profil : il suit l'épaisseur locale",
               "écart %d sur la colonne x = 150" % (spread if m else -1))
        im.delete()

        # peinture dynamique : recalcul incrémental (zones retrouvées par
        # leur forme), couleurs gardées, plus rapide
        lines = [([(10 + 12 * i, 5), (10 + 12 * i, 395)], False) for i in range(30)] + \
                [([(5, 10 + 12 * i), (395, 10 + 12 * i)], False) for i in range(30)]
        im, vl, c = scene(400, 400, lines, fill=False, sw=1)
        c("select-all")
        t0 = time.time(); ok_lm = c("livepaint-make"); t_full = time.time() - t0
        c("livepaint-fill:16:16:#ff0000")
        t0 = time.time(); c("livepaint-gap:0.5"); t_inc = time.time() - t0
        x_inc = vxml(vl)
        # le gain se mesure en relançant ChopGimp avec CHOPGIMP_LP_NO_INCREMENTAL=1
        # (variable lue par le cœur, pas par ce greffon) : 0,25 s au lieu de
        # 0,38 s en 3.99.0 ; ici, couleur gardée et temps raisonnable
        report(ok_lm and x_inc.count('color="1 0 0 1"') >= 1 and t_inc < 1.0,
               "Peinture dynamique : recalcul incrémental (couleur gardée, rapide)",
               "%.2f s (création %.2f s), %d zones" % (t_inc, t_full, x_inc.count('livepaint="face"')))
        im.delete()
    except Exception:
        report(False, "3.29.5", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.29.6 : performance complète (calques 16 / 32 bits en flottant,
    # rastérisation parallèle étendue, annulation partielle)
    try:
        import random as _r

        def scene17(w, h, n, precision=None, closed=True, seed=5):
            if precision is None:
                im = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
            else:
                im = Gimp.Image.new_with_precision(w, h, Gimp.ImageBaseType.RGB, precision)
            pa = Gimp.Path.new(im, "Formes")
            im.insert_path(pa, None, 0)
            rnd = _r.Random(seed)
            for i in range(n):
                x, y = rnd.uniform(10, w - 90), rnd.uniform(10, h - 90)
                sid = pa.bezier_stroke_new_moveto(x, y)
                pa.bezier_stroke_lineto(sid, x + rnd.uniform(20, 80), y + rnd.uniform(-5, 5))
                pa.bezier_stroke_lineto(sid, x + rnd.uniform(0, 40), y + rnd.uniform(20, 80))
                if closed:
                    pa.stroke_close(sid)
            vl = Gimp.VectorLayer.new(im, pa)
            im.insert_layer(vl, None, 0)
            vl.set_enable_fill(closed); vl.set_enable_stroke(True); vl.set_stroke_width(3)
            vl.refresh()
            im.set_selected_layers([vl])
            c = functools.partial(vcmd, im)
            c("split-new")
            return im, vl, c

        # calque 16 bits : même rendu (à 1 près en 8 bits) que le calque 8 bits
        im8, v8, c8 = scene17(300, 300, 30)
        x8 = vxml(v8)
        im16, v16, c16 = scene17(300, 300, 30, Gimp.Precision.U16_NON_LINEAR)
        run("chopgimp-vobjects-set-xml", layer=v16, xml=x8)
        a, b = layer_bytes(v8), layer_bytes(v16)
        dmax = max((abs(p - q) for p, q in zip(a[3], b[3])), default=999) if a[:3] == b[:3] else 999
        report(dmax <= 1 and any(a[3][3::4]),
               "3.29.6 calque 16 bits (conversion en flottant) : même rendu que 8 bits",
               "écart max %d" % dmax)
        im16.delete()
        im32, v32, c32 = scene17(300, 300, 30, Gimp.Precision.FLOAT_LINEAR)
        run("chopgimp-vobjects-set-xml", layer=v32, xml=x8)
        b = layer_bytes(v32)
        dmax = max((abs(p - q) for p, q in zip(a[3], b[3])), default=999) if a[:3] == b[:3] else 999
        report(dmax <= 1, "3.29.6 calque 32 bits linéaire : même rendu que 8 bits",
               "écart max %d" % dmax)
        im32.delete()
        im8.delete()

        # rastérisation parallèle étendue : flèches + profil + dégradé libre
        # sur 30 objets ; deux rendus complets identiques, rien de vide
        im, vl, c = scene17(400, 400, 30, closed=False)
        c("select-all"); c("width-profile:taper-end")
        x = vxml(vl)
        xa = x.replace("<stroke ", '<stroke arrow-end="triangle" ') if 'arrow-end=' not in x else x
        run("chopgimp-vobjects-set-xml", layer=vl, xml=xa)
        q1 = layer_bytes(vl)
        run("chopgimp-vobjects-set-xml", layer=vl, xml=xa)
        q2 = layer_bytes(vl)
        report(q1 == q2 and any(q1[3][3::4]),
               "3.29.6 rastérisation parallèle (profils, flèches) : rendu stable",
               "%d x %d" % (q1[1], q1[2]))
        im.delete()
        im, vl, c = scene17(400, 400, 20)
        c("select-all"); ok_ff = c("freeform-make")
        q1 = layer_bytes(vl)
        run("chopgimp-vobjects-set-xml", layer=vl, xml=vxml(vl))
        q2 = layer_bytes(vl)
        report(ok_ff and q1 == q2,
               "3.29.6 rastérisation parallèle (dégradés libres) : identique à un rendu complet")
        im.delete()

        # annulation partielle : deux changements, annuler / rétablir ;
        # objets et pixels exacts à chaque étape
        im, vl, c = scene17(400, 400, 40)
        x0, p0 = vxml(vl), layer_bytes(vl)
        c("select-all"); c("drag-sim:5:3:4")
        x1, p1 = vxml(vl), layer_bytes(vl)
        c("select-all"); c("hide")
        x2, p2 = vxml(vl), layer_bytes(vl)
        u1 = c("bench-undo"); xu1, pu1 = vxml(vl), layer_bytes(vl)
        u2 = c("bench-undo"); xu2, pu2 = vxml(vl), layer_bytes(vl)
        r1 = c("bench-redo"); xr1, pr1 = vxml(vl), layer_bytes(vl)
        r2 = c("bench-redo"); xr2, pr2 = vxml(vl), layer_bytes(vl)
        ok = (u1 and u2 and r1 and r2 and x0 != x1 != x2 and
              xu1 == x1 and pu1 == p1 and xu2 == x0 and pu2 == p0 and
              xr1 == x1 and pr1 == p1 and xr2 == x2 and pr2 == p2)
        report(ok, "3.29.6 annulation partielle : annuler / rétablir exacts (objets et pixels)",
               "annulé %s %s, rétabli %s %s" % (u1, u2, r1, r2))
        # un nouveau changement après une annulation, puis annuler
        c("bench-undo"); c("bench-undo")
        c("select-all"); c("drag-sim:-7:2:3")
        x3 = vxml(vl)
        u3 = c("bench-undo")
        report(u3 and vxml(vl) == x0 and layer_bytes(vl) == p0 and x3 != x0,
               "3.29.6 annulation partielle : nouveau changement après annuler")
        im.delete()
    except Exception:
        report(False, "3.29.6", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.30.0 : blocs vectoriels 4 et 5 (Pinceau goutte, formes de pinceau,
    # répétitions modifiables)
    try:
        import re as re18
        # scènes de ce bloc : sans contour, épaisseur 4 par défaut
        scene18 = functools.partial(scene, stroke=False, sw=4)

        # répétition radiale : 6 exemplaires autour d'un centre, puis grille,
        # miroir (la même répétition, modifiée), décomposer
        im, vl, c = scene18(400, 400, [square(180, 40, 40)])
        c("select-all")
        ok_r = c("repeat-radial:6")
        x = vxml(vl)
        n_r = x.count('blend="rinst"')
        report(ok_r and 'blend="repeat type=radial' in x and n_r == 5 and alpha_at(vl, 200, 180) > 0,
               "3.30.0 Répétition radiale (6 exemplaires, l'opposé dessiné)",
               "%d instances, alpha (200,180)=%d" % (n_r, alpha_at(vl, 200, 180)))
        # la source change (couleur) : les instances suivent
        xr = re18.sub(r'(<fill type="color" color=")[^"]*"', r'\g<1>1 0 0 1"', x, count=1)
        run("chopgimp-vobjects-set-xml", layer=vl, xml=xr)
        x = vxml(vl)
        report(x.count('color="1 0 0 1"') >= 6,
               "3.30.0 Répétition modifiable : les instances suivent la source",
               "%d fonds rouges" % x.count('color="1 0 0 1"'))
        c("select-all")
        ok_g = c("repeat-grid:2:3")
        x = vxml(vl)
        ok_g = ok_g and 'type=grid' in x and x.count('blend="rinst"') == 5
        c("select-all")
        ok_m = c("repeat-mirror")
        x = vxml(vl)
        ok_m = ok_m and 'type=mirror' in x and x.count('blend="rinst"') == 1
        c("select-all")
        ok_e = c("repeat-expand")
        x = vxml(vl)
        report(ok_g and ok_m and ok_e and "repeat " not in x and "rinst" not in x and
               x.count("<path ") == 2,
               "3.30.0 Répétition en grille, miroir, décomposer",
               "grille %s miroir %s décomposer %s" % (ok_g, ok_m, ok_e))
        im.delete()

        # un second objet dans le groupe est répété lui aussi, pas effacé
        im, vl, c = scene18(400, 400, [square(180, 40, 40)])
        c("select-all"); c("repeat-radial:4")
        x = vxml(vl)
        first = re18.search(r'<path .*?</path>', x, re18.S).group(0)
        second = re18.sub(r' name="[^"]*"', ' name="Ajout"', re18.sub(r' id="[^"]*"', "", first))
        run("chopgimp-vobjects-set-xml", layer=vl, xml=x.replace(first, first + second, 1))
        x = vxml(vl)
        report(x.count('name="Ajout"') == 1 and x.count('blend="rinst"') == 6,
               "Répétition : un objet ajouté au groupe est gardé et répété",
               "%d ajout, %d instances" % (x.count('name="Ajout"'), x.count('blend="rinst"')))
        # un point isolé (un clic de Plume) survit à l'aller-retour
        x1 = re18.sub(r'( d="[^"]*)"', r'\1 M 11 12"', x, count=1)
        run("chopgimp-vobjects-set-xml", layer=vl, xml=x1)
        report("M 11 12" in vxml(vl), "Point isolé gardé dans le tracé")
        im.delete()

        # libérer : la source seule reprend sa place
        im, vl, c = scene18(400, 400, [square(180, 40, 40)])
        c("select-all"); c("repeat-radial:4"); c("select-all")
        ok_l = c("repeat-release")
        x = vxml(vl)
        report(ok_l and "repeat" not in x and "rinst" not in x and x.count("<path ") == 1,
               "3.30.0 Répétition : libérer")
        im.delete()

        # formes de pinceau : calligraphique (plume ronde de 20 px)
        im, vl, c = scene18(400, 200, [([(50, 100), (350, 100)], False)], fill=False, stroke=True)
        c("select-all")
        ok_c = c("brush-callig:0:100:20")
        x = vxml(vl)
        report(ok_c and 'blend="brush type=calligraphic' in x and 'blend="bpart"' in x and
               alpha_at(vl, 200, 108) > 0 and alpha_at(vl, 200, 116) == 0,
               "3.30.0 Forme calligraphique (plume ronde de 20 px)",
               "alpha (200,108)=%d (200,116)=%d" % (alpha_at(vl, 200, 108), alpha_at(vl, 200, 116)))
        # le contour du tracé change de couleur : la forme suit
        xr = re18.sub(r'(<stroke type="color" color=")[^"]*"', r'\g<1>1 0 0 1"', x, count=1)
        run("chopgimp-vobjects-set-xml", layer=vl, xml=xr)
        x = vxml(vl)
        report(x.count('color="1 0 0 1"') >= 2,
               "3.30.0 Forme de pinceau modifiable : suit la couleur du contour")
        oks = []
        for cmd, t in (("brush-art", "art"), ("brush-pattern", "pattern"), ("brush-scatter:150", "scatter")):
            c("select-all")
            ok = c(cmd)
            x = vxml(vl)
            oks.append(ok and ('type=%s' % t) in x and x.count('blend="bpart"') == 1 and
                       alpha_at(vl, 200, 100) + alpha_at(vl, 120, 100) + alpha_at(vl, 280, 100) > 0)
        report(all(oks), "3.30.0 Formes Art, Motif et Dispersion", "%s" % oks)
        c("select-all")
        ok_rel = c("brush-release")
        x = vxml(vl)
        report(ok_rel and "brush" not in x and "bpart" not in x and x.count("<path ") == 1 and
               alpha_at(vl, 200, 100) > 0,
               "3.30.0 Retirer la forme : le contour ordinaire revient")
        c("select-all"); c("brush-callig:45:30:12"); c("select-all")
        ok_ex = c("brush-expand")
        x = vxml(vl)
        report(ok_ex and "brush" not in x and "bpart" not in x and x.count("<path ") == 1,
               "3.30.0 Décomposer l'aspect (forme calligraphique)")
        im.delete()

        # illustration définie : un triangle sert de forme Art
        im, vl, c = scene18(400, 300, [([(50, 200), (350, 200)], False),
                                       ([(20, 20), (60, 20), (40, 40)], True)],
                            fill=True, stroke=True)
        c("select-at:40:25")
        ok_d = c("brush-define")
        c("select-at:200:200")
        ok_a = c("brush-art")
        x = vxml(vl)
        report(ok_d and ok_a and " art=" in x and 'type=art' in x,
               "3.30.0 Définir l'illustration d'une forme Art")
        # export SVG : la spec du groupe dynamique est gardée
        out18 = os.path.join(TMP, "formes-3300.svg")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(out18), None)
        t18 = open(out18, encoding="utf-8").read()
        report('chopgimp:dynamic="brush type=art' in t18,
               "3.30.0 Export SVG : forme de pinceau (chopgimp:dynamic)")
        im.delete()

        # Pinceau goutte : fusion avec la forme de même couleur, pas avec
        # une forme éloignée
        im, vl, c = scene18(400, 400, [square(100, 100, 60), square(20, 360, 10)])
        x = vxml(vl)
        m = re18.search(r'<fill type="color" color="([^"]+)"', x)
        rgb = [float(v) for v in m.group(1).split()[:3]] if m else [0, 0, 0]
        hexc = "#%02x%02x%02x" % tuple(int(round(v * 255)) for v in rgb)
        ok_b1 = c("blob:20:120,130;220,130:%s" % hexc)
        x1 = vxml(vl)
        ok_b2 = c("blob:10:320,320;340,330:%s" % hexc)
        x2 = vxml(vl)
        report(ok_b1 and ok_b2 and x1.count("<path ") == 2 and x2.count("<path ") == 3 and
               alpha_at(vl, 215, 130) > 0,
               "3.30.0 Pinceau goutte : fusionne avec la forme touchée, pas avec l'autre",
               "%d puis %d objets" % (x1.count("<path "), x2.count("<path ")))
        im.delete()

        # 4.0.0 : calque d'un seul objet jamais modifié : clic de sélection
        # et Pinceau goutte acceptés par la PDB, comme par les outils
        im, vl, c = scene18(400, 400, [square(100, 100, 60)])
        x = vxml(vl)
        m = re18.search(r'<fill type="color" color="([^"]+)"', x)
        rgb = [float(v) for v in m.group(1).split()[:3]] if m else [0, 0, 0]
        hexc = "#%02x%02x%02x" % tuple(int(round(v * 255)) for v in rgb)
        ok_s = c("select-at:100:100")
        ok_b = c("blob:20:120,130;220,130:%s" % hexc)
        x1 = vxml(vl)
        report(ok_s and ok_b and x1.count("<path ") == 1 and alpha_at(vl, 215, 130) > 0,
               "4.0.0 Calque d'un seul objet jamais modifié : sélection au clic et Pinceau goutte",
               "sélection %s, goutte %s, %d objet(s)" % (ok_s, ok_b, x1.count("<path ")))
        im.delete()

        # répétitions : poignées (espacement de grille, nombre d'instances)
        im, vl, c = scene18(400, 400, [square(20, 20, 40)])
        c("select-all"); c("repeat-grid:2:1")
        ok_h = c("repeat-handle:3:160:40")
        report(ok_h and alpha_at(vl, 180, 40) > 0 and alpha_at(vl, 90, 40) == 0,
               "3.30.0 Répétition : poignée d'espacement de la grille",
               "alpha (180,40)=%d (90,40)=%d" % (alpha_at(vl, 180, 40), alpha_at(vl, 90, 40)))
        im.delete()
        im, vl, c = scene18(400, 400, [square(180, 40, 40)])
        c("select-all"); c("repeat-radial")
        ok_n = c("repeat-handle:2:260:120")
        x = vxml(vl)
        report(ok_n and x.count('blend="rinst"') == 3,
               "3.30.0 Répétition radiale : poignée du nombre d'instances (8 → 4)",
               "%d instances" % x.count('blend="rinst"'))
        im.delete()

        # calligraphique : variation aléatoire de l'angle et du diamètre
        im, vl, c = scene18(400, 200, [([(50, 100), (350, 100)], False)], fill=False, stroke=True)
        c("select-all")
        ok_cr = c("brush-callig-random:30:6")
        x = vxml(vl)
        report(ok_cr and "am=1" in x and "dm=1" in x and alpha_at(vl, 200, 100) > 0,
               "3.30.0 Forme calligraphique : variation aléatoire")
        im.delete()

        # panneau Formes : motif avec tuiles d'angle, de début et de fin ;
        # bibliothèque persistante (fichier) et gardée dans l'image ;
        # modifier la forme : les tracés suivent
        im, vl, c = scene18(400, 400, [([(50, 300), (300, 300), (300, 80)], False),
                                       square(20, 20, 10),
                                       ([(60, 20), (70, 25), (60, 30)], True)],
                            fill=True, stroke=True)
        c("select-at:25:25")
        ok_la = c("brush-lib-add:2")
        c("select-at:63:25")
        ok_t = all(c("brush-lib-tile:%d" % t) for t in (1, 2, 3, 4))
        c("select-at:150:300")
        ok_ap = c("brush-lib-apply")
        x = vxml(vl)
        report(ok_la and ok_t and ok_ap and "art-outer=" in x and "art-end=" in x and
               " def=" in x and x.count("<path ") == 7,
               "3.30.0 Motif : tuiles de côté, d'angle, de début et de fin",
               "%d tracés" % x.count("<path "))
        ok_sz = c("brush-lib-size:200")
        x = vxml(vl)
        report(ok_sz and "size=200" in x, "3.30.0 Formes : modifier la forme, les tracés suivent")
        par = im.get_parasite("chopgimp-brushes")
        report(par is not None and
               os.path.exists(os.path.join(Gimp.directory(), "chopgimp-brushes")),
               "3.30.0 Formes : bibliothèque enregistrée (dossier GIMP et XCF)")
        c("brush-lib-remove")
        im.delete()

        tr = open(os.path.join(Gimp.sysconf_directory(), "toolrc")).read()
        report('"gimp-vblob-tool"' in tr, "3.30.0 Pinceau goutte dans la boîte à outils")
    except Exception:
        report(False, "3.30.0", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.31.0 (lot 4a) : plans de travail, grille de perspective
    try:
        def ab(im, cmd):
            r = run("chopgimp-artboards-command", image=im, command=cmd)
            ok = r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and r.index(1)
            return ok, (r.index(2) if r is not None else "")

        def pg(im, cmd, item=None):
            kw = {"image": im, "command": cmd}
            if item is not None:
                kw["item"] = item
            r = run("chopgimp-perspective-command", **kw)
            ok = r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and r.index(1)
            return ok, (r.index(2) if r is not None else "")

        im = test_image()
        ok1, _ = ab(im, "add:0:0:200:150:Couverture")
        ok2, _ = ab(im, "add:200:150:200:150:Page 2")
        _, lst = ab(im, "list")
        report(ok1 and ok2 and lst.splitlines() == ["0 0 200 150 Couverture", "200 150 200 150 Page 2"],
               "3.31.0 Plans de travail : créer, lister (nom et rectangle)", lst.replace("\n", " | "))
        ab(im, "rename:1:Dos"); ab(im, "duplicate:0"); ab(im, "move:2:0")
        _, lst = ab(im, "list")
        names = [l.split(" ", 4)[4] for l in lst.splitlines()]
        report(names == ["Couverture copie", "Couverture", "Dos"],
               "3.31.0 Plans de travail : renommer, dupliquer, réordonner", ", ".join(names))
        _, f = ab(im, "find:300:200")
        report(f == "2", "3.31.0 Plans de travail : plan sous un point", f)
        par = im.get_parasite("chopgimp-artboards")
        report(par is not None, "3.31.0 Plans de travail enregistrés (parasite XCF)")
        # la taille du canevas suit (décalage) : les plans suivent comme les repères
        im.resize(500, 400, 50, 20)
        _, lst = ab(im, "list")
        report(lst.splitlines()[1].startswith("50 20 200 150"),
               "3.31.0 Plans de travail : suivent Taille du canevas", lst.splitlines()[1])
        # un plan hors du canevas : le canevas s'agrandit
        ab(im, "add:-100:0:80:80")
        ab(im, "fit")
        _, lst = ab(im, "list")
        report(im.get_width() >= 600 and lst.splitlines()[-1].startswith("0 "),
               "3.31.0 Plans de travail : agrandir le canevas", "%d px" % im.get_width())
        # exportation PNG, un fichier par plan
        d = os.path.join(TMP, "artboards")
        os.makedirs(d, exist_ok=True)
        for fn in os.listdir(d):
            os.remove(os.path.join(d, fn))
        ok_e, n_e = ab(im, "export|%s|png|t-|1-2" % d)
        files = sorted(os.listdir(d))
        report(ok_e and n_e == "2" and files == ["t-Couverture copie.png", "t-Couverture.png"],
               "3.31.0 Exporter les plans de travail (PNG, plage 1-2)", ", ".join(files))
        if files:
            ex = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(os.path.join(d, files[1])))
            report(ex.get_width() == 200 and ex.get_height() == 150,
                   "3.31.0 Exporter : taille du plan", "%dx%d" % (ex.get_width(), ex.get_height()))
            ex.delete()
        # XCF : les plans reviennent
        xcf = os.path.join(TMP, "artboards.xcf")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(xcf), None)
        im2 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(xcf))
        _, lst2 = ab(im2, "list")
        report(lst2 == lst, "3.31.0 Plans de travail relus du XCF")
        im2.delete()
        im.delete()

        # grille de perspective
        im = Gimp.Image.new(800, 600, Gimp.ImageBaseType.RGB)
        pg(im, "set:type=2;visible=1;snap=0;active=2;origin=400,480;vl=-200,270;vr=1000,270;cell=40")
        ok_p, xy = pg(im, "project:2:0:0")
        report(ok_p and xy == "400.000 480.000", "3.31.0 Grille de perspective : origine", xy)
        ok_f, xy = pg(im, "project:2:100000:0")
        x, y = (float(v) for v in xy.split()) if ok_f else (0, 0)
        report(ok_f and abs(x - 1000) < 10 and abs(y - 270) < 3,
               "3.31.0 Grille de perspective : point de fuite droit", xy)
        ok_u, uv = pg(im, "unproject:1:300:400")
        ok_b, xy = pg(im, "project:1:%s:%s" % tuple(uv.split())) if ok_u else (False, "")
        report(ok_b and xy == "300.000 400.000", "3.31.0 Grille : aller-retour plan gauche", xy)
        for t in (1, 3):
            ok_t, _ = pg(im, "type:%d" % t)
            _, gs = pg(im, "get")
            report(ok_t and "type=%d" % t in gs, "3.31.0 Grille à %d point(s) de fuite" % t)
        pg(im, "type:2")
        # un calque posé sur le plan droit (Sélection de perspective)
        ly = Gimp.Layer.new(im, "Carré", 100, 100, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(ly, None, 0)
        Gimp.context_set_foreground(color(1, 0, 0))
        ly.edit_fill(Gimp.FillType.FOREGROUND)
        ok_d, _ = pg(im, "drag:0:0:400:470", ly)
        _, pl = pg(im, "item-plane", ly)
        report(ok_d and pl == "2" and ly.get_width() != 100,
               "3.31.0 Sélection de perspective : calque posé sur le plan droit",
               "plan %s, %dx%d" % (pl, ly.get_width(), ly.get_height()))
        # une forme dessinée sur le plan actif s'y colle
        pa = Gimp.Path.new(im, "v")
        im.insert_path(pa, None, 0)
        st = pa.bezier_stroke_new_moveto(10, 10)
        pa.bezier_stroke_lineto(st, 20, 10)
        vl = Gimp.VectorLayer.new(im, pa)
        im.insert_layer(vl, None, 0)
        vl.refresh()
        ok_r, oid = pg(im, "rect:420:300:600:440", vl)
        _, pl = pg(im, "item-plane:%s" % oid, vl) if ok_r else (False, "")
        x = run("chopgimp-vobjects-get-xml", layer=vl).index(1) if ok_r else ""
        report(ok_r and pl == "2" and "Rectangle" in x,
               "3.31.0 Forme dessinée sur le plan actif (attachée au plan)", "objet %s plan %s" % (oid, pl))
        report(im.get_parasite("chopgimp-perspective-grid") is not None,
               "3.31.0 Grille de perspective enregistrée (parasite XCF)")
        im.delete()

        tr = open(os.path.join(Gimp.sysconf_directory(), "toolrc")).read()
        report(all(t in tr for t in ('"gimp-artboard-tool"', '"gimp-perspective-grid-tool"',
                                     '"gimp-perspective-select-tool"')),
               "3.31.0 Outils Plan de travail, Grille et Sélection de perspective dans la boîte")
        sc = open(os.path.join(Gimp.sysconf_directory(), "shortcutsrc")).read()
        report('(action "tools-artboard" "<Shift>o")' in sc, "3.31.0 Raccourci Maj+O : Plan de travail")
    except Exception:
        report(False, "3.31.0", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.31.0 partie 2 (lot 4b) : restes du lot 4a, exports PDF / EPS
    # vectoriels et calques PDF, export PSD façon Photoshop (relu par
    # psd-tools hors du paquet : tools/dev/check_psd_tools.py)
    try:
        def cmd2(proc, im, c, item=None):
            kw = {"image": im, "command": c}
            if item is not None:
                kw["item"] = item
            r = run(proc, **kw)
            ok = r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and r.index(1)
            return ok, (r.index(2) if r is not None else "")

        def streams(data):
            out = []
            for m in re.finditer(rb"stream\r?\n", data):
                end = data.find(b"endstream", m.end())
                try:
                    out.append(zlib.decompress(data[m.end():end]))
                except zlib.error:
                    out.append(data[m.end():end])
            return out

        # Sélection de perspective : deux déplacements, l'original gardé
        im = Gimp.Image.new(800, 600, Gimp.ImageBaseType.RGB)
        cmd2("chopgimp-perspective-command", im,
             "set:type=2;visible=1;snap=0;active=2;origin=400,480;vl=-200,270;vr=1000,270;cell=40")
        ly = Gimp.Layer.new(im, "Carré", 100, 100, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(ly, None, 0)
        Gimp.context_set_foreground(color(1, 0, 0))
        ly.edit_fill(Gimp.FillType.FOREGROUND)
        ok1, _ = cmd2("chopgimp-perspective-command", im, "drag:0:0:400:470", ly)
        ok2, _ = cmd2("chopgimp-perspective-command", im, "drag:450:420:520:430", ly)
        par = ly.get_parasite("chopgimp-persp-source")
        head = bytes(v & 255 for v in par.get_data()).split(b"\n")[0] if par else b""
        report(ok1 and ok2 and head.startswith(b"1|100|100|0|0|"),
               "3.31.0 Sélection de perspective : recalcul depuis l'original (source gardée)",
               head[:60].decode("latin-1"))
        im.delete()

        # document de test : fond, calque vectoriel (objets), texte, 2 plans
        im = Gimp.Image.new(600, 400, Gimp.ImageBaseType.RGB)
        bg = Gimp.Layer.new(im, "Fond", 600, 400, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(bg, None, 0)
        Gimp.context_set_foreground(color(1, 1, 1))
        bg.edit_fill(Gimp.FillType.FOREGROUND)
        pa = Gimp.Path.new(im, "Ellipse")
        im.insert_path(pa, None, 0)
        pa.bezier_stroke_new_ellipse(150, 200, 100, 80, 0)
        vl = Gimp.VectorLayer.new(im, pa)
        im.insert_layer(vl, None, 0)
        vl.set_name("Ellipse")
        vl.set_enable_fill(True)
        vl.set_fill_color(color(0.9, 0.2, 0.2))
        vl.refresh()
        font = Gimp.Font.get_by_name("Sans-serif") or Gimp.context_get_font()
        tl = Gimp.TextLayer.new(im, "Titre ChopGimp", font, 40.0, Gimp.Unit.pixel())
        im.insert_layer(tl, None, 0)
        tl.set_name("Titre")
        tl.set_offsets(320, 50)
        cmd2("chopgimp-artboards-command", im, "add:0:0:300:400:Gauche")
        cmd2("chopgimp-artboards-command", im, "add:300:0:300:400:Droite")

        # PDF : une page par plan, calques PDF
        pdf = os.path.join(TMP, "vec.pdf")
        r = run("file-pdf-export", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                      "file": Gio.File.new_for_path(pdf)})
        data = open(pdf, "rb").read() if os.path.exists(pdf) else b""
        pages = len(re.findall(rb"/Type /Page[^s]", data))
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and data.startswith(b"%PDF-1.5") and pages == 2,
               "3.31.0 Export PDF : une page par plan de travail", "%d page(s)" % pages)
        report(b"/OCProperties" in data and b"(Ellipse)" in data and b"(Titre)" in data
               and b"/UseOC" in data,
               "3.31.0 Export PDF : calques PDF (OCG) nommés comme les calques")
        st = streams(data)
        report(any(b" c\n" in x or b" c " in x for x in st) and any(b"BT" in x for x in st),
               "3.31.0 Export PDF : tracés et texte en vecteurs (courbes, BT)")

        # PDF : un fichier par plan ; sans calques PDF
        pdf2 = os.path.join(TMP, "vec2.pdf")
        r = run("file-pdf-export", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                      "file": Gio.File.new_for_path(pdf2), "artboards": "files",
                                      "pdf-layers": False})
        f1, f2 = (os.path.join(TMP, "vec2-0%d-%s.pdf" % (i + 1, n)) for i, n in enumerate(("Gauche", "Droite")))
        report(os.path.exists(f1) and os.path.exists(f2) and b"/OCProperties" not in open(f1, "rb").read(),
               "3.31.0 Export PDF : un fichier par plan de travail", os.path.basename(f1))

        # EPS vectoriel : un fichier par plan
        eps = os.path.join(TMP, "vec.eps")
        r = run("file-chopgimp-eps-export", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                               "file": Gio.File.new_for_path(eps)})
        e1 = os.path.join(TMP, "vec-01-Gauche.eps")
        head = open(e1, "rb").read(40) if os.path.exists(e1) else b""
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and head.startswith(b"%!PS-Adobe-3.0 EPSF"),
               "3.31.0 Export EPS vectoriel (un fichier par plan)", head[:24].decode("latin-1"))

        # PSD : styles de calque, forme, texte, filtre fusionné
        sq = Gimp.Layer.new(im, "Forme", 600, 400, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(sq, None, 0)
        sq.fill(Gimp.FillType.TRANSPARENT)
        im.select_rectangle(Gimp.ChannelOps.REPLACE, 400, 200, 120, 120)
        Gimp.context_set_foreground(color(0.2, 0.6, 0.2))
        sq.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(im)
        for op, name, props in (("gegl:dropshadow", "Ombre portée",
                                 {"x": 6.0, "y": 6.0, "radius": 4.0, "opacity": 0.8, "blend-mode": "multiply"}),
                                ("chopgimp:stroke", "Contour", {"width": 4.0, "color": color(0, 0, 1)})):
            f = Gimp.DrawableFilter.new(sq, op, name)
            cfg = f.get_config()
            for k, v in props.items():
                try:
                    cfg.set_property(k, v)
                except Exception:
                    pass
            f.update()
            sq.append_filter(f)
        fl = Gimp.Layer.new(im, "Flou", 200, 100, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(fl, None, 0)
        fl.set_offsets(20, 20)
        Gimp.context_set_foreground(color(0.1, 0.1, 0.8))
        fl.edit_fill(Gimp.FillType.FOREGROUND)
        fb = Gimp.DrawableFilter.new(fl, "gegl:gaussian-blur", "Flou")
        fb.update()
        fl.append_filter(fb)
        psd = os.path.join(TMP, "psd-tools.psd")       # relu par tools/dev/check_psd_tools.py
        r = run("file-psd-export", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                      "file": Gio.File.new_for_path(psd)})
        raw = open(psd, "rb").read() if os.path.exists(psd) else b""
        keys = [k for k in (b"lfx2", b"DrSh", b"FrFX", b"TySh", b"vmsk", b"vscg", b"cgFX", b"cgVX", b"cgTX")
                if k not in raw]
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and not keys,
               "3.31.0 Export PSD : styles, calque de forme, texte modifiable", "manque %s" % keys)
        rp = im.get_parasite("chopgimp-psd-export-report")
        rtext = bytes(v & 255 for v in rp.get_data()).decode("utf-8", "replace") if rp else ""
        report("Flou" in rtext and "fusionn" in rtext, "3.31.0 Export PSD : rapport (filtre fusionné)",
               rtext.replace("\n", " | ")[:120])

        im2 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(psd))
        every = list(walk_all(im2.get_layers()))
        by = {l.get_name(): l for l in every}
        ops = [f.get_operation_name() for f in (by["Forme"].get_filters() or [])] if "Forme" in by else []
        report("gegl:dropshadow" in ops and "chopgimp:stroke" in ops,
               "3.31.0 PSD relu : styles de calque repris", ", ".join(ops))
        report(isinstance(by.get("Titre"), Gimp.TextLayer) and isinstance(by.get("Ellipse"), Gimp.VectorLayer),
               "3.31.0 PSD relu : texte et calque vectoriel modifiables")
        fops = [f.get_operation_name() for f in (by["Flou"].get_filters() or [])] if "Flou" in by else []
        report("gegl:gaussian-blur" in fops and not any("original" in n for n in by),
               "3.31.0 PSD relu : calque d'origine et filtre repris", ", ".join(fops))
        im2.delete()
        im.delete()
    except Exception:
        report(False, "3.31.0 partie 2", traceback.format_exc().replace("\n", " | ")[:400])

    # 3.32.0 (lot 5) : Satin, Incrustation de motif (rendu, PSD aller-retour),
    # menus sans doublon façon Photoshop, icônes de la boîte à outils
    try:
        import base64
        import struct
        import sys as _sys

        def pat_b64(w, h, rgba, name="Test"):
            nm = name.encode() + b"\x00"
            head = struct.pack(">5I", 24 + len(nm), 1, w, h, 4) + b"GPAT" + nm
            return base64.b64encode(zlib.compress(head + rgba)).decode("ascii")

        def styled(im, op, name, props, mode=None):
            l = Gimp.Layer.new(im, name, 200, 200, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
            im.insert_layer(l, None, 0)
            l.fill(Gimp.FillType.TRANSPARENT)
            im.select_rectangle(Gimp.ChannelOps.REPLACE, 50, 50, 100, 100)
            Gimp.context_set_foreground(color(1, 1, 1))
            l.edit_fill(Gimp.FillType.FOREGROUND)
            Gimp.Selection.none(im)
            f = Gimp.DrawableFilter.new(l, op, name)
            cfg = f.get_config()
            for k, v in props.items():
                cfg.set_property(k, v)
            if mode is not None:
                f.set_blend_mode(mode)
            f.update()
            l.append_filter(f)
            return l

        im = Gimp.Image.new(200, 200, Gimp.ImageBaseType.RGB)
        sat = styled(im, "chopgimp:satin", "Satin",
                     {"color": color(0, 0, 0), "opacity": 1.0, "mode": Gimp.LayerMode.NORMAL,
                      "distance": 20.0, "size": 10.0, "invert": False, "contour": "linear"})
        sat_copy = sat.copy()
        im.insert_layer(sat_copy, None, 0)
        sat_copy.merge_filters()
        centre, bord, dehors = rgba_at(sat_copy, 100, 100), rgba_at(sat_copy, 55, 100), rgba_at(sat_copy, 20, 20)
        report(centre[:3] == (255, 255, 255) and bord[0] < 250 and bord[3] == 255 and dehors[3] == 0,
               "3.32.0 Satin : ombré près des bords, centre intact, alpha du calque gardé",
               "centre %s bord %s dehors %s" % (centre, bord, dehors))
        im.remove_layer(sat_copy)

        checker = bytes([255, 0, 0, 255, 0, 0, 255, 255, 0, 0, 255, 255, 255, 0, 0, 255])
        pov = styled(im, "chopgimp:pattern-overlay", "Incrustation de motif",
                     {"fill-type": "pattern", "pattern": pat_b64(2, 2, checker), "opacity": 1.0})
        pov_copy = pov.copy()
        im.insert_layer(pov_copy, None, 0)
        pov_copy.merge_filters()
        a, b, out = rgba_at(pov_copy, 60, 60), rgba_at(pov_copy, 61, 60), rgba_at(pov_copy, 20, 20)
        report({a[:3], b[:3]} == {(255, 0, 0), (0, 0, 255)} and out[3] == 0,
               "3.32.0 Incrustation de motif : le motif couvre le calque, rien autour",
               "%s %s %s" % (a, b, out))
        im.remove_layer(pov_copy)

        psd = os.path.join(TMP, "styles-332.psd")
        r = run("file-psd-export", **{"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": im,
                                      "file": Gio.File.new_for_path(psd)})
        raw = open(psd, "rb").read() if os.path.exists(psd) else b""
        miss = [k for k in (b"ChFX", b"MpgS", b"patternFill", b"Patt", b"8BIMPatt") if k not in raw]
        report(r.index(0) == Gimp.PDBStatusType.SUCCESS and not miss,
               "3.32.0 Export PSD : satin (ChFX) et incrustation de motif (patternFill + Patt)",
               "manque %s" % miss)
        for d in ("/app/lib/gimp/3.0/plug-ins/chopgimp_psd",):
            if d not in _sys.path:
                _sys.path.insert(0, d)
        import psdparse
        pd = psdparse.parse(psd)
        pats = psdparse.document_patterns(pd)
        ok_pat = any(w == 2 and h == 2 and rgba == checker for _, w, h, rgba in pats.values())
        fxs = [L.effects() or {} for L in pd.layers]
        report(ok_pat and any("ChFX" in e for e in fxs) and any("patternFill" in e for e in fxs),
               "3.32.0 PSD relu (psdparse) : effets et motif du document", "%d motif(s)" % len(pats))
        im2 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(psd))
        ops = sorted(f.get_operation_name() for l in walk_all(im2.get_layers())
                     for f in (l.get_filters() or []))
        report("chopgimp:satin" in ops and "chopgimp:pattern-overlay" in ops,
               "3.32.0 PSD relu dans ChopGimp : satin et incrustation de motif", ", ".join(ops))
        im2.delete()
        im.delete()
    except Exception:
        report(False, "3.32.0 styles", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.1.1 : UNE sélection d'objets, toute modification de style va à tous les objets sélectionnés
    try:
        im41, v41, c41 = scene(320, 120, [square(20, 20, 60), square(120, 20, 60), square(220, 20, 60)])

        def n41(cmd):
            r = run("chopgimp-vobjects-command", image=im41, command=cmd)
            return (bool(r.index(1)), r.index(2)) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else (False, -1)

        def px(x):
            return rgba_at(v41, x, 50)[:3]

        RED, GREEN, BLUE, YEL = (255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0)
        n41("select-at:50:50"); n41("fill-color:ff0000")
        n41("select-at:150:50"); n41("fill-color:00ff00")
        n41("select-at:250:50"); n41("fill-color:0000ff")
        report((px(50), px(150), px(250)) == (RED, GREEN, BLUE),
               "4.1.1 Sélection : chaque forme recolorée seule (la sélection, pas l'objet n° 1)",
               "%s %s %s" % (px(50), px(150), px(250)))
        ok_all, n_all = n41("select-all")
        n41("fill-color:ffff00")
        report(n_all == 3 and (px(50), px(150), px(250)) == (YEL, YEL, YEL),
               "4.1.1 Sélection : les 3 formes sélectionnées prennent toutes la couleur",
               "%d sélectionnées, %s %s %s" % (n_all, px(50), px(150), px(250)))
        n41("select-at:50:50"); n41("select-add-at:250:50")
        n41("stroke-color:00ff00")
        x = vxml(v41)
        report(rgba_at(v41, 20, 50)[:3] == GREEN and rgba_at(v41, 220, 50)[:3] == GREEN and
               rgba_at(v41, 120, 50)[:3] != GREEN,
               "4.1.1 Sélection : Maj+clic ajoute, le contour va aux deux objets seulement",
               "%s %s %s" % (rgba_at(v41, 20, 50)[:3], rgba_at(v41, 120, 50)[:3], rgba_at(v41, 220, 50)[:3]))
        # objet verrouillé ou masqué : jamais modifié sans être vu
        n41("select-at:50:50"); n41("lock")
        n41("select-all"); n41("fill-color:ff0000")
        report(px(50) == YEL and px(150) == RED and px(250) == RED,
               "4.1.1 Sélection : un objet verrouillé n'est pas recoloré", "%s %s %s" % (px(50), px(150), px(250)))
        n41("unlock-all")
        n41("select-at:150:50"); n41("hide")
        n41("select-all"); n41("fill-color:0000ff")
        n41("show-all")
        report(px(50) == BLUE and px(150) == RED and px(250) == BLUE,
               "4.1.1 Sélection : un objet masqué n'est pas recoloré", "%s %s %s" % (px(50), px(150), px(250)))
        # groupe : la couleur va à toutes ses formes
        n41("select-at:50:50"); n41("select-add-at:150:50"); n41("group")
        n41("select-none"); n41("select-at:50:50"); n41("fill-color:00ff00")
        report(px(50) == GREEN and px(150) == GREEN and px(250) == BLUE,
               "4.1.1 Sélection : un groupe sélectionné recolore toutes ses formes",
               "%s %s %s" % (px(50), px(150), px(250)))
        n41("ungroup")
        # rien de sélectionné : rien ne change
        ok_none, n_none = n41("select-none")
        ok_fill, _ = n41("fill-color:ff00ff")
        report(n_none == 0 and not ok_fill and px(50) == GREEN,
               "4.1.1 Sélection : rien de sélectionné, aucune forme modifiée")
        # tout objet créé devient la sélection (duplication, Pathfinder)
        n41("select-at:250:50")
        _, n_dup = n41("duplicate")
        n41("fill-color:ff0000")
        report(n_dup == 1 and px(250) == RED and px(50) == GREEN,
               "4.1.1 Sélection : la copie (dupliquer) devient la sélection", "%d" % n_dup)
        n41("select-at:50:50"); n41("select-add-at:150:50")
        rp = run("chopgimp-vobjects-pathfinder", image=im41, operation=0)
        n41("fill-color:0000ff")
        report(rp is not None and bool(rp.index(1)) and px(50) == BLUE and px(150) == BLUE and
               px(250) == RED,
               "4.1.1 Sélection : le résultat du Pathfinder devient la sélection",
               "%s %s %s" % (px(50), px(150), px(250)))
        im41.delete()
    except Exception:
        report(False, "4.1.1 sélection", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.1.1 : PSD CMJN aplati avec un profil d'entrée sans table B2A (plantage du sélecteur CMJN)
    try:
        import struct as _st
        import tempfile as _tf

        def _icc_cmyk_input():
            """Profil CMJN de classe « scnr » avec seulement A2B0 (mft2, grille 2) : lcms
            l'ouvre mais ne sait pas convertir vers le CMJN (comme le profil du fichier signalé)."""
            def tag_xyz(x, y, z):
                return b"XYZ \0\0\0\0" + _st.pack(">iii", *(int(v * 65536) for v in (x, y, z)))
            desc = b"desc\0\0\0\0" + _st.pack(">I", 5) + b"CMJN\0" + b"\0" * 79
            clut = bytearray()
            for c in (0, 1):
                for m in (0, 1):
                    for y in (0, 1):
                        for k in (0, 1):
                            L = max(0.0, 100.0 - 30 * (c + m + y) - 60 * k)
                            clut += _st.pack(">HHH", int(L / 100 * 65280), 32768, 32768)
            mft2 = (b"mft2\0\0\0\0" + bytes([4, 3, 2, 0]) +
                    _st.pack(">9i", 65536, 0, 0, 0, 65536, 0, 0, 0, 65536) +
                    _st.pack(">HH", 2, 2) + _st.pack(">HH", 0, 65535) * 4 + bytes(clut) +
                    _st.pack(">HH", 0, 65535) * 3)
            tags = [(b"desc", desc), (b"wtpt", tag_xyz(0.9642, 1.0, 0.8249)), (b"A2B0", mft2)]
            off, table, body = 128 + 4 + 12 * len(tags), b"", b""
            for sig, data in tags:
                data += b"\0" * (-len(data) % 4)
                table += sig + _st.pack(">II", off + len(body), len(data))
                body += data
            size = off + len(body)
            head = (_st.pack(">I", size) + b"lcms" + bytes([2, 0x10, 0, 0]) + b"scnrCMYKLab " +
                    b"\0" * 12 + b"acsp" + b"\0" * 28 + _st.pack(">iii", 63190, 65536, 54061) +
                    b"\0" * 48)
            return head + _st.pack(">I", len(tags)) + table + body

        def _psd_cmyk(path, w, h, icc):
            res = b"8BIM" + _st.pack(">H", 1039) + b"\0\0" + _st.pack(">I", len(icc)) + icc
            res += b"\0" * (len(icc) & 1)
            data = b"".join(bytes([v]) * (w * h) for v in (255 - 200, 255 - 30, 255 - 30, 255 - 0))
            with open(path, "wb") as f:
                f.write(b"8BPS" + _st.pack(">H", 1) + b"\0" * 6 + _st.pack(">HIIHH", 4, h, w, 8, 4))
                f.write(_st.pack(">I", 0) + _st.pack(">I", len(res)) + res + _st.pack(">I", 0))
                f.write(_st.pack(">H", 0) + data)

        icc = _icc_cmyk_input()
        cpath = os.path.join(_tf.gettempdir(), "chopgimp-smoke-cmjn.psd")
        _psd_cmyk(cpath, 64, 40, icc)
        imc = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(cpath))
        prof = Gimp.ColorProfile.new_from_icc_profile(icc)
        okc = imc is not None and imc.get_width() == 64 and len(imc.get_layers()) >= 1
        # la conversion CMJN qui plantait (babl → lcms sans transformation B2A)
        conv = "non testée"
        try:
            space = prof.get_space(Gimp.ColorRenderingIntent.RELATIVE_COLORIMETRIC)
            col = Gegl.Color.new("red")
            cmyk = col.get_cmyk(space)
            conv = "C %.2f M %.2f J %.2f N %.2f" % tuple(cmyk[:4])
        except (AttributeError, TypeError) as e:
            conv = "API absente (%s)" % e
        report(okc and prof is not None, "4.1.1 PSD CMJN aplati avec profil d'entrée sans B2A : ouvert, "
               "conversion CMJN sans plantage", conv)
        if imc is not None:
            imc.delete()
        os.unlink(cpath)
    except Exception:
        report(False, "4.1.1 PSD CMJN", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.2.0 : CMJN façon Photoshop
    def cmyk(image, command):
        r = run("chopgimp-cmyk-command", image=image, command=command)
        return (bool(r.index(1)), r.index(2) or "") if r is not None and \
            r.index(0) == Gimp.PDBStatusType.SUCCESS else (False, "procédure absente")

    try:
        _ok, listing = cmyk(None, "list")
        iso = next((p_ for p_ in listing.split("\n") if p_.endswith("ISOcoated_v2_eci.icc")), "")
        lic = os.path.join(Gimp.data_directory(), "color", "LICENSE-ISOcoated_v2_eci.txt")
        report(bool(iso) and os.path.exists(iso) and os.path.exists(lic),
               "4.2.0 Profil ISO Coated v2 (FOGRA39) fourni avec sa licence", iso)
        okp, pref = cmyk(None, "preferred")
        report(okp and pref.startswith(("ISO Coated v2", "PSO Coated v3")),
               "4.2.0 Profil CMJN de travail par défaut (PSO v3 si téléchargé, sinon ISO v2)", pref)

        imk = Gimp.Image.new(120, 80, Gimp.ImageBaseType.RGB)
        lk = Gimp.Layer.new(imk, "Fond", 120, 80, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imk.insert_layer(lk, None, 0)
        Gimp.context_set_foreground(color(0.1, 0.6, 0.9))
        lk.edit_fill(Gimp.FillType.FOREGROUND)
        ok1, _ = cmyk(imk, "set-cmyk")
        _o, isk = cmyk(imk, "is-cmyk")
        _o, sim = cmyk(imk, "simulation")
        report(ok1 and isk == "1" and sim == pref, "4.2.0 Image > Mode > CMJN : profil de travail en "
               "simulation, mode enregistré", sim)
        ok2, _ = cmyk(imk, "set-rgb")
        _o, isk2 = cmyk(imk, "is-cmyk")
        report(ok2 and isk2 == "0" and imk.get_simulation_profile() is not None,
               "4.2.0 Retour en RVB (le profil de simulation reste)")

        # robustesse : profil illisible, profil d'entrée sans B2A, fichier absent
        junk = os.path.join(TMP, "faux.icc")
        open(junk, "wb").write(b"pas un profil ICC" * 20)
        okj, msgj = cmyk(None, "check|" + junk)
        bad = os.path.join(TMP, "scnr.icc")
        open(bad, "wb").write(_icc_cmyk_input())
        okb, msgb = cmyk(None, "check|" + bad)
        oks, msgs = cmyk(imk, "set-cmyk|" + bad)
        okm, msgm = cmyk(imk, "convert|/nulle/part.icc")
        _o, isk3 = cmyk(imk, "is-cmyk")
        report(not okj and not okb and "convertir" in msgb and not oks and not okm and isk3 == "0",
               "4.2.0 Profil invalide ou sans table de conversion : message, aucun changement",
               "%s | %s" % (msgj[:60], msgb[:70]))

        # conversion CMJN → CMJN (mode de rendu, point noir)
        cmyk(imk, "set-cmyk")
        before = layer_bytes(lk)
        okc, msgc = cmyk(imk, "convert|%s|0|1" % iso)
        report(okc and imk.get_simulation_intent() == Gimp.ColorRenderingIntent.PERCEPTUAL and
               imk.get_simulation_bpc() and layer_bytes(lk)[1:3] == before[1:3],
               "4.2.0 Convertir en profil CMJN (perception, compensation du point noir)", msgc)

        # couleurs sRGB → CMJN du profil (export PDF/X-4)
        okr, txt = cmyk(None, "rgb2cmyk|%s|1|1|0,0,0;1,1,1;1,0,0" % iso)
        try:
            vals = [tuple(float(v) for v in t.split(",")) for t in txt.split(";")] if okr else []
        except ValueError:
            vals = []
        report(len(vals) == 3 and max(vals[1]) < 0.01 and vals[0][3] > 0.6 and vals[2][1] > 0.8,
               "4.2.0 Conversion des couleurs vers le CMJN du profil", txt[:80])

        # PSD CMJN au profil sans B2A : ouvert en mode CMJN, profil de travail à la place
        cpath = os.path.join(TMP, "cmjn-mauvais-profil.psd")
        _psd_cmyk(cpath, 32, 20, _icc_cmyk_input())
        imp = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(cpath))
        if imp is not None:     # ce que fait l'ouverture (gimp-file-load ne l'applique pas)
            run("gimp-image-policy-color-profile", image=imp, interactive=False)
        _o, ispk = cmyk(imp, "is-cmyk") if imp else (False, "")
        _o, simp = cmyk(imp, "simulation") if imp else (False, "")
        report(imp is not None and ispk == "1" and simp == pref,
               "4.2.0 Fichier CMJN à profil inutilisable : ouvert en CMJN, profil de travail", simp)
        if imp is not None:
            imp.delete()

        # Exporter pour l'imprimeur : PDF/X-4 vectoriel, PDF/X-1a, TIFF, plans de travail
        imx, vx, _c = scene(300, 200, [square(20, 20, 80), square(150, 60, 80)])
        imx.set_resolution(150.0, 150.0)
        cmyk(imx, "set-cmyk")
        bgx = Gimp.Layer.new(imx, "Photo", 300, 200, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imx.insert_layer(bgx, None, 1)
        Gimp.context_set_foreground(color(0.95, 0.85, 0.2))
        bgx.edit_fill(Gimp.FillType.FOREGROUND)

        def pexport(name, **kw):
            path = os.path.join(TMP, name)
            args = {"run-mode": Gimp.RunMode.NONINTERACTIVE, "image": imx,
                    "file": Gio.File.new_for_path(path)}
            args.update(kw)
            r = run("file-chopgimp-print-export", **args)
            okx = r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS
            return okx, (open(path, "rb").read() if os.path.exists(path) else b""), \
                ("" if okx or r is None else str(r.index(1)))

        okx4, d4, e4 = pexport("imprimeur-x4.pdf", format="pdf-x4", profile="iso-coated",
                               bleed=3.0, **{"crop-marks": True, "artboards": "image"})
        report(okx4 and d4.startswith(b"%PDF-1.6") and b"/GTS_PDFX" in d4 and b"FOGRA39" in d4
               and b"pdfxid:GTS_PDFXVersion>PDF/X-4" in d4 and b"/TrimBox" in d4 and
               b"/BleedBox" in d4 and b"/All" in d4,
               "4.2.0 Export pour l'imprimeur : PDF/X-4, intention de sortie, boîtes, traits de coupe",
               e4 or "%d octets" % len(d4))
        st4 = b"".join(zlib.decompress(m_.group(1)) for m_ in
                       re.finditer(rb"stream\n(x.*?)\nendstream", d4, re.S)
                       if m_.group(1)[:1] == b"x")
        report(b" k" in st4 and not re.search(rb"[\d.]+ [\d.]+ [\d.]+ rg\b", st4) and b"/ICCBased" in d4,
               "4.2.0 PDF/X-4 vectoriel : couleurs des tracés en CMJN, images en RVB balisé")
        okx1, d1, e1 = pexport("imprimeur-x1a.pdf", format="pdf-x1a", profile="image",
                               bleed=2.0, **{"crop-marks": False, "artboards": "image"})
        report(okx1 and d1.startswith(b"%PDF-1.3") and b"/DeviceCMYK" in d1 and
               b"PDF/X-1a:2001" in d1 and b"/DestOutputProfile" in d1,
               "4.2.0 Export pour l'imprimeur : PDF/X-1a (image CMJN, profil intégré)",
               e1 or "%d octets" % len(d1))
        m1 = re.search(rb"/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]", d1)
        exp_w = 300 * 72 / 150.0 + 2 * round(2.0 / 25.4 * 150) * 72 / 150.0
        report(m1 is not None and abs(float(m1.group(1)) - exp_w) < 0.5,
               "4.2.0 Fond perdu ajouté autour de la page", m1.group(1).decode() if m1 else "")
        okt, dt, et = pexport("imprimeur.tif", format="tiff", profile="iso-coated", bleed=0.0,
                              **{"crop-marks": False, "artboards": "image"})
        imt = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE,
                             Gio.File.new_for_path(os.path.join(TMP, "imprimeur.tif"))) if okt else None
        if imt is not None:
            run("gimp-image-policy-color-profile", image=imt, interactive=False)
        _o, ist = cmyk(imt, "is-cmyk") if imt else (False, "")
        report(okt and dt[:2] in (b"II", b"MM") and ist == "1",
               "4.2.0 Export pour l'imprimeur : TIFF CMJN relu en mode CMJN", et)
        if imt is not None:
            imt.delete()
        run("chopgimp-artboards-command", image=imx, command="add:0:0:150:200:Gauche")
        run("chopgimp-artboards-command", image=imx, command="add:150:0:150:200:Droite")
        oka, _da, ea = pexport("plans.pdf", format="pdf-x1a", profile="image", bleed=0.0,
                               **{"crop-marks": True, "artboards": "files"})
        fa = [os.path.join(TMP, "plans-0%d-%s.pdf" % (i + 1, n)) for i, n in enumerate(("Gauche", "Droite"))]
        report(oka and all(os.path.exists(f_) for f_ in fa),
               "4.2.0 Export pour l'imprimeur : un fichier par plan de travail", ea)

        # copier-coller d'objets ; la vectorisation sélectionne ses objets
        imx.set_selected_layers([vx])
        n_ok = vcmd(imx, "select-at:60:60")
        rc = run("chopgimp-vobjects-command", image=imx, command="copy-objects")
        pth = Gimp.Path.new(imx, "Cible")
        imx.insert_path(pth, None, 0)
        st_ = pth.bezier_stroke_new_moveto(250, 150)
        pth.bezier_stroke_lineto(st_, 290, 150); pth.bezier_stroke_lineto(st_, 290, 190)
        pth.stroke_close(st_)
        vx2 = Gimp.VectorLayer.new(imx, pth)
        imx.insert_layer(vx2, None, 0)
        vx2.refresh()
        imx.set_selected_layers([vx2])
        vcmd(imx, "split-new")
        n_before = vxml(vx2).count("<path")
        rp = run("chopgimp-vobjects-command", image=imx, command="paste-objects")
        n_after = vxml(vx2).count("<path")
        report(n_ok and rc is not None and bool(rc.index(1)) and rp is not None and bool(rp.index(1))
               and n_after == n_before + 1 and rp.index(2) == 1,
               "4.2.0 Coller des objets dans un calque vectoriel : objets créés et sélectionnés",
               "%d → %d, %d sélectionné(s)" % (n_before, n_after, rp.index(2) if rp else -1))
        imx.delete()

        imv = Gimp.Image.new(120, 80, Gimp.ImageBaseType.RGB)
        lv = Gimp.Layer.new(imv, "Logo", 120, 80, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imv.insert_layer(lv, None, 0)
        Gimp.context_set_foreground(color(1, 1, 1)); lv.edit_fill(Gimp.FillType.FOREGROUND)
        imv.select_rectangle(Gimp.ChannelOps.REPLACE, 20, 20, 40, 40)
        Gimp.context_set_foreground(color(0.8, 0.1, 0.1)); lv.edit_fill(Gimp.FillType.FOREGROUND)
        imv.select_ellipse(Gimp.ChannelOps.REPLACE, 70, 20, 40, 40)
        Gimp.context_set_foreground(color(0.1, 0.2, 0.8)); lv.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(imv)
        rt = run("chopgimp-image-trace", drawable=lv, options="3-colors", **{"selection-only": False,
                                                                            "live": False})
        tl = rt.index(1) if rt is not None and rt.index(0) == Gimp.PDBStatusType.SUCCESS else None
        rn = run("chopgimp-vobjects-command", image=imv, command="noop") if tl else None
        n_leaves = vxml(tl).count("<path") if tl else 0
        report(tl is not None and rn is not None and rn.index(2) >= 2 and n_leaves >= 2,
               "4.2.0 Le calque vectorisé sélectionne ses objets",
               "%s sélectionné(s) / %d" % (rn.index(2) if rn else "?", n_leaves))
        imv.delete()
        imk.delete()

        tr = open(os.path.join(Gimp.sysconf_directory(), "toolrc"), encoding="utf-8").read()
        mn = open(os.path.join(Gimp.data_directory(), "menus", "image-menu.ui"), encoding="utf-8").read()
        prn = pdb.lookup_procedure("file-chopgimp-print-export")
        report('"gimp-direct-lasso-tool"' in tr and "app.image-convert-cmyk" in mn and
               "app.chopgimp-cmyk-convert-profile" in mn and prn is not None and
               "<Image>/File/Export" in (prn.get_menu_paths() or []) and
               pdb.lookup_procedure("plug-in-chopgimp-cmyk-download") is not None,
               "4.2.0 Lasso direct, Image > Mode > CMJN, Convertir en profil CMJN, Exporter pour "
               "l'imprimeur, téléchargement PSO v3 présents")
    except Exception:
        report(False, "4.2.0 CMJN", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.2.1 : coller un SVG copié depuis Inkscape / Illustrator
    try:
        svg = ('<?xml version="1.0" encoding="UTF-8"?>\n'
               '<svg xmlns="http://www.w3.org/2000/svg" xmlns:inkscape='
               '"http://www.inkscape.org/namespaces/inkscape" width="100" height="60" '
               'viewBox="0 0 100 60"><g inkscape:groupmode="layer" inkscape:label="Calque 1">'
               '<rect x="5" y="5" width="30" height="20" fill="#cc2020"/>'
               '<circle cx="60" cy="20" r="12" fill="#2040cc" stroke="#000" stroke-width="2"/>'
               '<path d="M 10 40 L 90 40 L 50 58 Z" fill="#20a040"/></g></svg>')
        ims = Gimp.Image.new(300, 200, Gimp.ImageBaseType.RGB)
        bg = Gimp.Layer.new(ims, "Fond", 300, 200, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        ims.insert_layer(bg, None, 0)
        ims.set_selected_layers([bg])
        n_layers = len(ims.get_layers())
        r1 = run("chopgimp-vobjects-command", image=ims, command="paste-svg:" + svg)
        sel = ims.get_selected_layers()
        vl_ = sel[0] if len(sel) == 1 and isinstance(sel[0], Gimp.VectorLayer) else None
        x1 = vxml(vl_) if vl_ else ""
        report(r1 is not None and bool(r1.index(1)) and r1.index(2) == 3 and vl_ is not None and
               len(ims.get_layers()) == n_layers + 1 and x1.count("<path") == 3,
               "4.2.1 SVG collé sans calque vectoriel actif : nouveau calque, un objet par forme, "
               "sélectionnés", "%s sélectionné(s), %d objets" % (r1.index(2) if r1 else "?",
                                                               x1.count("<path")))
        # centré sur l'image (Ctrl+V) : boîte des formes 5..90 × 5..58 → centre
        # (47,5 ; 31,5) amené en (150 ; 100) : décalage (102,5 ; 68,5)
        tfs = [tuple(map(float, m_.split())) for m_ in
               re.findall(r'<path[^>]*?transform="([^"]+)"', x1)]
        moved = (len(tfs) == 3 and all(abs(t_[4] - 102.5) < 1 and abs(t_[5] - 68.5) < 1 for t_ in tfs)) \
            or re.search(r'd="M ?107\.5[ ,]73\.5', x1) is not None
        report(moved, "4.2.1 SVG collé centré sur l'image (Ctrl+V)", x1[x1.find("<path"):][:200])
        # texte contenant du SVG, collé dans le calque vectoriel actif, sur place
        r2 = run("chopgimp-vobjects-command", image=ims,
                 command="paste-svg-in-place:Copié depuis Illustrator\n" + svg + "\nfin")
        x2 = vxml(vl_) if vl_ else ""
        report(r2 is not None and bool(r2.index(1)) and r2.index(2) == 3 and
               len(ims.get_layers()) == n_layers + 1 and x2.count("<path") == 6,
               "4.2.1 Texte contenant du SVG collé dans le calque vectoriel actif : objets "
               "ajoutés et sélectionnés", "%s sélectionné(s), %d objets" %
               (r2.index(2) if r2 else "?", x2.count("<path")))
        r3 = run("chopgimp-vobjects-command", image=ims, command="paste-svg:pas de SVG ici")
        report(r3 is not None and not r3.index(1) and vxml(vl_).count("<path") == 6,
               "4.2.1 Texte sans SVG : rien collé")
        ims.delete()
        report(pdb.lookup_procedure("plug-in-chopgimp-svg-to-vobjects") is not None,
               "4.2.1 Import SVG du presse-papiers (plug-in-chopgimp-svg-to-vobjects) présent")
    except Exception:
        report(False, "4.2.1 Coller un SVG", traceback.format_exc().replace("\n", " | ")[:400])

    try:
        menus = os.path.join(Gimp.data_directory(), "menus", "image-menu.ui")
        txt = open(menus, encoding="utf-8").read()
        acts_ = re.findall(r'name="action">app\.([^<]+)<', txt)
        dups = sorted(set(a for a in acts_ if acts_.count(a) > 1))
        report(not dups, "3.32.0 Menus : une seule place par commande", ", ".join(dups[:8]))

        def menu_actions(label):
            i = txt.index(">%s</attribute>" % label)
            j = txt.find("\n    </submenu>", i)
            return re.findall(r'name="action">app\.([^<]+)<', txt[i:j])
        fic, edi, sel = menu_actions("_File"), menu_actions("_Edit"), menu_actions("_Select")
        tex, cal = menu_actions("_Texte"), menu_actions("_Layer")
        report("file-export-artboards" in fic and "chopgimp-batch" in fic and
               "dialogs-action-search" in edi and "windows-edit-toolbar" in edi and
               "python-fu-select-and-mask" in sel and "chopgimp-ia-select-subject" in sel and
               not any(a.startswith("dialogs-") for a in tex) and "layers-text-to-path" not in cal and
               "filters-chopgimp-satin" in cal and "filters-chopgimp-pattern-overlay" in cal,
               "3.32.0 Menus Fichier / Édition / Sélection / Texte / Calque façon Photoshop")

        # 4.3.0 : menus allégés (au plus 30 entrées de premier niveau par
        # menu, Débogage dans Aide, plus de liste d'outils, apparence dans
        # Fenêtres > Interface)
        import xml.etree.ElementTree as _ET
        _bar = [m for m in _ET.fromstring(txt).iter("menu")][0]

        def _first_level(node):
            n = 0
            for c in node:
                if c.tag == "section":
                    n += _first_level(c)
                elif c.tag in ("item", "submenu"):
                    n += 1
            return n
        _big = [(t.find("attribute").text, _first_level(t)) for t in _bar
                if t.tag == "submenu" and _first_level(t) > 30]
        aid, fen = menu_actions("_Help"), menu_actions("_Windows")
        report(not _big and "debug-gtk-inspector" in aid and "debug-gtk-inspector" not in fic and
               "tools-rect-select" not in acts_ and "windows-appearance-sombre" in fen and
               "view-zoom-16-1" not in acts_,
               "4.3.0 Menus allégés (premier niveau ≤ 30, Débogage dans Aide, apparence dans "
               "Fenêtres)", str(_big))
        stray = []
        for proc in ("chopgimp-text-outline", "chopgimp-content-aware-fill", "python-fu-command-search",
                     "python-fu-select-and-mask", "chopgimp-export-web", "chopgimp-ia-select-subject"):
            pr = pdb.lookup_procedure(proc)
            if pr is not None:
                stray += [p_ for p_ in (pr.get_menu_paths() or []) if p_.startswith("<Image>")]
        report(not stray, "3.32.0 Plug-ins placés par les menus (plus de chemin en double)",
               ", ".join(stray))
        icons = os.path.join(Gimp.data_directory(), "icons", "PS-Line", "scalable", "apps")
        miss = [n for n in ("gimp-tool-hand", "gimp-tool-rotate-view", "gimp-tool-shape",
                            "gimp-tool-levels", "gimp-tool-curves", "gimp-tool-threshold",
                            "gimp-tool-brightness-contrast")
                if not os.path.exists(os.path.join(icons, n + ".svg"))]
        report(not miss, "3.32.0 Icônes de la boîte à outils (Main, Rotation, Forme, réglages)",
               ", ".join(miss))
    except Exception:
        report(False, "3.32.0 menus", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.4.0 : animation (calques animés, clés, mouvement, export) et mode BD
    try:
        def acmd(im, c, item=None):
            r = run("chopgimp-animation-command", image=im, item=item, command=c)
            return r.index(2) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else None

        ima = Gimp.Image.new(64, 48, Gimp.ImageBaseType.RGB)
        bga = Gimp.Layer.new(ima, "Fond", 64, 48, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        ima.insert_layer(bga, None, 0)
        Gimp.context_set_background(color(1, 1, 1))
        bga.fill(Gimp.FillType.BACKGROUND)
        gid = acmd(ima, "new")
        grp = Gimp.Item.get_by_id(int(gid)) if gid else None
        report(isinstance(grp, Gimp.GroupLayer), "4.4.0 Animation : nouveau calque animé", str(gid))
        acmd(ima, "settings:8:0:5:0")
        k1 = acmd(ima, "key:3", grp)
        info = (acmd(ima, "info") or "").split()
        report(k1 and len(info) >= 3 and float(info[0]) == 8 and info[1:3] == ["0", "5"], "4.4.0 Animation : clé à l'image 4, réglages",
               " ".join(info))
        keys = grp.get_children()            # du haut : la clé de l'image 4 en premier
        acmd(ima, "frame:0")
        v0 = [k.get_visible() for k in keys]
        acmd(ima, "frame:4")
        v4 = [k.get_visible() for k in keys]
        report(v0 == [False, True] and v4 == [True, False],
               "4.4.0 Animation : la bonne clé visible à chaque image", "%s %s" % (v0, v4))
        # une image différente par clé (rouge à l'image 4)
        Gimp.context_set_foreground(color(1, 0, 0))
        keys[0].edit_fill(Gimp.FillType.FOREGROUND)
        tmpd = os.path.join(GLib.get_tmp_dir(), "chopgimp-smoke-anim")
        os.makedirs(tmpd, exist_ok=True)
        outs = {}
        for fmt, ext in (("gif", ".gif"), ("webp", ".webp"), ("apng", ".png"), ("png", ".png"),
                         ("mp4", ".mp4"), ("mp4av1", ".mp4"), ("webm", ".webm"), ("webmav1", ".webm")):
            path = os.path.join(tmpd, "anim-" + fmt + ext)
            for f in os.listdir(tmpd):
                if f.startswith("anim-" + fmt):
                    os.remove(os.path.join(tmpd, f))
            r = run("chopgimp-anim-export", run_mode=Gimp.RunMode.NONINTERACTIVE, image=ima,
                    format=fmt, path=path, whole=False, scale=100)
            okr = r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS
            if fmt == "png":
                files = sorted(f for f in os.listdir(tmpd) if f.startswith("anim-png_"))
                outs[fmt] = okr and len(files) == 6
            else:
                outs[fmt] = okr and os.path.exists(path) and os.path.getsize(path) > 0
        apng = os.path.join(tmpd, "anim-apng.png")
        is_apng = os.path.exists(apng) and b"acTL" in open(apng, "rb").read(200)
        report(all(outs[k] for k in ("gif", "webp", "apng", "png")) and is_apng,
               "4.4.0 Animation : export GIF, WebP, APNG, séquence PNG", str(outs))
        report(all(outs[k] for k in ("mp4", "mp4av1", "webm", "webmav1")),
               "4.4.0 Animation : export vidéo MP4 (H.264, AV1), WebM (VP9, AV1)",
               str({k: outs[k] for k in ("mp4", "mp4av1", "webm", "webmav1")}))
        gif = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE,
                             Gio.File.new_for_path(os.path.join(tmpd, "anim-gif.gif")))
        report(gif is not None and len(gif.get_layers()) == 2,
               "4.4.0 Animation : GIF à 2 images (images identiques fusionnées)",
               str(len(gif.get_layers())) if gif else "")
        if gif:
            gif.delete()
        # mouvement : la clé de mouvement décale le calque à l'image 4
        mv = Gimp.Layer.new(ima, "Balle", 10, 10, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        ima.insert_layer(mv, None, 0)
        mv.fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(ima)
        okm = acmd(ima, "tween:0:0:0:0:1:1:0", mv) is not None and \
            acmd(ima, "tween:4:30:0:0:1:1:0", mv) is not None
        acmd(ima, "frame:4")
        ima.select_rectangle(Gimp.ChannelOps.REPLACE, 0, 0, 64, 48)
        vis = Gimp.Layer.new_from_visible(ima, ima, "v")
        ima.insert_layer(vis, None, 0)
        px_moved = rgba_at(vis, 35, 5)
        report(okm and px_moved[0] > 230 and px_moved[1] < 25,
               "4.4.0 Animation : mouvement interpolé (décalage de 30 px)", str(px_moved))
        ima.delete()
    except Exception:
        report(False, "4.4.0 Animation", traceback.format_exc().replace("\n", " | ")[:400])

    try:
        # Cutteur avec gouttière : deux cases séparées par 20 px
        imk, vlk, ck = scene(300, 300, [square(50, 50, 200), square(270, 270, 20)])
        ck("select-none")
        okk = ck("knife-gap:20:150:20:150:280")
        xk = vxml(vlk)
        report(okk and xk.count("<path ") == 3 and "M 140 50" in xk and "M 160 50" in xk,
               "4.4.0 Cutteur : gouttière de BD (2 cases à 20 px)",
               "%d objets" % xk.count("<path "))
        imk.delete()

        before = set(i.get_id() for i in Gimp.get_images())
        r = run("chopgimp-bd-new-page", run_mode=Gimp.RunMode.NONINTERACTIVE, image=None)
        new = [i for i in Gimp.get_images() if i.get_id() not in before]
        imb = new[0] if new else None
        boards = run("chopgimp-artboards-command", image=imb, command="list") if imb else None
        names = [l.get_name() for l in imb.get_layers()] if imb else []
        report(imb is not None and boards is not None and boards.index(2).count("Planche") == 1 and
               "Encrage" in names and "Lettrage" in names and any(n.startswith("Cases") for n in names),
               "4.4.0 BD : nouvelle planche (plan de travail, cases, calques)", ", ".join(names))
        if imb:
            imb.set_selected_layers([l for l in imb.get_layers() if l.get_name() == "Lettrage"])
            imb.select_rectangle(Gimp.ChannelOps.REPLACE, 600, 600, 1200, 600)
            rb = run("chopgimp-comic-balloon", run_mode=Gimp.RunMode.NONINTERACTIVE, image=imb,
                     drawables=imb.get_selected_drawables())
            grp_b = [l for l in all_layers(imb.get_layers()) if l.get_name().startswith("Bulle")]
            report(rb is not None and rb.index(0) == Gimp.PDBStatusType.SUCCESS and grp_b,
                   "4.4.0 BD : bulle (forme + texte)", str(len(grp_b)))
            ro = run("chopgimp-bd-onomatopoeia", run_mode=Gimp.RunMode.NONINTERACTIVE, image=imb,
                     drawables=imb.get_selected_drawables())
            report(ro is not None and ro.index(0) == Gimp.PDBStatusType.SUCCESS and
                   any(isinstance(l, Gimp.TextLayer) and l.get_name() == "BOUM !"
                       for l in all_layers(imb.get_layers())),
                   "4.4.0 BD : onomatopée")
            imb.delete()
        report(os.path.exists("/app/share/fonts/chopgimp-bd/Bangers-Regular.ttf") or
               os.path.exists("/app/share/fonts/chopgimp-bd/bangers-Bangers-Regular.ttf"),
               "4.4.0 BD : polices de lettrage (Bangers, Comic Neue)")
    except Exception:
        report(False, "4.4.0 BD", traceback.format_exc().replace("\n", " | ")[:400])

    try:
        ui = open(os.path.join(Gimp.data_directory(), "menus", "image-menu.ui"), encoding="utf-8").read()
        tops = re.findall(r'^    <submenu>\n      <attribute name="label" translatable="no">([^<]+)<', ui, re.M)
        stray = []
        for proc in ("chopgimp-bd-new-page", "chopgimp-comic-balloon", "chopgimp-screentone",
                     "chopgimp-anim-export", "chopgimp-anim-import"):
            pr = pdb.lookup_procedure(proc)
            if pr is not None:
                stray += [p_ for p_ in (pr.get_menu_paths() or []) if p_.startswith("<Image>")]
        # chaque entrée de menu d'un greffon a sa procédure (sinon : plantage
        # au démarrage de la fenêtre, 4.4.0)
        missing = sorted(set(n for n in re.findall(r'app\.((?:chopgimp|photogimp|python-fu|plug-in)-[\w-]+)', ui)
                             if pdb.lookup_procedure(n) is None and n not in
                             ("chopgimp-cmyk-convert-profile", "plug-in-reset-all")))  # actions du cœur
        report(not missing, "4.4.0 Menus : chaque entrée de greffon existe", ", ".join(missing))
        report("_Animation" not in tops and "_BD" not in tops and not stray,
               "4.4.0 Menus Animation et BD masqués (pour l'instant)", " ".join(stray))
    except Exception:
        report(False, "4.4.0 menus", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.4.0 (suite) : pantin, os, tracé, effets, substitution, caméra, scènes,
    # poses, brouillons, son, sprites, formats, APNG, BD
    try:
        def acmd2(im, c, item=None):
            r = run("chopgimp-animation-command", image=im, item=item, command=c)
            return r.index(2) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else None

        def world(im, layer, f):
            v = (acmd2(im, "world:%d" % f, layer) or "1 0 0 1 0 0").split()
            return [float(x) for x in v]

        def solid(im, name, w, h, x, y, rgb):
            l = Gimp.Layer.new(im, name, w, h, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
            im.insert_layer(l, None, 0)
            l.set_offsets(x, y)
            Gimp.context_set_foreground(color(*rgb))
            l.fill(Gimp.FillType.FOREGROUND)
            return l

        imr = Gimp.Image.new(200, 200, Gimp.ImageBaseType.RGB)
        bg = Gimp.Layer.new(imr, "Fond", 200, 200, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imr.insert_layer(bg, None, 0)
        Gimp.context_set_background(color(1, 1, 1))
        bg.fill(Gimp.FillType.BACKGROUND)
        acmd2(imr, "settings:10:0:9:0")

        # rotation réelle (la 1re version n'appliquait que la translation)
        bar = solid(imr, "Barre", 80, 10, 60, 95, (1, 0, 0))
        acmd2(imr, "pivot:40:5", bar)
        acmd2(imr, "tween:0:0:0:90:1:1:0", bar)
        acmd2(imr, "frame:0")
        vis = Gimp.Layer.new_from_visible(imr, imr, "v")
        imr.insert_layer(vis, None, 0)
        top = rgba_at(vis, 100, 65)       # la barre debout : du rouge au-dessus du centre
        side = rgba_at(vis, 65, 100)      # plus rien à gauche
        imr.remove_layer(vis)
        report(top[0] > 200 and top[1] < 60 and side[1] > 200,
               "4.4.0 Mouvement : rotation de 90° autour du pivot", "%s %s" % (top, side))

        # pantin : l'enfant suit le parent
        arm = solid(imr, "Avant-bras", 20, 20, 150, 90, (0, 0, 1))
        acmd2(imr, "parent:%d:-1" % bar.get_tattoo(), arm)
        acmd2(imr, "tween:0:0:0:0:1:1:0", bar)
        acmd2(imr, "tween:5:30:0:0:1:1:0", bar)
        wa = world(imr, arm, 5)
        report(abs(wa[4] - 30) < 0.5 and abs(wa[5]) < 0.5, "4.4.0 Pantin : l'enfant suit le parent",
               str(wa))
        acmd2(imr, "unparent", arm)

        # os : une barre pliée à 90° au milieu
        rod = solid(imr, "Tige", 100, 10, 50, 150, (0, 0.6, 0))
        acmd2(imr, "bones:0.2:0:5:50:5:100:5", rod)
        acmd2(imr, "joints:0:90", rod)
        acmd2(imr, "frame:0")
        vis = Gimp.Layer.new_from_visible(imr, imr, "v")
        imr.insert_layer(vis, None, 0)
        bent = rgba_at(vis, 100, 185)     # la 2e moitié pend vers le bas
        gone = rgba_at(vis, 140, 155)     # plus à droite
        imr.remove_layer(vis)
        report(bent[1] > 100 and bent[0] < 60 and gone[0] > 200,
               "4.4.0 Os : la tige se plie à l'articulation", "%s %s" % (bent, gone))

        # suivre un tracé
        pth = Gimp.Path.new(imr, "Chemin")
        imr.insert_path(pth, None, 0)
        st = pth.bezier_stroke_new_moveto(20, 20)
        pth.bezier_stroke_lineto(st, 180, 20)
        dot = solid(imr, "Point", 10, 10, 0, 0, (0, 0, 0))
        acmd2(imr, "tween:0:0:0:0:1:1:0", dot)
        acmd2(imr, "tween:8:0:0:0:1:1:0", dot)
        acmd2(imr, "path:%d:0" % pth.get_tattoo(), dot)
        w0, w8 = world(imr, dot, 0), world(imr, dot, 8)
        report(abs(w0[4] - 15) < 1 and abs(w8[4] - 175) < 1 and abs(w8[5] - 15) < 1,
               "4.4.0 Suivre un tracé (début et fin)", "%s %s" % (w0[4:], w8[4:]))

        # courbe de vitesse personnalisée : « ralentit » fort, la moitié du
        # temps fait plus de la moitié du chemin
        slow = solid(imr, "Lent", 10, 10, 0, 180, (0, 0, 0))
        ok_b = acmd2(imr, "tween:0:0:0:0:1:1:6", slow) is not None
        acmd2(imr, "tween:8:80:0:0:1:1:0", slow)
        wq, wm = world(imr, slow, 2), world(imr, slow, 4)
        report(ok_b and 0 < wq[4] < 20 and abs(wm[4] - 40) < 1,
               "4.4.0 Courbe de vitesse (Bézier : départ lent, milieu au milieu)",
               "%.1f %.1f" % (wq[4], wm[4]))

        # effets animés
        fx = Gimp.DrawableFilter.new(dot, "gegl:gaussian-blur", "Flou animé")
        dot.append_filter(fx)
        lst = acmd2(imr, "fx-list", dot) or ""
        okfx = acmd2(imr, "fx-key|0|0|0|Flou animé|std-dev-x", dot) is not None and \
            acmd2(imr, "fx-key|6|12|0|Flou animé|std-dev-x", dot) is not None
        report("Flou animé\tstd-dev-x" in lst and okfx, "4.4.0 Effets animés (clés sur un réglage)",
               str(len(lst.splitlines())))

        # substitution
        grp = Gimp.GroupLayer.new(imr, "Bouche")
        imr.insert_layer(grp, None, 0)
        ma = Gimp.Layer.new(imr, "A", 20, 20, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        mo = Gimp.Layer.new(imr, "O", 20, 20, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        imr.insert_layer(ma, grp, 0)
        imr.insert_layer(mo, grp, 0)
        acmd2(imr, "switch-make", grp)
        acmd2(imr, "switch-set:3:%d" % ma.get_tattoo(), grp)
        acmd2(imr, "frame:0")
        v0 = (ma.get_visible(), mo.get_visible())
        acmd2(imr, "frame:4")
        v4 = (ma.get_visible(), mo.get_visible())
        report(v0 == (False, True) and v4 == (True, False), "4.4.0 Calque de substitution",
               "%s %s" % (v0, v4))

        # caméra
        acmd2(imr, "camera-size:100:60")
        acmd2(imr, "camera-key:0:50:50:1:0:1")
        cm = (acmd2(imr, "camera-matrix:0") or "").split()
        report(len(cm) == 8 and cm[6:] == ["100", "60"], "4.4.0 Caméra (cadre 100 × 60)", " ".join(cm))

        # scènes
        acmd2(imr, "scene-add|0|4|Intro")
        acmd2(imr, "scene-add|5|9|Fin")
        sc1 = acmd2(imr, "scenes") or ""
        okm = acmd2(imr, "scene-move:0:1") is not None
        sc2 = acmd2(imr, "scenes") or ""
        report("Intro" in sc1 and okm and sc2.splitlines()[0].endswith("Fin"),
               "4.4.0 Scènes : ajouter, échanger", sc2.replace("\n", " | "))

        # poses en miroir
        lg = solid(imr, "bras gauche", 10, 10, 0, 0, (0, 0, 0))
        ld = solid(imr, "bras droit", 10, 10, 20, 0, (0, 0, 0))
        acmd2(imr, "tween:0:0:0:30:1:1:0", lg)
        acmd2(imr, "tween:0:0:0:0:1:1:0", ld)
        nc = acmd2(imr, "pose-copy:0", lg)
        acmd2(imr, "pose-paste:7:1")
        wd = world(imr, ld, 7)
        ang = math.degrees(math.atan2(wd[1], wd[0]))
        report(nc and abs(ang + 30) < 1, "4.4.0 Pose collée en miroir (gauche → droit)", "%.1f°" % ang)
        imr.delete()

        # frames : exposer en 2, inverser, répéter ; brouillon non exporté
        ime = Gimp.Image.new(40, 40, Gimp.ImageBaseType.RGB)
        b2 = Gimp.Layer.new(ime, "Fond", 40, 40, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        ime.insert_layer(b2, None, 0)
        b2.fill(Gimp.FillType.BACKGROUND)
        g = Gimp.Item.get_by_id(int(acmd2(ime, "new")))
        acmd2(ime, "key:1", g)
        acmd2(ime, "key:2", g)
        acmd2(ime, "expose:0:2:2")
        keys = sorted(int(bytes(b & 0xFF for b in k.get_parasite("chopgimp-anim-start").get_data())
                          .decode().strip("\x00")) for k in g.get_children())
        acmd2(ime, "repeat:0:5:1:0")
        n_rep = len(g.get_children())
        report(keys == [0, 2, 4] and n_rep == 6, "4.4.0 Exposer en 2, répéter",
               "%s, %d clés" % (keys, n_rep))
        sk = Gimp.Item.get_by_id(int(acmd2(ime, "sketch")))
        skey = sk.get_children()[0]
        Gimp.context_set_foreground(color(1, 0, 0))
        skey.edit_fill(Gimp.FillType.FOREGROUND)
        tmpd2 = os.path.join(GLib.get_tmp_dir(), "chopgimp-smoke-anim2")
        os.makedirs(tmpd2, exist_ok=True)
        for f_ in os.listdir(tmpd2):
            os.remove(os.path.join(tmpd2, f_))
        run("chopgimp-anim-export", run_mode=Gimp.RunMode.NONINTERACTIVE, image=ime, format="png",
            path=os.path.join(tmpd2, "s.png"), whole=False, scale=100, range="play", aspect="orig")
        firsts = sorted(f_ for f_ in os.listdir(tmpd2) if f_.startswith("s_"))
        im_s = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(os.path.join(tmpd2, firsts[0]))) if firsts else None
        px_s = rgba_at(im_s.get_layers()[0], 20, 20) if im_s else (0, 0, 0, 0)
        report(firsts and px_s[1] > 200, "4.4.0 Brouillon d'animation jamais exporté", str(px_s))
        if im_s:
            im_s.delete()

        # sprites + formats réseaux
        run("chopgimp-anim-export", run_mode=Gimp.RunMode.NONINTERACTIVE, image=ime, format="sheet",
            path=os.path.join(tmpd2, "sheet.png"), whole=False, scale=100, range="play", aspect="orig")
        js = os.path.join(tmpd2, "sheet.json")
        meta = json.load(open(js)) if os.path.exists(js) else {}
        report(os.path.exists(os.path.join(tmpd2, "sheet.png")) and len(meta.get("frames", [])) >= 1,
               "4.4.0 Planche de sprites (PNG + JSON)", str(len(meta.get("frames", []))))
        run("chopgimp-anim-export", run_mode=Gimp.RunMode.NONINTERACTIVE, image=ime, format="apng",
            path=os.path.join(tmpd2, "v916.png"), whole=False, scale=100, range="play", aspect="9:16")
        v916 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(os.path.join(tmpd2, "v916.png")))
        report(v916 is not None and abs(v916.get_width() / v916.get_height() - 9 / 16) < 0.02,
               "4.4.0 Format réseaux 9:16", "%dx%d" % ((v916.get_width(), v916.get_height()) if v916 else (0, 0)))
        if v916:
            v916.delete()

        # import d'un PNG animé (celui du premier test)
        apng_in = os.path.join(GLib.get_tmp_dir(), "chopgimp-smoke-anim", "anim-apng.png")
        before = set(i.get_id() for i in Gimp.get_images())
        run("chopgimp-anim-import", run_mode=Gimp.RunMode.NONINTERACTIVE, image=None, files=apng_in, fps=8)
        new = [i for i in Gimp.get_images() if i.get_id() not in before]
        n_ap = len(new[0].get_layers()[0].get_children()) if new and new[0].get_layers() else 0
        report(n_ap == 2, "4.4.0 Import d'un PNG animé (2 images)", str(n_ap))
        for i in new:
            i.delete()

        # son : un WAV d'une seconde, la vidéo MP4 avec le son
        import gi
        import wave, struct as _st
        wav = os.path.join(tmpd2, "bip.wav")
        with wave.open(wav, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(22050)
            wf.writeframes(b"".join(_st.pack("<h", int(8000 * math.sin(i * 0.12))) for i in range(22050)))
        rs = run("chopgimp-anim-sound-import", run_mode=Gimp.RunMode.NONINTERACTIVE, image=ime, file=wav)
        has_snd = ime.get_parasite("chopgimp-anim-sound") is not None
        mp4 = os.path.join(tmpd2, "son.mp4")
        run("chopgimp-anim-export", run_mode=Gimp.RunMode.NONINTERACTIVE, image=ime, format="mp4",
            path=mp4, whole=False, scale=100, range="play", aspect="orig")
        audio_ok = False
        try:
            gi.require_version("GstPbutils", "1.0")
            from gi.repository import Gst, GstPbutils
            Gst.init(None)
            info = GstPbutils.Discoverer.new(10 * Gst.SECOND).discover_uri(Gst.filename_to_uri(mp4))
            audio_ok = len(info.get_audio_streams()) == 1 and len(info.get_video_streams()) == 1
        except Exception:
            audio_ok = False
        report(has_snd and audio_ok, "4.4.0 Son : import, vidéo MP4 avec la piste son",
               "%s %s" % (has_snd, audio_ok))
        ime.delete()
    except Exception:
        report(False, "4.4.0 Animation (suite)", traceback.format_exc().replace("\n", " | ")[:500])

    try:
        sys.path.insert(0, os.path.join(Gimp.PlugIn.directory() if hasattr(Gimp.PlugIn, "directory")
                                        else "/app/lib/gimp/3.0", "plug-ins", "chopgimp_atelier"))
        sys.path.insert(0, "/app/lib/gimp/3.0/plug-ins/chopgimp_atelier")
        import bd as _bd
        before = set(i.get_id() for i in Gimp.get_images())
        _bd.new_cover("fb", 150, 48, 0.1, True)
        new = [i for i in Gimp.get_images() if i.get_id() not in before]
        cov = new[0] if new else None
        meta = _bd.page_meta(cov) if cov else {}
        report(cov is not None and meta.get("spine", 0) > 0 and len(_bd.artboards(cov)) == 1,
               "4.4.0 BD : couverture (4e, dos, 1re)", str(meta))
        if cov:
            cov.delete()

        before = set(i.get_id() for i in Gimp.get_images())
        _bd.new_page("a5", 2, 150, "2,2", 4, True, 12800)
        new = [i for i in Gimp.get_images() if i.get_id() not in before]
        imp = new[0]
        boards = _bd.artboards(imp)
        # une bulle dans chaque planche, l'ordre de lecture
        for nm, bx in (("A", boards[0][0] + 100), ("B", boards[1][0] + 100)):
            imp.select_rectangle(Gimp.ChannelOps.REPLACE, bx, 100, 200, 100)
            _bd.balloon(imp, "parole", "bg", "Salut " + nm, 150)
        msg = _bd.reading_order(imp)
        og = [l for l in imp.get_layers() if l.get_name() == _bd.ORDER_GROUP]
        report(og and len(og[0].get_children()) == 2, "4.4.0 BD : ordre de lecture des bulles", msg)
        # chemin de fer : les deux planches échangées, la bulle suit
        def bx_of(name):
            for l in _bd._all_layers(imp.get_layers()):
                if l.get_name().startswith("Bulle") and l.get_name().endswith(name):
                    return min(c.get_offsets()[1] for c in l.get_children())
            return None
        a0, b0 = bx_of("A"), bx_of("B")
        _bd.reorder_pages(imp, [1, 0])
        a1, b1 = bx_of("A"), bx_of("B")
        report(a0 is not None and abs(a1 - b0) < 2 and abs(b1 - a0) < 2,
               "4.4.0 BD : chemin de fer (planches échangées, les bulles suivent)",
               "A %s→%s, B %s→%s" % (a0, a1, b0, b1))
        imp.delete()
    except Exception:
        report(False, "4.4.0 BD (suite)", traceback.format_exc().replace("\n", " | ")[:500])

    for label, path in [("4.4.0 Préréglage BD — Plume G",
                         os.path.join(Gimp.data_directory(), "tool-presets", "PhotoGIMP", "BD-Plume-G.gtp")),
                        ("4.4.0 Espace de travail Animation",
                         os.path.join(Gimp.sysconf_directory(), "workspaces", "animation.sessionrc")),
                        ("4.4.0 Espace de travail BD",
                         os.path.join(Gimp.sysconf_directory(), "workspaces", "bd.sessionrc"))]:
        report(os.path.exists(path), label, path)
    try:
        ui = open(os.path.join(Gimp.data_directory(), "menus", "image-menu.ui"), encoding="utf-8").read()
        report("windows-workspace-animation" not in ui and "windows-workspace-bd" not in ui,
               "4.5.3 Espaces Animation et BD absents du menu (masqués)")
    except Exception:
        report(False, "4.5.3 Espaces masqués", traceback.format_exc().replace("\n", " | ")[:300])

    # 4.5.4 — Fichier > Aplatir des affiches PDF… (plug-in chopgimp_aplatir)
    try:
        import hashlib
        gi_ = __import__("gi")
        gi_.require_version("Poppler", "0.18")
        from gi.repository import Poppler
        import cairo
        adir = os.path.join(TMP, "aplatir")
        import shutil
        shutil.rmtree(adir, ignore_errors=True)
        os.makedirs(os.path.join(adir, "sous"))
        # A4, rectangle bleu visible, rectangle rouge dans un calque OCG masqué, texte Helvetica
        cont = (b"q 0 0 1 rg 50 50 200 200 re f Q\n"
                b"/OC /L1 BDC q 1 0 0 rg 300 500 200 200 re f Q EMC\n"
                b"BT /F1 24 Tf 0 0 0 rg 50 750 Td (Affiche) Tj ET\n")
        objs = [b"<< /Type /Catalog /Pages 2 0 R /OCProperties << /OCGs [5 0 R] "
                b"/D << /Order [5 0 R] /OFF [5 0 R] >> >> >>",
                b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595.276 841.89] /Contents 4 0 R "
                b"/Resources << /Font << /F1 6 0 R >> /Properties << /L1 5 0 R >> >> >>",
                b"<< /Length %d >>\nstream\n" % len(cont) + cont + b"endstream",
                b"<< /Type /OCG /Name (Masque) >>",
                b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
        pdf, offs = b"%PDF-1.5\n", []
        for i, o in enumerate(objs, 1):
            offs.append(len(pdf))
            pdf += b"%d 0 obj\n" % i + o + b"\nendobj\n"
        x = len(pdf)
        pdf += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
        pdf += b"".join(b"%010d 00000 n \n" % o for o in offs)
        pdf += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, x)
        src = os.path.join(adir, "sous", "affiche.pdf")
        open(src, "wb").write(pdf)
        h0 = hashlib.sha256(pdf).hexdigest()

        def flatten():
            return run("chopgimp-pdf-flatten", **{"run-mode": Gimp.RunMode.NONINTERACTIVE,
                       "folder": Gio.File.new_for_path(adir), "scale": 50.0, "margin": 10.0,
                       "suffix": "-plat"})
        res = flatten()
        st, out, nok = res.index(0), res.index(1), res.index(2)
        dest = os.path.join(out or "", "sous", "affiche-plat.pdf")
        report(st == Gimp.PDBStatusType.SUCCESS and nok == 1 and os.path.isfile(dest),
               "4.5.4 Aplatir des affiches : PDF aplati (non interactif, sous-dossier, suffixe)",
               "%s %s %s" % (st, out, nok))
        doc = Poppler.Document.new_from_file(Gio.File.new_for_path(dest).get_uri(), None)
        pg = doc.get_page(0)
        wmm, hmm = [v * 25.4 / 72 for v in pg.get_size()]
        report(abs(wmm - 125) < 0.2 and abs(hmm - 168.5) < 0.2,
               "4.5.4 Aplatir : A4 à 50 % + marge 10 mm → 125 × 168,5 mm", "%.2f × %.2f" % (wmm, hmm))
        pw, ph = pg.get_size()
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(pw) + 1, int(ph) + 1)
        cr = cairo.Context(surf)
        cr.set_source_rgb(1, 1, 1)
        cr.paint()
        pg.render_for_printing(cr)
        surf.flush()
        data, stride = surf.get_data(), surf.get_stride()

        def bgr(px, py):   # coordonnées PDF (origine en bas)
            i = int(ph - py) * stride + int(px) * 4
            return tuple(data[i:i + 3])
        m = 10 * 72 / 25.4
        blue, hidden = bgr(m + 75, m + 75), bgr(m + 200, m + 300)
        raw = open(dest, "rb").read()
        flux = b"".join(zlib.decompress(mm_.group(1)) for mm_ in
                        re.finditer(rb"stream\r?\n(x.*?)endstream", raw, re.S))
        # le contenu masqué doit être supprimé, pas seulement recopié dans un calque éteint
        report(blue[0] > 200 and blue[2] < 60 and min(hidden) > 240 and b"0 0 1 rg" in flux and
               b"1 0 0 rg" not in flux and b"BDC" not in flux,
               "4.5.4 Aplatir : calque masqué supprimé, visible gardé", "bleu %s, masqué %s" % (blue, hidden))
        rap = open(os.path.join(out, "rapport.txt"), encoding="utf-8").read()
        report(rap.startswith("Aplatissement : traces · photos : impression · échelle : 50 % · marge : 10 mm"
                              " · suffixe : -plat") and "OK     sous/affiche.pdf  (210 × 297 mm → 125 × 168 mm)"
               in rap and "remplacées : Helvetica" in rap and "Terminé : 1 aplatie(s), 0 échec(s), 1 avec" in rap,
               "4.5.4 Aplatir : rapport.txt (même contenu que le script)", rap.replace("\n", " | ")[:300])
        res2 = flatten()
        report(res2.index(1) == out + "-2" and res2.index(2) == 1 and
               hashlib.sha256(open(src, "rb").read()).hexdigest() == h0 and
               os.path.exists(os.path.join(out, ".aplatir-affiches")),
               "4.5.4 Aplatir : sortie jamais écrasée (-2), ancienne sortie ignorée, original intact",
               "%s %s" % (res2.index(1), res2.index(2)))
        ui = open(os.path.join(Gimp.data_directory(), "menus", "image-menu.ui"), encoding="utf-8").read()
        report("app.chopgimp-pdf-prepare" in ui and "app.chopgimp-pdf-flatten" not in ui and
               pdb.lookup_procedure("chopgimp-pdf-flatten") is not None,
               "4.5.8 Menu Fichier > Préparer des PDF… (chopgimp-pdf-flatten gardé hors menu)")
    except Exception:
        report(False, "4.5.4 Aplatir des affiches PDF", traceback.format_exc().replace("\n", " | ")[:500])

    # 4.5.8 — Fichier > Préparer des PDF… (chopgimp_aplatir) : formats, fond perdu,
    # traits de coupe, gris / CMJN, PNG, PDF regroupé, planche contact, préréglages
    try:
        import hashlib
        import struct as struct_
        gi_ = __import__("gi")
        gi_.require_version("Poppler", "0.18")
        from gi.repository import Poppler
        import cairo
        import shutil
        pdir = os.path.join(TMP, "preparer")
        shutil.rmtree(pdir, ignore_errors=True)
        os.makedirs(os.path.join(pdir, "p"))
        os.makedirs(os.path.join(pdir, "l"))
        # A4 portrait (bleu en bas à gauche, texte en haut) et la même page en paysage
        cont = (b"q 0 0 1 rg 50 50 200 200 re f Q\n"
                b"BT /F1 24 Tf 0 0 0 rg 50 750 Td (Affiche) Tj ET\n")

        def mkpdf(box):
            objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
                    b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                    b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %s] /Contents 4 0 R "
                    b"/Resources << /Font << /F1 5 0 R >> >> >>" % box,
                    b"<< /Length %d >>\nstream\n" % len(cont) + cont + b"endstream",
                    b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
            pdf, offs = b"%PDF-1.5\n", []
            for i, o in enumerate(objs, 1):
                offs.append(len(pdf))
                pdf += b"%d 0 obj\n" % i + o + b"\nendobj\n"
            x = len(pdf)
            pdf += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
            pdf += b"".join(b"%010d 00000 n \n" % o for o in offs)
            pdf += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, x)
            return pdf
        srcs = {os.path.join(pdir, "p", "affiche.pdf"): mkpdf(b"595.276 841.89"),
                os.path.join(pdir, "l", "paysage.pdf"): mkpdf(b"841.89 595.276")}
        for pth, data in srcs.items():
            open(pth, "wb").write(data)
        h0 = {pth: hashlib.sha256(d).hexdigest() for pth, d in srcs.items()}

        def prep(**kw):
            kw2 = {"run-mode": Gimp.RunMode.NONINTERACTIVE, "folder": Gio.File.new_for_path(pdir)}
            kw2.update(kw)
            r = run("chopgimp-pdf-prepare", **kw2)
            return r.index(0), r.index(1) or "", r.index(2)

        def taille(pth, n=0):
            pg = Poppler.Document.new_from_file(Gio.File.new_for_path(pth).get_uri(), None).get_page(n)
            return tuple(round(v * 25.4 / 72, 1) for v in pg.get_size())

        def npages(pth):
            return Poppler.Document.new_from_file(Gio.File.new_for_path(pth).get_uri(), None).get_n_pages()

        def pixel(pth, xmm, ymm):   # mm depuis le coin haut gauche
            pg = Poppler.Document.new_from_file(Gio.File.new_for_path(pth).get_uri(), None).get_page(0)
            pw, ph = pg.get_size()
            k = 2.0
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(pw * k) + 1, int(ph * k) + 1)
            cr = cairo.Context(surf)
            cr.set_source_rgb(1, 1, 1)
            cr.paint()
            cr.scale(k, k)
            pg.render_for_printing(cr)
            surf.flush()
            i = int(ymm * 72 / 25.4 * k) * surf.get_stride() + int(xmm * 72 / 25.4 * k) * 4
            b_, g_, r_ = surf.get_data()[i:i + 3]
            return (r_, g_, b_)

        def flux(pth):
            raw = open(pth, "rb").read()
            return raw + b"".join(zlib.decompress(m_.group(1)) for m_ in
                                  re.finditer(rb"stream\r?\n(x.*?)endstream", raw, re.S))

        # format A3, ajuster, orientation auto : portrait → 297 × 420, paysage → 420 × 297
        st, out, nok = prep(**{"size-mode": "format", "paper-format": "A3", "fit": "ajuster"})
        tp, tl = taille(os.path.join(out, "p", "affiche.pdf")), taille(os.path.join(out, "l", "paysage.pdf"))
        report(st == Gimp.PDBStatusType.SUCCESS and nok == 2 and tp == (297.0, 420.0) and tl == (420.0, 297.0),
               "4.5.8 Préparer des PDF : A4 → A3 ajuster, orientation auto (297 × 420 et 420 × 297 mm)",
               "%s %s %s %s" % (st, nok, tp, tl))
        rap = open(os.path.join(out, "rapport.txt"), encoding="utf-8").read()
        report(os.path.basename(out) == "prepares" and "Préparation : format A3" in rap and
               "OK     p/affiche.pdf  (210 × 297 mm → 297 × 420 mm)" in rap and
               "Terminé : 2 préparé(s), 0 échec(s)" in rap and os.path.exists(os.path.join(out, ".aplatir-affiches")),
               "4.5.8 Préparer : rapport.txt, sortie « prepares » marquée", rap.replace("\n", " | ")[:300])
        # 40 × 60 cm : ajuster → bandes noires en haut et en bas ; remplir (haut) → pleine page, rognée
        st, out, nok = prep(**{"size-mode": "format", "paper-format": "40x60", "fit": "ajuster",
                               "orientation": "portrait", "band-color": "#000000"})
        st2, out2, _n = prep(**{"size-mode": "format", "paper-format": "40x60", "fit": "remplir",
                                "orientation": "portrait", "position": "haut", "band-color": "#000000"})
        fa, fr = os.path.join(out, "p", "affiche.pdf"), os.path.join(out2, "p", "affiche.pdf")
        ta, tr = taille(fa), taille(fr)
        band, haut_r = pixel(fa, 200, 3), pixel(fr, 200, 3)
        report(ta == (400.0, 600.0) and tr == (400.0, 600.0) and band == (0, 0, 0) and haut_r != (0, 0, 0)
               and pixel(fr, 3, 590) == (255, 255, 255) and pixel(fa, 200, 300) == (255, 255, 255),
               "4.5.8 Préparer : 40 × 60 ajuster (bandes noires) et remplir haut (rogné, sans bande)",
               "%s %s bande %s remplir %s" % (ta, tr, band, haut_r))
        # fond perdu 3 mm + traits de coupe : 400 + 2 × (3 + 7) mm, bandes prolongées dans le fond
        # perdu ; fond perdu seul en A3 : 303 × 426
        st, out, nok = prep(**{"size-mode": "format", "paper-format": "40x60", "orientation": "portrait",
                               "band-color": "#000000", "bleed": 3.0, "crop-marks": True})
        st2, out2, _n = prep(**{"size-mode": "format", "paper-format": "A3", "bleed": 3.0})
        f3 = os.path.join(out, "p", "affiche.pdf")
        tb, tb2 = taille(f3), taille(os.path.join(out2, "p", "affiche.pdf"))
        px = (pixel(f3, 210, 8.5), pixel(f3, 210, 5), pixel(f3, 1, 10))
        report(tb == (420.0, 620.0) and tb2 == (303.0, 426.0) and px[0] == (0, 0, 0) and
               px[1] == (255, 255, 255) and px[2] != (255, 255, 255),
               "4.5.8 Préparer : fond perdu 3 mm + traits de coupe (40 × 60 → 420 × 620 mm), "
               "fond perdu seul (A3 → 303 × 426)", "%s %s fond perdu/marge/trait %s" % (tb, tb2, px))
        # niveaux de gris
        st, out, nok = prep(**{"colors": "gris"})
        fl = flux(os.path.join(out, "p", "affiche.pdf"))
        report(st == Gimp.PDBStatusType.SUCCESS and re.search(rb"\n[\d.]+ g\n", fl) is not None and
               re.search(rb"\n[\d.]+ [\d.]+ [\d.]+ rg\n", fl) is None and b"DeviceRGB" not in fl,
               "4.5.8 Préparer : niveaux de gris (opérateurs g, aucun RVB)", "%s" % st)
        # CMJN (profil par défaut de Ghostscript), vectoriel et image
        st, out, nok = prep(**{"colors": "cmjn"})
        fl = flux(os.path.join(out, "p", "affiche.pdf"))
        st2, out2, _n = prep(**{"colors": "cmjn", "mode": "image", "dpi": 72})
        fl2 = flux(os.path.join(out2, "p", "affiche.pdf"))
        report(st == Gimp.PDBStatusType.SUCCESS and re.search(rb"\n[\d.]+ [\d.]+ [\d.]+ [\d.]+ k\n", fl)
               is not None and re.search(rb"\n[\d.]+ [\d.]+ [\d.]+ rg\n", fl) is None and
               b"/DeviceCMYK" in fl2 and b"/DeviceRGB" not in fl2,
               "4.5.8 Préparer : CMJN (opérateurs k ; image en DeviceCMYK)", "%s %s" % (st, st2))
        # profil ICC introuvable → refusé proprement
        bad = prep(**{"colors": "cmjn", "icc-profile": os.path.join(pdir, "absent.icc")})
        report(bad[0] != Gimp.PDBStatusType.SUCCESS,
               "4.5.8 Préparer : profil ICC introuvable refusé proprement", "%s" % bad[0])
        # PNG seul, 500 px de grand côté ; pas de PDF
        st, out, nok = prep(**{"output-pdf": False, "image-format": "png", "image-px": 500})
        png = os.path.join(out, "p", "affiche.png")
        wh = struct_.unpack(">II", open(png, "rb").read()[16:24]) if os.path.isfile(png) else None
        report(st == Gimp.PDBStatusType.SUCCESS and wh is not None and max(wh) == 500 and
               not os.path.exists(os.path.join(out, "p", "affiche.pdf")),
               "4.5.8 Préparer : PNG seul (500 px), aucun PDF", "%s %s" % (st, wh))
        # PDF regroupé (2 pages) + planche contact A4
        st, out, nok = prep(**{"group": True, "contact-sheet": True, "output-name": "lot"})
        grp = os.path.join(out, "lot.pdf")
        pc = os.path.join(out, "planche-contact.pdf")
        report(st == Gimp.PDBStatusType.SUCCESS and os.path.isfile(grp) and npages(grp) == 2 and
               not os.path.exists(os.path.join(out, "p")),
               "4.5.8 Préparer : PDF regroupé (2 pages, pas de PDF séparés)",
               "%s %s" % (st, npages(grp) if os.path.isfile(grp) else "absent"))
        report(os.path.isfile(pc) and taille(pc) == (210.0, 297.0) and npages(pc) == 1,
               "4.5.8 Préparer : planche contact A4", "%s" % ((taille(pc),) if os.path.isfile(pc) else "absente"))
        # préréglages : enregistré, relu (A5 gris), préréglage fourni « Affiches A3 imprimeur »
        jp = os.path.join(Gimp.directory(), "chopgimp-pdf-preparer.json")
        st, out, nok = prep(**{"size-mode": "format", "paper-format": "A5", "colors": "gris",
                               "save-preset": "Essai smoke"})
        js = json.load(open(jp, encoding="utf-8")) if os.path.isfile(jp) else {}
        st2, out2, _n = prep(**{"preset": "Essai smoke"})
        t5 = taille(os.path.join(out2, "p", "affiche.pdf"))
        fl = flux(os.path.join(out2, "p", "affiche.pdf"))
        report(js.get("Essai smoke", {}).get("paper-format") == "A5" and t5 == (148.0, 210.0) and
               re.search(rb"\n[\d.]+ g\n", fl) is not None,
               "4.5.8 Préparer : préréglage enregistré puis relu (A5, gris)", "%s %s" % (sorted(js), t5))
        st, out, nok = prep(**{"preset": "Affiches A3 imprimeur"})
        fl = flux(os.path.join(out, "p", "affiche.pdf"))
        report(os.path.basename(out) == "imprimeur" and taille(os.path.join(out, "p", "affiche.pdf")) ==
               (317.0, 440.0) and re.search(rb"\n[\d.]+ [\d.]+ [\d.]+ [\d.]+ k\n", fl) is not None,
               "4.5.8 Préparer : préréglage « Affiches A3 imprimeur » (A3 + 3 mm + traits, CMJN)", out)
        report(all(hashlib.sha256(open(p_, "rb").read()).hexdigest() == h for p_, h in h0.items()),
               "4.5.8 Préparer : originaux intacts")
    except Exception:
        report(False, "4.5.8 Préparer des PDF", traceback.format_exc().replace("\n", " | ")[:500])

    # 4.5.0 — calques et objets (lot 1)
    def nobj(l):
        x = vxml(l)
        return x.count("<path ")
    try:
        im, va, c = scene(300, 200, [square(10, 10, 40), square(100, 10, 40), square(200, 10, 40)])
        pb = Gimp.Path.new(im, "B")
        im.insert_path(pb, None, 0)
        st = pb.bezier_stroke_new_moveto(10, 120)
        for x, y in ((60, 120), (60, 170)):
            pb.bezier_stroke_lineto(st, x, y)
        pb.stroke_close(st)
        vb = Gimp.VectorLayer.new(im, pb)
        im.insert_layer(vb, None, 0)
        vb.refresh()
        # A5 : envoyer la sélection vers un autre calque
        im.set_selected_layers([va])
        c("select-at:30:30")
        n0a, n0b = nobj(va), nobj(vb)
        ok = c("send-to-layer:%d" % vb.get_tattoo())
        sel = im.get_selected_layers()
        report(ok and nobj(va) == n0a - 1 and nobj(vb) == n0b + 1 and len(sel) == 1 and sel[0] == vb
               and not va.is_rasterized() and not vb.is_rasterized(),
               "4.5.0 Envoyer vers le calque (objet déplacé, calque cible actif, rien de pixellisé)",
               "%d→%d, %d→%d" % (n0a, nobj(va), n0b, nobj(vb)))
        r = run("chopgimp-vobjects-command", image=im, command="select-none")
        nsel = run("chopgimp-vobjects-command", image=im, command="select-at:30:30").index(2)
        report(nsel == 1 and alpha_at(vb, 30, 30) > 0 and alpha_at(va, 30, 30) == 0,
               "4.5.0 Envoyer vers le calque : même place, sélectionné dans le calque cible",
               "%d %d %d" % (nsel, alpha_at(vb, 30, 30), alpha_at(va, 30, 30)))
        # une seule étape d'annulation : tout revient
        u = c("bench-undo")
        report(u and nobj(va) == n0a and nobj(vb) == n0b,
               "4.5.0 Envoyer vers le calque : une seule étape d'annulation",
               "%s %d %d" % (u, nobj(va), nobj(vb)))
        im.set_selected_layers([va])
        rr = c("bench-redo")
        report(rr and nobj(va) == n0a - 1 and nobj(vb) == n0b + 1, "4.5.0 Envoyer vers le calque : refaire", "%s %d %d" % (rr, nobj(va), nobj(vb)))
        # Nouveau calque avec la sélection
        im.set_selected_layers([va])
        c("select-at:120:30")
        nl0 = len(im.get_layers())
        ok = c("new-layer-from-selection")
        sel = im.get_selected_layers()
        report(ok and len(im.get_layers()) == nl0 + 1 and sel and sel[0] not in (va, vb)
               and nobj(sel[0]) == 1 and nobj(va) == 1 and alpha_at(sel[0], 120, 30) > 0,
               "4.5.0 Nouveau calque avec la sélection", "%d calques" % len(im.get_layers()))
        u = c("bench-undo")
        report(u and len(im.get_layers()) == nl0 and nobj(va) == 2,
               "4.5.0 Nouveau calque avec la sélection : une seule étape d'annulation",
               "%s %d %d" % (u, len(im.get_layers()), nobj(va)))
        im.set_selected_layers([va])
        c("bench-redo")
        # groupe transformé : l'objet envoyé garde sa place vue (transformations des groupes)
        im2, v2, c2 = scene(300, 200, [square(10, 10, 20), square(60, 10, 20)])
        c2("select-all"); c2("group"); c2("scale-objects:2")
        a_before = alpha_at(v2, 130, 40)
        pc = Gimp.Path.new(im2, "C")
        im2.insert_path(pc, None, 0)
        st = pc.bezier_stroke_new_moveto(200, 150)
        pc.bezier_stroke_lineto(st, 220, 150); pc.bezier_stroke_lineto(st, 220, 170); pc.stroke_close(st)
        v3 = Gimp.VectorLayer.new(im2, pc)
        im2.insert_layer(v3, None, 0); v3.refresh()
        im2.set_selected_layers([v2])
        c2("select-all")
        ok = c2("send-to-layer:%d" % v3.get_tattoo())
        report(ok and a_before > 0 and alpha_at(v3, 130, 40) > 0 and alpha_at(v2, 130, 40) == 0,
               "4.5.0 Envoyer un groupe agrandi : il reste à sa place", "%s %d" % (ok, a_before))
        # A6 : Ctrl+X d'objets (copie + suppression), Ctrl+V les recolle, rien de pixellisé
        im3, v4, c3 = scene(300, 200, [square(10, 10, 40), square(100, 10, 40)])
        c3("select-at:30:30")
        ok = c3("cut-objects")
        n_after = nobj(v4)
        okp = c3("paste-objects")
        report(ok and n_after == 1 and okp and nobj(v4) == 2 and alpha_at(v4, 30, 30) > 0
               and not v4.is_rasterized(),
               "4.5.0 Couper / coller des objets (pas de pixellisation)", "%d %d" % (n_after, nobj(v4)))
        # copie d'un objet d'un groupe agrandi : collé où on le voyait (4.2.0 : transformation perdue)
        im4, v5, c4 = scene(300, 200, [square(10, 10, 20), square(60, 10, 20)])
        c4("select-all"); c4("group"); c4("scale-objects:2")
        pe = Gimp.Path.new(im4, "E")
        im4.insert_path(pe, None, 0)
        st = pe.bezier_stroke_new_moveto(250, 150)
        pe.bezier_stroke_lineto(st, 280, 150); pe.bezier_stroke_lineto(st, 280, 180); pe.stroke_close(st)
        v7 = Gimp.VectorLayer.new(im4, pe)
        im4.insert_layer(v7, None, 0); v7.refresh()
        im4.set_selected_layers([v5])
        okc = c4("select-leaf-at:30:30")
        c4("copy-objects")
        im4.set_selected_layers([v7])
        okp = c4("paste-objects")
        report(okc and okp and alpha_at(v7, 50, 50) > 0 and alpha_at(v7, 15, 15) == 0,
               "4.5.0 Copier un objet d'un groupe agrandi : collé où on le voyait",
               "%s %s %d %d" % (okc, okp, alpha_at(v7, 50, 50), alpha_at(v7, 15, 15)))
        # A1 : objets dès la création (« adopt »), calque non pixellisé
        im5 = Gimp.Image.new(200, 200, Gimp.ImageBaseType.RGB)
        pd = Gimp.Path.new(im5, "D")
        im5.insert_path(pd, None, 0)
        st = pd.bezier_stroke_new_moveto(10, 10)
        pd.bezier_stroke_lineto(st, 60, 10); pd.bezier_stroke_lineto(st, 60, 60); pd.stroke_close(st)
        v6 = Gimp.VectorLayer.new(im5, pd)
        im5.insert_layer(v6, None, 0); v6.refresh()
        im5.set_selected_layers([v6])
        # un calque « ancien » (un seul objet jamais modifié) refuse les commandes d'objets
        before = vcmd(im5, "select-inverse")
        oka = vcmd(im5, "adopt")
        vcmd(im5, "select-none")
        after = vcmd(im5, "select-inverse")
        report(not before and oka and after and alpha_at(v6, 50, 20) > 0 and not v6.is_rasterized(),
               "4.5.0 Calque vectoriel en objets dès sa création", "%s %s %s" % (before, oka, after))
        for i in (im, im2, im3, im4, im5):
            i.delete()
    except Exception:
        report(False, "4.5.0 Calques et objets", traceback.format_exc().replace("\n", " | ")[:500])

    # 4.5.0 — effets par objet, aspect, styles graphiques (lot 2)
    def vq(image, query):
        r = run("chopgimp-vobjects-query", image=image, query=query)
        return r.index(1) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else None
    try:
        im, vl, c = scene(320, 200, [square(20, 20, 60), square(180, 20, 60)])
        out_a, out_b = alpha_at(vl, 50, 14), alpha_at(vl, 210, 14)
        c("select-at:50:50")
        # C1 : Zigzag sur l'objet sélectionné seulement (effet vivant, rien de pixellisé)
        ok = c("lpe-add:type=zigzag;size=8;ridges=12")
        x = vxml(vl)
        report(ok and x.count("<lpe>") == 1 and "type=zigzag" in x and not vl.is_rasterized()
               and alpha_at(vl, 210, 14) == out_b and vq(im, "lpe-count") == "1",
               "4.5.0 Zigzag sur l'objet sélectionné seul",
               "%s lpe=%d hors B %d→%d" % (ok, x.count("<lpe>"), out_b, alpha_at(vl, 210, 14)))
        u = c("bench-undo")
        report(u and "<lpe>" not in vxml(vl), "4.5.0 Effet vivant : une étape d'annulation", str(u))
        c("bench-redo")
        # C2 : afficher / masquer, modifier, ordre, supprimer (verbes du panneau Aspect)
        ok1 = c("lpe-add:type=twist;angle=30")
        ok2 = c("lpe-move:1:-1")
        g = vq(im, "lpe-get") or ""
        ok3 = c("lpe-enable:0:0")
        ok4 = c("lpe-edit:1:size=4")
        g2 = vq(im, "lpe-get") or ""
        ok5 = c("lpe-remove:0")
        report(ok1 and ok2 and ok3 and ok4 and ok5 and g.index("twist") < g.index("zigzag")
               and "enabled=0" in g2 and "size=4" in g2 and vq(im, "lpe-count") == "1",
               "4.5.0 Panneau Aspect : masquer, modifier, réordonner, supprimer un effet",
               g2.replace("\n", " ")[:120])
        # C3 : Décomposer l'aspect (le tracé devient celui de l'effet, une étape)
        def nseg(xml):   # segments des tracés (attributs d, sans d-effective)
            return sum(d.count(" C ") for d in re.findall(r' d="([^"]*)"', xml))
        a_zig = alpha_at(vl, 50, 14)
        n_before = nseg(vxml(vl))
        ok = c("expand-appearance")
        x = vxml(vl)
        report(ok and "<lpe>" not in x and "d-effective" not in x and nseg(x) > n_before
               and alpha_at(vl, 50, 14) == a_zig,
               "4.5.0 Décomposer l'aspect", "%s %d→%d" % (ok, n_before, nseg(x)))
        u = c("bench-undo")
        report(u and "<lpe>" in vxml(vl), "4.5.0 Décomposer l'aspect : une étape d'annulation", str(u))
        # E1 : ombre portée = pixels hors de l'objet, dans le XML, relue du XCF
        c("select-none"); c("select-at:210:50")
        before = alpha_at(vl, 250, 88)
        ok = c("rfx-add:type=shadow;dx=8;dy=8;blur=4;opacity=100")
        after = alpha_at(vl, 250, 88)
        report(ok and before == 0 and after > 0 and "<rfx>" in vxml(vl) and alpha_at(vl, 50, 88) == 0,
               "4.5.0 Ombre portée par objet (pixels hors de l'objet)", "%d→%d" % (before, after))
        okg = all(c("fx-add:type=" + t) for t in ("outer-glow", "inner-glow", "blur", "bevel"))
        report(okg and vq(im, "rfx-count") == "5", "4.5.0 Lueurs, flou, biseau par objet", vq(im, "rfx-count"))
        xcf = os.path.join(TMP, "lot2-rfx.xcf")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(xcf), None)
        im2 = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(xcf))
        v2 = [l for l in im2.get_layers() if isinstance(l, Gimp.VectorLayer)][0]
        report(vxml(v2).count("type=shadow") == 1 and alpha_at(v2, 250, 88) > 0,
               "4.5.0 Effets d'objet relus du XCF", str(alpha_at(v2, 250, 88)))
        im2.delete()
        # E2 : styles graphiques (enregistrer, appliquer en un clic, renommer, supprimer)
        ok = c("style-save:Essai lot 2")
        names = (vq(im, "styles") or "").split("\n")
        c("select-none"); c("select-at:50:50")
        oka = c("style-apply:Essai lot 2")
        report(ok and "Essai lot 2" in names and oka and vq(im, "rfx-count") == "5"
               and os.path.exists(os.path.join(Gimp.directory(), "chopgimp-graphic-styles.xml")),
               "4.5.0 Style graphique enregistré puis appliqué", ", ".join(names[:8]))
        report(c("style-rename:Essai lot 2|Essai 2") and c("style-delete:Essai 2")
               and "Essai 2" not in (vq(im, "styles") or ""), "4.5.0 Style graphique renommé, supprimé")
        # ancien parasite de calque « chopgimp-lpe » : lu, puis passé dans les objets
        im3, v3, c3 = scene(320, 200, [square(20, 20, 60), square(180, 20, 60)])
        v3.attach_parasite(Gimp.Parasite.new("chopgimp-lpe", 3, b"[0]\ntype=twist\nangle=45\n"))
        v3.refresh()
        c3("select-at:50:50")
        old_get = vq(im3, "lpe-get") or ""
        ok = c3("lpe-add:type=zigzag")
        x = vxml(v3)
        report("twist" in old_get and ok and x.count("type=twist") == 2 and x.count("type=zigzag") == 1
               and v3.get_parasite("chopgimp-lpe") is None,
               "4.5.0 Ancien effet de calque (chopgimp-lpe) passé dans les objets", old_get.replace("\n", " "))
        u = c3("bench-undo")
        report(u and v3.get_parasite("chopgimp-lpe") is not None and "type=twist" not in vxml(v3),
               "4.5.0 Ancien effet de calque : une étape d'annulation", str(u))
        # menus : un seul sous-menu « Effets » d'effets par objet, panneau Styles graphiques
        ui = open(os.path.join(Gimp.data_directory(), "menus", "image-menu.ui"), encoding="utf-8").read()
        report("app.layers-vobjects-fx-zigzag" in ui and "app.layers-vobjects-fx-shadow" in ui
               and "app.layers-vobjects-expand-appearance" in ui and "app.dialogs-graphic-styles" in ui
               and "app.chopgimp-fx-zigzag<" not in ui and "app.chopgimp-fx-width<" not in ui,
               "4.5.0 Menu Vecteur > Effets (par objet), Fenêtres > Styles graphiques")
        for i in (im, im3):
            i.delete()
    except Exception:
        report(False, "4.5.0 Effets par objet", traceback.format_exc().replace("\n", " | ")[:500])

    # 4.5.0 — sélection sur plusieurs calques, isolation, Sélectionner > Même (lot 3)
    def vq3(image, query):
        r = run("chopgimp-vobjects-query", image=image, query=query)
        return r.index(1) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else None
    def nsel3(image, cmd):
        r = run("chopgimp-vobjects-command", image=image, command=cmd)
        return r.index(2) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else -1
    try:
        im, va, c = scene(300, 260, [square(10, 10, 40), square(100, 10, 40)])
        pb = Gimp.Path.new(im, "B")
        im.insert_path(pb, None, 0)
        for (x, y) in ((10, 120), (100, 120)):
            st = pb.bezier_stroke_new_moveto(x, y)
            for px, py in ((x + 40, y), (x + 40, y + 40), (x, y + 40)):
                pb.bezier_stroke_lineto(st, px, py)
            pb.stroke_close(st)
        vb = Gimp.VectorLayer.new(im, pb)
        im.insert_layer(vb, None, 0)
        vb.set_enable_fill(True); vb.set_enable_stroke(True); vb.set_stroke_width(2)
        vb.refresh()
        im.set_selected_layers([vb]); c("split-new")
        # B1 : clic puis Maj+clic sur un objet d'un autre calque → deux calques sélectionnés
        im.set_selected_layers([va])
        ok1 = c("vsel-click:30:30")
        ok2 = c("vsel-click:30:140:1")
        report(ok1 and ok2 and len(im.get_selected_layers()) == 2 and vq3(im, "multi") == "2 2",
               "4.5.0 Sélection d'objets sur deux calques (Maj+clic)",
               "%d calques, %s" % (len(im.get_selected_layers()), vq3(im, "multi")))
        a0, b0 = alpha_at(va, 55, 35), alpha_at(vb, 55, 145)
        ok = c("multi-move:10:0")
        report(ok and a0 == 0 and b0 == 0 and alpha_at(va, 55, 35) > 0 and alpha_at(vb, 55, 145) > 0
               and not va.is_rasterized() and not vb.is_rasterized(),
               "4.5.0 Déplacer des objets de deux calques ensemble",
               "%d %d" % (alpha_at(va, 55, 35), alpha_at(vb, 55, 145)))
        u = c("bench-undo")
        report(u and alpha_at(va, 55, 35) == 0 and alpha_at(vb, 55, 145) == 0,
               "4.5.0 Déplacer sur deux calques : une seule étape d'annulation", str(u))
        c("bench-redo")
        ok = c("vsel-rect:0:0:300:260")
        report(ok and vq3(im, "multi") == "2 4", "4.5.0 Rectangle de sélection à travers les calques",
               vq3(im, "multi"))
        ok = c("deselect-all")
        report(ok and vq3(im, "multi") == "0 0" and len(im.get_selected_layers()) == 1,
               "4.5.0 Clic dans le vide : tout désélectionné, le calque reste", vq3(im, "multi"))
        # D2 : Même épaisseur de contour, à travers les calques
        im.set_selected_layers([vb]); c("vsel-click:120:140")
        okw = c("stroke-align:center:6")
        c("vsel-click:30:30"); c("vsel-click:30:140:1")
        oks = c("select-same-width")
        report(okw and oks and vq3(im, "multi") == "2 3",
               "4.5.0 Sélectionner > Même épaisseur de contour (tous les calques)", vq3(im, "multi"))
        # aligner à gauche sur deux calques, une étape
        c("vsel-click:30:30"); c("vsel-click:120:140:1")
        oka = c("align-left")
        report(oka and alpha_at(vb, 135, 145) == 0, "4.5.0 Aligner des objets de deux calques",
               "%s %d" % (oka, alpha_at(vb, 135, 145)))
        u = c("bench-undo")
        report(u and alpha_at(vb, 135, 145) > 0,
               "4.5.0 Aligner sur deux calques : une seule étape d'annulation", str(u))
        # grouper à travers les calques : dans le calque du dessus
        c("vsel-click:30:30"); c("vsel-click:120:140:1")
        na, nb = nobj(va), nobj(vb)
        okg = c("group")
        x = vxml(vb)
        report(okg and nobj(va) == na - 1 and "<group" in x and x.count("<path ") == nb + 1,
               "4.5.0 Grouper des objets de deux calques (dans celui du dessus)",
               "%d %d" % (nobj(va), x.count("<path ")))
        u = c("bench-undo")
        report(u and nobj(va) == na and nobj(vb) == nb,
               "4.5.0 Grouper sur deux calques : une seule étape d'annulation", "%d %d" % (nobj(va), nobj(vb)))
        # Ctrl+Alt+clic : l'objet du dessous, d'un calque à l'autre ; objet suivant au-dessus
        im2, v1, c2 = scene(200, 200, [square(10, 10, 60)])
        p2 = Gimp.Path.new(im2, "B2"); im2.insert_path(p2, None, 0)
        st = p2.bezier_stroke_new_moveto(20, 20)
        for px, py in ((60, 20), (60, 60), (20, 60)):
            p2.bezier_stroke_lineto(st, px, py)
        p2.stroke_close(st)
        v2 = Gimp.VectorLayer.new(im2, p2); im2.insert_layer(v2, None, 0); v2.refresh()
        im2.set_selected_layers([v2]); c2("adopt")
        c2("vsel-click:40:40")
        p1 = vq3(im2, "primary")
        u1 = c2("select-under:40:40"); pu = vq3(im2, "primary")
        u2 = c2("select-under:40:40"); pw = vq3(im2, "primary")
        report(u1 and u2 and p1 == v2.get_name() and pu == v1.get_name() and pw == p1,
               "4.5.0 Ctrl+Alt+clic : objet du dessous à travers les calques", "%s %s %s" % (p1, pu, pw))
        im2.set_selected_layers([v1]); c2("vsel-click:15:15")
        okn = c2("select-next-above")
        report(okn and vq3(im2, "primary") == v2.get_name(),
               "4.5.0 Objet suivant au-dessus à travers les calques", vq3(im2, "primary"))
        # D1 : mode isolation (double-clic), Échap
        oki = c2("isolate-at:15:15")
        lab = vq3(im2, "isolation") or ""
        oke = c2("isolation-exit")
        report(oki and lab.startswith("Isolation") and oke and vq3(im2, "isolation") == "",
               "4.5.0 Mode isolation : entrer, sortir", lab)
        # D2 : même aspect / opacité / mode ; un effet distingue l'aspect
        im3, v3, c3 = scene(300, 100, [square(10, 10, 30), square(60, 10, 30), square(110, 10, 30)])
        c3("vsel-click:20:20")
        oka = c3("select-same-appearance")
        no = nsel3(im3, "select-same-opacity")
        nm = nsel3(im3, "select-same-mode")
        c3("vsel-click:20:20"); c3("lpe-add:type=zigzag"); c3("vsel-click:20:20")
        nl = nsel3(im3, "select-same-appearance")
        report(oka and no == 3 and nm == 3 and nl == 1,
               "4.5.0 Sélectionner > Même aspect, opacité, mode de fusion", "%d %d %d" % (no, nm, nl))
        # F2 : Vue tracés dans le menu Affichage ; Même … dans Vecteur > Sélectionner
        ui = open(os.path.join(Gimp.data_directory(), "menus", "image-menu.ui"), encoding="utf-8").read()
        report("app.view-outline" in ui and "app.layers-vobjects-select-same-appearance" in ui,
               "4.5.0 Menus : Affichage > Vue tracés, Sélectionner > Même aspect")
        for i in (im, im2, im3):
            i.delete()
    except Exception:
        report(False, "4.5.0 Sélection sur plusieurs calques", traceback.format_exc().replace("\n", " | ")[:500])

    # 4.5.0 — style sur plusieurs calques, modes de dessin, modification globale, glisser entre documents (lot 4)
    def vq4(image, query):
        r = run("chopgimp-vobjects-query", image=image, query=query)
        return r.index(1) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS else None
    def names4(l):
        return re.findall(r'<(path|group) id="\d+" name="([^"]*)"', vxml(l))
    try:
        # 1. un changement de style touche les objets sélectionnés de TOUS les calques
        im, va, c = scene(300, 260, [square(10, 10, 40), square(100, 10, 40)])
        pb = Gimp.Path.new(im, "B")
        im.insert_path(pb, None, 0)
        for (x, y) in ((10, 120), (100, 120)):
            st = pb.bezier_stroke_new_moveto(x, y)
            for px, py in ((x + 40, y), (x + 40, y + 40), (x, y + 40)):
                pb.bezier_stroke_lineto(st, px, py)
            pb.stroke_close(st)
        vb = Gimp.VectorLayer.new(im, pb)
        im.insert_layer(vb, None, 0)
        vb.set_enable_fill(True); vb.set_enable_stroke(True); vb.set_stroke_width(2)
        vb.refresh()
        im.set_selected_layers([vb]); c("split-new")
        im.set_selected_layers([va])
        c("vsel-click:30:30"); c("vsel-click:30:140:1")
        multi0 = vq4(im, "multi")
        okf = c("fill-color:ff0000")
        ra, rb, rc = rgba_at(va, 30, 30), rgba_at(vb, 30, 140), rgba_at(vb, 120, 140)
        report(multi0 == "2 2" and okf and ra[:3] == (255, 0, 0) and rb[:3] == (255, 0, 0)
               and rc[:3] != (255, 0, 0),
               "4.5.0 Couleur de fond sur deux calques (objets sélectionnés seulement)",
               "%s %s %s %s" % (multi0, ra, rb, rc))
        u = c("bench-undo")
        report(u and rgba_at(va, 30, 30)[:3] != (255, 0, 0) and rgba_at(vb, 30, 140)[:3] != (255, 0, 0),
               "4.5.0 Couleur sur deux calques : une seule étape d'annulation", str(u))
        c("vsel-click:30:30"); c("vsel-click:30:140:1")
        okz = c("lpe-add:type=zigzag;size=6;ridges=10")
        xa, xb = vxml(va), vxml(vb)
        report(okz and xa.count("<lpe>") == 1 and xb.count("<lpe>") == 1,
               "4.5.0 Effet vivant ajouté sur deux calques", "%d %d" % (xa.count("<lpe>"), xb.count("<lpe>")))
        u = c("bench-undo")
        report(u and "<lpe>" not in vxml(va) and "<lpe>" not in vxml(vb),
               "4.5.0 Effet sur deux calques : une seule étape d'annulation", str(u))
        c("vsel-click:120:30")
        c("lpe-add:type=twist;angle=20")
        oks = c("style-save:Essai lot 4")
        c("vsel-click:30:30"); c("vsel-click:30:140:1")
        oka = c("style-apply:Essai lot 4")
        report(oks and oka and "type=twist" in vxml(vb) and vxml(va).count("type=twist") == 2,
               "4.5.0 Style graphique appliqué sur deux calques",
               "%d %d" % (vxml(va).count("type=twist"), vxml(vb).count("type=twist")))
        c("style-delete:Essai lot 4")
        oksw = c("swap-fill-stroke")
        u = c("bench-undo")
        report(oksw and u, "4.5.0 Permuter fond et contour sur deux calques (une étape)")
        im.delete()

        # 2. D3 : dessiner derrière / à l'intérieur
        im, vl, c = scene(300, 200, [square(10, 10, 40), square(100, 10, 40)])
        c("select-at:120:30")
        okm = c("draw-mode:1")
        okr = c("add-rect:110:20:20:20")
        nm = [n for _, n in names4(vl)]
        report(okm and okr and nm[1:] == ["Formes 1", "Rectangle", "Formes 2"],
               "4.5.0 Dessiner derrière : juste derrière l'objet sélectionné", " ".join(nm))
        c("select-none")
        c("add-rect:200:100:20:20")
        nm = [n for _, n in names4(vl)]
        report(nm[1] == "Rectangle" and len(nm) == 5,
               "4.5.0 Dessiner derrière sans sélection : tout en bas du calque", " ".join(nm))
        u = c("bench-undo")
        c("select-at:30:30")
        c("draw-mode:2")
        n0 = vxml(vl).count("<path ")
        oki = c("add-rect:40:40:30:30")
        x = vxml(vl)
        report(oki and 'clip="1"' in x and alpha_at(vl, 65, 65) == 0 and alpha_at(vl, 45, 45) > 0
               and x.count("<path ") == n0 + 2,
               "4.5.0 Dessiner à l'intérieur : groupe d'écrêtage, rien hors de l'objet",
               "%d %d" % (alpha_at(vl, 65, 65), alpha_at(vl, 45, 45)))
        oki2 = c("add-rect:15:15:5:5")
        x2 = vxml(vl)
        report(oki2 and x2.count('clip="1"') == 1 and x2.count("<path ") == n0 + 3,
               "4.5.0 Dessiner à l'intérieur : l'objet suivant va dans le même groupe")
        c("bench-undo")
        u = c("bench-undo")
        report(u and 'clip="1"' not in vxml(vl) and vxml(vl).count("<path ") == n0,
               "4.5.0 Dessiner à l'intérieur : une étape d'annulation par objet", str(u))
        c("draw-mode:0")
        okc = c("draw-mode-cycle")
        c("select-none"); c("add-rect:200:150:10:10")
        nm = [n for _, n in names4(vl)]
        c("draw-mode:0")
        report(okc and nm[1] == "Rectangle", "4.5.0 Maj+D : mode de dessin suivant (normal → derrière)",
               " ".join(nm))
        im.delete()

        # 3. D4 : modification globale (même forme, même taille, même aspect ; calque / document)
        im, va, c = scene(400, 300, [square(10, 10, 30), square(60, 10, 30), square(110, 10, 30),
                                     square(10, 80, 60), ([(200, 10), (260, 10), (230, 60)], True)])
        c("select-at:20:20")
        n_shape = vcmd(im, "global-edit:1:0:0.5") and run("chopgimp-vobjects-command", image=im,
                                                          command="global-edit:1:0:0.5").index(2)
        n_size = run("chopgimp-vobjects-command", image=im, command="global-edit:3:0:0.5").index(2)
        report(n_shape == 4 and n_size == 3,
               "4.5.0 Modification globale : même forme (4), même forme et taille (3)",
               "%s %s" % (n_shape, n_size))
        okf = c("fill-color:00ff00")
        report(okf and rgba_at(va, 125, 25)[:3] == (0, 255, 0) and rgba_at(va, 40, 110)[:3] != (0, 255, 0),
               "4.5.0 Modification globale : la couleur change sur les objets identiques",
               "%s %s" % (rgba_at(va, 125, 25), rgba_at(va, 40, 110)))
        c("select-at:40:110")
        n_look = run("chopgimp-vobjects-command", image=im, command="global-edit:4:0:0.5").index(2)
        report(n_look == 2, "4.5.0 Modification globale : même aspect", str(n_look))
        pc = Gimp.Path.new(im, "C"); im.insert_path(pc, None, 0)
        st = pc.bezier_stroke_new_moveto(300, 200)
        for px, py in ((330, 200), (330, 230), (300, 230)):
            pc.bezier_stroke_lineto(st, px, py)
        pc.stroke_close(st)
        vc = Gimp.VectorLayer.new(im, pc); im.insert_layer(vc, None, 0); vc.refresh()
        im.set_selected_layers([vc]); c("adopt")
        im.set_selected_layers([va]); c("select-at:20:20")
        okd = c("global-edit:3:1:0.5")
        report(okd and vq4(im, "multi") == "2 4",
               "4.5.0 Modification globale dans tout le document (deux calques)", vq4(im, "multi"))
        im.delete()

        # 4. G1 : objets glissés d'un document à l'autre ; SVG collé dans le calque actif
        im, va, c = scene(300, 200, [square(10, 10, 40), square(100, 10, 40)])
        im2 = Gimp.Image.new(300, 200, Gimp.ImageBaseType.RGB)
        bg = Gimp.Layer.new(im2, "Fond", 300, 200, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im2.insert_layer(bg, None, 0)
        im2.set_selected_layers([bg])
        c("select-at:30:30")
        n2 = len(im2.get_layers())
        okg = c("drag-copy-to:%d:200:150" % im2.get_id())
        sel2 = im2.get_selected_layers()
        v2 = sel2[0] if len(sel2) == 1 and isinstance(sel2[0], Gimp.VectorLayer) else None
        report(okg and v2 is not None and len(im2.get_layers()) == n2 + 1 and nobj(v2) == 1
               and alpha_at(v2, 200, 150) > 0 and nobj(va) == 2,
               "4.5.0 Objet glissé sur le canevas d'un autre document (nouveau calque vectoriel, copie)",
               "%s %d" % (okg, len(im2.get_layers())))
        okg2 = c("drag-copy-to:%d" % im2.get_id())
        report(okg2 and len(im2.get_layers()) == n2 + 1 and nobj(v2) == 2 and alpha_at(v2, 30, 30) > 0,
               "4.5.0 Objet glissé vers le calque vectoriel actif d'un autre document, même place")
        u = vcmd(im2, "bench-undo")
        report(u and nobj(v2) == 1, "4.5.0 Glisser entre documents : une étape d'annulation", str(u))
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40">'
               '<rect x="2" y="2" width="30" height="20" fill="#cc2020"/></svg>')
        im2.set_selected_layers([v2])
        nl = len(im2.get_layers())
        r = run("chopgimp-vobjects-command", image=im2, command="paste-svg:" + svg)
        report(r is not None and bool(r.index(1)) and len(im2.get_layers()) == nl and nobj(v2) == 2,
               "4.5.0 SVG (Illustrator / Inkscape) collé dans le calque vectoriel actif",
               "%d calques, %d objets" % (len(im2.get_layers()), nobj(v2)))
        ui = open(os.path.join(Gimp.data_directory(), "menus", "image-menu.ui"), encoding="utf-8").read()
        rc = open(os.path.join(Gimp.sysconf_directory(), "shortcutsrc"), encoding="utf-8").read()
        report("app.layers-vobjects-draw-inside" in ui and "app.layers-vobjects-global-edit" in ui
               and '"layers-vobjects-draw-mode-cycle" "<Shift>d"' in rc,
               "4.5.0 Menus Vecteur > Mode de dessin, Sélectionner > Modification globale ; Maj+D")
        for i in (im, im2):
            i.delete()
    except Exception:
        report(False, "4.5.0 Lot 4", traceback.format_exc().replace("\n", " | ")[:500])

    # 4.5.0 : brosses libres (GPS, CC-BY-SA 3.0 ; David Revoy, CC-BY 3.0)
    try:
        bdir = os.path.join(Gimp.data_directory(), "brushes")
        cats = sorted(d for d in os.listdir(bdir) if d.startswith("ChopGimp-"))
        nb = sum(len(os.listdir(os.path.join(bdir, d))) for d in cats)
        found = [n for n in ("O_Oils 1", "A - 15 Speed Blocking Knife", "P_Graphite Pencil",
                             "A-4 Fairy Dust", "L_Foliage 1") if Gimp.Brush.get_by_name(n)]
        presets = [f for f in os.listdir(os.path.join(Gimp.data_directory(), "tool-presets", "PhotoGIMP"))
                   if f.startswith("Libre-")]
        credits = os.path.exists("/app/share/licenses/chopgimp-brushes/CREDITS.txt")
        report(len(cats) == 8 and nb == 57 and len(found) == 5 and len(presets) == 11 and credits,
               "4.5.0 Brosses libres (8 catégories, 57 brosses, 11 préréglages, crédits)",
               "%d cat., %d brosses, %d trouvées, %d préréglages" % (len(cats), nb, len(found), len(presets)))
    except Exception:
        report(False, "4.5.0 Brosses libres", traceback.format_exc().replace("\n", " | ")[:300])

    try:
        img = Gimp.Image.new(120, 120, Gimp.ImageBaseType.RGB)
        bg = Gimp.Layer.new(img, "bg", 120, 120, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
        img.insert_layer(bg, None, 0)
        made = vcmd(img, "new-empty-layer")
        vl = img.get_selected_layers()[0]
        empty = vl.is_vector_layer() and "<path " not in vxml(vl)
        vcmd(img, 'paste-svg:<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20">'
                  '<rect width="20" height="20" fill="red"/></svg>')
        inside = len(img.get_layers()) == 2 and vxml(vl).count("<path ") == 1
        report(made and empty and inside, "4.5.0 Nouveau calque vectoriel vide (puis objet ajouté dedans)",
               "créé=%s vide=%s ajout=%s" % (made, empty, inside))
        img.delete()
    except Exception:
        report(False, "4.5.0 Nouveau calque vectoriel vide", traceback.format_exc().replace("\n", " | ")[:300])

    try:
        ui = open(os.path.join(Gimp.data_directory(), "menus", "image-menu.ui"), encoding="utf-8").read()
        lui = open(os.path.join(Gimp.data_directory(), "menus", "layers-menu.ui"), encoding="utf-8").read()
        sc = open(os.path.join(Gimp.sysconf_directory(), "shortcutsrc"), encoding="utf-8").read()
        m = re.search(r'\(action "view-snap-enabled"[^)]*\)', sc)
        icon = os.path.exists("/app/share/gimp/3.0/icons/Default/scalable/apps/chopgimp-magnet-symbolic.svg") or \
            any(os.path.exists(os.path.join(Gimp.data_directory(), "icons", t, "scalable", "apps",
                                            "chopgimp-magnet-symbolic.svg"))
                for t in os.listdir(os.path.join(Gimp.data_directory(), "icons")))
        report("app.view-snap-enabled" in ui and bool(m and "semicolon" in m.group(0)) and icon,
               "4.5.0 Magnétisme : interrupteur général (menu, Ctrl+Maj+;, icône aimant)",
               "menu=%s raccourci=%s icône=%s" % ("app.view-snap-enabled" in ui, bool(m), icon))
        report("app.layers-new-vector-layer" in ui and "app.layers-new-vector-layer" in lui,
               "4.5.0 Menus : Calque > Nouveau calque vectoriel (et clic droit du panneau)")
    except Exception:
        report(False, "4.5.0 Magnétisme / menus", traceback.format_exc().replace("\n", " | ")[:300])

    # 4.5.6 Texture de papier : grain sans quadrillage (jointures du motif,
    # cumul des touches), lissé quand il est agrandi
    try:
        def paper_profile(pat, vertical, strength=0.7, scale=1.0, period=1, passes=1):
            W6, H6 = (320, 512) if vertical else (512, 320)
            im6 = Gimp.Image.new(W6, H6, Gimp.ImageBaseType.RGB)
            l6 = Gimp.Layer.new(im6, "fond", W6, H6, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
            im6.insert_layer(l6, None, 0)
            Gimp.context_push()
            try:
                Gimp.context_set_defaults()
                Gimp.context_set_background(color(1, 1, 1)); l6.fill(Gimp.FillType.BACKGROUND)
                Gimp.context_set_foreground(color(0, 0, 0))
                Gimp.context_set_brush(Gimp.Brush.get_by_name("2. Hardness 100"))
                Gimp.context_set_brush_size(200.0)
                Gimp.context_set_pattern(Gimp.Pattern.get_by_name(pat))
                run("gimp-context-set-paper-texture", enabled=True, strength=strength, scale=scale)
                pts = [160.0, 20.0, 160.0, 492.0] if vertical else [20.0, 160.0, 492.0, 160.0]
                for k6 in range(1, passes):     # back and forth in the same stroke
                    pts += pts[0:2] if k6 % 2 else pts[2:4]
                Gimp.paintbrush(l6, 0.0, pts, Gimp.PaintApplicationMode.CONSTANT, 0.0)
            finally:
                Gimp.context_pop()
            d6 = bytes(l6.get_buffer().get(Gegl.Rectangle.new(0, 0, W6, H6), 1.0, "Y' u8", Gegl.AbyssPolicy.NONE))
            im6.delete()
            g6 = lambda a, b: d6[(b * W6 + a) if not vertical else (a * W6 + b)]
            # along the stroke: a = position (40..472), b = across (110..210)
            vals = [g6(a, b) for a in range(40, 472, 3) for b in range(110, 210, 3)]
            mean = sum(vals) / len(vals)
            sd = (sum((v - mean) ** 2 for v in vals) / len(vals)) ** 0.5
            # joins of the tile (canvas x = k × period): step there vs everywhere
            per = max(1, round(period * scale))
            dif = {a: sum(abs(g6(a, b) - g6(a - 1, b)) for b in range(110, 210)) for a in range(41, 472)}
            # mean step for each phase of the tile: a join (at the wrap or
            # inside the tile) repeats at the same phase
            ph = [[dif[a] for a in dif if a % per == f] for f in range(per)]
            seam = max(sum(v) / len(v) for v in ph if v) / (sum(dif.values()) / len(dif) + 1e-6)
            # staircase of a nearest-neighbour enlargement: equal neighbours
            same = sum(1 for a in range(41, 472) for b in range(110, 210, 7) if g6(a, b) == g6(a - 1, b))
            same /= 431.0 * len(range(110, 210, 7))
            return seam, mean, sd, same
        for pat in ["Pine", "Paper", "Crinkled Paper", "Burlap", "Leather", "Amethyst"]:
            if not Gimp.Pattern.get_by_name(pat):
                report(False, "4.5.6 Texture de papier « %s »" % pat, "motif absent"); continue
            p6 = Gimp.Pattern.get_by_name("Paper" if pat == "Pine" else pat)
            w6, h6 = p6.get_info()[1:3] if len(p6.get_info()) > 3 else p6.get_info()[0:2]
            r6 = [paper_profile(pat, v, period=(h6 if v else w6)) for v in (False, True)]
            seam6 = max(r[0] for r in r6)
            report(seam6 < 2.5 and all(40 < r[1] < 215 and r[2] > 10 for r in r6),
                   "4.5.6 Texture de papier « %s » : grain sans lignes ni quadrillage" % pat,
                   "jointure/moyenne=%.2f moy=%s écart=%s" % (seam6, ["%.0f" % r[1] for r in r6], ["%.1f" % r[2] for r in r6]))
        r6, r6b = paper_profile("Paper", False, 0.6, period=100), paper_profile("Paper", False, 0.6, period=100, passes=4)
        report(abs(r6[1] - r6b[1]) < 15 and r6b[2] > 20,
               "4.5.6 Texture de papier : le grain tient quand les touches se superposent (aller-retour)",
               "moyenne 1 passage=%.0f, 4 passages=%.0f, écart=%.1f" % (r6[1], r6b[1], r6b[2]))
        r6 = paper_profile("Burlap", False, 0.7, 3.0, 96)
        report(r6[3] < 0.35 and r6[2] > 10, "4.5.6 Texture de papier agrandie (×3) : lissée, sans marches",
               "voisins égaux=%.0f %% écart=%.1f" % (100 * r6[3], r6[2]))
    except Exception:
        report(False, "4.5.6 Texture de papier", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.5.6 Barre d'options du Pinceau : vignette du motif entre « Texture de
    # papier » et « Grain », puis « Échelle » ; Grain par défaut 40 %
    try:
        repo6 = os.environ.get("SMOKE_REPO", os.path.expanduser("~/DOCKER/photogimp-pro"))
        src6 = os.path.join(repo6, "build", "gimp-src", "app")
        bar6 = open(os.path.join(src6, "display", "gimpoptionsbar.c"), encoding="utf-8").read()
        opt6 = open(os.path.join(src6, "paint", "gimppaintoptions.c"), encoding="utf-8").read()
        pat6 = bar6[bar6.index('if (! strcmp (prop, "pattern"))'):][:600]
        report('"paper-texture", "pattern", "paper-strength",\n                                     "paper-scale"' in bar6 and
               "gimp_prop_pattern_box_new" in pat6 and
               re.search(r'"paper-strength",[^;]*0\.0, 1\.0, 0\.4,', opt6) is not None,
               "4.5.6 Barre du Pinceau : Texture de papier, vignette du motif, Grain (40 %), Échelle")
    except Exception:
        report(False, "4.5.6 Barre du Pinceau (motif, échelle)", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.5.9 : exports JPG répétés d'un XCF multi-calques sans image orpheline ;
    # la copie de travail d'un export dont le greffon meurt est supprimée
    try:
        im = Gimp.Image.new(640, 480, Gimp.ImageBaseType.RGB)
        for i in range(12):
            l = Gimp.Layer.new(im, "c%d" % i, 640, 480, Gimp.ImageType.RGBA_IMAGE,
                               100, Gimp.LayerMode.NORMAL)
            im.insert_layer(l, None, 0)
            if i == 0:
                l.fill(Gimp.FillType.WHITE)
        xcf = os.path.join(TMP, "orphelin-multi.xcf")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(xcf), None)
        im.delete()
        im = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(xcf))

        def ids():
            return sorted(i.get_id() for i in Gimp.get_images())

        avant = ids()
        jpgs = []
        for n in range(3):
            jpg = os.path.join(TMP, "orphelin-%d.jpg" % n)
            Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(jpg), None)
            jpgs.append(os.path.isfile(jpg) and os.path.getsize(jpg) > 0)
        apres = ids()
        report(all(jpgs) and apres == avant,
               "4.5.9 Trois exports JPG d'un XCF de 12 calques : aucune image orpheline",
               "%s %d -> %d images" % (jpgs, len(avant), len(apres)))

        if pdb.lookup_procedure("chopgimp-test-export-crash"):
            try:
                Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im,
                               Gio.File.new_for_path(os.path.join(TMP, "x.cgcrash")), None)
            except Exception:
                pass
            for _ in range(20):
                if ids() == avant:
                    break
                time.sleep(0.25)
            apres = ids()
            report(apres == avant and len(im.get_layers()) == 12,
                   "4.5.9 Greffon d'export mort : sa copie de travail est supprimée",
                   "%d -> %d images" % (len(avant), len(apres)))
        else:
            report(False, "4.5.9 Greffon de test chopgimp-test-export-crash absent")
        im.delete()
    except Exception:
        report(False, "4.5.9 Exports sans image orpheline", traceback.format_exc().replace("\n", " | ")[:400])

    # 4.5.10 (portage de la 4.6.3) — « Fusionner les calques sélectionnés » (Ctrl+E sur plusieurs
    # calques), Ctrl+G qui range les calques, « Supprimer les calques
    # masqués », fusion de calques animés image par image
    try:
        def acmd15(im, c, item=None):
            r = run("chopgimp-animation-command", image=im, item=item, command=c)
            return r.index(2) if r is not None and r.index(0) == Gimp.PDBStatusType.SUCCESS and \
                r.index(1) else None

        def px15(layer, x, y):
            ox, oy = layer.get_offsets()[1:]
            if x < ox or y < oy or x >= ox + layer.get_width() or y >= oy + layer.get_height():
                return (0, 0, 0, 0)
            return tuple(bytes(layer.get_buffer().get(Gegl.Rectangle.new(x - ox, y - oy, 1, 1), 1.0,
                                                      "R'G'B'A u8", Gegl.AbyssPolicy.NONE))[:4])

        def lay15(im, name, parent=None, rect=None, rgb=None, opacity=100):
            l = Gimp.Layer.new(im, name, im.get_width(), im.get_height(), Gimp.ImageType.RGBA_IMAGE,
                               opacity, Gimp.LayerMode.NORMAL)
            im.insert_layer(l, parent, 0)
            l.fill(Gimp.FillType.TRANSPARENT)
            if rect:
                Gimp.context_set_foreground(color(*rgb))
                im.select_rectangle(Gimp.ChannelOps.REPLACE, *rect)
                l.edit_fill(Gimp.FillType.FOREGROUND)
                Gimp.Selection.none(im)
            return l

        def track15(im, name, cells, durations):
            g = Gimp.GroupLayer.new(im, name)
            im.insert_layer(g, None, 0)
            for n, rect, rgb in cells:                  # du bas vers le haut
                lay15(im, n, g, rect, rgb)
            acmd15(im, "from-layers:" + durations, g)
            return g

        def start15(it):
            p = it.get_parasite("chopgimp-anim-start")
            return int(bytes(b & 0xFF for b in p.get_data()).decode().rstrip("\0")) if p else None

        def byid15(r):
            return Gimp.Item.get_by_id(int(r)) if r and r.isdigit() and r != "0" else None

        repo15 = os.environ.get("SMOKE_REPO", os.path.expanduser("~/DOCKER/photogimp-pro"))
        lc15 = open(os.path.join(repo15, "build", "gimp-src", "app", "actions", "layers-commands.c"),
                    encoding="utf-8").read()
        Gimp.context_push()

        # 1. deux calques visibles fusionnés à la place du plus haut, opacité
        #    gardée, le calque masqué de la sélection reste intact, une annulation
        im = Gimp.Image.new(100, 80, Gimp.ImageBaseType.RGB)
        lay15(im, "Fond", rect=(0, 0, 100, 80), rgb=(1, 1, 1))
        a = lay15(im, "A", rect=(10, 10, 20, 20), rgb=(1, 0, 0))
        c = lay15(im, "C", rect=(40, 10, 20, 20), rgb=(0, 1, 0))
        c.set_visible(False)
        b = lay15(im, "B", rect=(60, 40, 20, 20), rgb=(0, 0, 1), opacity=50)
        im.set_selected_layers([a, c, b])
        r1 = acmd15(im, "merge-selected")
        m1 = byid15(r1)
        n1 = [l.get_name() for l in im.get_layers()]
        p1 = (px15(m1, 20, 20), px15(m1, 70, 50)) if m1 else None
        ok1 = (m1 is not None and n1 == ["B", "C", "Fond"] and Gimp.Item.id_is_valid(c.get_id()) and
               not c.get_visible() and px15(c, 50, 20) == (0, 255, 0, 255) and
               p1[0] == (255, 0, 0, 255) and p1[1][:3] == (0, 0, 255) and 120 <= p1[1][3] <= 135)
        u1 = acmd15(im, "undo")
        n1u = [l.get_name() for l in im.get_layers()]
        # mouvement sans calque image par image : refusé, rien ne bouge
        acmd15(im, "tween:0:0:0:0:1:1:0", a)
        acmd15(im, "tween:9:30:0:0:1:1:0", a)
        im.set_selected_layers([a, b])
        r1b = acmd15(im, "merge-selected") or ""
        n1b = [l.get_name() for l in im.get_layers()]
        im.delete()
        report(ok1 and u1 == "1" and n1u == ["B", "C", "A", "Fond"] and
               r1b.startswith("0:") and n1b == n1u and
               "layers_merge_selected_cmd_callback (action, value, data)" in lc15 and
               "CHOPGIMP_NO_MERGE_SELECTED" in lc15,
               "4.5.10 Fusionner les calques sélectionnés : 2 calques en un, le masqué gardé, Ctrl+E, une annulation",
               "res=%s noms=%s px=%s annulé=%s mouvement=%r" % (r1, n1, p1, n1u, r1b[:60]))

        # 2. Ctrl+G : un groupe à la place du plus haut, les calques rangés
        #    dans leur ordre ; une cellule range son calque animé entier
        im = Gimp.Image.new(60, 40, Gimp.ImageBaseType.RGB)
        lay15(im, "Fond")
        x = lay15(im, "X")
        lay15(im, "Y")
        z = lay15(im, "Z")
        im.set_selected_layers([x, z])
        g2 = byid15(acmd15(im, "group-selected"))
        n2 = [l.get_name() for l in im.get_layers()]
        k2 = [l.get_name() for l in g2.get_children()] if g2 else None
        ok2 = g2 is not None and im.get_layers()[0].get_id() == g2.get_id() and \
            n2[1:] == ["Y", "Fond"] and k2 == ["Z", "X"]
        u2 = acmd15(im, "undo")
        n2u = [l.get_name() for l in im.get_layers()]
        t2 = track15(im, "Anim", [("i1", None, None), ("i2", None, None)], "1,1")
        im.set_selected_layers([t2.get_children()[0]])
        g2b = byid15(acmd15(im, "group-selected"))
        ok2b = (g2b is not None and [l.get_id() for l in g2b.get_children()] == [t2.get_id()] and
                t2.get_parasite("chopgimp-anim") is not None and len(t2.get_children()) == 2)
        im.delete()
        report(ok2 and u2 == "1" and n2u == ["Z", "Y", "X", "Fond"] and ok2b and
               "CHOPGIMP_NO_GROUP_SELECTED" in lc15,
               "4.5.10 Ctrl+G : les calques sélectionnés rangés dans un groupe (cellule : son calque animé)",
               "noms=%s enfants=%s annulé=%s cellule=%s" % (n2, k2, n2u, ok2b))

        # 3. supprimer les calques masqués : récursif, une annulation ; les
        #    cellules, un calque animé masqué et un calque en mouvement restent
        im = Gimp.Image.new(60, 40, Gimp.ImageBaseType.RGB)
        lay15(im, "Fond")
        h1 = lay15(im, "H1")
        h1.set_visible(False)
        g3 = Gimp.GroupLayer.new(im, "G")
        im.insert_layer(g3, None, 0)
        h2 = lay15(im, "H2", g3)
        h2.set_visible(False)
        lay15(im, "V", g3)
        t3 = track15(im, "Anim", [("c1", None, None), ("c2", None, None)], "1,1")
        t3b = track15(im, "Anim masqué", [("d1", None, None)], "1")
        t3b.set_visible(False)
        p3 = lay15(im, "Pièce")
        acmd15(im, "tween:0:0:0:0:1:1:0", p3)
        p3.set_visible(False)
        acmd15(im, "frame:0")
        hidden_cell = [k for k in t3.get_children() if not k.get_visible()]
        d3 = acmd15(im, "delete-hidden")
        ok3 = (d3 == "2" and not Gimp.Item.id_is_valid(h1.get_id()) and
               not Gimp.Item.id_is_valid(h2.get_id()) and len(t3.get_children()) == 2 and
               len(hidden_cell) == 1 and Gimp.Item.id_is_valid(t3b.get_id()) and
               Gimp.Item.id_is_valid(p3.get_id()) and len(g3.get_children()) == 1)
        u3 = acmd15(im, "undo")
        ok3u = u3 == "1" and Gimp.Item.id_is_valid(h1.get_id()) and len(g3.get_children()) == 2
        im.delete()
        report(ok3 and ok3u,
               "4.5.10 Supprimer les calques masqués : récursif, épargne cellules, calque animé, mouvement",
               "supprimés=%s cellule masquée=%d annulé=%s" % (d3, len(hidden_cell), ok3u))

        # 4. deux calques animés fusionnés image par image : une cellule à
        #    chaque début de clé (0, 2, 3), composite des deux à cette image
        im = Gimp.Image.new(60, 40, Gimp.ImageBaseType.RGB)
        lay15(im, "Fond", rect=(0, 0, 60, 40), rgb=(1, 1, 1))
        ta = track15(im, "Balle", [("r", (0, 0, 10, 10), (1, 0, 0)),
                                   ("v", (0, 0, 10, 10), (0, 1, 0))], "2,2")
        tb = track15(im, "Cube", [("b", (30, 0, 10, 10), (0, 0, 1)),
                                  ("j", (30, 0, 10, 10), (1, 1, 0))], "3,3")
        im.set_selected_layers([ta.get_children()[0], tb])
        m4 = byid15(acmd15(im, "merge-selected"))
        cells = sorted(m4.get_children(), key=start15) if m4 else []
        st4 = [start15(k) for k in cells]
        cols4 = [(px15(k, 5, 5)[:3], px15(k, 35, 5)[:3]) for k in cells]
        ok4 = (m4 is not None and m4.get_parasite("chopgimp-anim") is not None and st4 == [0, 2, 3] and
               cols4 == [((255, 0, 0), (0, 0, 255)), ((0, 255, 0), (0, 0, 255)),
                         ((0, 255, 0), (255, 255, 0))] and
               [l.get_name() for l in im.get_layers()] == ["Cube", "Fond"])
        u4 = acmd15(im, "undo")
        n4u = [l.get_name() for l in im.get_layers()]
        im.delete()
        Gimp.context_pop()
        report(ok4 and u4 == "1" and n4u == ["Cube", "Balle", "Fond"],
               "4.5.10 Fusion de 2 calques animés image par image (cellules 0, 2, 3), une annulation",
               "débuts=%s couleurs=%s annulé=%s" % (st4, cols4, n4u))
    except Exception:
        report(False, "4.5.10 Fusion / groupe / masqués", traceback.format_exc().replace("\n", " | ")[:400])

    # 4. Réglages d'usine présents (thème, icônes, menus, raccourcis)
    data = Gimp.data_directory()
    sysconf = Gimp.sysconf_directory()
    for label, path in [("Thème ChopGimp (sombre)", os.path.join(data, "themes", "ChopGimp", "gimp-dark.css")),
                        ("Thème ChopGimp (clair)", os.path.join(data, "themes", "ChopGimp", "gimp-light.css")),
                        ("Thème : palette Krita", os.path.join(data, "themes", "ChopGimp", "palette-krita.css")),
                        ("Ancien nom PS-Dark", os.path.join(data, "themes", "PS-Dark", "gimp-dark.css")),
                        ("Police Inter", "/app/share/fonts/chopgimp/Inter-Regular.ttf"),
                        ("Préréglage Aquarelle (texture de papier)",
                         os.path.join(data, "tool-presets", "PhotoGIMP", "Peinture-Aquarelle.gtp")),
                        ("Préréglage pinceau mélangeur",
                         os.path.join(data, "tool-presets", "PhotoGIMP", "Melangeur-Humide.gtp")),
                        ("Préréglage Gouache (mélange) MyPaint",
                         os.path.join(data, "tool-presets", "PhotoGIMP", "Peinture-Gouache-Melange.gtp")),
                        ("Brosses MyPaint par catégorie (4.2.12)",
                         os.path.join(sysconf, "mybrush-categories.ini")),
                        ("Espace de travail du mode Toile (4.2.12)",
                         os.path.join(sysconf, "workspaces", "toile.sessionrc")),
                        ("Icônes PS-Line", os.path.join(data, "icons", "PS-Line", "index.theme")),
                        ("Menus Photoshop", os.path.join(data, "menus", "layers-menu.ui")),
                        ("Raccourcis d'usine", os.path.join(sysconf, "shortcutsrc")),
                        ("Options d'outils d'usine", os.path.join(sysconf, "tool-options", "gimp-move-tool"))]:
        report(os.path.exists(path), label, path)

    # 4.5.12 : icônes propres à ChopGimp : présentes dans le thème de secours, donc
    # avec tous les packs d'icônes (Default, Legacy…)
    icons = os.path.join(data, "icons")
    own = [f for _d, _s, fs in os.walk(os.path.join(icons, "PS-Line")) for f in fs
           if f.startswith(("chopgimp-", "photogimp-")) and f.endswith(".svg")]
    lost = [f for f in own
            if not os.path.exists(os.path.join(icons, "hicolor", "scalable", "actions", f))]
    report(own and not lost, "Icônes de ChopGimp avec tous les packs d'icônes (%d)" % len(own),
           "manquent : %s" % sorted(lost)[:8] if lost else "")

    # 4.5.11 : bibliothèque de brosses unique — chaque brosse des
    # « Essentielles » existe (classiques : PDB ; MyPaint : fichier .myb ;
    # préréglages : fichier .gtp de ChopGimp), motifs du pack chargés
    try:
        import configparser
        lib = configparser.ConfigParser(interpolation=None, delimiters=("=",))
        lib.optionxform = str
        lib.read(os.path.join(sysconf, "brush-library.ini"), encoding="utf-8")
        mydir = os.path.normpath(os.path.join(data, "..", "..", "mypaint-data", "2.0", "brushes"))
        names = set()
        for d in (os.path.join(data, "tool-presets", "PhotoGIMP"),):
            for f in os.listdir(d):
                if f.endswith(".gtp"):
                    for line in open(os.path.join(d, f), encoding="utf-8"):
                        if line.startswith("(name "):
                            names.add(line.strip()[7:-2])
                            break
        bad, n = [], 0
        for sec in lib.sections():
            ids = lib.get(sec, "brushes", fallback="").split(";")
            for i in filter(None, ids):
                n += 1
                fam, name = i.split(":", 1)
                ok = (fam == "gimp" and Gimp.Brush.get_by_name(name) is not None) or \
                     (fam == "mypaint" and os.path.exists(os.path.join(mydir, name + ".myb"))) or \
                     (fam == "preset" and name in names)
                if not ok:
                    bad.append(i)
        report(n >= 70 and not bad, "4.5.11 Bibliothèque de brosses (%d)" % n,
               "introuvables : %s" % bad if bad else "toutes présentes")
        pats = [p for p in ("grain fin", "grain epais", "craquele", "poussiere", "trame")
                if Gimp.Pattern.get_by_name("ChopGimp %s.png" % p) is None]
        report(not pats, "4.5.11 Textures de papier du pack", "manquent : %s" % pats if pats else "5")
    except Exception:
        report(False, "4.5.11 Bibliothèque de brosses", traceback.format_exc().replace("\n", " | ")[:400])

    # Fichiers de l'utilisateur jamais écrasés (fonctions seules, sans fenêtre)
    try:
        import ast

        def functions(plugin, *names):
            src = open(os.path.join(os.environ.get("SMOKE_REPO", "."), "plug-ins", plugin,
                                    plugin + ".py"), encoding="utf-8").read()
            tree = ast.parse(src)
            tree.body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
            env = {"os": os}
            exec(compile(tree, plugin, "exec"), env)
            return [env[n] for n in names]

        d = os.path.join(TMP, "sans-ecraser")
        os.makedirs(d, exist_ok=True)
        free_path, asset_path = functions("chopgimp_web", "free_path", "asset_path")
        smart_file, = functions("chopgimp_psd", "smart_file")
        open(os.path.join(d, "photo.jpg"), "wb").write(b"original")
        report(free_path(d, "photo", "jpg") == os.path.join(d, "photo (2).jpg") and
               free_path(d, "autre", "jpg") == os.path.join(d, "autre.jpg"),
               "Traitement par lots : nom libre, original gardé")
        report([asset_path(d, n) for n in ("../a.png", "/a.png", "C:\\a.png", "x/../../a.png")] ==
               [None] * 4 and asset_path(d, "x/a.png") == os.path.join(d, "x", "a.png"),
               "Ressources : chemins qui sortent du dossier refusés")
        p1, new1 = smart_file(d, "uid", "logo.psb", b"un")
        p2, new2 = smart_file(d, "uid", "logo.psb", b"un")
        open(p1, "wb").write(b"modifie")
        p3, new3 = smart_file(d, "uid", "logo.psb", b"un")
        report(new1 and not new2 and p1 == p2 and new3 and p3 != p1 and p3.endswith(".psb") and
               open(p1, "rb").read() == b"modifie",
               "Objet dynamique modifié gardé quand le PSD est rouvert", os.path.basename(p3))
    except Exception:
        report(False, "Fichiers jamais écrasés", traceback.format_exc().replace("\n", " | ")[:400])

    # Importer des brosses (Photoshop, Procreate) : réglages retrouvés dans le
    # préréglage, brosse, dynamique et motif chargés
    try:
        import importlib.util
        import shutil
        spec = importlib.util.spec_from_file_location("make_brushes", os.path.join(
            os.environ.get("SMOKE_REPO", "."), "tools", "fixtures", "make_brushes.py"))
        mk = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mk)
        files = mk.write(os.path.join(TMP, "brosses"))
        res = run("chopgimp-brushes-import", files="\n".join(files),
                  **{"run-mode": Gimp.RunMode.NONINTERACTIVE})
        made = [(k, d) for k in ("brushes", "dynamics", "patterns", "tool-presets")
                for d in ("essai-ps", "essai-procreate")]
        report(res.index(0) == Gimp.PDBStatusType.SUCCESS and "2 brosses" in res.index(1),
               "Importer des brosses : .abr et .brushset", str(res.index(1)).replace("\n", " | "))
        # un fichier abîmé n'arrête pas les autres
        cut = os.path.join(TMP, "brosses", "coupe.abr")
        open(cut, "wb").write(open(files[0], "rb").read()[:300])
        badzip = os.path.join(TMP, "brosses", "abime.brushset")
        raw = bytearray(open(files[1], "rb").read())
        raw[60:200] = bytes(140)
        open(badzip, "wb").write(raw)
        good = os.path.join(TMP, "brosses", "essai-suite.abr")
        shutil.copy(files[0], good)
        res = run("chopgimp-brushes-import", files="\n".join((cut, badzip, good)),
                  **{"run-mode": Gimp.RunMode.NONINTERACTIVE})
        report(res.index(0) == Gimp.PDBStatusType.SUCCESS and
               os.path.isdir(os.path.join(Gimp.directory(), "tool-presets", "essai-suite")),
               "Importer des brosses : un fichier abîmé n'arrête pas les autres",
               str(res.index(1)).replace("\n", " | ")[:300])
        made += [(k, d) for k in ("brushes", "dynamics", "patterns", "tool-presets")
                 for d in ("essai-suite", "coupe", "abime")]
        gtp = open(os.path.join(Gimp.directory(), "tool-presets", "essai-ps",
                                "Essai texture.gtp"), encoding="utf-8").read()
        want = ["(paint-mode multiply)", "(brush-size 40.000000)", "(use-jitter yes)",
                "(jitter-amount 1.500000)", "(opacity 0.400000)", "(paper-texture yes)",
                "(application-mode incremental)"]
        report(all(w in gtp for w in want), "Importer des brosses : réglages Photoshop",
               "manquent : %s" % [w for w in want if w not in gtp])
        gdyn = open(os.path.join(Gimp.directory(), "dynamics", "essai-ps",
                                 "Essai texture.gdyn"), encoding="utf-8").read()
        report("0.000000 0.200000 1.000000 1.000000" in gdyn and
               Gimp.context_set_dynamics_name("Essai texture — essai-ps"),
               "Importer des brosses : pression sur la taille (20 à 100 %)")
        tip = Gimp.Brush.get_by_name("Essai texture — essai-ps")
        grain = Gimp.Pattern.get_by_name("essai-ps — grain 1.png")
        pro = Gimp.Brush.get_by_name("Essai Procreate — essai-procreate")
        report(None not in (tip, grain, pro), "Importer des brosses : brosse et motif chargés",
               str((tip, grain, pro)))

        # la texture de papier agit aussi sur une brosse en image (.gbr), et
        # une trame régulière reste nette (pas prise pour des jointures)
        im = Gimp.Image.new(400, 200, Gimp.ImageBaseType.GRAY)
        la = Gimp.Layer.new(im, "t", 400, 200, Gimp.ImageType.GRAY_IMAGE, 100,
                            Gimp.LayerMode.NORMAL)
        im.insert_layer(la, None, 0)
        la.fill(Gimp.FillType.WHITE)
        Gimp.context_push()
        try:
            Gimp.context_set_foreground(color(0, 0, 0))
            Gimp.context_set_opacity(100)
            Gimp.context_set_paint_mode(Gimp.LayerMode.NORMAL)
            Gimp.context_enable_dynamics(False)
            Gimp.context_set_brush(tip)
            Gimp.context_set_brush_size(120.0)
            Gimp.context_set_pattern(grain)
            run("gimp-context-set-paper-texture", enabled=True, strength=1.0, scale=1.0)
            Gimp.paintbrush(la, 0.0, [80.0, 100.0, 320.0, 100.0],
                            Gimp.PaintApplicationMode.CONSTANT, 0.0)
        finally:
            Gimp.context_pop()
        px = bytes(la.get_buffer().get(Gegl.Rectangle.new(100, 95, 200, 10), 1.0, "Y' u8",
                                       Gegl.AbyssPolicy.NONE))
        im.delete()
        light, dark = sum(v > 230 for v in px) / len(px), sum(v < 25 for v in px) / len(px)
        report(light > 0.3 and dark > 0.3, "Texture de papier : brosse en image, trame nette",
               "clair %.0f %%, foncé %.0f %%" % (light * 100, dark * 100))
        report(pdb.procedure_exists("chopgimp-brushes-refresh"),
               "Préréglages d'outils relus sans redémarrer")
        for k, d in made:
            shutil.rmtree(os.path.join(Gimp.directory(), k, d), ignore_errors=True)
    except Exception:
        report(False, "Importer des brosses", traceback.format_exc().replace("\n", " | ")[:400])
    # 4.5.13 — contrôle du code : plantages, annulations et vectoriel
    try:
        import re as re513
        # supprimer / couper un groupe et son enfant sélectionnés ensemble (plantage)
        for cmd in ("delete", "cut-objects"):
            im, vl, c = scene(300, 200, [square(20, 20, 40), square(80, 20, 40), square(200, 20, 40)])
            c("select-at:40:40"); c("select-add-at:100:40"); c("group")
            m = re513.search(r'<group id="([1-9][0-9]*)".*?<path id="([0-9]+)"', vxml(vl), re513.S)
            sel = c("select-ids:%s:%s" % m.groups())
            ok = c(cmd)
            x = vxml(vl)
            u = c("bench-undo")
            report(sel and ok and x.count("<path ") == 1 and u and vxml(vl).count("<path ") == 3,
                   "Groupe et son enfant sélectionnés : %s" % cmd, "%d objet(s)" % x.count("<path "))
            im.delete()

        # objet de plus de 32 767 px de large
        im, vl, c = scene(40000, 40, [([(10, 10), (39990, 10), (39990, 30), (10, 30)], True)], stroke=False)
        a = [alpha_at(vl, x_, 20) for x_ in (100, 16390, 32700, 32800, 39900)]
        report(vl.get_width() > 39000 and min(a) == 255, "Objet vectoriel de 40 000 px de large", str(a))
        im.delete()

        # Historique : deux étapes d'un coup, le déplacement du calque aussi
        im, vl, c = scene(300, 200, [square(20, 20, 40), square(100, 20, 40)], stroke=False)
        o0, x0 = vl.get_offsets()[1:], vxml(vl)
        vl.set_offsets(o0[0] + 50, o0[1] + 30)
        c("select-all"); c("drag-sim:7:0:1")
        o1 = vl.get_offsets()[1:]
        u = c("bench-undo:2")
        x2 = vxml(vl)
        o2 = vl.get_offsets()[1:]
        r2 = c("bench-redo:2")
        o3 = vl.get_offsets()[1:]
        report(u and o1 != o0 and o2 == o0 and x2 == x0 and r2 and o3 == o1,
               "Annuler / rétablir plusieurs étapes d'un coup : calque d'objets à sa place",
               "%s -> %s -> %s -> %s" % (o0, o1, o2, o3))
        im.delete()

        # « Modifier le symbole » puis annuler : symbole et occurrences des autres calques
        im, vl, c = scene(400, 300, [square(20, 20, 40), square(90, 40, 40)], stroke=False)
        c("select-all"); c("symbol-new:S")
        v2 = vl.copy(); im.insert_layer(v2, None, 0)
        im.set_selected_layers([vl])
        def state513():
            p_ = im.get_parasite("chopgimp-symbols")
            strip = lambda t: re513.sub(r' (next-)?id="[0-9]+"', "", t)
            return (bytes(p_.get_data()), strip(vxml(vl)), strip(vxml(v2)))
        s0 = state513()
        ok = c("symbol-edit:s1") and c("align-left")
        s1 = state513()
        u = c("bench-undo")
        s2 = state513()
        r2 = c("bench-redo")
        s3 = state513()
        report(ok and all(a_ != b_ for a_, b_ in zip(s0, s1)) and u and s2 == s0 and r2 and s3 == s1,
               "Modifier le symbole, annuler, rétablir : symbole et autres calques suivent",
               "change %s, annule %s, retabli %s" % ([a_ != b_ for a_, b_ in zip(s0, s1)],
                                                    [a_ == b_ for a_, b_ in zip(s0, s2)],
                                                    [a_ == b_ for a_, b_ in zip(s1, s3)]))
        im.delete()

        # Simplifier un tracé ouvert : il reste ouvert
        im, vl, c = scene(400, 200, [([(20 + 6 * i, 100 + (i % 3)) for i in range(50)], False)],
                          fill=False)
        c("select-all")
        ok = c("simplify:2")
        d_ = re513.search(r' d="([^"]*)"', vxml(vl)).group(1)
        report(ok and "Z" not in d_.upper() and alpha_at(vl, 60, 101) > 0,
               "Simplifier : un tracé ouvert reste ouvert", d_[:80])
        im.delete()

        # effets des objets d'un motif gardés à la réouverture ; deux motifs sur un objet
        im, vl, c = scene(400, 300, [square(200, 200, 40), square(20, 20, 120)], stroke=False)
        c("select-at:220:220"); c("lpe-add:type=zigzag;size=8;ridges=12")
        c("pattern-make:M1"); c("select-at:80:80"); c("pattern-apply:M1")
        before = vxml(vl)
        p1 = os.path.join(TMP, "motif-effets.xcf")
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(p1), None)
        im.delete()
        im = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(p1))
        vl = im.get_layers()[0]
        mat = lambda t: re513.search(r'type="vpattern"[^>]*material="([^"]*)"', t)
        m0, m1 = mat(before), mat(vxml(vl))
        report(m0 and m1 and "zigzag" in m0.group(1) and "&#10;" in m1.group(1) and
               m0.group(1) == m1.group(1), "Motif : effets de ses objets gardés à la réouverture")
        im.delete()

        # vectorisation agrandie : les épaisseurs suivent
        im, vl, c = scene(200, 200, [square(20, 20, 60)])
        la = Gimp.Layer.new(im, "trait", 200, 200, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
        im.insert_layer(la, None, 0)
        la.fill(Gimp.FillType.WHITE)
        im.select_rectangle(Gimp.ChannelOps.REPLACE, 20, 95, 160, 10)
        Gimp.context_push(); Gimp.context_set_foreground(color(0, 0, 0))
        la.edit_fill(Gimp.FillType.FOREGROUND); Gimp.context_pop()
        Gimp.Selection.none(im)
        r = run("chopgimp-image-trace", drawable=la, options="technical", live=True)
        lt = r.index(1)
        w0 = [float(v_) for v_ in re513.findall(r'<stroke type="color"[^>]* width="([^"]*)"', vxml(lt))]
        im.scale(400, 400)
        run("chopgimp-image-trace-command", layer=lt, command="retrace")
        w1 = [float(v_) for v_ in re513.findall(r'<stroke type="color"[^>]* width="([^"]*)"', vxml(lt))]
        report(w0 and w1 and abs(max(w1) / max(w0) - 2) < 0.1,
               "Vectoriser de nouveau un calque agrandi : épaisseurs à l'échelle",
               "%s -> %s" % (w0[:3], w1[:3]))
        im.delete()

        # tracé vide ou ligne droite, sans contour : dupliquer (plantage)
        for pts_ in ((), ((10, 40), (90, 40))):
            im = Gimp.Image.new(100, 80, Gimp.ImageBaseType.RGB)
            p = Gimp.Path.new(im, "p")
            if pts_:
                s_ = p.bezier_stroke_new_moveto(*pts_[0]); p.bezier_stroke_lineto(s_, *pts_[1])
            im.insert_path(p, None, -1)
            v_ = Gimp.VectorLayer.new(im, p); v_.set_enable_stroke(False); im.insert_layer(v_, None, 0)
            v_.refresh()
            size_ = (v_.get_width(), v_.get_height())
            d_ = im.duplicate()
            report(min(size_) >= 1 and d_ is not None and len(d_.get_layers()) == 1,
                   "Dupliquer un calque vectoriel sans surface (%s)" % ("ligne" if pts_ else "vide"), str(size_))
            d_.delete(); im.delete()

        # aligner un groupe et son enfant sélectionnés ensemble : un seul déplacement
        im, vl, c = scene(300, 200, [square(100, 20, 40), square(160, 20, 40), square(20, 120, 40)], stroke=False)
        c("select-at:110:40"); c("select-add-at:170:40"); c("group")
        m = re513.search(r'<group id="([1-9][0-9]*)".*?<path id="([0-9]+)"', vxml(vl), re513.S)
        solo = [i_ for i_ in re513.findall(r'<path id="([0-9]+)"', re513.sub(r'<group id="[1-9].*?</group>', "", vxml(vl), flags=re513.S))]
        ok = len(solo) == 1 and c("select-ids:%s:%s:%s" % (m.groups() + (solo[0],)))
        c("align-left")
        a = [alpha_at(vl, x_, 40) for x_ in (30, 70, 100)]
        report(ok and a == [255, 0, 255], "Aligner un groupe et son enfant : un seul déplacement", str(a))
        im.delete()

        # commandes vides : refusées, sans plantage
        im, vl, c = scene(100, 100, [square(20, 20, 40)])
        c("select-all")
        r = [c(""), c("drag-copy-to:")]
        report(r == [False, False], "Commandes d'objets vides : refusées", str(r))

        # rétrécir de plus de la moitié : plus rien (et non une forme retournée)
        pa = Gimp.Path.new(im, "r"); im.insert_path(pa, None, -1)
        s_ = pa.bezier_stroke_new_moveto(10, 10)
        for xy in ((60, 10), (60, 30), (10, 30)):
            pa.bezier_stroke_lineto(s_, *xy)
        pa.stroke_close(s_)
        def n513(d_):
            r_ = run("chopgimp-path-offset", path=pa, distance=float(d_), join=0)
            p_ = r_.index(1) if r_ is not None and r_.length() > 1 else None
            return len(p_.get_strokes()) if p_ is not None else 0
        n_ = [n513(d_) for d_ in (5, -5, -9, -14)]
        report(n_ == [1, 1, 1, 0], "Rétrécir une forme de plus de la moitié : rien", str(n_))
        im.delete()

        # Pathfinder : les formes telles qu'on les voit (effets compris)
        im, vl, c = scene(300, 200, [square(40, 40, 60), square(90, 40, 60)], stroke=False)
        c("select-at:50:70"); c("lpe-add:type=offset;distance=20")
        seen = alpha_at(vl, 30, 70)
        c("select-all")
        run("chopgimp-vobjects-pathfinder", image=im, operation=0)
        x = vxml(vl)
        report(seen == 255 and x.count("<path ") == 1 and alpha_at(vl, 30, 70) == 255,
               "Pathfinder : effets des objets compris", "%s %s" % (x.count("<path "), alpha_at(vl, 30, 70)))
        im.delete()

        # motif dont la taille n'est pas entière : pas de dérive
        im, vl, c = scene(700, 200, [square(600, 150, 10.4), square(10, 10, 100)], stroke=False)
        c("select-at:605:155"); c("pattern-make:M2"); c("select-at:50:50"); c("pattern-apply:M2")
        report("vpattern" in vxml(vl) and alpha_at(vl, 60, 60) > 200, "Motif de taille non entière")
        im.delete()

        # groupes imbriqués à l'infini (fichier piégé) : refusé, sans plantage
        im, vl, c = scene(100, 100, [square(20, 20, 40)])
        x0 = vxml(vl)
        i_ = x0.index("<path ")
        run("chopgimp-vobjects-set-xml", layer=vl, xml=x0[:i_] + "<group>" * 100000 + "</group>" * 100000 + x0[i_:])
        report(vxml(vl).count("<path ") == 1, "Groupes imbriqués sans fin : refusés")
        im.delete()

        # emoji en couleur dans un texte tourné ; contour seul extérieur
        im = Gimp.Image.new(400, 300, 0)
        font = Gimp.Font.get_by_name("Noto Color Emoji") or Gimp.Font.get_by_name("Sans-serif")
        t = Gimp.TextLayer.new(im, "\U0001F534", font, 100.0, Gimp.Unit.pixel()); im.insert_layer(t, None, 0)
        t.set_offsets(100, 80)
        def reds(l_):
            b_ = bytes(l_.get_buffer().get(Gegl.Rectangle.new(0, 0, l_.get_width(), l_.get_height()), 1.0,
                                           "R'G'B'A u8", Gegl.AbyssPolicy.NONE))
            return sum(1 for k in range(0, len(b_), 4) if b_[k + 3] > 200 and b_[k] > 180 and b_[k + 2] < 120)
        n0 = reds(t)
        run("chopgimp-text-fx-set", layer=t, spec="warp=arc;bend=20", **{"push-undo": True})
        n1 = reds(t)
        report(n0 > 1000 and 0.6 < n1 / n0 < 1.6, "Emoji en couleur gardé sur un texte déformé", "%d -> %d" % (n0, n1))
        t2 = Gimp.TextLayer.new(im, "I", Gimp.Font.get_by_name("Sans-serif"), 200.0, Gimp.Unit.pixel()); im.insert_layer(t2, None, 0)
        t2.set_outline(Gimp.TextOutline.STROKE_ONLY); t2.set_outline_width(4.0, Gimp.Unit.pixel())
        t2.set_outline_direction(Gimp.TextOutlineDirection.OUTER)
        def opaque(l_):
            b_ = bytes(l_.get_buffer().get(Gegl.Rectangle.new(0, 0, l_.get_width(), l_.get_height()), 1.0,
                                           "R'G'B'A u8", Gegl.AbyssPolicy.NONE))
            return sum(b_[3::4]) / 255.0
        n0 = opaque(t2)
        run("chopgimp-text-fx-set", layer=t2, spec="warp=arc;bend=5", **{"push-undo": True})
        n1 = opaque(t2)
        report(n0 > 100 and 0.8 < n1 / n0 < 1.25, "Contour seul, extérieur : l'intérieur reste vide avec un effet",
               "%d -> %d" % (n0, n1))
        im.delete()
    except Exception:
        report(False, "4.5.13 Contrôle du code", traceback.format_exc().replace("\n", " | ")[:500])
    # 4.5.13 — contrôle du code : greffons
    try:
        import re, shutil, sys
        NI = {"run-mode": Gimp.RunMode.NONINTERACTIVE}
        base = os.path.join(TMP, "greffons-4513"); shutil.rmtree(base, ignore_errors=True); os.makedirs(base)
        for p_ in ("chopgimp_text", "chopgimp_studio", "chopgimp_atelier", "chopgimp_pdf", "chopgimp_update"):
            sys.path.insert(0, next(d for d in (os.path.join(b, "plug-ins", p_) for b in (Gimp.directory(), "/app/lib/gimp/3.0"))
                                    if os.path.isdir(d)))
        import bd, chopgimp_text, chopgimp_studio, chopgimp_pdf, chopgimp_update

        def walk513(ls):
            for l_ in ls:
                yield l_
                if l_.is_group():
                    yield from walk513(l_.get_children())

        # contour : chaque objet garde sa couleur
        im_, vl_, _c = scene(300, 300, [square(20, 20, 60), square(150, 150, 80)])
        x_ = vxml(vl_).replace('color="1 1 1 1"', 'color="1 0 0 1"', 1).replace('color="1 1 1 1"', 'color="0 0 1 1"', 1)
        run("chopgimp-vobjects-set-xml", layer=vl_, xml=x_)
        run("chopgimp-contour-offset", **NI, image=im_, drawables=[vl_], distance=5.0)
        l_ = im_.get_layers()[0]
        report(rgba_at(l_, 50, 50)[:3] == (255, 0, 0) and rgba_at(l_, 190, 190)[:3] == (0, 0, 255),
               "Contours : styles gardés sur un calque à plusieurs objets")

        # redresser avec une sélection
        im_ = Gimp.Image.new(200, 200, 0)
        l_ = Gimp.Layer.new(im_, "f", 200, 200, 1, 100, 28); im_.insert_layer(l_, None, 0); l_.fill(Gimp.FillType.WHITE)
        p_ = Gimp.Path.new(im_, "p"); im_.insert_path(p_, None, 0)
        s_ = p_.bezier_stroke_new_moveto(20, 90); p_.bezier_stroke_lineto(s_, 180, 110); im_.set_selected_paths([p_])
        im_.select_rectangle(Gimp.ChannelOps.REPLACE, 0, 0, 60, 60)
        run("chopgimp-straighten", **NI, image=im_, drawables=[l_])
        report(im_.get_floating_sel() is None and len(im_.get_layers()) == 1, "Redresser avec une sélection")

        # rechercher / remplacer dans un texte à styles
        new_, n_ = chopgimp_text.markup_subn(re.compile("chat"), "A&B", "<markup>un <b>chat</b> &amp; moi</markup>")
        report((new_, n_) == ("<markup>un <b>A&amp;B</b> &amp; moi</markup>", 1), "Remplacer : styles gardés", new_)

        # « Si » : masque repeint gardé ; Camera Raw : curseurs relus
        im_ = Gimp.Image.new(60, 60, 0)
        l_ = Gimp.Layer.new(im_, "f", 60, 60, 1, 100, 28); im_.insert_layer(l_, None, 0); l_.fill(Gimp.FillType.WHITE)
        chopgimp_studio.cr_apply(l_, {"exposure": 1.25, "grain": 37, "vignette": 30})
        report(chopgimp_studio.cr_values(l_) == {"exposure": 1.25, "grain": 37, "vignette": 30}, "Camera Raw : réglages relus")
        chopgimp_studio.blend_if_apply(im_, l_, (10, 20, 255, 255), (0, 0, 255, 255))
        m_ = l_.get_mask(); m_.get_buffer().set(Gegl.Rectangle.new(0, 0, 5, 5), "Y u8", bytes(25)); m_.get_buffer().flush(); m_.update(0, 0, 5, 5)
        report(chopgimp_studio.blend_if_apply(im_, l_, (0, 0, 255, 255), (0, 0, 255, 255)) and l_.get_mask() is not None,
               "« Si » : masque repeint gardé")

        # BD : 11 planches, ordre et noms libres
        im_ = Gimp.Image.new(440, 30, 0)
        l_ = Gimp.Layer.new(im_, "f", 440, 30, 1, 100, 28); im_.insert_layer(l_, None, 0); l_.fill(Gimp.FillType.WHITE)
        for i_ in range(11):
            run("chopgimp-artboards-command", image=im_, command="add:%d:0:40:30:Planche %d" % (i_ * 40, i_ + 1))
        w1_, w2_ = [], []
        e_ = bd.export_pages(im_, "png", base + "/alb", 20, w1_) or bd.export_pages(im_, "png", base + "/alb", 20, w2_)
        report(not e_ and [os.path.basename(f) for f in w1_] == ["alb-Planche %d.png" % (i + 1) for i in range(11)] and
               w2_[0].endswith("alb-Planche 1 (2).png"), "BD : ordre des planches, rien d'écrasé", str(e_))

        # BD : réglages du texte gardés (ils étaient posés avant l'insertion)
        im_ = Gimp.Image.new(400, 300, 0)
        bd.onomatopoeia(im_, "BOUM", 20, color(1, 0, 0), color(0, 0, 1), 0.8)
        t_ = im_.get_selected_layers()[0]
        c_ = [round(v) for v in t_.get_color().get_rgba()[:3]]
        report(c_ == [1, 0, 0] and t_.get_outline() == Gimp.TextOutline.STROKE_FILL,
               "BD : couleur et contour d'une onomatopée", str(c_))
        bd.balloon(im_, *list(bd.BUBBLE_STYLE)[:1], "none", "Salut", 300.0)
        t_ = next(l_ for l_ in walk513(im_.get_layers()) if l_.is_text_layer() and l_.get_text() == "Salut")
        report(t_.get_justification() == Gimp.TextJustification.CENTER, "BD : texte d'une bulle centré")

        # PDF : pages ; SVG : symbole accentué, <use> en cascade
        def pages_(s):
            try:
                return chopgimp_pdf.parse_pages(s, 3)
            except ValueError:
                return "refus"
        report([pages_(s) for s in ("1;3", "2-", "abc", "9")] == [[0, 2], [1, 2], "refus", "refus"], "PDF : choix des pages")
        def svg_(name, body):
            f = os.path.join(base, name)
            open(f, "w", encoding="utf-8").write('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink='
                '"http://www.w3.org/1999/xlink" width="100" height="100">%s</svg>' % body)
            return run("file-chopgimp-svg-load", **NI, file=Gio.File.new_for_path(f)).index(1)
        im_ = svg_("s.svg", '<symbol id="étoile"><rect width="20" height="20"/></symbol><use xlink:href="#étoile"/>')
        report(im_ is not None and im_.get_parasite("chopgimp-symbols") is not None, "SVG : symbole au nom accentué")
        g_ = "".join('<g id="g%d">%s</g>' % (i, '<use xlink:href="#g%d"/>' % (i - 1) * 8 if i else '<rect width="3" height="3"/>')
                     for i in range(6))
        im_ = svg_("b.svg", "<defs>%s</defs><use xlink:href='#g5'/>" % g_)
        report(im_ is not None and len(im_.get_layers()) == 1, "SVG : <use> en cascade importés en image")

        # PSD : l'ombre d'un groupe revient
        im_ = Gimp.Image.new(200, 200, 0)
        g_ = Gimp.GroupLayer.new(im_, "Groupe"); im_.insert_layer(g_, None, 0); g_.set_mode(Gimp.LayerMode.NORMAL)
        l_ = Gimp.Layer.new(im_, "f", 60, 60, 1, 100, 28); im_.insert_layer(l_, g_, 0); l_.set_offsets(50, 50); l_.fill(Gimp.FillType.WHITE)
        g_.append_filter(Gimp.DrawableFilter.new(g_, "gegl:dropshadow", "Ombre portée"))
        f_ = Gio.File.new_for_path(os.path.join(base, "groupe.psd"))
        Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im_, f_, None)
        im_ = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, f_)
        n_ = [f.get_operation_name() for l in im_.get_layers() if l.is_group() for f in l.get_filters() or []]
        report(n_ == ["gegl:dropshadow"], "PSD : ombre d'un groupe gardée", str(n_))

        # mise à jour : jamais sans empreinte (aucun réseau)
        d_ = object.__new__(chopgimp_update.UpdateDialog); d_.assets, d_.digests = {}, {}
        f_ = os.path.join(base, "p.flatpak"); open(f_, "wb").write(b"x")
        r1_ = d_.check_sum(f_, None); d_.digests = {"p.flatpak": "0" * 64}
        report(r1_ is None and d_.check_sum(f_, None) is False, "Mise à jour : refusée sans empreinte ou si elle diffère")
    except Exception:
        report(False, "Greffons (contrôle du code)", traceback.format_exc().replace("\n", " | ")[-400:])
    # 4.5.13 — contrôle du code : scripts
    try:
        import tempfile
        # 4.5.13 : scripts/python (PDF multi-pages, planche contact, fusion CSV, aligner)
        def scripts_python():
            d = tempfile.mkdtemp(prefix="scripts-", dir=TMP)
            im = Gimp.Image.new(200, 100, Gimp.ImageBaseType.RGB)
            fond = Gimp.Layer.new(im, "Fond", 200, 100, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
            im.insert_layer(fond, None, 0)
            fond.fill(Gimp.FillType.WHITE)
            a = Gimp.Layer.new(im, "a", 40, 40, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
            im.insert_layer(a, None, 0)
            a.set_offsets(20, 20)
            Gimp.context_set_foreground(Gegl.Color.new("#c86432"))
            a.edit_fill(Gimp.FillType.FOREGROUND)

            def call(name, **kw):
                p = Gimp.get_pdb().lookup_procedure(name)
                c = p.create_config()
                c.set_property("run-mode", Gimp.RunMode.NONINTERACTIVE)
                c.set_property("image", im)
                c.set_core_object_array("drawables", [a])
                for k, v in kw.items():
                    c.set_property(k.replace("_", "-"), v)
                return p.run(c)
            good = lambda r: r.index(0) == Gimp.PDBStatusType.SUCCESS

            # 1. PDF : une page par calque visible, jamais d'écrasement
            pdf = os.path.join(d, "x.pdf")
            r = [good(call("photogimp-multi-page-pdf", output_file=pdf)) for _i in range(2)]
            pages = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(pdf))
            n = len(pages.get_layers()) if pages else 0
            report(all(r) and n == 2 and os.path.isfile(os.path.join(d, "x (2).pdf")),
                   "PDF multi-pages", "%d page(s)" % n)
            if pages:
                pages.delete()

            # 2. Planche contact : remplie ; un dossier illisible est un échec
            src = os.path.join(d, "src")
            os.makedirs(src)
            with open(os.path.join(src, "casse.png"), "w") as f:
                f.write("x")
            vide = good(call("python-fu-contact-sheet", input_folder=Gio.File.new_for_path(src)))
            Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(os.path.join(src, "a.png")), None)
            r = call("python-fu-contact-sheet", input_folder=Gio.File.new_for_path(src), columns=1, thumb_size=200, spacing=0)
            sheet = r.index(1) if good(r) else None
            px = sheet.get_layers()[0].get_pixel(40, 90).get_rgba() if sheet else None
            report(not vide and px is not None and abs(px[0] - 0.578) < 0.03, "Planche contact", str(px))
            if sheet:
                sheet.delete()

            # 3. Aligner : seul le calque choisi bouge
            b = Gimp.Layer.new(im, "b", 40, 40, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
            im.insert_layer(b, None, 0)
            b.set_offsets(100, 50)
            ok = good(call("python-fu-align-right"))
            report(ok and tuple(a.get_offsets())[1:] == (160, 20) and tuple(b.get_offsets())[1:] == (100, 50),
                   "Aligner à droite", "a %s, b %s" % (tuple(a.get_offsets())[1:], tuple(b.get_offsets())[1:]))
            im.delete()


        scripts_python()
    except Exception:
        report(False, "Scripts (contrôle du code)", traceback.format_exc().replace("\n", " | ")[-400:])
except Exception:
    report(False, "Exception", traceback.format_exc().replace("\n", " | ")[:400])

open(OUT, "w").write("\n".join(results) + "\nFIN\n")
pdb.lookup_procedure("gimp-quit").run(pdb.lookup_procedure("gimp-quit").create_config())
