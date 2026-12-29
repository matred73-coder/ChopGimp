#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ChopGimp — production et exports façon Photoshop (étape « Base III »).

Fichier > Exporter pour le web…
    JPEG, WebP, PNG ou AVIF ; qualité, taille ; aperçu avant / après avec
    le poids du fichier, recalculé à chaque réglage.
Fichier > Générer les ressources
    Chaque calque dont le nom est un nom de fichier (« logo.png »,
    « bannière.jpg 80% », « icône.png 200% », plusieurs séparés par des
    virgules) est exporté dans « <image>-ressources/ ». Activable pour
    chaque enregistrement (Fichier > Générer les ressources à chaque
    enregistrement), comme le Generator de Photoshop.
Fichier > Traitement par lots…
    Applique à tout un dossier : taille maximale, accentuation, sRGB,
    filigrane texte, format et qualité de sortie.
Fenêtres > Compositions de calques…
    Mémorise visibilité, position et opacité des calques sous un nom,
    les rappelle, et exporte chaque composition.
"""
import os
import re
import shutil
import sys
import tempfile

import gi
gi.require_version("Gimp", "3.0")
gi.require_version("GimpUi", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gimp, GimpUi, Gio, GLib, GdkPixbuf, Gtk

from chopgimp_common import (ok, fail, walk_layers, get_parasite_json, set_parasite_json, dialog_box,
                             vbox, spin_scale, form_grid, frame)

PROCS = {
    "chopgimp-export-web": ("Exporter pour le web…", None),
    "chopgimp-generate-assets": ("Générer les ressources", None),
    "chopgimp-generator-toggle": ("Générer les ressources à chaque enregistrement", None),
    "chopgimp-batch": ("Traitement par lots…", None),
    "chopgimp-layer-comps": ("Compositions de calques…", None),
}
GEN_PARASITE = "chopgimp-generator-on"
COMPS_PARASITE = "chopgimp-layer-comps"

FORMATS = {
    "jpg": ("file-jpeg-export", {"quality": lambda q: q / 100.0}),
    "webp": ("file-webp-export", {"quality": lambda q: float(q)}),
    "avif": ("file-heif-av1-export", {"quality": lambda q: int(q)}),
    "png": ("file-png-export", {"compression": lambda q: 9}),
}


def export_image(image, path, fmt, quality):
    """Exporte une image (aplatie) au format voulu. → taille en octets ou None."""
    proc_name, props = FORMATS[fmt]
    proc = Gimp.get_pdb().lookup_procedure(proc_name)
    if proc is None:
        return None
    flat = image.duplicate()
    try:
        if fmt == "jpg":
            flat.flatten()
        else:
            flat.merge_visible_layers(Gimp.MergeType.CLIP_TO_IMAGE)
        cfg = proc.create_config()
        cfg.set_property("run-mode", Gimp.RunMode.NONINTERACTIVE)
        cfg.set_property("image", flat)
        cfg.set_property("file", Gio.File.new_for_path(path))
        for k, f in props.items():
            try:
                cfg.set_property(k, f(quality))
            except (TypeError, ValueError):
                pass
        res = proc.run(cfg)
    finally:
        flat.delete()
    if res.index(0) != Gimp.PDBStatusType.SUCCESS or not os.path.exists(path):
        return None
    return os.path.getsize(path)


def human(n):
    return "%.0f Ko" % (n / 1024.0) if n < 1024 * 1024 else "%.2f Mo" % (n / 1048576.0)


# ─── exporter pour le web ───────────────────────────────────────────────

def export_web(image):
    GimpUi.init("chopgimp_web")
    dlg = GimpUi.Dialog(title="Exporter pour le web", role="chopgimp-export-web", modal=True)
    dlg.add_button("_Annuler", Gtk.ResponseType.CANCEL)
    dlg.add_button("_Enregistrer…", Gtk.ResponseType.OK)
    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    dialog_box(dlg).pack_start(box, True, True, 0)
    previews = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    box.pack_start(previews, True, True, 0)
    pics, caps = [], []
    for title in ("Original", "Exporté"):
        col = vbox()
        img = Gtk.Image()
        img.set_size_request(320, 320)
        cap = Gtk.Label(label=title)
        col.pack_start(img, True, True, 0)
        col.pack_start(cap, False, False, 0)
        previews.pack_start(col, True, True, 0)
        pics.append(img)
        caps.append(cap)
    opts = vbox()
    opts.set_size_request(220, -1)
    box.pack_start(frame("Réglages", opts), False, False, 0)
    fmt = Gtk.ComboBoxText()
    for k, lab in (("jpg", "JPEG"), ("webp", "WebP"), ("avif", "AVIF"), ("png", "PNG")):
        fmt.append(k, lab)
    fmt.set_active_id("jpg")
    opts.pack_start(form_grid([("Format", fmt)]), False, False, 0)
    qual = spin_scale(Gtk.Adjustment(value=80, lower=10, upper=100, step_increment=1, page_increment=10),
                      "Qualité")
    opts.pack_start(qual, False, False, 0)
    size = spin_scale(Gtk.Adjustment(value=100, lower=5, upper=100, step_increment=5, page_increment=10),
                      "Taille (%)", unit="%")
    opts.pack_start(size, False, False, 0)
    info = Gtk.Label(xalign=0)
    info.get_style_context().add_class("dim-label")
    opts.pack_start(info, False, False, 0)

    tmpdir = tempfile.mkdtemp(prefix="chopgimp-web-")
    pending = [0]
    state = {}

    def preview_of(path):
        pb = GdkPixbuf.Pixbuf.new_from_file(path)
        k = min(320.0 / pb.get_width(), 320.0 / pb.get_height(), 1.0)
        return pb.scale_simple(max(1, int(pb.get_width() * k)), max(1, int(pb.get_height() * k)),
                               GdkPixbuf.InterpType.BILINEAR)

    def refresh():
        pending[0] = 0
        f = fmt.get_active_id()
        work = image.duplicate()
        try:
            pct = size.get_value() / 100.0
            if pct < 1.0:
                work.scale(max(1, int(image.get_width() * pct)), max(1, int(image.get_height() * pct)))
            orig = os.path.join(tmpdir, "original.png")
            out = os.path.join(tmpdir, "export." + f)
            export_image(work, orig, "png", 100)
            n = export_image(work, out, f, qual.get_value())
            state.update(fmt=f, quality=qual.get_value(), pct=pct)
            try:
                pics[0].set_from_pixbuf(preview_of(orig))
                if n and f != "avif":
                    pics[1].set_from_pixbuf(preview_of(out))
            except GLib.Error:
                pass
            caps[0].set_text("Original — %s (PNG)" % (human(os.path.getsize(orig))
                                                      if os.path.exists(orig) else "?"))
            caps[1].set_text("Exporté — %s" % (human(n) if n else "format indisponible"))
            info.set_text("%d × %d px" % (work.get_width(), work.get_height()))
        finally:
            work.delete()
        return False

    def changed(*_):
        if pending[0]:
            GLib.source_remove(pending[0])
        pending[0] = GLib.timeout_add(300, refresh)

    for w, sig in ((fmt, "changed"), (qual, "value-changed"), (size, "value-changed")):
        w.connect(sig, changed)
    try:
        dlg.show_all()
        refresh()
        resp = dlg.run()
    finally:
        if pending[0]:
            GLib.source_remove(pending[0])
            pending[0] = 0
        dlg.destroy()
        shutil.rmtree(tmpdir, ignore_errors=True)    # fichiers d'aperçu
    if resp != Gtk.ResponseType.OK:
        return "cancel"
    chooser = Gtk.FileChooserDialog(title="Enregistrer pour le web", action=Gtk.FileChooserAction.SAVE)
    chooser.add_button("_Annuler", Gtk.ResponseType.CANCEL)
    chooser.add_button("_Enregistrer", Gtk.ResponseType.OK)
    chooser.set_do_overwrite_confirmation(True)
    base = os.path.splitext(image.get_name() or "image")[0]
    chooser.set_current_name("%s.%s" % (base, state["fmt"]))
    f = image.get_file()
    if f is not None and f.get_parent() is not None:
        chooser.set_current_folder_file(f.get_parent())
    r = chooser.run()
    target = chooser.get_filename()
    chooser.destroy()
    if r != Gtk.ResponseType.OK or not target:
        return "cancel"
    work = image.duplicate()
    try:
        if state["pct"] < 1.0:
            work.scale(max(1, int(image.get_width() * state["pct"])),
                       max(1, int(image.get_height() * state["pct"])))
        n = export_image(work, target, state["fmt"], state["quality"])
    finally:
        work.delete()
    if not n:
        return "Export impossible dans ce format."
    Gimp.message("Exporté : %s (%s)" % (target, human(n)))
    return None


# ─── génération de ressources ───────────────────────────────────────────

ASSET = re.compile(r"^\s*(?:(\d+)%\s+)?([^,]+?\.(png|jpe?g|webp|gif))(?:\s+(\d+)%)?\s*$", re.I)


def asset_path(folder, name):
    """Chemin d'une ressource dans folder ; None si le nom du calque en sort
    (« ../ », chemin absolu) : il peut venir du fichier de quelqu'un d'autre."""
    parts = name.replace("\\", "/").split("/")
    if any(p.strip() in ("", ".", "..") or ":" in p for p in parts):
        return None
    return os.path.join(folder, *parts)


def generate_assets(image, quiet=False):
    f = image.get_file()
    if f is None:
        return "Enregistrez d'abord l'image : les ressources vont à côté du fichier."
    folder = os.path.join(os.path.dirname(f.get_path()),
                          os.path.splitext(os.path.basename(f.get_path()))[0] + "-ressources")
    made, refused = [], []
    for layer in walk_layers(image.get_layers()):
        for part in layer.get_name().split(","):
            m = ASSET.match(part)
            if not m:
                continue
            scale_pre, name, ext, num = m.group(1), m.group(2), m.group(3).lower(), m.group(4)
            ext = "jpg" if ext == "jpeg" else ext
            if ext == "gif":
                continue
            scale = int(scale_pre) / 100.0 if scale_pre else 1.0
            quality = 90
            if num:
                if ext == "jpg" or ext == "webp":
                    quality = int(num)
                else:
                    scale = int(num) / 100.0
            target = asset_path(folder, name)
            if target is None:
                refused.append(name)
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            # image à la taille du calque, calque en 0,0 : le calque entier est
            # exporté même s'il déborde du canevas
            tmp = Gimp.Image.new(layer.get_width(), layer.get_height(), Gimp.ImageBaseType.RGB)
            try:
                if image.get_base_type() == Gimp.ImageBaseType.RGB:
                    try:
                        profile = image.get_color_profile()
                        if profile is not None:
                            tmp.set_color_profile(profile)
                    except Exception:
                        pass
                copy = Gimp.Layer.new_from_drawable(layer, tmp)
                tmp.insert_layer(copy, None, 0)
                copy.set_visible(True)
                copy.set_offsets(0, 0)
                if scale != 1.0:
                    tmp.scale(max(1, int(tmp.get_width() * scale)), max(1, int(tmp.get_height() * scale)))
                if export_image(tmp, target, ext, quality):
                    made.append(name)
            finally:
                tmp.delete()
    if refused:
        Gimp.message("Ressources non générées, le nom du calque sort du dossier : %s"
                     % ", ".join(refused))
    if not quiet:
        Gimp.message("Ressources générées dans %s : %s" % (folder, ", ".join(made) if made else
                     "aucune (nommez des calques « logo.png », « photo.jpg 80% »…)"))
    return None


# ─── traitement par lots ────────────────────────────────────────────────

def batch_dialog():
    GimpUi.init("chopgimp_web")
    dlg = GimpUi.Dialog(title="Traitement par lots", role="chopgimp-batch", modal=True)
    dlg.add_button("_Annuler", Gtk.ResponseType.CANCEL)
    dlg.add_button("_Lancer", Gtk.ResponseType.OK)
    main = dialog_box(dlg, spacing=12)
    src = Gtk.FileChooserButton(title="Dossier source", action=Gtk.FileChooserAction.SELECT_FOLDER)
    dst = Gtk.FileChooserButton(title="Dossier de sortie", action=Gtk.FileChooserAction.SELECT_FOLDER)
    maxs = spin_scale(Gtk.Adjustment(value=2000, lower=0, upper=20000, step_increment=100, page_increment=500),
                      "Côté maximal (px, 0 = garder)", limits=(0, 8000))
    sharpen = Gtk.CheckButton(label="Accentuer légèrement")
    srgb = Gtk.CheckButton(label="Convertir en sRGB")
    srgb.set_active(True)
    mark = Gtk.Entry(placeholder_text="Filigrane (texte, facultatif)")
    fmt = Gtk.ComboBoxText()
    for k, lab in (("jpg", "JPEG"), ("webp", "WebP"), ("png", "PNG"), ("avif", "AVIF")):
        fmt.append(k, lab)
    fmt.set_active_id("jpg")
    qual = spin_scale(Gtk.Adjustment(value=85, lower=10, upper=100, step_increment=1, page_increment=10),
                      "Qualité")
    main.pack_start(frame("Dossiers", form_grid([("Source", src), ("Sortie", dst)])), False, False, 0)
    img_box = vbox()
    for w in (maxs, sharpen, srgb, form_grid([("Filigrane", mark)])):
        img_box.pack_start(w, False, False, 0)
    main.pack_start(frame("Traitement", img_box), False, False, 0)
    out_box = vbox()
    out_box.pack_start(form_grid([("Format", fmt)]), False, False, 0)
    out_box.pack_start(qual, False, False, 0)
    main.pack_start(frame("Export", out_box), False, False, 0)
    dlg.show_all()
    resp = dlg.run()
    opts = None
    if resp == Gtk.ResponseType.OK and src.get_filename() and dst.get_filename():
        opts = {"src": src.get_filename(), "dst": dst.get_filename(), "max": int(maxs.get_value()),
                "sharpen": sharpen.get_active(), "srgb": srgb.get_active(), "mark": mark.get_text(),
                "fmt": fmt.get_active_id(), "quality": qual.get_value()}
    dlg.destroy()
    return opts


def free_path(folder, stem, ext):
    """Chemin qui n'existe pas encore : un original n'est jamais écrasé.
    (même fonction dans chopgimp_common ; tools/smoke_test.py lit celle-ci)"""
    path, i = os.path.join(folder, "%s.%s" % (stem, ext)), 2
    while os.path.lexists(path):
        path = os.path.join(folder, "%s (%d).%s" % (stem, i, ext))
        i += 1
    return path


def batch_one(im, name, opts):
    """Traite une image chargée et l'exporte → True si exportée."""
    w, h = im.get_width(), im.get_height()
    if opts["max"] and max(w, h) > opts["max"]:
        k = opts["max"] / float(max(w, h))
        im.scale(max(1, int(w * k)), max(1, int(h * k)))
    if opts["srgb"]:
        try:
            im.convert_color_profile(Gimp.ColorProfile.new_rgb_srgb(),
                                     Gimp.ColorRenderingIntent.PERCEPTUAL, True)
        except Exception:
            pass
    im.flatten() if opts["fmt"] == "jpg" else im.merge_visible_layers(Gimp.MergeType.CLIP_TO_IMAGE)
    if opts["sharpen"]:
        d = im.get_layers()[0]
        f = Gimp.DrawableFilter.new(d, "gegl:unsharp-mask", "Accentuation")
        cfg = f.get_config()
        cfg.set_property("std-dev", 1.0)
        cfg.set_property("scale", 0.5)
        f.update()
        d.merge_filter(f)
    if opts["mark"]:
        size = max(12.0, im.get_width() / 40.0)
        tl = Gimp.TextLayer.new(im, opts["mark"], Gimp.Font.get_by_name("Sans-serif"), size,
                                Gimp.Unit.pixel())
        im.insert_layer(tl, None, 0)
        tl.set_opacity(60)
        tl.set_offsets(int(im.get_width() - tl.get_width() - size), int(im.get_height() - tl.get_height() - size / 2))
    out = free_path(opts["dst"], os.path.splitext(name)[0], opts["fmt"])
    return bool(export_image(im, out, opts["fmt"], opts["quality"]))


