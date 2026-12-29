#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ChopGimp — mise à jour du logiciel (4.2.15).

Aide > Rechercher une mise à jour…
    Compare la version installée à la dernière version publiée sur GitHub
    (Releases de matred73-coder/ChopGimp). Si une nouvelle version existe :
    notes de version, puis « Mettre à jour » télécharge le paquet du
    système (Linux : ChopGimp-<version>.flatpak, Windows :
    chopgimp-<version>-setup.exe, macOS : chopgimp-<version>-macos-arm64.dmg),
    vérifie son empreinte SHA-256 (fichier SHA256SUMS de la Release, sinon
    celle de GitHub ; sans empreinte, rien n'est installé), et l'installe :
      - Linux (Flatpak) : « flatpak install --bundle » sur le système
        (flatpak-spawn --host) ; à défaut, le paquet est ouvert par le
        gestionnaire de logiciels ;
      - Windows : l'installateur est lancé ;
      - macOS : l'image disque est ouverte (ChopGimp à glisser dans
        Applications).
    ChopGimp doit ensuite être relancé.

Au démarrage (appelé par ChopGimp, mode automatique) : au plus une fois par
jour, en silence ; la fenêtre ne s'ouvre que si une nouvelle version existe.
Désactivable dans la fenêtre (« Rechercher les mises à jour au démarrage »)
ou par CHOPGIMP_NO_UPDATE_CHECK=1.

Seule la page publique des Releases est lue : aucune donnée n'est envoyée.
"""
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import time
import urllib.request

import gi
gi.require_version("Gimp", "3.0")
gi.require_version("GimpUi", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gimp, GimpUi, GLib, GObject, Gio, Gtk

from chopgimp_common import ok, fail, dialog_box

PROC = "chopgimp-update-check"
REPO = "matred73-coder/ChopGimp"
API = "https://api.github.com/repos/%s/releases/latest" % REPO
PAGE = "https://github.com/%s/releases/latest" % REPO
UA = "ChopGimp-update"
DAY = 24 * 3600


# ─── réglages (dossier de configuration de ChopGimp) ───────────────────

def _settings_path():
    return os.path.join(Gimp.directory(), "chopgimp-update.ini")


def _load_settings():
    kf = GLib.KeyFile()
    try:
        kf.load_from_file(_settings_path(), GLib.KeyFileFlags.NONE)
    except GLib.Error:
        pass
    return kf


def _get(kf, key, default):
    try:
        if isinstance(default, bool):
            return kf.get_boolean("update", key)
        return kf.get_int64("update", key)
    except GLib.Error:
        return default


def _save(kf):
    try:
        kf.save_to_file(_settings_path())
    except GLib.Error:
        pass


# ─── versions ──────────────────────────────────────────────────────────

def installed_version():
    """share/chopgimp/VERSION, installé avec ChopGimp."""
    data = Gimp.data_directory()                       # …/share/gimp/3.0
    for path in (os.path.join(data, "..", "..", "chopgimp", "VERSION"),
                 "/app/share/chopgimp/VERSION"):
        try:
            with open(path, encoding="utf-8") as f:
                return f.read().strip()
        except OSError:
            continue
    return "0"


def vtuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:4]) or (0,)


def fetch_latest(timeout):
    """La dernière Release : (version, notes, assets {nom: url}, page,
    empreintes données par GitHub {nom: sha256})."""
    req = urllib.request.Request(API, headers={"User-Agent": UA,
                                               "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode("utf-8"))
    assets = {a["name"]: a["browser_download_url"] for a in data.get("assets", [])}
    return (data.get("tag_name", "").lstrip("v"), data.get("body") or "",
            assets, data.get("html_url") or PAGE,
            {a["name"]: a["digest"][7:].lower() for a in data.get("assets", [])
             if (a.get("digest") or "").startswith("sha256:")})


def platform_asset(assets, version):
    """Le paquet du système et le fichier d'empreintes qui va avec."""
    if sys.platform.startswith("win"):
        names = [n for n in assets if n.lower().endswith("-setup.exe")]
        sums = [n for n in assets if n.upper().startswith("SHA256SUMS") and "flatpak" not in n.lower()]
    elif sys.platform == "darwin":
        # l'app est faite pour les puces Apple : pas de paquet pour un Mac Intel
        names = [n for n in assets if n.lower().endswith(".dmg") and
                 ("arm64" not in n.lower() or platform.machine() == "arm64")]
        sums = [n for n in assets if n.upper().startswith("SHA256SUMS") and "flatpak" not in n.lower()]
    else:
        names = [n for n in assets if n.lower().endswith(".flatpak")]
        sums = [n for n in assets if n.upper().startswith("SHA256SUMS") and "flatpak" in n.lower()]
    names.sort(key=lambda n: (version not in n, n))
    return (names[0] if names else None), (sums[0] if sums else None)


def in_flatpak():
    return os.path.exists("/.flatpak-info")


