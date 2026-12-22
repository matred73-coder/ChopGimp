# Interrupteurs `CHOPGIMP_*`

Chaque nouveauté peut être coupée par une variable d'environnement, pour revenir au
comportement précédent ou isoler un défaut. Il suffit de lui donner la valeur `1` :

```bash
flatpak run --env=CHOPGIMP_NO_VOBJECTS=1 org.cen_na.ChopGimp
```

Sous Windows, définissez la variable avant de lancer `chopgimp.exe`.

Les fonctions éprouvées jusqu'à la 3.29.4 n'ont plus d'interrupteur depuis la 4.1.0
(`CHOPGIMP_NO_FAST_LOAD`, `NO_FAST_DRAG`, `NO_DRAG_SPRITE`, `NO_FAST_UNDO`,
`NO_FAST_BABL`, `NO_PAR_RENDER`, `NO_FG_RECOLOR`, `NO_HOVER_TIP`, `NO_FUSED_STYLES`,
`NO_BEHIND_MODES`, `NO_BEHIND_LAYERS`, `NO_XCF_FX_CACHE`, `NO_DRAFT`, `LP_NO_THROTTLE`
sont sans effet). Le cache des effets reste réglable dans `chopgimprc`
(`[xcf] fx-cache=false`).

**Interface**

