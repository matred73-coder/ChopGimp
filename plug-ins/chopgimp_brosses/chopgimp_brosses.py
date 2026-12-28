#!/usr/bin/env python3
"""ChopGimp — Importer des brosses : Photoshop (.abr), Procreate (.brush,
.brushset), GIMP (.gbr, .gih, .vbr), MyPaint (.myb), seules ou en .zip.

Les réglages Photoshop et Procreate (espacement, angle, pression, hasard,
dispersion, texture, flux, mode) deviennent un préréglage du Pinceau : voir
convert.py. Rien n'est écrasé : un pack déjà présent est importé sous un
autre nom. Les fichiers d'origine ne sont pas modifiés.
"""
import collections
import os
import sys
import tempfile
import zipfile

import gi
gi.require_version("Gimp", "3.0")
from gi.repository import Gimp, GLib, GObject

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from chopgimp_common import dialog_box, fail, ok, pdb_run

PROC = "chopgimp-brushes-import"
CONVERT = (".abr", ".brush", ".brushset")
GIMP_EXT = (".gbr", ".gih", ".vbr")
MYPAINT = ".myb"
ALL_EXT = CONVERT + GIMP_EXT + (MYPAINT, ".zip")
MAX_FILE = 2 * 1024 ** 3          # un fichier de pack dans un .zip


def load_gray(data):
    """PNG → tableau uint8 (gris ; la transparence compte pour du noir)."""
    import numpy as np
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    loader = GdkPixbuf.PixbufLoader()
    loader.write(data)
    loader.close()
    pb = loader.get_pixbuf()
    w, h, n, stride = (pb.get_width(), pb.get_height(), pb.get_n_channels(),
                       pb.get_rowstride())
    raw = np.frombuffer(pb.get_pixels(), np.uint8)
    # la dernière ligne peut être plus courte que rowstride
    raw = np.concatenate([raw, np.zeros(max(0, h * stride - raw.size), np.uint8)])
    a = raw[:h * stride].reshape(h, stride)[:, :w * n].reshape(h, w, n).astype(np.float32)
    v = 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]
    if n == 4:
        v = v * a[..., 3] / 255.0
    return (v + 0.5).astype(np.uint8)


class Result:
    def __init__(self):
        self.packs = []            # (nom, nombre)
        self.names = []            # préréglages créés
        self.copied = 0            # brosses GIMP et MyPaint copiées
        self.lost = collections.OrderedDict()   # réglage → [brosses]
        self.errors = []           # (nom, message)
        self.files = []


def unique_dir(parent, name):
    path, i = os.path.join(parent, name), 2
    while os.path.exists(path):
        path = os.path.join(parent, "%s (%d)" % (name, i))
        i += 1
    return path


def import_pack(path, label, res):
    import convert
    if path.lower().endswith(".abr"):
        with open(path, "rb") as f:
            brushes, bad = convert.read_abr(f.read())
    else:
        brushes, bad = convert.read_procreate(path, load_gray)
    res.errors += bad
    if not brushes:
        if not bad:
            res.errors.append((label, "aucune brosse trouvée"))
        return
    w = convert.Writer(Gimp.directory(), label)
    n = 0
    for i, b in enumerate(brushes):
        Gimp.progress_update(i / len(brushes))
        try:
            res.names.append(w.add(b))
            n += 1
        except OSError:                       # disque plein, droits : inutile de continuer
            raise
        except Exception as e:
            res.errors.append((b.name, str(e) or type(e).__name__))
            continue
        for what in dict.fromkeys(b.lost):
            res.lost.setdefault(what, []).append(b.name)
    res.files += w.files
    res.packs.append((w.label, n))


def copy_plain(items, label, res):
    """items : [(nom de fichier, octets)] de brosses GIMP ou MyPaint."""
    import convert
    for ext, parent in ((GIMP_EXT, os.path.join(Gimp.directory(), "brushes")),
                        ((MYPAINT, "_prev.png"),
                         os.path.join(GLib.get_home_dir(), ".mypaint", "brushes"))):
        mine = [(n, d) for n, d in items if n.lower().endswith(ext)]
        if not any(not n.lower().endswith("_prev.png") for n, _d in mine):
            continue
        folder = unique_dir(parent, convert.file_name(label))
        os.makedirs(folder)
        for n, d in mine:
            out = os.path.join(folder, n)
            if os.path.exists(out):           # même nom dans deux sous-dossiers
                stem, e = os.path.splitext(n)
                i = 2
                while os.path.exists(out):
                    out = os.path.join(folder, "%s (%d)%s" % (stem, i, e))
                    i += 1
            with open(out, "wb") as f:
                f.write(d)
            res.files.append(out)
            res.copied += not n.lower().endswith("_prev.png")