def batch_run(opts):
    exts = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".psd", ".xcf", ".heic", ".avif")
    files = sorted(f for f in os.listdir(opts["src"]) if f.lower().endswith(exts))
    done, errors = 0, []
    Gimp.progress_init("Traitement par lots…")
    try:
        for i, name in enumerate(files):
            Gimp.progress_update(i / max(1, len(files)))
            try:
                im = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE,
                                    Gio.File.new_for_path(os.path.join(opts["src"], name)))
            except GLib.Error as e:
                errors.append("%s (%s)" % (name, e.message))
                continue
            if im is None:
                errors.append(name)
                continue
            # une erreur sur un fichier n'arrête pas le lot
            try:
                if batch_one(im, name, opts):
                    done += 1
                else:
                    errors.append(name)
            except Exception as e:
                errors.append("%s (%s)" % (name, getattr(e, "message", None) or e))
            finally:
                im.delete()
    finally:
        Gimp.progress_end()
    Gimp.message("Traitement par lots : %d fichier(s) dans %s%s" %
                 (done, opts["dst"], ("\nErreurs : " + ", ".join(errors)) if errors else ""))


# ─── compositions de calques ────────────────────────────────────────────

def comp_capture(image):
    return {str(l.get_tattoo()): {"visible": l.get_visible(), "x": l.get_offsets()[1],
                                  "y": l.get_offsets()[2], "opacity": l.get_opacity()}
            for l in walk_layers(image.get_layers())}