def flatpak_installation():
    """« --user » ou « --system », selon l'installation de ChopGimp (et pas
    celle de l'environnement GNOME, souvent sur le système)."""
    try:
        with open("/.flatpak-info", encoding="utf-8") as f:
            for line in f:
                if line.startswith("app-path="):
                    path = line.partition("=")[2].strip()
                    return "--system" if path.startswith("/var/lib/flatpak/") else "--user"
    except OSError:
        pass
    return "--user"


# ─── fenêtre ───────────────────────────────────────────────────────────

def _pump():
    while Gtk.events_pending():
        Gtk.main_iteration()


class UpdateDialog:
    def __init__(self, current, latest=None, notes="", assets=None, page=PAGE, error=None,
                 digests=None):
        GimpUi.init(PROC)
        self.current, self.latest, self.assets, self.page = current, latest, assets or {}, page
        self.digests = digests or {}
        self.kf = _load_settings()

        self.dialog = GimpUi.Dialog(title="Mise à jour de ChopGimp", role=PROC)
        self.dialog.set_default_size(520, -1)
        box = dialog_box(self.dialog, spacing=8)

        newer = latest and vtuple(latest) > vtuple(current)
        title = Gtk.Label(xalign=0.0)
        if error:
            title.set_markup("<b>Impossible de vérifier les mises à jour.</b>")
        elif newer:
            title.set_markup("<big><b>ChopGimp %s est disponible</b></big>" % GLib.markup_escape_text(latest))
        else:
            title.set_markup("<b>ChopGimp est à jour.</b>")
        box.pack_start(title, False, False, 0)

        info = Gtk.Label(xalign=0.0)
        info.set_line_wrap(True)
        if error:
            info.set_text("Vérifiez la connexion à Internet.\n(%s)" % error)
        else:
            info.set_text("Version installée : %s%s" % (current, ("    Nouvelle version : %s" % latest) if newer else ""))
        box.pack_start(info, False, False, 0)

        if newer and notes.strip():
            view = Gtk.TextView(editable=False, cursor_visible=False, wrap_mode=Gtk.WrapMode.WORD)
            view.get_buffer().set_text(notes.strip()[:6000])
            sw = Gtk.ScrolledWindow()
            sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            sw.set_min_content_height(180)
            sw.add(view)
            box.pack_start(sw, True, True, 0)

        self.progress = Gtk.ProgressBar(show_text=True)
        self.progress.set_no_show_all(True)
        box.pack_start(self.progress, False, False, 0)

        self.status = Gtk.Label(xalign=0.0)
        self.status.set_line_wrap(True)
        self.status.set_selectable(True)
        self.status.set_no_show_all(True)
        box.pack_start(self.status, False, False, 0)

        self.auto = Gtk.CheckButton(label="Rechercher les mises à jour au démarrage (une fois par jour)")
        self.auto.set_active(_get(self.kf, "check-at-startup", True))
        box.pack_start(self.auto, False, False, 0)

        self.dialog.add_button("Voir la page", 1)
        if newer:
            self.dialog.add_button("Plus tard", Gtk.ResponseType.CLOSE)
            self.update_button = self.dialog.add_button("Mettre à jour", Gtk.ResponseType.OK)
            self.update_button.get_style_context().add_class("suggested-action")
            self.dialog.set_default_response(Gtk.ResponseType.OK)
            name, _sums = platform_asset(self.assets, latest)
            if not name:
                self.update_button.set_sensitive(False)
                self._say("Pas de paquet pour ce système dans cette version : "
                          "utilisez « Voir la page ».")
        else:
            self.dialog.add_button("Fermer", Gtk.ResponseType.CLOSE)

        self.dialog.show_all()

    def _say(self, text):
        self.status.set_text(text)
        self.status.show()
        _pump()

    def run(self):
        while True:
            response = self.dialog.run()
            if response == 1:
                Gio.AppInfo.launch_default_for_uri(self.page, None)
                continue
            if response == Gtk.ResponseType.OK:
                if self.install():
                    self.update_button.set_sensitive(False)
                continue
            break
        self.kf.set_boolean("update", "check-at-startup", self.auto.get_active())
        _save(self.kf)
        self.dialog.destroy()

    # ── téléchargement et installation ──

    def download(self, url, dest):
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        self.progress.show()
        with urllib.request.urlopen(req, timeout=30) as r, open(dest + ".part", "wb") as out:
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            while True:
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                done += len(chunk)
                if total:
                    self.progress.set_fraction(done / total)
                    self.progress.set_text("%d / %d Mo" % (done >> 20, total >> 20))
                else:
                    self.progress.pulse()
                _pump()
        os.replace(dest + ".part", dest)

    def check_sum(self, path, sums_name):
        """Vrai / faux ; None : aucune empreinte pour ce fichier."""
        sums = ""
        if sums_name:
            req = urllib.request.Request(self.assets[sums_name], headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=15) as r:
                sums = r.read().decode("utf-8", "replace")
        want = None
        for line in sums.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[-1].lstrip("*") == os.path.basename(path):
                want = parts[0].lower()
        want = want or self.digests.get(os.path.basename(path))
        if not want:
            return None
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
        return h.hexdigest() == want

    def install(self):
        name, sums = platform_asset(self.assets, self.latest)
        folder = os.path.join(GLib.get_user_cache_dir(), "chopgimp-update")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, name)
        try:
            self._say("Téléchargement de %s…" % name)
            self.download(self.assets[name], path)
            self._say("Vérification du fichier…")
            good = self.check_sum(path, sums)
            if good is None:
                os.remove(path)
                self._say("Cette version ne donne pas l'empreinte SHA-256 de %s : le fichier ne peut "
                          "pas être vérifié, il n'est pas installé. Utilisez « Voir la page »." % name)
                return False
            if not good:
                os.remove(path)
                self._say("Le fichier téléchargé est abîmé (empreinte différente) : réessayez.")
                return False
        except Exception as e:                       # réseau, disque
            for rest in (path, path + ".part"):      # jamais de paquet non vérifié gardé
                try:
                    os.remove(rest)
                except OSError:
                    pass
            self._say("Le téléchargement a échoué : %s" % e)
            return False

        if sys.platform.startswith("win"):
            try:
                subprocess.Popen([path], close_fds=True,
                                 creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
                self._say("L'installateur est lancé. Fermez ChopGimp pour terminer "
                          "la mise à jour.")
                return True
            except OSError as e:
                self._say("Impossible de lancer l'installateur : %s\n%s" % (e, path))
                return False

        if sys.platform == "darwin":
            try:
                subprocess.run(["open", path], check=True, timeout=60)
                self._say("L'image disque est ouverte : fermez ChopGimp, puis glissez-le dans "
                          "Applications pour remplacer l'ancienne version.")
                return True
            except (OSError, subprocess.SubprocessError) as e:
                self._say("Impossible d'ouvrir l'image disque : %s\n%s" % (e, path))
                return False

        if in_flatpak():
            self._say("Installation… (le système peut demander votre mot de passe)")
            cmd = ["flatpak-spawn", "--host", "flatpak", "install", flatpak_installation(),
                   "-y", "--noninteractive", "--reinstall", "--bundle", path]
            try:
                done = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
                if done.returncode == 0:
                    self.progress.set_fraction(1.0)
                    self._say("ChopGimp %s est installé. Relancez ChopGimp pour "
                              "l'utiliser." % self.latest)
                    return True
                detail = (done.stderr or done.stdout or "").strip().splitlines()[-1:] or [""]
            except (OSError, subprocess.SubprocessError) as e:
                detail = [str(e)]
            # sans l'autorisation d'appeler flatpak : le gestionnaire de logiciels
            try:
                Gio.AppInfo.launch_default_for_uri(GLib.filename_to_uri(path, None), None)
                self._say("Le paquet est ouvert dans le gestionnaire de logiciels : "
                          "cliquez sur « Installer », puis relancez ChopGimp.\n(%s)" % detail[0])
                return True
            except GLib.Error:
                pass
            self._say("Installez le paquet téléchargé avec :\nflatpak install %s %s"
                      % (flatpak_installation(), path))
            return False

        self._say("Paquet téléchargé : %s" % path)
        return True


# ─── procédure ─────────────────────────────────────────────────────────

def check(automatic):
    current = installed_version()
    kf = _load_settings()

    if automatic:
        if os.environ.get("CHOPGIMP_NO_UPDATE_CHECK") or not _get(kf, "check-at-startup", True):
            return
        now = int(time.time())
        if now - _get(kf, "last-check", 0) < DAY:
            return
        kf.set_int64("update", "last-check", now)
        _save(kf)
        try:
            latest, notes, assets, page, digests = fetch_latest(timeout=6)
        except Exception:
            return                                   # hors ligne : rien à dire
        if vtuple(latest) <= vtuple(current):
            return
        UpdateDialog(current, latest, notes, assets, page, digests=digests).run()
        return

    try:
        latest, notes, assets, page, digests = fetch_latest(timeout=15)
    except Exception as e:
        UpdateDialog(current, error=str(e)).run()
        return
    UpdateDialog(current, latest, notes, assets, page, digests=digests).run()


class ChopGimpUpdate(Gimp.PlugIn):
    def do_query_procedures(self):
        return [PROC]

    def do_create_procedure(self, name):
        p = Gimp.Procedure.new(self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        p.set_menu_label("Rechercher une _mise à jour…")
        p.set_documentation("Rechercher une mise à jour de ChopGimp",
                            __doc__.strip().split("\n")[0], name)
        p.set_attribution("ChopGimp", "ChopGimp", "2026")
        p.add_enum_argument("run-mode", "Mode", "Mode d'exécution", Gimp.RunMode,
                            Gimp.RunMode.INTERACTIVE, GObject.ParamFlags.READWRITE)
        p.add_boolean_argument("automatic", "Automatique",
                               "Vérification du démarrage (une fois par jour, silencieuse)",
                               False, GObject.ParamFlags.READWRITE)
        return p

    def run(self, procedure, config, data):
        try:
            check(config.get_property("automatic"))
        except Exception as e:
            return fail(procedure, "Mise à jour : %s" % e)
        return ok(procedure)


if __name__ == "__main__":
    Gimp.main(ChopGimpUpdate.__gtype__, sys.argv)
