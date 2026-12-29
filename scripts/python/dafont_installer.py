#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
#   PhotoGIMP Pro — DaFont Installer
#   Browse and install fonts from DaFont directly in GIMP
#
#   License: GPL v3+

import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp
gi.require_version('GimpUi', '3.0')
from gi.repository import GimpUi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk
from gi.repository import GLib
import sys
import os
import zipfile
import tempfile
import subprocess
import urllib.request
import urllib.parse
from html.parser import HTMLParser

def N_(message): return message
def _(message): return GLib.dgettext(None, message)


FONTS_DIR = os.path.expanduser("~/.local/share/fonts")
DAFONT_BASE = "https://www.dafont.com"
DAFONT_SEARCH = "https://www.dafont.com/search.php?q={}"
DAFONT_DL = "https://dl.dafont.com/dl/?f={}"
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64; rv:120.0) Gecko/20100101 Firefox/120.0"


class DaFontParser(HTMLParser):
    """Résultats de DaFont → fonts : [{name, slug}] (nom et licence affichés,
    identifiant du téléchargement).

    Chaque police : <div class="lv1left …">Nom … by auteur</div>, sa licence
    dans <div class="lv2right">, puis <a class="dl" href="//dl.dafont.com/dl/?f=…">."""

    def __init__(self):
        super().__init__()
        self.fonts = []
        self._zone = None       # "name", "licence" ou None
        self._skip = False      # repères « à », « € » à côté du nom
        self._name = self._licence = ""

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        cls = a.get("class", "").split()
        if tag == "div":
            self._zone = None
            if "lv1left" in cls:
                self._zone, self._name, self._licence = "name", "", ""
        elif tag == "span":
            self._skip = "contain" in cls
        elif tag == "a":
            if "faq.php" in a.get("href", ""):
                self._zone = "licence"
            elif self._zone == "name":
                self._zone = None               # l'auteur
            if "dl" in cls:
                query = urllib.parse.urlsplit(a.get("href", "")).query
                slug = urllib.parse.parse_qs(query).get("f", [""])[0]
                name = " ".join(self._name.split())
                if name.endswith(" by"):
                    name = name[:-3]
                if slug:
                    licence = " ".join(self._licence.split())
                    self.fonts.append({"name": "%s — %s" % (name or slug, licence) if licence
                                       else name or slug, "slug": slug})

    def handle_endtag(self, tag):
        if tag == "span":
            self._skip = False
        elif tag in ("a", "div") and self._zone == "licence":
            self._zone = None

    def handle_data(self, data):
        if self._zone == "name" and not self._skip:
            self._name += data
        elif self._zone == "licence":
            self._licence += data


def search_dafont(keyword):
    """Search DaFont → (list of font dicts, error message or None)."""
    url = DAFONT_SEARCH.format(urllib.parse.quote(keyword))
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read()
        try:
            html = raw.decode("utf-8")
        except UnicodeDecodeError:
            html = raw.decode("cp1252", errors="replace")
    except Exception as e:
        return [], str(e)

    parser = DaFontParser()
    parser.feed(html)

    # Deduplicate by slug
    seen = set()
    unique = []
    for f in parser.fonts:
        if f["slug"] not in seen:
            seen.add(f["slug"])
            unique.append(f)
    return unique, None


def write_font(basename, data):
    """Écrit une police → son nom de fichier ; un fichier différent du même nom est gardé."""
    base, ext = os.path.splitext(basename)
    dest, i = os.path.join(FONTS_DIR, basename), 2
    while os.path.lexists(dest):
        if os.path.isfile(dest):
            with open(dest, "rb") as f:
                if f.read() == data:
                    return os.path.basename(dest)   # déjà installée
        dest, i = os.path.join(FONTS_DIR, "%s (%d)%s" % (base, i, ext)), i + 1
    with open(dest, "wb") as f:
        f.write(data)
    return os.path.basename(dest)


def download_and_install_font(slug):
    """Download a font zip from DaFont, extract .ttf/.otf, install to user fonts dir."""
    os.makedirs(FONTS_DIR, exist_ok=True)

    url = DAFONT_DL.format(urllib.parse.quote(slug))
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})

    installed = []
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = resp.read()

        with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tmp:
            tmp.write(data)
            tmp_path = tmp.name

        try:
            with zipfile.ZipFile(tmp_path, "r") as zf:
                for member in zf.namelist():
                    lower = member.lower()
                    if lower.endswith((".ttf", ".otf")) and not member.startswith("__MACOSX"):
                        basename = os.path.basename(member)
                        if not basename:
                            continue
                        installed.append(write_font(basename, zf.read(member)))
        finally:
            os.unlink(tmp_path)

        # Refresh font cache
        try:
            subprocess.run(["fc-cache", "-f", FONTS_DIR], timeout=30,
                           capture_output=True)
        except Exception:
            pass

    except zipfile.BadZipFile:
        return [], "le site n'a pas renvoyé d'archive de polices"
    except Exception as e:
        return [], str(e)

    if not installed:
        return [], "aucun fichier .ttf ou .otf dans l'archive"
    return installed, None