def comp_apply(image, state, target=None):
    """Applique une composition. target : copie de image (image.duplicate(),
    même arborescence, tatouages différents) à modifier à la place de image."""
    src = list(walk_layers(image.get_layers()))
    dst = list(walk_layers(target.get_layers())) if target is not None else src
    for l, d in zip(src, dst):
        s = state.get(str(l.get_tattoo()))
        if not s:
            continue
        d.set_visible(s["visible"])
        d.set_opacity(s["opacity"])
        _, x, y = d.get_offsets()
        if (x, y) != (s["x"], s["y"]) and not d.get_lock_position():
            d.set_offsets(s["x"], s["y"])


def layer_comps(image):
    comps = get_parasite_json(image, COMPS_PARASITE, {})
    GimpUi.init("chopgimp_web")
    dlg = GimpUi.Dialog(title="Compositions de calques", role="chopgimp-layer-comps", modal=True)
    dlg.add_button("_Fermer", Gtk.ResponseType.CLOSE)
    box = dialog_box(dlg)
    store = Gtk.ListStore(str)
    view = Gtk.TreeView(model=store, headers_visible=False)
    view.append_column(Gtk.TreeViewColumn("Nom", Gtk.CellRendererText(), text=0))
    sw = Gtk.ScrolledWindow(min_content_height=200, min_content_width=280, shadow_type=Gtk.ShadowType.IN)
    sw.add(view)
    box.pack_start(sw, True, True, 0)
    row = Gtk.Box(spacing=6)
    box.pack_start(row, False, False, 0)

    def reload():
        store.clear()
        for name in comps:
            store.append([name])

    def selected():
        m, it = view.get_selection().get_selected()
        return m[it][0] if it else None

    def save():
        set_parasite_json(image, COMPS_PARASITE, comps)

    def on_new(_):
        i = len(comps) + 1
        while "Composition %d" % i in comps:        # une autre a été supprimée
            i += 1
        n = "Composition %d" % i
        comps[n] = comp_capture(image)
        save()
        reload()

    def on_update(_):
        n = selected()
        if n:
            comps[n] = comp_capture(image)
            save()

    def on_apply(_):
        n = selected()
        if n:
            image.undo_group_start()
            try:
                comp_apply(image, comps[n])
            finally:
                image.undo_group_end()
            Gimp.displays_flush()

    def on_delete(_):
        n = selected()
        if n:
            del comps[n]
            save()
            reload()

    def on_export(_):
        f = image.get_file()
        if f is None or not comps:
            Gimp.message("Enregistrez l'image et créez au moins une composition.")
            return
        folder = os.path.splitext(f.get_path())[0] + "-compositions"
        os.makedirs(folder, exist_ok=True)
        # chaque composition sur une copie : l'image ouverte et son historique
        # ne sont pas touchés
        failed = []
        for n, st in comps.items():
            copy = image.duplicate()
            try:
                comp_apply(image, st, target=copy)
                if not export_image(copy, free_path(folder, re.sub(r"[^\w.\- ]", "_", n), "png"),
                                    "png", 100):
                    failed.append(n)
            finally:
                copy.delete()
        if failed:
            Gimp.message("Compositions non exportées : %s" % ", ".join(failed))
        if len(failed) < len(comps):
            Gimp.message("Compositions exportées dans " + folder)

    for lab, cb in (("Nouvelle", on_new), ("Mettre à jour", on_update), ("Appliquer", on_apply),
                    ("Supprimer", on_delete), ("Exporter tout", on_export)):
        b = Gtk.Button(label=lab)
        b.connect("clicked", cb)
        row.pack_start(b, True, True, 0)
    view.connect("row-activated", lambda *a: on_apply(None))
    reload()
    dlg.show_all()
    dlg.run()
    dlg.destroy()
    return None


