#!/usr/bin/env python3
"""
ChopGimp 4.5.13 — ajouts téléchargés, pour Windows et macOS.

Le Flatpak les reçoit par ses propres modules (tools/make_manifest.py) ; ici on
relit ce même manifeste (flatpak/org.cen_na.ChopGimp.json), pour que les trois
versions aient les mêmes fichiers, aux mêmes révisions et empreintes :
  - chopgimp-icc       profil CMJN ISO Coated v2 (ECI) ;
  - chopgimp-fonts-bd  polices de lettrage BD (Bangers, Comic Neue) ;
  - chopgimp-brushes   brosses libres (GPS, David Revoy).

Les polices vont dans share/gimp/3.0/fonts (lu par GIMP partout ; hors de
Linux, fontconfig ne lit pas <préfixe>/share/fonts).

Usage : install_extras.py <préfixe>
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(ROOT, "flatpak", "org.cen_na.ChopGimp.json")


def sources(name):
    for m in json.load(open(MANIFEST, encoding="utf-8"))["modules"]:
        if isinstance(m, dict) and m["name"] == name:
            return m["sources"]
    sys.exit("module absent du manifeste : " + name)


def retry(what, fn):
    for i in range(1, 5):
        try:
            return fn()
        except (OSError, subprocess.CalledProcessError) as e:
            print(f"{what} : tentative {i} échouée ({e})", flush=True)
            if i == 4:
                raise
            time.sleep(20)


def download(src, folder):
    """le fichier de @src, empreinte vérifiée"""
    dest = os.path.join(folder, src.get("dest-filename") or src["url"].rsplit("/", 1)[-1])

    def get():
        req = urllib.request.Request(src["url"], headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
            shutil.copyfileobj(r, f)
    retry(src["url"], get)
    digest = hashlib.sha256(open(dest, "rb").read()).hexdigest()
    if digest != src["sha256"]:
        sys.exit(f"empreinte inattendue : {src['url']} ({digest})")
    return dest


def main(prefix):
    data = os.path.join(prefix, "share", "gimp", "3.0")
    if not os.path.isdir(data):
        sys.exit("absent : " + data)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        # 1. profil CMJN
        os.makedirs(os.path.join(data, "color"), exist_ok=True)
        z = zipfile.ZipFile(download(sources("chopgimp-icc")[0], tmp))
        with z, open(os.path.join(data, "color", "ISOcoated_v2_eci.icc"), "wb") as f:
            f.write(z.read("ECI_Offset_2009/ISOcoated_v2_eci.icc"))

        # 2. polices BD
        fonts = os.path.join(data, "fonts", "chopgimp-bd")
        os.makedirs(fonts, exist_ok=True)
        for s in sources("chopgimp-fonts-bd"):
            shutil.copy(download(s, tmp), fonts)

        # 3. brosses
        dirs = {}
        for s in sources("chopgimp-brushes"):
            d = os.path.join(tmp, s.get("dest", ""))
            if s["type"] == "git":
                def clone():
                    shutil.rmtree(d, ignore_errors=True)
                    os.makedirs(d)
                    git = ["git", "-C", d]
                    subprocess.run(git + ["init", "-q"], check=True)
                    subprocess.run(git + ["-c", "core.longpaths=true", "fetch", "-q", "--depth", "1",
                                          s["url"], s["commit"]], check=True)
                    subprocess.run(git + ["checkout", "-q", "FETCH_HEAD"], check=True)
                retry(s["url"], clone)
                head = subprocess.run(["git", "-C", d, "rev-parse", "HEAD"], check=True,
                                      capture_output=True, text=True).stdout.strip()
                if head != s["commit"]:
                    sys.exit(f"révision inattendue : {s['url']} ({head})")
                dirs[s["dest"]] = d
            elif s["type"] == "archive":
                raw = os.path.join(tmp, "archive-" + s["dest"])
                with tarfile.open(download(s, tmp)) as t:
                    t.extractall(raw, filter="data")
                inner = os.listdir(raw)   # strip-components: 1
                dirs[s["dest"]] = os.path.join(raw, inner[0]) if len(inner) == 1 else raw
        subprocess.run([sys.executable, os.path.join(ROOT, "tools", "install_brush_packs.py"),
                        dirs["gps"], dirs["revoy"], prefix], check=True,
                       env=dict(os.environ, PYTHONUTF8="1"))

    n = sum(len(fs) for d, _s, fs in os.walk(os.path.join(data, "brushes")) if "ChopGimp-" in d)
    print(f"profil CMJN, {len(os.listdir(fonts))} fichiers de polices, {n} brosses ajoutées")
    if n < 50:
        sys.exit("brosses manquantes")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
