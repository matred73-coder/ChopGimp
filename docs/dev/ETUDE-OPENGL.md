# Étude — affichage du canevas par OpenGL (plan 4.6, point 13.2)

Étude seulement : **rien n'est codé**, rien ne le sera sans nouvelle validation.

## 1. Où va le temps aujourd'hui (zoom, défilement)

Fichier lourd `heavy.xcf` (4000×3000, 30 calques, 10 à effets), binaire de dev, écran virtuel 1600×900,
`tools/dev/bench-all.sh` (médiane de 3, lot 11 puis lot 13) :

| Geste | CPU fil principal | CPU total | Délai p95 / max de la boucle principale |
|---|---|---|---|
| 4 crans de zoom avant | 0,09–0,11 s | 0,11–0,13 s | 1–2 / 4–7 ms |
| 4 crans de zoom arrière | 0,07–0,08 s | 0,07–0,10 s | 1 / 2–3 ms |
| Défilement à 100 % (Espace + glisser, 2 × 360 px) | 0,29–0,39 s | 0,32–0,43 s | 1 / 7–10 ms |
| Pour comparaison : déplacer un calque à effets | 0,66–0,75 s | 5,7 s (lot 11) | 15–29 / 39–135 ms |
| Pour comparaison : un glisser du curseur du Flou gaussien | 4,7 s | 43 s (lot 11) | 22–26 / 37–44 ms |

Chaîne d'affichage actuelle (GIMP 3.2, inchangée par ChopGimp) : la projection (rendue par GEGL,
pyramide mipmap) → `gimp_display_shell_render()` lit le niveau voulu par `gegl_buffer_get()`
(rééchantillonnage bilinéaire hors des zooms 1/2ⁿ), transforme les couleurs pour l'écran
(babl / lcms, `gimpdisplayshell-filter`), écrit dans une surface cairo, puis cairo la peint dans la
fenêtre GTK 3 (tampon partagé Wayland / X11), les repères et outils par-dessus (cairo).
Échantillonnage gdb du déplacement (lot 13) : 6 échantillons actifs sur 66 dans
`gimp_display_shell_render` (dont 2 dans `gegl_resample_bilinear_generic`), tout le reste dans GEGL
(composition des modes de calque, conversions babl, effets).

**Conclusion chiffrée** : zoom et défilement coûtent 0,1 à 0,4 s de CPU par geste, avec un délai
p95 de 1–2 ms : ils sont déjà fluides. Le temps des gestes lents est dans le **calcul de l'image**
(GEGL : effets, flou IIR, composition), que l'affichage OpenGL ne touche pas.

## 2. Gain possible

- Zoom / défilement : au mieux les 0,1–0,4 s de CPU ci-dessus (mise à l'échelle et peinture faites
  par la carte graphique) ; gain ressenti nul aujourd'hui (p95 ≤ 2 ms), sensible seulement sur un
  écran 4K / 5K en zoom non entier (rééchantillonnage bilinéaire plein écran à chaque image).
- Rotation de la vue et zoom continu (pincement, molette fine) : plus doux, la texture étant
  rééchantillonnée par la carte au lieu d'un nouveau rendu par morceaux.
- Gestes sur des calques à effets : **aucun** (le calcul GEGL reste sur le processeur).

## 3. Coût estimé

- Nouveau canevas `GtkGLArea` (GTK 3.16+) : la projection découpée en tuiles-textures (mipmaps
  gardés par niveau), mises à jour sur les zones invalidées ; transformation de couleur écran en
  nuanceur (table 3D lcms) ; filtres d'affichage (simulation daltonisme, épreuvage) à refaire en
  nuanceurs ou à garder en repli logiciel.
- Les 35 éléments de canevas (`app/display/gimpcanvas*.c`, `chopgimp-canvas*.c` : outils, guides, grilles, pelure
  d'oignon, os…) dessinent en cairo : soit une surface cairo transparente téléversée à chaque
  image (simple, coûte un téléversement plein écran), soit un portage élément par élément (gros).
- Estimation : 3 à 5 semaines pour un canevas GL avec repli automatique sur le chemin actuel,
  plus les essais Windows / macOS / pilotes ; ~2 000–4 000 lignes de C dans `app/display/`.

## 4. Risques (GTK 3)

- `GtkGLArea` de GTK 3 : contexte GL par widget, pas de partage simple entre fenêtres (vue
  multiple, fenêtre de navigation) ; sous X11 sans GLX/EGL correct, repli obligatoire.
- Pilotes : contextes GL refusés (machines virtuelles, bureau à distance, vieux Intel), couleurs
  ou fondus incorrects selon les pilotes ; Windows (WGL via GTK 3) moins éprouvé ; macOS :
  OpenGL déprécié par Apple.
- Gestion des couleurs : la transformation écran doit rester identique au pixel près à celle de
  lcms (épreuvage, intentions) — à valider sur chaque plateforme.
- Flatpak : accès au GPU (`--device=all`) déjà présent, mais versions Mesa du runtime ≠ système.
- Double chemin (GL / logiciel) à maintenir, et divergence avec GIMP amont (qui vise GTK 4 et son
  propre rendu GPU).

## 5. Recommandation

Ne pas faire maintenant : rapport coût / gain défavorable sur les gestes mesurés. Les gains se
trouvent dans le calcul (lot 13 : flou IIR par blocs, biseau brouillonnable, brouillon pendant
l'édition d'un filtre) et, plus tard, dans un cache de l'empilement aux niveaux réduits (R13).
À reconsidérer avec le passage à GTK 4 (rendu GPU natif du toolkit) ou sur demande pour les
écrans 4K / 5K.
