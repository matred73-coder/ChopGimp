#!/usr/bin/env python3
# ChopGimp 4.5.9 — greffon de TEST (copié par tools/dev/smoke.sh dans la
# configuration jetable du smoke, jamais livré) : un export qui fait sa copie
# de travail puis meurt sans la supprimer, comme file-jpeg-export tué par GDK
# quand la fenêtre de son image est fermée pendant l'export.
import os
import sys

import gi
gi.require_version("Gimp", "3.0")
from gi.repository import Gimp, GLib


def run(procedure, run_mode, image, file, options, metadata, config, data):
    copy = image.duplicate()
    copy.flatten()
    sys.stdout.flush()
    os._exit(1)


class TestExportCrash(Gimp.PlugIn):
    def do_query_procedures(self):
        return ["chopgimp-test-export-crash"]

    def do_create_procedure(self, name):
        proc = Gimp.ExportProcedure.new(self, name, Gimp.PDBProcType.PLUGIN,
                                        False, run, None)
        proc.set_image_types("*")
        proc.set_extensions("cgcrash")
        proc.set_documentation("Test : export qui meurt", "", name)
        proc.set_attribution("ChopGimp", "ChopGimp", "2026")
        return proc


Gimp.main(TestExportCrash.__gtype__, sys.argv)