class ChopGimpWeb(Gimp.PlugIn):
    def do_query_procedures(self):
        return list(PROCS)

    def do_create_procedure(self, name):
        label, menu = PROCS[name]
        p = Gimp.ImageProcedure.new(self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        p.set_image_types("*")
        p.set_menu_label(label)
        # 3.32.0 : None = placé par tools/build_menus.py (Fichier > Exporter,
        # Générer, Automatisation ; Fenêtres)
        if menu:
            p.add_menu_path(menu)
        p.set_documentation(label.rstrip("…"), label.rstrip("…"), name)
        p.set_attribution("ChopGimp", "ChopGimp", "2026")
        p.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE |
                               Gimp.ProcedureSensitivityMask.DRAWABLES |
                               Gimp.ProcedureSensitivityMask.NO_DRAWABLES |
                               (Gimp.ProcedureSensitivityMask.NO_IMAGE if name == "chopgimp-batch" else 0))
        return p

    def run(self, procedure, run_mode, image, drawables, config, data):
        name = procedure.get_name()
        interactive = run_mode == Gimp.RunMode.INTERACTIVE
        msg = None
        if name == "chopgimp-export-web":
            msg = export_web(image) if interactive else "Fenêtre interactive."
        elif name == "chopgimp-generate-assets":
            msg = generate_assets(image, quiet=not interactive)
        elif name == "chopgimp-generator-toggle":
            on = not get_parasite_json(image, GEN_PARASITE, False)
            set_parasite_json(image, GEN_PARASITE, on)
            Gimp.message("Génération des ressources à chaque enregistrement : %s" %
                         ("activée" if on else "désactivée"))
        elif name == "chopgimp-batch":
            opts = batch_dialog() if interactive else None
            if opts is None:
                return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, GLib.Error())
            batch_run(opts)
        else:
            msg = layer_comps(image) if interactive else None
        if msg == "cancel":
            return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, GLib.Error())
        return fail(procedure, msg) if msg else ok(procedure)


if __name__ == "__main__":
    Gimp.main(ChopGimpWeb.__gtype__, sys.argv)
