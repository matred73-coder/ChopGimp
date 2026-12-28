# Organisation du dépôt et compilation

## Organisation du dépôt

| Dossier | Contenu |
|---|---|
| `patches/gimp-3.2.8/` | Les modifications de GIMP : 23 thèmes (T01 – T23) et l'icône Windows, appliqués dans l'ordre ([`docs/dev/PATCHS.md`](PATCHS.md)) |
| `patches/gegl-0.4.72/`, `patches/babl-0.1.128/` | Patchs de GEGL et de babl (performances, styles de calque, traductions) |
| `plug-ins/` | 15 greffons Python : brosses, PSD, PDF, vectoriel, effets, IA, web, texte, atelier, animation, mise à jour… |
| `themes/`, `icons/`, `cursors/`, `branding/` | Thèmes (générés depuis `themes/src/`), icônes (`icons/build_icons.py`), curseurs, marque |
| `config/`, `presets/`, `data/` | Raccourcis, menus, dispositions, préréglages, palettes, dictionnaire |
| `flatpak/` | Manifeste Flatpak (généré par `tools/make_manifest.py`) et lanceur |
| `tools/` | Générateurs (menus, raccourcis, thèmes, brosses…), tests (`tools/dev/smoke.sh`), banc graphique (`tools/gui-test/`), scripts Windows |
| `docs/` | Guide, journal des versions, plans, déploiement, compilation Windows, CI, crédits ; `docs/dev/` : notes de développement |
| `.github/workflows/` | Paquets Flatpak et Windows automatiques |

En chiffres : environ 145 000 lignes ajoutées à GIMP dans 549 fichiers (dont
168 fichiers `chopgimp-*` nouveaux), 12 patchs sur GEGL et babl, 15 greffons,
409 tests automatiques.

## Compiler et tester

Sous Linux, il faut `flatpak`, `flatpak-builder` et Flathub.

```bash
git clone https://gitlab.gnome.org/GNOME/gimp.git build/gimp-src   # puis : git checkout GIMP_3_2_8
# appliquer patches/gimp-3.2.8/*.patch sur une branche « photogimp-v2 » (git am)
make patches       # réexporte la série depuis build/gimp-src
make manifest      # génère flatpak/org.cen_na.ChopGimp.json
make build         # flatpak-builder (LTO=0 plus court ; LTO=all PGO=1 optimisé)
make bundle        # dist/ChopGimp-<VERSION>.flatpak
make install       # installe le bundle pour l'utilisateur
tools/dev/smoke.sh # tests automatiques
```

- **Modifier GIMP** : corriger le thème concerné dans `build/gimp-src` (un commit par
  thème : `git commit --fixup`, puis `git rebase --autosquash`), puis `make patches`.
  Correspondance fichier → thème : `docs/dev/patchs-4.2-fichiers.tsv`.
- **Banc graphique sans écran** : `tools/gui-test/guitest.sh start <fichier>`, puis
  captures et clics simulés (`ui shot`, `ui click`, `ui action`).
- **Banc de performance du vectoriel** : `tools/dev/bench_vector.sh`.
- **Windows** : [`docs/COMPILATION-WINDOWS.md`](../COMPILATION-WINDOWS.md) (MSYS2
  CLANG64), ou GitHub Actions.
