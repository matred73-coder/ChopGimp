# ChopGimp

**ChopGimp est GIMP 3.2.8 recompilé pour se manier comme Photoshop et Illustrator.**
Gestes, raccourcis, menus, barre d'options, styles de calque, objets vectoriels,
vectorisation, CMJN, import et export PSD, PDF, AI et SVG : tout en français, sous
Linux et Windows.

> **Version actuelle : 4.5.10** — Un gros fichier XCF (centaines de Mo, dizaines de
> calques) s'ouvre et s'enregistre sans que GNOME affiche « ChopGimp ne répond pas » :
> barre de progression, interface figée proprement (clics ignorés) mais toujours
> vivante. Nouvelles commandes : Calque > **Fusionner les calques sélectionnés**
> (Ctrl+E sur plusieurs calques), **Ctrl+G** range les calques sélectionnés dans un
> groupe, Calque > Supprimer > **Calques masqués**.
>
> La 4.5.9 a corrigé le plantage en quittant après des exports et l'image
> « [Sans titre] » orpheline ; la 4.5.8 a apporté Fichier > « Préparer des PDF… ».
>
> Sur la 4.5.6 / 4.5.7 : Pinceau, « Texture de papier » : plus de quadrillage de
> lignes claires dans le trait ; grain lissé quand il est agrandi ; vignette du motif et
> « Échelle » dans la barre d'options. L'écran d'accueil affiche la bonne version.
>
> Sur la 4.5.5 : Fichier > « Aplatir des affiches PDF… » : un dossier
> de PDF aplati d'un coup (calques masqués supprimés, texte en tracés ou page en image,
> échelle en %, marge en mm, sous-dossiers, suffixe optionnel, rapport). Espaces de
> travail Animation et BD retirés du menu ; correctif de plantage du panneau des filtres.
>
> Sur la 4.5.1 : Pinceau MyPaint repensé : menu « Peinture »
> (Couvrante, Huile, Acrylique, Gouache, Aquarelle, Estompe) avec le trait de chaque
> choix, un curseur « Mélange » de « couvre » à « étale », et « Réglages ▾ » avec
> l'aperçu du trait en direct ; chaque brosse retient ses réglages ; liste « Brosse »
> par catégories pour le Pinceau classique. Sur la 4.5.0 : vectoriel
> > façon Illustrator, interrupteur général du magnétisme, barre d'options stable,
> 57 brosses libres. Journal détaillé : [`docs/SUIVI.md`](docs/SUIVI.md).

Ce n'est pas un thème ni un pack de raccourcis : le code de GIMP est modifié par une
série de patchs, complétée par des greffons, des thèmes et des données propres à
ChopGimp. Le logiciel reste **libre (GPL-3.0-ou-ultérieure)** et garde le format
**XCF** : un fichier ChopGimp s'ouvre dans un GIMP standard, qui y voit les pixels
rendus.

## Sommaire