def run_dafont_browser(procedure, run_mode, image, drawables, config, data):
    """Main plugin entry: show search dialog, list results, download selected."""
    if run_mode == Gimp.RunMode.INTERACTIVE:
        GimpUi.init("python-fu-dafont-installer")

        # --- Search dialog ---
        dialog = Gtk.Dialog(
            title="Browse DaFont",
            flags=0,
        )
        dialog.set_default_size(500, 450)
        dialog.add_button("_Close", Gtk.ResponseType.CLOSE)

        content = dialog.get_content_area()
        content.set_spacing(8)
        content.set_border_width(12)

        # Search bar
        hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        entry = Gtk.Entry()
        entry.set_placeholder_text("Search DaFont...")
        entry.set_hexpand(True)
        hbox.pack_start(entry, True, True, 0)

        search_btn = Gtk.Button(label="Search")
        hbox.pack_start(search_btn, False, False, 0)
        content.pack_start(hbox, False, False, 0)

        # Results list
        store = Gtk.ListStore(bool, str, str)  # selected, name, slug
        tree = Gtk.TreeView(model=store)
        tree.set_headers_visible(True)

        toggle_render = Gtk.CellRendererToggle()
        toggle_render.set_property("activatable", True)

        def on_toggle(widget, path):
            store[path][0] = not store[path][0]
        toggle_render.connect("toggled", on_toggle)

        col_sel = Gtk.TreeViewColumn("Install", toggle_render, active=0)
        col_sel.set_fixed_width(60)
        tree.append_column(col_sel)

        name_render = Gtk.CellRendererText()
        col_name = Gtk.TreeViewColumn("Font Name", name_render, text=1)
        col_name.set_expand(True)
        tree.append_column(col_name)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroll.set_vexpand(True)
        scroll.add(tree)
        content.pack_start(scroll, True, True, 0)

        # Install button
        install_btn = Gtk.Button(label="Install Selected Fonts")
        content.pack_start(install_btn, False, False, 0)

        # Status label
        status_label = Gtk.Label(label="Enter a keyword and click Search.")
        status_label.set_xalign(0)
        content.pack_start(status_label, False, False, 0)

        def do_search(_widget=None):
            keyword = entry.get_text().strip()
            if not keyword:
                return
            store.clear()
            status_label.set_text("Searching...")
            # Force UI refresh
            while Gtk.events_pending():
                Gtk.main_iteration()

            results, err = search_dafont(keyword)
            if err:
                status_label.set_text(f"Recherche impossible : {err}")
                return
            if not results:
                status_label.set_text("No fonts found.")
                return
            for f in results:
                store.append([False, f["name"], f["slug"]])
            status_label.set_text(f"Found {len(results)} font(s).")

        def do_install(_widget=None):
            selected = [(row[1], row[2]) for row in store if row[0]]
            if not selected:
                status_label.set_text("No fonts selected.")
                return

            total_installed = []
            errors = []
            for name, slug in selected:
                status_label.set_text(f"Downloading {name}...")
                while Gtk.events_pending():
                    Gtk.main_iteration()
                files, err = download_and_install_font(slug)
                if err:
                    errors.append(f"{name}: {err}")
                else:
                    total_installed.extend(files)

            # Refresh GIMP fonts
            Gimp.fonts_refresh()

            if errors:
                status_label.set_text(
                    f"Installed {len(total_installed)} file(s). Errors: {'; '.join(errors)}")
            else:
                status_label.set_text(
                    f"Installed {len(total_installed)} font file(s) to {FONTS_DIR}")

        search_btn.connect("clicked", do_search)
        entry.connect("activate", do_search)
        install_btn.connect("clicked", do_install)

        dialog.show_all()
        dialog.run()
        dialog.destroy()
    else:
        return procedure.new_return_values(
            Gimp.PDBStatusType.CALLING_ERROR,
            GLib.Error("Parcourir DaFont ne fonctionne qu'avec sa fenêtre."))

    return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, GLib.Error())


class DaFontInstaller(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return False

    def do_query_procedures(self):
        return ['python-fu-dafont-installer']

    def do_create_procedure(self, name):
        if name == 'python-fu-dafont-installer':
            procedure = Gimp.ImageProcedure.new(
                self, name, Gimp.PDBProcType.PLUGIN, run_dafont_browser, None)
            procedure.set_image_types("*")
            procedure.set_sensitivity_mask(
                Gimp.ProcedureSensitivityMask.ALWAYS)
            procedure.set_documentation(
                _("Parcourir DaFont..."),
                _("Rechercher, previsualiser et installer des polices depuis DaFont.com directement dans GIMP."),
                name)
            procedure.set_menu_label(_("Parcourir _DaFont..."))
            procedure.set_attribution("PhotoGIMP Pro", "GPL v3+", "2026")
            procedure.add_menu_path("<Image>/Filters/Typographie")
            return procedure

        return None


Gimp.main(DaFontInstaller.__gtype__, sys.argv)