def import_zip(path, label, res):
    plain, seen = [], 0
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            # seul le nom de fichier sert : un chemin piégé ne sort pas du dossier
            base = os.path.basename(info.filename.replace("\\", "/"))
            low = base.lower()
            if info.is_dir() or not base or base.startswith("._") or \
                    info.filename.startswith("__MACOSX") or info.file_size > MAX_FILE:
                continue
            if low.endswith(CONVERT):
                seen += 1
                with tempfile.TemporaryDirectory(prefix="chopgimp-brosses-") as tmp:
                    out = os.path.join(tmp, "pack" + os.path.splitext(low)[1])
                    with z.open(info) as src, open(out, "wb") as dst:
                        while True:
                            block = src.read(1 << 20)
                            if not block:
                                break
                            dst.write(block)
                    one(out, os.path.splitext(base)[0], res)
            elif low.endswith(GIMP_EXT + (MYPAINT, "_prev.png")):
                try:
                    plain.append((base, z.read(info)))
                except Exception as e:
                    res.errors.append((base, str(e) or type(e).__name__))
                    seen += 1
    if plain:
        copy_plain(plain, label, res)
    if not seen and not plain:
        res.errors.append((os.path.basename(path), "aucune brosse dans ce .zip"))


def one(path, label, res):
    import convert
    low = path.lower()
    try:
        if low.endswith(".zip"):
            import_zip(path, label, res)
        elif low.endswith(CONVERT):
            import_pack(path, label, res)
        else:
            res.errors.append((os.path.basename(path), "format non reconnu"))
    except (convert.ImportError_, OSError) as e:
        res.errors.append((label, str(e) or type(e).__name__))
    except Exception as e:
        # fichier tronqué, compression inconnue, zip chiffré… : seul ce fichier
        # est perdu, les autres sont importés et le compte rendu s'affiche
        if isinstance(e, RuntimeError) and "password" in str(e):
            why = "archive protégée par un mot de passe"
        else:
            why = "fichier abîmé ou illisible (%s)" % (str(e) or type(e).__name__)
        res.errors.append((label, why))


def do_import(paths):
    res = Result()
    Gimp.progress_init("Importation des brosses…")
    plain = []
    for p in paths:
        label = os.path.splitext(os.path.basename(p))[0]
        if p.lower().endswith(GIMP_EXT + (MYPAINT,)):
            try:
                with open(p, "rb") as f:
                    plain.append((os.path.basename(p), f.read()))
                prev = p[:-4] + "_prev.png"
                if p.lower().endswith(MYPAINT) and os.path.exists(prev):
                    with open(prev, "rb") as f:
                        plain.append((os.path.basename(prev), f.read()))
            except OSError as e:
                res.errors.append((label, str(e)))
        else:
            one(p, label, res)
    if plain:
        copy_plain(plain, "Brosses importées", res)
    # relit tout en gardant la brosse en cours et sa taille ; absente avant la 4.5.13
    res.reloaded = Gimp.get_pdb().procedure_exists("chopgimp-brushes-refresh")
    if res.reloaded:
        pdb_run("chopgimp-brushes-refresh")
    else:
        for proc in ("gimp-brushes-refresh", "gimp-dynamics-refresh", "gimp-patterns-refresh"):
            pdb_run(proc)
    Gimp.progress_end()
    return res


def report(res):
    lines = ["%s : %d brosse%s avec leurs réglages" % (n, c, "s" if c > 1 else "")
             for n, c in res.packs]
    if res.copied:
        lines.append("%d brosse(s) GIMP ou MyPaint copiée(s)" % res.copied)
    if not lines:
        lines.append("Aucune brosse importée.")
    if res.lost:
        lines += ["", "Réglages sans équivalent, laissés de côté :"]
        lines += ["  • %s : %d brosse%s" % (k, len(v), "s" if len(v) > 1 else "")
                  for k, v in sorted(res.lost.items(), key=lambda kv: -len(kv[1]))]
    if res.errors:
        lines += ["", "Non importées :"]
        lines += ["  • %s : %s" % e for e in res.errors[:12]]
        if len(res.errors) > 12:
            lines.append("  • et %d autres" % (len(res.errors) - 12))
    if (res.packs or res.copied) and not res.reloaded:
        lines += ["", "Relancez ChopGimp pour les voir, puis ouvrez Fenêtres > "
                      "Fenêtres ancrables > Préréglages d'outils."]
    return "\n".join(lines)


