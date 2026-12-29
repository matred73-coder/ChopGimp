#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#   PhotoGIMP Pro — Multi-Page PDF Export
#   Export layers as multi-page PDF
import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp
gi.require_version('GimpUi', '3.0')
from gi.repository import GimpUi
gi.require_version('Gegl', '0.4')
from gi.repository import Gegl
from gi.repository import GObject, GLib
import sys, os

MAX_PAGES = 350   # limite de file-pdf-export-multi


def free_path(path):
    """Chemin libre : « nom (2).ext » si le fichier existe (jamais écrasé)."""
    base, ext = os.path.splitext(path)
    i = 2
    while os.path.lexists(path):
        path = "%s (%d)%s" % (base, i, ext)
        i += 1
    return path


def _failure(procedure, status, message):
    return procedure.new_return_values(status, GLib.Error(message))


def build_pages(image):
    """Une image aplatie sur fond blanc par calque racine visible, du bas vers le haut.

    → (pages, noms des calques en échec) ; l'appelant supprime les pages."""
    pages, failed = [], []
    layers = image.get_layers()
    for i in reversed(range(len(layers))):
        if not layers[i].get_visible():
            continue
        page = image.duplicate()
        try:
            # par position : deux calques peuvent porter le même nom
            for j, layer in enumerate(page.get_layers()):
                layer.set_visible(j == i)
            if page.flatten() is None:
                raise RuntimeError("aplatissement impossible")
            pages.append(page)
        except Exception:
            page.delete()
            failed.append(layers[i].get_name())
    return pages, failed


def write_pdf(pages, path):
    """Écrit les pages dans un seul PDF → None, ou le message d'erreur."""
    pdb = Gimp.get_pdb()
    proc = pdb.lookup_procedure("file-pdf-export-multi")
    if proc is None:
        return "l'export PDF de GIMP est absent"
    cfg = proc.create_config()
    cfg.set_property("run-mode", Gimp.RunMode.NONINTERACTIVE)
    cfg.set_core_object_array("images", pages)
    cfg.set_property("uri", GLib.filename_to_uri(path, None))
    result = proc.run(cfg)
    error = None
    if result.index(0) != Gimp.PDBStatusType.SUCCESS:
        error = pdb.get_last_error() or "erreur inconnue"
    elif not os.path.isfile(path) or os.path.getsize(path) == 0:
        error = "aucun fichier écrit"
    if error and os.path.isfile(path):
        os.unlink(path)   # chemin libre avant l'export : c'est notre fichier incomplet
    return error


def pdf_export_run(procedure, run_mode, image, drawables, config, data):
    if run_mode == Gimp.RunMode.INTERACTIVE:
        GimpUi.init("multi_page_pdf")
        dialog = GimpUi.ProcedureDialog.new(procedure, config, "Exporter un PDF multi-pages")
        dialog.fill(None)
        if not dialog.run():
            dialog.destroy()
            return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, GLib.Error())
        dialog.destroy()

    output_path = (config.get_property("output-file") or "").strip() or "~/output.pdf"
    output_path = os.path.abspath(os.path.expanduser(output_path))
    if not os.path.isdir(os.path.dirname(output_path)):
        return _failure(procedure, Gimp.PDBStatusType.EXECUTION_ERROR,
                        f"Le dossier n'existe pas : {os.path.dirname(output_path)}")

    n_pages = sum(1 for layer in image.get_layers() if layer.get_visible())
    if n_pages == 0:
        return _failure(procedure, Gimp.PDBStatusType.EXECUTION_ERROR,
                        "Aucun calque visible à exporter.")
    if n_pages > MAX_PAGES:
        return _failure(procedure, Gimp.PDBStatusType.EXECUTION_ERROR,
                        f"Trop de pages : {n_pages} calques visibles, {MAX_PAGES} au plus.")

    pages = []
    Gimp.context_push()
    try:
        Gimp.context_set_background(Gegl.Color.new("white"))
        pages, failed = build_pages(image)
        output_path = free_path(output_path)
        error = write_pdf(pages, output_path) if pages else "aucune page n'a pu être préparée"
    finally:
        for page in pages:
            page.delete()
        Gimp.context_pop()

    if error:
        return _failure(procedure, Gimp.PDBStatusType.EXECUTION_ERROR,
                        f"PDF non exporté : {error}")

    message = f"PDF exporté : {output_path}\n({len(pages)} page(s))"
    if failed:
        message += "\nCalques non exportés : " + ", ".join(failed)
    Gimp.message(message)
    return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, GLib.Error())


class MultiPagePdf(Gimp.PlugIn):
    def do_query_procedures(self):
        return ["photogimp-multi-page-pdf"]

    def do_set_i18n(self, name):
        return False

    def do_create_procedure(self, name):
        Gegl.init(None)
        procedure = Gimp.ImageProcedure.new(self, name, Gimp.PDBProcType.PLUGIN, pdf_export_run, None)
        procedure.set_menu_label("Exporter PDF multi-pages...")
        procedure.set_icon_name("document-save")
        # 3.32.0 : placé dans Fichier > Exporter par tools/build_menus.py
        procedure.set_documentation("Multi-Page PDF", "Export layers as PDF pages", name)
        procedure.set_attribution("PhotoGIMP Pro", "PhotoGIMP Pro", "2026")
        procedure.add_string_argument("output-file", "Fichier de sortie", "PDF output path", os.path.expanduser("~/output.pdf"), GObject.ParamFlags.READWRITE)
        return procedure

Gimp.main(MultiPagePdf.__gtype__, sys.argv)
