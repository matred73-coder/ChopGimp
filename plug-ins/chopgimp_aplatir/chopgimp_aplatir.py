#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ChopGimp — Fichier > Aplatir des affiches PDF… (4.5.4)

Reprise en greffon de l'outil aplatir-affiches.sh : chaque PDF d'un dossier
(sous-dossiers compris, même arborescence en sortie) est réécrit par
Ghostscript, calques visibles fusionnés, calques masqués supprimés
(-dPrinted=false), texte en tracés ou page en image, à l'échelle voulue
avec une marge blanche. Les originaux ne sont jamais modifiés ; la sortie
(« aplaties », sinon aplaties-2, -3…) porte le marqueur .aplatir-affiches
et n'est jamais retraitée. Un rapport.txt y est écrit (même contenu que le
script), affiché à la fin.

Ghostscript : bibliothèque libgs du paquet par ctypes (pas de commande
« gs »), une instance par fichier. Taille (CropBox) et polices non incluses :
Poppler (gi.repository.Poppler).
"""
import ctypes
import ctypes.util
import os
import sys

import gi
gi.require_version("Gimp", "3.0")
gi.require_version("GimpUi", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gimp, GimpUi, Gio, GLib, GObject, Gtk

try:
    gi.require_version("Poppler", "0.18")
    from gi.repository import Poppler
except (ValueError, ImportError):
    Poppler = None

from chopgimp_common import fail, dialog_box

PROC = "chopgimp-pdf-flatten"
LABEL = "Aplatir des affiches PDF…"
MARQUE = ".aplatir-affiches"
MAX_OUVERTS = 20          # « Ouvrir les résultats » : au plus 20 documents
INDISPONIBLE = ("Aplatir des affiches PDF : indisponible — la bibliothèque "
                "Ghostscript (libgs) est introuvable sur ce système.")


# ─── Ghostscript (libgs) ────────────────────────────────────────────────

_GS = None


def libgs():
    """Bibliothèque Ghostscript du paquet, ou None."""
    global _GS
    if _GS is None:
        _GS = False
        for name in ("libgs.so.10", "libgs.so", "libgs-10.dll", "gsdll64.dll",
                     ctypes.util.find_library("gs") or ""):
            if not name:
                continue
            try:
                _GS = ctypes.CDLL(name)
                break
            except OSError:
                continue
    return _GS or None


_OUT = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_char), ctypes.c_int)
_IN = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_char), ctypes.c_int)


def gs_run(args):
    """Lance Ghostscript avec args (chaînes, sans argv[0]) dans une instance
    neuve. → (réussi, messages d'erreur)."""
    lib = libgs()
    err, out = [], []

    def w_err(_h, s, n):
        err.append(ctypes.string_at(s, n))
        return n

    def w_out(_h, s, n):
        out.append(ctypes.string_at(s, n))
        return n

    cb_in, cb_out, cb_err = _IN(lambda _h, _s, _n: 0), _OUT(w_out), _OUT(w_err)
    inst = ctypes.c_void_p()
    if lib.gsapi_new_instance(ctypes.byref(inst), None) < 0:
        return False, "Ghostscript : démarrage impossible\n"
    raw = [b"gs"] + [os.fsencode(a) if isinstance(a, str) else a for a in args]
    argv = (ctypes.c_char_p * len(raw))(*raw)
    code = -1
    try:
        lib.gsapi_set_stdio(inst, cb_in, cb_out, cb_err)
        lib.gsapi_set_arg_encoding(inst, 1)          # UTF-8
        code = lib.gsapi_init_with_args(inst, len(raw), argv)
        code2 = lib.gsapi_exit(inst)
        if code in (0, -101):                         # -101 : gs_error_Quit
            code = code2 if code2 not in (0, -101) else 0
    except Exception as e:                            # noqa: BLE001
        err.append(("%s\n" % e).encode())
    finally:
        lib.gsapi_delete_instance(inst)
    reussi = code == 0
    msg = b"".join(err + ([] if reussi else out)).decode("utf-8", "replace")
    if not reussi and not msg.strip():
        msg = "Ghostscript : erreur %d\n" % code
    return reussi, msg


# ─── lecture du PDF (Poppler) ───────────────────────────────────────────

def pdf_infos(path):
    """→ (largeur, hauteur en points de la CropBox de la 1re page,
    polices non incluses triées) ou None si le PDF est illisible."""
    if Poppler is None:
        return None
    try:
        doc = Poppler.Document.new_from_file(Gio.File.new_for_path(path).get_uri(), None)
        page = doc.get_page(0)
        if page is None:
            return None
        r = page.get_crop_box()
        w, h = abs(r.x2 - r.x1), abs(r.y2 - r.y1)
        if w <= 0 or h <= 0:
            w, h = page.get_size()
        manquantes = set()
        try:
            res = Poppler.FontInfo.new(doc).scan(doc.get_n_pages())
            it = res[1] if isinstance(res, tuple) else None
            while it is not None:
                if not it.is_embedded():
                    manquantes.add(it.get_name() or "[none]")
                if not it.next():
                    break
        except Exception:                             # noqa: BLE001
            pass
        return w, h, sorted(manquantes)
    except Exception:                                 # noqa: BLE001
        return None


# ─── traitement (logique de aplatir-affiches.sh) ────────────────────────

def g(v):
    return "%g" % v


def mm(p):
    return "%.0f" % (p * 25.4 / 72)


def lister(src, recursif):
    """PDF du dossier (sous-dossiers compris si recursif), sauf les dossiers
    de sortie précédents (marqueur .aplatir-affiches)."""
    fichiers = []
    for racine, dirs, files in os.walk(src):
        if os.path.exists(os.path.join(racine, MARQUE)):
            dirs[:] = []
            continue
        for f in files:
            p = os.path.join(racine, f)
            if f.lower().endswith(".pdf") and os.path.isfile(p) and not os.path.islink(p):
                fichiers.append(p)
        if not recursif:
            dirs[:] = []
    return sorted(fichiers)


def dossier_sortie(src, nom):
    out, i = os.path.join(src, nom), 2
    while os.path.lexists(out):
        out, i = os.path.join(src, "%s-%d" % (nom, i)), i + 1
    return out


def aplatir(o, progress=True):
    """o : dict (src, recursif, mode, dpi, qualite, echelle, marge, nom,
    suffixe). → (dossier de sortie, nb OK, nb échecs, [fichiers créés])
    ou lève ValueError (message pour l'utilisateur)."""
    src = os.path.abspath(o["src"])
    if not os.path.isdir(src):
        raise ValueError("Dossier introuvable : %s" % src)
    if o["echelle"] <= 0:
        raise ValueError("L'échelle doit être positive.")
    nom = (o["nom"].strip().replace("/", "-") or "aplaties")
    suffixe = o["suffixe"].replace("/", "-")
    mode, qualite = o["mode"], o["qualite"]

    out = dossier_sortie(src, nom)
    os.makedirs(out)
    open(os.path.join(out, MARQUE), "w").close()       # marque : jamais retraité
    rapport = os.path.join(out, "rapport.txt")
    entete = "Aplatissement : %s%s · photos : %s · échelle : %s %% · marge : %s mm%s\n" % (
        mode, " (%d dpi)" % o["dpi"] if mode == "image" else "", qualite,
        g(o["echelle"]), g(o["marge"]), " · suffixe : %s" % suffixe if suffixe else "")
    lignes = [entete, "Source : %s\n" % src, "\n"]

    s = float("%.6f" % (o["echelle"] / 100))
    m_pt = float("%.3f" % (o["marge"] * 72 / 25.4))
    preset = "/ebook" if qualite == "ecran" else "/prepress"

    fichiers = lister(src, o["recursif"])
    total = len(fichiers)
    if total == 0:
        import shutil
        shutil.rmtree(out, ignore_errors=True)
        raise ValueError("Aucun PDF dans %s" % src)

    erreurs, crees = [], []
    nok = nko = npol = 0
    for n, f in enumerate(fichiers, 1):
        rel = os.path.relpath(f, src)
        dest = os.path.join(out, os.path.splitext(rel)[0] + suffixe + ".pdf")
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if progress:
            Gimp.progress_set_text("%d / %d : %s" % (n, total, rel))
            Gimp.progress_update((n - 1) / total)

        infos = pdf_infos(f)
        if infos is None:
            lignes.append("ÉCHEC  %s  (PDF illisible)\n" % rel)
            nko += 1
            continue
        w, h, manquantes = infos
        nw = float("%.3f" % (w * s + 2 * m_pt))
        nh = float("%.3f" % (h * s + 2 * m_pt))
        if mode == "image":
            dev = ["-sDEVICE=pdfimage24", "-r%d" % o["dpi"]]
        else:
            dev = ["-sDEVICE=pdfwrite", "-dNoOutputFonts", "-dPDFSETTINGS=" + preset,
                   "-dCompatibilityLevel=1.6"]
        # -dPrinted=false : état « affichage » des calques, les calques masqués disparaissent ;
        # -dPreserveMarkedContent=false : sans lui, pdfwrite (gs 10) recopie le contenu masqué
        # dans un calque OCG éteint au lieu de le supprimer
        args = ["-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-dAutoRotatePages=/None", "-dUseCropBox",
                "-dPrinted=false", "-dPreserveMarkedContent=false"] + dev + [
                "-sOutputFile=" + dest.replace("%", "%%"),   # % = modèle de page pour gs
                "-dFIXEDMEDIA", "-dDEVICEWIDTHPOINTS=%.3f" % nw, "-dDEVICEHEIGHTPOINTS=%.3f" % nh,
                "-c", "<</BeginPage {%.3f %.3f translate %.6f %.6f scale}>> setpagedevice"
                % (m_pt, m_pt, s, s), "-f", f]
        reussi, msg = gs_run(args)
        if reussi and os.path.isfile(dest) and os.path.getsize(dest) > 0:
            ligne = "OK     %s  (%s × %s mm → %s × %s mm)" % (rel, mm(w), mm(h), mm(nw), mm(nh))
            if manquantes:
                ligne += "  ⚠ polices non incluses, remplacées : %s " % " ".join(manquantes)
                npol += 1
            nok += 1
            crees.append(dest)
        else:
            if os.path.exists(dest):
                os.remove(dest)
            ligne = "ÉCHEC  %s  (détail dans rapport.txt.err)" % rel
            nko += 1
        if msg.strip():
            erreurs.append(msg if msg.endswith("\n") else msg + "\n")
        lignes.append(ligne + "\n")
    if progress:
        Gimp.progress_update(1.0)

    if erreurs:
        with open(rapport + ".err", "w", encoding="utf-8") as fe:
            fe.write("".join(erreurs))
    lignes.append("\nTerminé : %d aplatie(s), %d échec(s), %d avec polices remplacées.\n"
                  "Résultats : %s\n" % (nok, nko, npol, out))
    with open(rapport, "w", encoding="utf-8") as fr:
        fr.write("".join(lignes))
    return out, nok, nko, crees


# ─── fenêtre (reprise de options-fenetre.py) ────────────────────────────

def fenetre(config):
    """Fenêtre d'options, préremplie par config. → dict d'options ou None."""
    GimpUi.init("chopgimp_aplatir")
    dlg = GimpUi.Dialog(title="Aplatir des affiches PDF", role=PROC, modal=True)
    dlg.set_default_size(560, -1)
    dlg.add_button("_Annuler", Gtk.ResponseType.CANCEL)
    okb = dlg.add_button("_Aplatir", Gtk.ResponseType.OK)
    okb.get_style_context().add_class("suggested-action")
    dlg.set_default_response(Gtk.ResponseType.OK)

    gr = Gtk.Grid(column_spacing=12, row_spacing=10)
    dialog_box(dlg).pack_start(gr, True, True, 0)
    r = [0]

    def titre(texte):
        lab = Gtk.Label(xalign=0)
        lab.set_markup("<b>%s</b>" % GLib.markup_escape_text(texte))
        gr.attach(lab, 0, r[0], 2, 1)
        r[0] += 1

    def ligne(nom, widget, aide=None):
        gr.attach(Gtk.Label(label=nom, xalign=0), 0, r[0], 1, 1)
        gr.attach(widget, 1, r[0], 1, 1)
        if aide:
            widget.set_tooltip_text(aide)
        r[0] += 1

    def seul(widget, col=1, large=1):
        gr.attach(widget, col, r[0], large, 1)
        r[0] += 1

    get = config.get_property
    titre("Affiches")
    dossier = Gtk.FileChooserButton(title="Dossier des affiches PDF",
                                    action=Gtk.FileChooserAction.SELECT_FOLDER)
    dossier.set_hexpand(True)
    f0 = get("folder")
    if f0 is not None and f0.get_path() and os.path.isdir(f0.get_path()):
        dossier.set_filename(f0.get_path())
    ligne("Dossier", dossier)
    sous = Gtk.CheckButton(label="Inclure les sous-dossiers (même arborescence en sortie)")
    sous.set_active(get("recursive"))
    seul(sous)

    titre("Aplatissement")
    traces = Gtk.RadioButton.new_with_label(None, "Texte en tracés — net à toute taille (recommandé)")
    image = Gtk.RadioButton.new_with_label_from_widget(traces, "Image — chaque page devient une image")
    image.set_active(get("mode") == "image")
    seul(traces, 0, 2)
    seul(image, 0, 2)
    dpi = Gtk.ComboBoxText()
    for v, t in (("300", "300 dpi — impression"), ("150", "150 dpi — écran, léger"),
                 ("600", "600 dpi — grand format")):
        dpi.append(v, t)
    if not dpi.set_active_id(str(get("dpi"))):
        dpi.append(str(get("dpi")), "%d dpi" % get("dpi"))
        dpi.set_active_id(str(get("dpi")))
    ligne("Résolution de l'image", dpi)
    image.connect("toggled", lambda b: dpi.set_sensitive(b.get_active()))
    dpi.set_sensitive(image.get_active())
    qualite = Gtk.ComboBoxText()
    qualite.append("impression", "Impression — photos intactes")
    qualite.append("ecran", "Écran — photos réduites, fichiers plus légers")
    qualite.set_active_id(get("quality"))
    ligne("Qualité des photos", qualite)
    seul(Gtk.Label(label="Les calques masqués disparaissent ; les visibles sont fusionnés.",
                   xalign=0, sensitive=False), 0, 2)

    titre("Taille (proportions toujours gardées)")
    echelle = Gtk.SpinButton.new_with_range(1, 1000, 5)
    echelle.set_value(get("scale"))
    ligne("Échelle (%)", echelle, "100 % = taille d'origine")
    marge = Gtk.SpinButton.new_with_range(0, 500, 1)
    marge.set_digits(1)
    marge.set_value(get("margin"))
    ligne("Marge blanche autour (mm)", marge, "Ajoutée après l'échelle, sur chaque bord")

    titre("Sortie")
    nom = Gtk.Entry(text=get("output-name") or "aplaties")
    ligne("Dossier de sortie", nom, "Créé dans le dossier des affiches ; jamais écrasé (aplaties-2…)")
    suff_case = Gtk.CheckButton(label="Ajouter un suffixe au nom des fichiers")
    suff_case.set_active(bool(get("suffix")))
    suff = Gtk.Entry(text=get("suffix") or "-aplatie", sensitive=suff_case.get_active())
    suff_case.connect("toggled", lambda b: suff.set_sensitive(b.get_active()))
    gr.attach(suff_case, 0, r[0], 1, 1)
    seul(suff)
    exemple = Gtk.Label(xalign=0, sensitive=False)
    seul(exemple)

    def maj_exemple(*_):
        sx = suff.get_text() if suff_case.get_active() else ""
        exemple.set_text("Exemple : affiche.pdf → affiche%s.pdf" % sx.replace("/", "-"))
    suff.connect("changed", maj_exemple)
    suff_case.connect("toggled", maj_exemple)
    maj_exemple()
    ouvrir = Gtk.CheckButton(label="Ouvrir les résultats dans ChopGimp")
    ouvrir.set_active(get("open-results"))
    ouvrir.set_tooltip_text("Au plus %d documents" % MAX_OUVERTS)
    seul(ouvrir, 0, 2)
    dlg.show_all()

    o = None
    while dlg.run() == Gtk.ResponseType.OK:
        d = dossier.get_filename()
        if not d:
            m = Gtk.MessageDialog(transient_for=dlg, modal=True, message_type=Gtk.MessageType.WARNING,
                                  buttons=Gtk.ButtonsType.OK, text="Choisissez le dossier des affiches.")
            m.run()
            m.destroy()
            continue
        o = {"src": d, "recursif": sous.get_active(),
             "mode": "image" if image.get_active() else "traces",
             "dpi": int(dpi.get_active_id()), "qualite": qualite.get_active_id(),
             "echelle": echelle.get_value(), "marge": marge.get_value(),
             "nom": nom.get_text(),
             "suffixe": suff.get_text() if suff_case.get_active() else "",
             "ouvrir": ouvrir.get_active()}
        break
    dlg.destroy()
    if o:   # mémorisé pour la prochaine fois
        for k, v in (("folder", Gio.File.new_for_path(o["src"])), ("recursive", o["recursif"]),
                     ("mode", o["mode"]), ("dpi", o["dpi"]), ("quality", o["qualite"]),
                     ("scale", o["echelle"]), ("margin", o["marge"]), ("output-name", o["nom"]),
                     ("suffix", o["suffixe"]), ("open-results", o["ouvrir"])):
            config.set_property(k, v)
    return o


def montrer_rapport(path):
    GimpUi.init("chopgimp_aplatir")
    dlg = GimpUi.Dialog(title="Rapport", role=PROC + "-rapport", modal=True)
    dlg.add_button("_Fermer", Gtk.ResponseType.CLOSE)
    dlg.set_default_size(760, 420)
    sw = Gtk.ScrolledWindow(hexpand=True, vexpand=True)
    tv = Gtk.TextView(editable=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
    tv.get_buffer().set_text(open(path, encoding="utf-8").read())
    sw.add(tv)
    dialog_box(dlg).pack_start(sw, True, True, 0)
    dlg.show_all()
    dlg.run()
    dlg.destroy()


def ouvrir_resultats(crees):
    for p in crees[:MAX_OUVERTS]:
        try:
            im = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(p))
            if im:
                Gimp.Display.new(im)
        except Exception as e:                        # noqa: BLE001
            Gimp.message("Ouverture impossible : %s (%s)" % (p, e))
    if len(crees) > MAX_OUVERTS:
        Gimp.message("%d résultats : seuls les %d premiers ont été ouverts."
                     % (len(crees), MAX_OUVERTS))


# ─── procédure ──────────────────────────────────────────────────────────

def run(procedure, config, data):
    interactive = config.get_property("run-mode") == Gimp.RunMode.INTERACTIVE
    if libgs() is None or Poppler is None:
        if interactive:
            Gimp.message(INDISPONIBLE)
        return fail(procedure, INDISPONIBLE)
    if interactive:
        o = fenetre(config)
        if o is None:
            return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, GLib.Error())
    else:
        f = config.get_property("folder")
        if f is None or not f.get_path():
            return fail(procedure, "Aucun dossier indiqué (paramètre folder).")
        get = config.get_property
        o = {"src": f.get_path(), "recursif": get("recursive"), "mode": get("mode"),
             "dpi": get("dpi"), "qualite": get("quality"), "echelle": get("scale"),
             "marge": get("margin"), "nom": get("output-name") or "aplaties",
             "suffixe": get("suffix") or "", "ouvrir": get("open-results")}
    Gimp.progress_init("Aplatissement des affiches")
    try:
        out, nok, nko, crees = aplatir(o)
    except (ValueError, OSError) as e:
        if interactive:
            Gimp.message(str(e))
        return fail(procedure, str(e))
    finally:
        Gimp.progress_end()
    if o["ouvrir"] and crees:
        ouvrir_resultats(crees)
    if interactive:
        montrer_rapport(os.path.join(out, "rapport.txt"))
    return Gimp.ValueArray.new_from_values([
        GObject.Value(Gimp.PDBStatusType, Gimp.PDBStatusType.SUCCESS),
        GObject.Value(GObject.TYPE_STRING, out),
        GObject.Value(GObject.TYPE_INT, nok),
        GObject.Value(GObject.TYPE_INT, nko)])