- [Installer](#installer)
- [Premiers pas](#premiers-pas)
- [Fonctionnalités](#fonctionnalités)
- [Raccourcis principaux](#raccourcis-principaux)
- [Interrupteurs `CHOPGIMP_*`](#interrupteurs-chopgimp_)
- [Historique des versions](#historique-des-versions)
- [Organisation du dépôt](#organisation-du-dépôt)
- [Compiler et tester](#compiler-et-tester)
- [Licence et crédits](#licence-et-crédits)

---

## Installer

Les paquets de chaque version sont dans les
[**Releases GitHub**](https://github.com/matred73-coder/ChopGimp/releases).

| Fichier | Système | Installation |
|---|---|---|
| `ChopGimp-<version>.flatpak` | Linux | `flatpak install --user ChopGimp-<version>.flatpak` (l'environnement GNOME vient de Flathub) |
| `chopgimp-<version>-setup.exe` | Windows 10 / 11 | Double-clic |
| `ChopGimp-<version>-portable.zip` | Windows | À décompresser, sans installation |

- **À côté de GIMP** : ChopGimp s'installe sans toucher à un GIMP existant. Sa
  configuration est séparée (Linux : `~/.var/app/org.cen_na.ChopGimp/`).
- **Lancer** : menu des applications, ou `flatpak run org.cen_na.ChopGimp`.
- **Mises à jour** : Aide > Rechercher une mise à jour. ChopGimp vérifie aussi au
  démarrage, au plus une fois par jour, et ne dit rien s'il n'y a rien de nouveau
  (aucune donnée personnelle envoyée ; `CHOPGIMP_NO_UPDATE_CHECK=1` pour couper).
- **Parc de postes** : dépôt Flatpak privé signé avec mises à jour automatiques, voir
  [`docs/DEPLOIEMENT.md`](docs/DEPLOIEMENT.md).

Les paquets sont produits par GitHub Actions à chaque étiquette `v*`
([`docs/CI-WINDOWS.md`](docs/CI-WINDOWS.md)).

---

## Premiers pas

- **Guide de l'utilisateur**, rangé par tâche (vectoriser, objets, exports, CMJN,
  raccourcis) : [`docs/GUIDE.md`](docs/GUIDE.md).
- **Espaces de travail** (Fenêtres > Espace de travail) : Essentiel, Photographie,
  Peinture, Typographie, Illustration, et « Mon espace de travail ».
- **Fenêtre d'accueil** : la page « Créer » propose des formats en un clic et les
  fichiers récents, comme l'accueil de Photoshop.
- **Clic droit sur l'image** : un menu court selon ce qui est sélectionné (objets
  vectoriels, sélection, outil de peinture). Maj+clic droit donne le menu complet.
- **Recherche universelle** (Ctrl+F) : toutes les commandes, filtres et réglages.
- **En cas de problème** : chaque nouveauté se coupe par un
  [interrupteur](#interrupteurs-chopgimp_), et un rapport de plantage est enregistré
  dans `crash-reports/` (voir le guide).

---

## Fonctionnalités

### Interface façon Photoshop
- **Raccourcis et gestes Photoshop** : V, Ctrl+T, Espace pour la main (retour à
  l'outil au relâchement), Alt+clic droit glissé pour la taille et la dureté du
  pinceau, Ctrl+clic sur une vignette, Ctrl+Y pour l'épreuve écran, etc.
- **Boîte à outils par familles** : un clic sur l'outil actif ouvre la liste de son
  groupe ; la touche d'un groupe active l'outil affiché. Outils ajoutés : Main (H),
  Rotation de la vue (R), Forme (U), Lasso magnétique, Sélection rapide.
- **Barre d'options** pour une quarantaine d'outils, sur **deux lignes en
  permanence** (le canevas ne bouge plus en changeant d'outil). Les champs sont
  compacts (« 51 px ▾ », avec calculs « 2*5 ») ; ce qui ne tient pas passe dans « ⋯ ».
- **Curseurs façon Photoshop** : libellé, piste fine, valeur avec unité, Maj pour un
  réglage fin.
- **Menus dans l'ordre de Photoshop**, une seule place par commande : Image >
  Réglages (le menu Couleurs y est fondu), créations de calques en tête du menu
  Calque, un menu **Vecteur** pour tout le vectoriel, Affichage > Afficher et
  Magnétisme, Fenêtres par thème. Environ 650 libellés traduits.
- **Magnétisme** : Affichage > Magnétisme, avec un **interrupteur général**
  (Ctrl+Maj+; ou l'aimant de la barre d'état) qui coupe tout d'un coup — repères,
  grille, canevas, tracés, calques, objets, grille de perspective — sans perdre les
  options choisies. Les outils de peinture ne sont jamais aimantés.
- **Apparence** : thème « ChopGimp » en 7 variantes (accent, densité, polices Inter
  et Source Sans 3, taille de l'interface), panneaux modernisés, onglets de documents
  et barre d'état « Doc » façon Photoshop, icônes originales « PS-Line ».
- **Mode Toile** (Ctrl+Maj+F) : plein écran avec seulement les outils, les couleurs
  et les brosses.

### Calques et styles de calque
- **Styles de calque non destructifs** : ombre portée et interne, lueurs, biseau,
  contour, satin, incrustations de couleur, de dégradé et de motif ; fenêtre « Style
  de calque » unifiée, icône fx, copier / coller de style, « Pixelliser le style ».
- **Calques de réglage** (15 réglages), **calques de remplissage**, **options de
  fusion « Si »**, **compositions de calques**, **instantanés**.
- **Objets dynamiques** : Placer (lié ou incorporé), calques liés surveillés.
- **Outil Déplacement** : Maj+clic et rectangle pour plusieurs calques, un texte pris
  n'importe où dans son cadre, cadre de transformation.
- **Effets rapides** : cache par calque (gardé dans le XCF), effets consécutifs en une
  passe, flou limité à la zone touchée. Peindre reste fluide sur un calque à effets.

### Vectoriel façon Illustrator
- **Calques vectoriels à objets** : chaque objet a son tracé, sa pile de fonds et de
  contours (couleur, dégradé, motif, opacité, mode), sa transformation, ses verrous ;
  groupes imbriqués. **Calque > Nouveau calque vectoriel** crée un calque vide.
- **Objets dans le panneau Calques** : la bande « Objets de … » sous son calque (œil,
  cadenas, renommer, glisser pour réorganiser ou grouper, opacité et mode). Un clic
  sur un objet le sélectionne sur le canevas, quel que soit l'outil.
- **D'un calque à l'autre** : glisser des objets vers un autre calque, le carré coloré
  de sélection, Vecteur > Envoyer vers le calque, Ctrl+X / Ctrl+V d'objets,
  Ctrl+Maj+V coller sur place ; glisser des objets vers un autre document ; SVG
  d'Inkscape ou d'Illustrator collé ou glissé en objets.
- **Sélection (V) et Sélection directe (A)** : objets de **plusieurs calques à la
  fois** (déplacer, aligner, grouper, styles en une seule annulation), mode
  **isolation** (double-clic, le reste voilé de blanc), Sélectionner > Même (fond,
  contour, épaisseur, aspect, opacité, mode), Ctrl+Alt+clic pour l'objet du dessous,
  **repères commentés** (bords, centres, nœuds, distances, espacements égaux).
- **Effets par objet** : effets vivants (Zigzag, Ondulation, Rugosité, Torsion,
  Flèches…) et effets d'image (ombre portée, lueurs, flou, biseau) ; **panneau Aspect**
  (pile fonds / contours / effets, Décomposer l'aspect), **panneau Styles graphiques**
  (aspects enregistrés, partagés entre documents).
- **Dessiner** derrière ou à l'intérieur (Maj+D), **Modification globale** des objets
  identiques, couleur de calque pour la sélection, **Vue tracés** (Ctrl+Alt+Maj+Y).
- **Outils** : Plume, Courbure, Crayon vectoriel, Lissage, Ciseaux, Cutter, Jonction,
  Gomme vectorielle, angles dynamiques, spirale, arc, grilles, **Largeur** (Maj+W,
  profils réutilisables), **Pinceau goutte**, **Transition**, **Filet de dégradé**,
  dégradé libre.
- **Pathfinder, Bâtisseur de formes**, décalages, simplification, effets de tracé
  (moteur lib2geom d'Inkscape) ; **Distorsion** (Déformation, Enveloppe, Distorsion
  libre) ; **Peinture dynamique** (K / Maj+K) ; **Symboles** ; masques d'opacité,
  motifs vectoriels, formes de pinceau (Calligraphique, Art, Motif, Dispersion),
  répétitions radiale / grille / miroir.
- **Transformations précises** : panneau Transformation, Répéter (Ctrl+D),
  Transformer chaque, objet clé.
- **Plans de travail** (Maj+O, export par plan) et **grille de perspective** à 1, 2 ou
  3 points de fuite.
- **Couleurs globales** et **Redéfinir les couleurs** (harmonies, réduction à N
  couleurs).

### Vectoriser (Vectorisation dynamique)
- Moteurs **potrace**, **autotrace** (ligne centrale) et **depixelize** (pixel art).
- 13 préréglages façon Illustrator et toutes les options avancées ; aperçu en direct,
  calcul annulable, sélection seule.
- Le résultat reste réglable ; « Décomposer » le fige en objets ordinaires.

### Texte
- Outil Texte refait : texte de point ou de paragraphe, poignées, surlignage par ligne.
- **Sélecteur de polices** : aperçu, thèmes (avec / sans empattement, manuscrites…),
  thèmes personnels, polices installées détectées sans redémarrer.
- Panneaux **Caractère** et **Paragraphe**, styles de texte, glyphes, texte déformé,
  sur tracé ou dans une forme, **orthographe française** (Hunspell, dictionnaire de
  Grammalecte).

### Peinture et dessin
- **Classique | Mélange** (touche ²) : **Pinceau mélangeur** façon Photoshop, en mots
  de peintre. Dans la barre : **Peinture ▾** (Couvrante, Huile, Acrylique, Gouache,
  Aquarelle, Estompe — chaque choix montre son trait avec la brosse actuelle) et un
  curseur **Mélange** de « couvre » à « étale ». **Réglages ▾** : Mélange (couvre ↔
  étale), Charge (se vide ↔ ne se vide pas, mesurée à l'écran), Épaisseur (diluée ↔
  épaisse), au-dessus d'un **aperçu du trait en direct** sur deux couleurs déjà
  peintes. **Chaque brosse MyPaint retient ses réglages** ; une brosse jamais réglée
  part de valeurs tirées d'elle-même (une estompe étale, une aquarelle est diluée).
- Stabilisateur, courbe de pression, palette contextuelle (Maj+clic droit), boutons
  du stylet façon Photoshop ; souris et stylet partagent l'outil (la gomme Wacom garde
  le sien).
- Texture de papier, QuickShape, préréglages Huile, Gouache, Aquarelle, Fusain,
  Pastel ; brosses MyPaint rangées en 10 catégories ; panneau **Harmonies** (roue
  chromatique, nuances, enregistrement en palette).
- **Liste « Brosse » par catégories** pour le Pinceau classique aussi : les brosses
  ChopGimp en tête, puis celles de GIMP et les vôtres.
- **57 brosses libres** en 8 catégories (huile, couteau et estompe, crayon et
  esquisse, aérographe et nuages, textures, nature, poussière, étincelles) et
  11 préréglages « Libre — … », tirés de GIMP Paint Studio et du kit de David Revoy.
- **Atelier** : calque de croquis bleu, aplats sous l'encrage, guides de perspective,
  fenêtre de références, enregistrement en accéléré.

### Retouche photo et IA locale
- **Camera Raw** (réglages non destructifs), mise à l'échelle selon le contenu,
  recadrage en perspective, Redresser.
- **Remplir d'après le contenu** et **correcteur localisé** (Resynthesizer),
  séparation de fréquences, netteté optimisée, Sélectionner et masquer.
- **IA hors ligne** (onnxruntime) : Sélectionner le sujet, Supprimer l'arrière-plan,
  Agrandir ×2 à ×4. Les modèles sont téléchargés une seule fois, après accord ; les
  images ne quittent pas l'ordinateur.

### CMJN et impression
- **Image > Mode > CMJN** avec profils ECI (ISO Coated v2 fourni, PSO v3 en un clic),
  Convertir en profil CMJN, fenêtre « profil incorporé différent ».
- **Exporter pour l'imprimeur** : PDF/X-4 vectoriel, PDF/X-1a, TIFF CMJN, fond perdu,
  traits de coupe, un fichier ou une page par plan de travail.

### Fichiers
- **PSD** : import avancé (textes et formes modifiables, masques vectoriels, effets,
  calques de réglage, objets dynamiques, rapport d'import) et export façon Photoshop
  (styles, calques de forme, textes modifiables ; relu sans perte).
- **PDF, Illustrator, EPS, SVG** importés en objets modifiables (groupes, dégradés,
  masques d'écrêtage).
- **Export SVG** (un `<path>` par objet, calques Inkscape), **PDF et EPS vectoriels**
  (calques PDF, modes de fusion, masques), **export pour le web** avec poids du
  fichier, **traitement par lots**, **génération de ressources**.
- **Enregistrement automatique** et récupération après plantage.

### Animation et BD (4.4)
Le code est en place, mais **les menus Animation et BD sont masqués depuis la 4.5.0**,
le temps de finir les corrections.
- **Animation** : calques animés image par image, pelure d'oignon, feuilletage,
  mouvement interpolé avec courbes de vitesse, trajectoires, pantin articulé et os,
  caméra, effets animés, son ; export GIF, WebP, APNG, sprites, MP4 (H.264, AV1),
  WebM avec le son.
- **BD** : planches, couverture, chemin de fer, cases, bulles, onomatopées, ordre de
  lecture, lettrage ; export PDF, CBZ, webtoon.

### Performances et fiabilité
- Rendu par tranches pendant l'action, « Aperçu rapide », brouillons en résolution
  réduite, rendu en arrière-plan en option.
- Vectoriel rapide : rendus d'objets en cache et en parallèle, annulation partielle,
  caches d'une seule couleur 4× plus légers.
- mimalloc ; babl et GEGL en -O3 avec LTO ; GIMP en LTO + PGO ; 48 conversions
  directes ajoutées à babl.
- **Traceur de plantage** : journal de session, rapport avec pile d'appels
  (`tools/crash_symbolize.sh`).

---

## Raccourcis principaux

| Raccourci | Action |
|---|---|
| V / A | Sélection (Déplacement) / Sélection directe |
| P / U / T | Plume / Forme / Texte |
| B / E / G | Pinceau / Gomme / Dégradé |
| L / M / W | Lasso / Rectangle de sélection / Baguette magique |
| H / R / Espace | Main / Rotation de la vue / Main tant que la touche est enfoncée |
| Maj+W / Maj+O | Largeur / Plan de travail |
| K / Maj+K | Pot de peinture dynamique / Sélection de peinture dynamique |
| ² | Classique / Mélange |
| Ctrl+T | Transformation manuelle |
| Ctrl+D | Répéter la dernière transformation (objets) |
| Ctrl+G / Ctrl+Maj+G | Grouper / Dissocier |
| Maj+D | Mode de dessin (normal, derrière, à l'intérieur) |
| Ctrl+Maj+V | Coller sur place |
| Ctrl+Maj+; | Magnétisme : tout activer / tout couper |
| Ctrl+Alt+Maj+Y | Vue tracés |
| Ctrl+Z / Ctrl+Maj+Z | Annuler / Rétablir |
| Alt+clic droit glissé | Taille et dureté du pinceau |
| Ctrl+F | Recherche universelle |
| Ctrl+Maj+F | Mode Toile |
| Ctrl+Maj+Alt+I | Grille de perspective |
| Ctrl+Maj+Alt+X | Peinture dynamique |
| Ctrl+Maj+Alt+W | Exporter sous |

La liste complète est dans Édition > Raccourcis clavier et dans le
[guide](docs/GUIDE.md#6-raccourcis-clés).

---

## Interrupteurs `CHOPGIMP_*`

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

**Système et diagnostic**

| Variable | Effet |
|---|---|
| `CHOPGIMP_NO_MIMALLOC` | Allocateur de la glibc au lieu de mimalloc (Flatpak) |
| `CHOPGIMP_NO_SESSION_LOG` | Pas de journal de session (traceur de plantage) |
| `CHOPGIMP_CRASH_TEST` | Provoque un plantage de test (`N`, ou `tN` dans un fil de calcul) |
| `CHOPGIMP_DEBUG_RENDER`, `CHOPGIMP_DEBUG_GRAPH`, `CHOPGIMP_FUSED_STYLES_DEBUG`, `CHOPGIMP_FX_CACHE_DEBUG` | Messages de diagnostic du rendu, du graphe GEGL, des effets fusionnés et du cache des effets |

Les options de compilation (`make build LTO=… PGO=… GIMP_O=…`) passent par
`CHOPGIMP_LTO`, `CHOPGIMP_PGO` et `CHOPGIMP_GIMP_O` : voir le Makefile.

---

## Historique des versions

| Versions | Étape |
|---|---|
| 1.0 – 2.1 | « PhotoGIMP Pro » : thème, raccourcis et disposition façon Photoshop sur un GIMP non modifié |
| 3.0 – 3.11 | GIMP recompilé en Flatpak : gestes Photoshop, barre d'options, outil Forme, styles de calque, premiers greffons, installateur Windows |
| 3.12 – 3.16 | Panneaux, outils vectoriels avancés (lib2geom), curseurs, texte |
| 3.17 – 3.24 | Apparence, outil Texte refait, PSD, PDF / AI / EPS / SVG, IA locale, dessin |
| 3.25 – 3.26 | Performances, barre d'options compacte, curseurs et panneaux modernisés |
| 3.27 – 3.28 | Objets vectoriels, panneaux Objets / Aspect / Contour, Vectoriser, menus façon Photoshop, Peinture dynamique, Symboles, Lasso magnétique, Sélection rapide |
| 3.29 – 3.32 | Vectoriel complet (Courbure, Largeur, Transition, filet, vectoriel rapide), Pinceau goutte et formes de pinceau, plans de travail, grille de perspective, export PDF / EPS / PSD façon Photoshop, interface Photoshop |
| 3.99 – 4.1 | Recette complète (tests, bancs de performance et graphique), LTO + PGO, guide de l'utilisateur ; allègement du code |
| 4.2 | CMJN et export pour l'imprimeur ; SVG collé en objets ; mode Toile, Harmonies, sélecteur de polices, mise à jour intégrée ; Pinceau mélangeur et « Classique \| Mélange » ; barre d'options sur deux lignes |
| 4.3 | Menus allégés, clic droit selon le contexte |
| 4.4 | Animation et mode BD (menus masqués depuis la 4.5) |
| 4.5 | 4.5.10 : gros XCF ouverts / enregistrés sans « ne répond pas » (progression, clics ignorés pendant le chargement), Fusionner les calques sélectionnés (Ctrl+E), Ctrl+G qui groupe, Supprimer les calques masqués (repris de la 4.6.3), avertissement du pantin à la réouverture corrigé. 4.5.9 : plantage en quittant corrigé, copie d'export orpheline supprimée, double ouverture depuis l'accueil et avertissements de la barre d'état corrigés. 4.5.8 : Fichier > Préparer des PDF… (formats, fond perdu, traits de coupe, gris / CMJN avec profil ICC, PNG/JPG, PDF regroupé, planche contact, préréglages). 4.5.7 : publication de la 4.5.6 (CI de l'écran d'accueil réparée). 4.5.6 : texture de papier du Pinceau corrigée (plus de quadrillage, grain lissé), motif et échelle dans la barre, écran d'accueil à la bonne version. 4.5.5 : aplatissement des affiches PDF (Fichier), espaces Animation et BD retirés du menu, correctif du panneau des filtres, release Windows réparée. 4.5.1 : brosses MyPaint qui retiennent leurs réglages, échelle de « Peinture » à l'écran, liste « Brosse » classique par catégories. 4.5.0 : vectoriel façon Illustrator : objets d'un calque à l'autre, sélection sur plusieurs calques, isolation, effets vivants et effets d'image par objet, Aspect et Styles graphiques, dessiner derrière / à l'intérieur, modification globale, glisser entre documents ; nouveau calque vectoriel vide ; interrupteur général du magnétisme ; barre d'options stable ; 57 brosses libres |

Le détail de chaque version (fait, vérifié, reste à faire) est dans
[`docs/SUIVI.md`](docs/SUIVI.md).

---

## Organisation du dépôt

| Dossier | Contenu |
|---|---|
| `patches/gimp-3.2.8/` | Les modifications de GIMP : 23 thèmes (T01 – T23) et l'icône Windows, appliqués dans l'ordre ([`docs/dev/PATCHS.md`](docs/dev/PATCHS.md)) |
| `patches/gegl-0.4.72/`, `patches/babl-0.1.128/` | Patchs de GEGL et de babl (performances, styles de calque, traductions) |
| `plug-ins/` | 14 greffons Python : PSD, PDF, vectoriel, effets, IA, web, texte, atelier, animation, mise à jour… |
| `themes/`, `icons/`, `cursors/`, `branding/` | Thèmes (générés depuis `themes/src/`), icônes (`icons/build_icons.py`), curseurs, marque |
| `config/`, `presets/`, `data/` | Raccourcis, menus, dispositions, préréglages, palettes, dictionnaire |
| `flatpak/` | Manifeste Flatpak (généré par `tools/make_manifest.py`) et lanceur |
| `tools/` | Générateurs (menus, raccourcis, thèmes, brosses…), tests (`tools/dev/smoke.sh`), banc graphique (`tools/gui-test/`), scripts Windows |
| `docs/` | Guide, journal des versions, plans, déploiement, compilation Windows, CI, crédits ; `docs/dev/` : notes de développement |
| `.github/workflows/` | Paquets Flatpak et Windows automatiques |

En chiffres : environ 145 000 lignes ajoutées à GIMP dans 549 fichiers (dont
168 fichiers `chopgimp-*` nouveaux), 12 patchs sur GEGL et babl, 14 greffons,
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
- **Windows** : [`docs/COMPILATION-WINDOWS.md`](docs/COMPILATION-WINDOWS.md) (MSYS2
  CLANG64), ou GitHub Actions.

## Licence et crédits

ChopGimp est un logiciel libre sous **GPL-3.0-ou-ultérieure**, comme GIMP. Il
s'appuie sur GIMP, GEGL et babl, Resynthesizer, lib2geom et Inkscape, potrace,
autotrace, libdepixelize, liblqr, onnxruntime, mimalloc, Hunspell et le dictionnaire
de Grammalecte. Les brosses libres viennent de **GIMP Paint Studio** (Ramon Miranda,
CC-BY-SA 3.0) et du kit **Chaos & Evolutions** (David Revoy / Blender Foundation,
CC-BY 3.0). Détails : [`docs/CREDITS.md`](docs/CREDITS.md).

ChopGimp n'est ni affilié ni approuvé par l'équipe GIMP ni par Adobe. Photoshop et
Illustrator sont des marques d'Adobe, citées seulement pour décrire le comportement
imité.