| Variable | Effet |
|---|---|
| `CHOPGIMP_CLASSIC_PANELS` | Panneaux de GIMP (onglets, panneau Calques d'origine) |
| `CHOPGIMP_CLASSIC_SPIN_SCALE` | Curseurs de GIMP au lieu des curseurs façon Photoshop |
| `CHOPGIMP_CLASSIC_STATUSBAR` | Barre d'état de GIMP au lieu de la barre « Doc » |
| `CHOPGIMP_CLASSIC_TABS` | Onglets de documents de GIMP |
| `CHOPGIMP_NO_GROUP_KEY` | La touche d'un groupe d'outils active le premier outil du groupe, et non l'outil affiché |
| `CHOPGIMP_NO_INNER_STYLES` | Masque les styles Satin et Incrustation de motif |
| `CHOPGIMP_NO_BAR_WRAP` | Barre d'options sur une ligne, le reste dans « ⋯ » |
| `CHOPGIMP_NO_BAR_FIXED` | Barre d'options : la 2e ligne n'apparaît que si nécessaire (le canevas peut bouger) |
| `CHOPGIMP_NO_CONTEXT_MENU` | Clic droit sur l'image : tout le menu, et non un menu selon le contexte |
| `CHOPGIMP_NO_CANVAS_FULLSCREEN` | Mode Toile sans passer en plein écran |
| `CHOPGIMP_NO_BRUSH_MENU` | Barre d'options : choix de la brosse de GIMP au lieu de la liste « Brosse » |
| `CHOPGIMP_NO_MYBRUSH_CATEGORIES` | Liste « Brosse » (MyPaint et classique) sans catégories |
| `CHOPGIMP_NO_FONT_PICKER` | Choix de police de GIMP au lieu du sélecteur de polices |
| `CHOPGIMP_NO_FONT_WATCH` | Polices installées détectées seulement au redémarrage |
| `CHOPGIMP_NO_PANEL_FOCUS_RETURN` | Après un clic dans le panneau Calques, le clavier reste dans le panneau |
| `CHOPGIMP_NO_SHARED_POINTERS` | Un outil par périphérique (souris, stylet), comme GIMP |
| `CHOPGIMP_NO_UPDATE_CHECK` | Pas de recherche de mise à jour au démarrage |
| `CHOPGIMP_FULL_REDRAW` | Plans de travail et grille de perspective : toute la vue redessinée à chaque changement |

**Outils, calques et effets**

| Variable | Effet |
|---|---|
| `CHOPGIMP_NO_MOVE_MULTISEL` | Outil Déplacement : un seul calque par clic |
| `CHOPGIMP_NO_TEXT_FRAME_PICK` | Outil Déplacement : un texte n'est pris que sur ses pixels |
| `CHOPGIMP_NO_DROP_EMPTY_MOVE` | Un simple clic de l'outil Déplacement crée une étape d'annulation |
| `CHOPGIMP_NO_MIXER` | Pinceau mélangeur : la peinture ne s'épuise pas au fil du trait |
| `CHOPGIMP_NO_BRUSH_MIX` | Brosses MyPaint : Mélange, Charge et Épaisseur restent les mêmes d'une brosse à l'autre (sans mémoire par brosse) |
| `CHOPGIMP_NO_THREADED_RENDER` | Pas de rendu en arrière-plan |
| `CHOPGIMP_RENDER_THREAD_MIN_US`, `CHOPGIMP_THREADABLE_RECHECK_MS` | Réglages fins du rendu en arrière-plan (µs, ms) |
| `CHOPGIMP_NO_LASSO_STEPS` | Lasso magnétique : un grand saut de souris ne suit plus le bord par étapes |

**Vectoriel**

| Variable | Effet |
|---|---|
| `CHOPGIMP_NO_VOBJECTS` | Calques vectoriels de GIMP, sans objets (aussi à l'import PDF / AI) |
| `CHOPGIMP_NO_OBJECTS_AT_CREATION` | Un calque vectoriel neuf n'a pas d'objets tant qu'on ne le convertit pas |
| `CHOPGIMP_NO_OBJECT_CUT` | Ctrl+X sur un calque vectoriel coupe des pixels (et le pixellise) |
| `CHOPGIMP_NO_VMULTI` | Sélection d'objets sur un seul calque à la fois |
| `CHOPGIMP_NO_VISOLATE` | Pas de mode isolation |
| `CHOPGIMP_NO_WHITE_VEIL` | Isolation : le reste est assombri, et non voilé de blanc |
| `CHOPGIMP_NO_LAYER_COLOR` | Sélection tracée en bleu, et non dans la couleur du calque |
| `CHOPGIMP_NO_RFX` | Pas d'effets d'image par objet |
| `CHOPGIMP_NO_SVG_DROP_OBJECTS` | Un SVG glissé sur le canevas est ouvert comme une image, pas en objets |
| `CHOPGIMP_NO_STRIP_INDENT` | Bande « Objets » collée à gauche, et non en retrait sous son calque |
| `CHOPGIMP_NO_SEL_OVERLAY` | Les objets sélectionnés ne sont montrés sur le canevas qu'avec l'outil Sélection |
| `CHOPGIMP_NO_LAZY_LEGACY` | Ancien tracé réécrit tout de suite après chaque annulation |
| `CHOPGIMP_NO_PARTIAL_UNDO` | Annulation : tous les objets sont copiés, pas seulement ceux qui changent |
| `CHOPGIMP_NO_FAST_FLOAT` | Calques 16 / 32 bits : conversion du rendu par babl |
| `CHOPGIMP_NO_PAR_RENDER_EXT` | Filets, motifs, flèches et profils rastérisés un à un |
| `CHOPGIMP_NO_A8_CACHE` | Cache d'un objet d'une seule couleur en RVBA au lieu de sa seule couverture |
| `CHOPGIMP_NO_MULTI_NEW_PATH` | Plume : un sous-tracé dessiné pendant une sélection de plusieurs objets est perdu |
| `CHOPGIMP_NO_AUTO_KEY` | « Aligner sur l'objet clé » sans objet clé automatique |
| `CHOPGIMP_NO_BLEND_GROUPS`, `CHOPGIMP_NO_BLEND_ORIENT`, `CHOPGIMP_NO_SPINE_KEYS` | Transition : pas de groupes comme objets clés, étapes non orientées le long du tracé, objets clés laissés en place |
| `CHOPGIMP_NO_GRADIENT_FREEFORM` | L'outil Dégradé ne modifie plus le dégradé libre d'un objet |
| `CHOPGIMP_NO_LOCAL_ACROSS` | Dégradé en travers d'un contour à profil : largeur moyenne |
| `CHOPGIMP_LP_NO_INCREMENTAL` | Peinture dynamique : recalcul complet |
| `CHOPGIMP_NO_BLOB_MERGE` | Pinceau goutte : les coups ne fusionnent jamais |
| `CHOPGIMP_NO_VBRUSHES` | Pas de formes de pinceau |
| `CHOPGIMP_NO_REPEAT` | Pas de répétitions |
| `CHOPGIMP_NO_PART_HIT` | Clic sur une forme de pinceau ou une répétition : la partie touchée, non l'ensemble |
| `CHOPGIMP_NO_PERSP_SOURCE` | Sélection de perspective : un calque pixel rééchantillonné à chaque déplacement |

**Animation**

| Variable | Effet |
|---|---|
| `CHOPGIMP_NO_ONION` | Pas de pelure d'oignon |
| `CHOPGIMP_NO_ANIM_CACHE` | Lecture sans cache des images |
| `CHOPGIMP_NO_RIG_OVERLAY` | Pantin et os non dessinés sur le canevas |

**Fichiers**

| Variable | Effet |
|---|---|
| `CHOPGIMP_NO_PDF_VECTOR` | Export PDF de GIMP (images, sans calques PDF) |
| `CHOPGIMP_PDF_PAGES` | Import PDF non interactif : pages à importer (ex. `1-3`) |
| `CHOPGIMP_PSD_PLAIN` | Import PSD de GIMP, sans reprise des styles, formes et textes |
| `CHOPGIMP_IA_ALLOW_DOWNLOAD` | Autorise un script à télécharger un modèle d'IA absent |
| `CHOPGIMP_NO_RESPONSIVE_FILE` | Ouverture / enregistrement XCF comme GIMP : pas de progression sans fenêtre vide ni dans la fenêtre Ouvrir, clics non filtrés (4.5.10) |
| `CHOPGIMP_NO_MERGE_SELECTED`, `CHOPGIMP_NO_GROUP_SELECTED` | Ctrl+E fusionne vers le bas, Ctrl+G crée un groupe au-dessus de chaque calque, comme GIMP (4.5.10) |
| `CHOPGIMP_NO_BRUSH_LIBRARY` | Liste « Brosse » d'avant la 4.5.11 : chaque pinceau sa bibliothèque, sans Essentielles ni aperçu du tracé (4.5.11) |
| `CHOPGIMP_NO_SIZE_LINK` | La taille ne suit plus d'un pinceau à l'autre (Pinceau ⇄ brosse 💧) (4.5.11) |

**Système et diagnostic**

| Variable | Effet |
|---|---|
| `CHOPGIMP_NO_MIMALLOC` | Allocateur de la glibc au lieu de mimalloc (Flatpak) |
| `CHOPGIMP_NO_SESSION_LOG` | Pas de journal de session (traceur de plantage) |
| `CHOPGIMP_CRASH_TEST` | Provoque un plantage de test (`N`, ou `tN` dans un fil de calcul) |
| `CHOPGIMP_DEBUG_RENDER`, `CHOPGIMP_DEBUG_GRAPH`, `CHOPGIMP_FUSED_STYLES_DEBUG`, `CHOPGIMP_FX_CACHE_DEBUG` | Messages de diagnostic du rendu, du graphe GEGL, des effets fusionnés et du cache des effets |

Les options de compilation (`make build LTO=… PGO=… GIMP_O=…`) passent par
`CHOPGIMP_LTO`, `CHOPGIMP_PGO` et `CHOPGIMP_GIMP_O` : voir le Makefile.