class ChopGimpAplatir(Gimp.PlugIn):
    def do_query_procedures(self):
        return [PROC]

    def do_set_i18n(self, name):
        return False

    def do_create_procedure(self, name):
        p = Gimp.Procedure.new(self, name, Gimp.PDBProcType.PLUGIN, run, None)
        p.set_menu_label(LABEL)
        # pas de chemin : placé par tools/build_menus.py (Fichier)
        p.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.ALWAYS)
        p.set_documentation("Aplatir un dossier d'affiches PDF",
                            "Calques visibles fusionnés, calques masqués supprimés, texte en "
                            "tracés ou page en image, échelle et marge ; originaux intacts, "
                            "sortie dans un sous-dossier jamais écrasé, avec rapport.txt.", name)
        p.set_attribution("ChopGimp", "ChopGimp", "2026")
        P = GObject.ParamFlags.READWRITE
        p.add_enum_argument("run-mode", "Run mode", "Run mode", Gimp.RunMode,
                            Gimp.RunMode.INTERACTIVE, P)
        p.add_file_argument("folder", "_Dossier", "Dossier des affiches PDF",
                            Gimp.FileChooserAction.SELECT_FOLDER, True, None, P)
        p.add_boolean_argument("recursive", "_Sous-dossiers", "Inclure les sous-dossiers", True, P)
        mode = Gimp.Choice.new()
        mode.add("traces", 0, "Texte en tracés", "")
        mode.add("image", 1, "Image", "")
        p.add_choice_argument("mode", "_Aplatissement", "traces ou image", mode, "traces", P)
        p.add_int_argument("dpi", "_Résolution", "Résolution du mode image (dpi)",
                           36, 2400, 300, P)
        qual = Gimp.Choice.new()
        qual.add("impression", 0, "Impression — photos intactes", "")
        qual.add("ecran", 1, "Écran — photos réduites à 150 dpi", "")
        p.add_choice_argument("quality", "_Qualité des photos", "impression ou ecran", qual,
                              "impression", P)
        p.add_double_argument("scale", "É_chelle (%)", "Taille en % de l'original",
                              1.0, 1000.0, 100.0, P)
        p.add_double_argument("margin", "_Marge (mm)", "Blanc ajouté autour, après l'échelle",
                              0.0, 500.0, 0.0, P)
        p.add_string_argument("output-name", "Dossier de _sortie",
                              "Sous-dossier créé (jamais écrasé : -2, -3…)", "aplaties", P)
        p.add_string_argument("suffix", "Su_ffixe", "Ajouté au nom des fichiers (vide : aucun)",
                              "", P)
        p.add_boolean_argument("open-results", "_Ouvrir les résultats",
                               "Ouvrir les PDF aplatis dans ChopGimp", False, P)
        p.add_string_return_value("output-folder", "Sortie", "Dossier de sortie créé", "", P)
        p.add_int_return_value("n-ok", "Aplatis", "PDF aplatis", 0, 1 << 30, 0, P)
        p.add_int_return_value("n-failed", "Échecs", "PDF en échec", 0, 1 << 30, 0, P)
        return p


if __name__ == "__main__":
    Gimp.main(ChopGimpAplatir.__gtype__, sys.argv)