def choose():
    gi.require_version("GimpUi", "3.0")
    gi.require_version("Gtk", "3.0")
    from gi.repository import GimpUi, Gtk
    GimpUi.init(PROC)
    dlg = Gtk.FileChooserDialog(title="Importer des brosses",
                                action=Gtk.FileChooserAction.OPEN)
    dlg.add_buttons("_Annuler", Gtk.ResponseType.CANCEL, "_Importer", Gtk.ResponseType.OK)
    dlg.set_default_response(Gtk.ResponseType.OK)
    dlg.set_select_multiple(True)
    for title, exts in (("Toutes les brosses", ALL_EXT),
                        ("Photoshop (*.abr)", (".abr",)),
                        ("Procreate (*.brush, *.brushset)", (".brush", ".brushset")),
                        ("GIMP (*.gbr, *.gih, *.vbr)", GIMP_EXT),
                        ("MyPaint (*.myb)", (MYPAINT,)),
                        ("Archives (*.zip)", (".zip",))):
        flt = Gtk.FileFilter()
        flt.set_name(title)
        for e in exts:
            flt.add_pattern("*" + e)
            flt.add_pattern("*" + e.upper())
        dlg.add_filter(flt)
    paths = dlg.get_filenames() if dlg.run() == Gtk.ResponseType.OK else []
    dlg.destroy()
    while Gtk.events_pending():
        Gtk.main_iteration()
    return paths


def show_report(text):
    from gi.repository import GimpUi, Gtk
    dlg = GimpUi.Dialog(title="Brosses importées", role=PROC)
    dlg.add_button("_Fermer", Gtk.ResponseType.CLOSE)
    scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
    scroll.set_size_request(520, 300)
    label = Gtk.Label(label=text, xalign=0.0, yalign=0.0, selectable=True, wrap=True)
    scroll.add(label)
    dialog_box(dlg).pack_start(scroll, True, True, 0)
    dlg.show_all()
    dlg.run()
    dlg.destroy()


class ChopGimpBrosses(Gimp.PlugIn):
    def do_set_i18n(self, name):
        return False

    def do_query_procedures(self):
        return [PROC]

    def do_create_procedure(self, name):
        p = Gimp.Procedure.new(self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        p.set_menu_label("Importer des _brosses…")
        p.add_menu_path("<Image>/Edit")
        p.add_menu_path("<Brushes>")
        p.set_documentation("Importer des brosses Photoshop, Procreate, GIMP ou MyPaint",
                            __doc__.strip().split("\n\n")[1].replace("\n", " "), name)
        p.set_attribution("ChopGimp", "ChopGimp", "2026")
        rw = GObject.ParamFlags.READWRITE
        p.add_enum_argument("run-mode", "Mode", "Mode d'exécution", Gimp.RunMode,
                            Gimp.RunMode.INTERACTIVE, rw)
        p.add_string_argument("files", "Fichiers",
                              "Chemins des fichiers, un par ligne (mode non interactif)",
                              "", rw)
        p.add_string_return_value("report", "Rapport", "Compte rendu", "", rw)
        return p

    def run(self, procedure, config, data):
        interactive = config.get_property("run-mode") == Gimp.RunMode.INTERACTIVE
        try:
            import numpy                                        # noqa: F401
        except ImportError:
            return fail(procedure, "Importer des brosses : le module numpy est absent.")
        paths = [p for p in (config.get_property("files") or "").split("\n") if p.strip()]
        if interactive and not paths:
            paths = choose()
            if not paths:
                return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, GLib.Error())
        if not paths:
            return fail(procedure, "Importer des brosses : aucun fichier.")
        try:
            res = do_import(paths)
        except Exception as e:
            return fail(procedure, "Importer des brosses : %s" % e)
        text = report(res)
        if interactive:
            show_report(text)
        elif not res.packs and not res.copied:
            return fail(procedure, text)
        ret = ok(procedure)
        ret.remove(1)
        ret.insert(1, text)
        return ret


if __name__ == "__main__":
    Gimp.main(ChopGimpBrosses.__gtype__, sys.argv)
