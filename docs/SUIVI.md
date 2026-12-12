# ChopGimp — suivi du plan d'attaque (depuis la 3.16.1)

Plan complet : lots 0 à 6, idées en plus, calendrier de 17 étapes (voir l'historique des commits « ChopGimp 3.x »).

| Étape | Version | Contenu | État |
|---|---|---|---|
| 1 | 3.16.2 | Fin de la revue de code | ✅ livrée |
| 2 | 3.17.0 | Apparence I (variantes, rem, accent, densité, polices, menu) | ✅ livrée |
| 3 | 3.17.1 | Apparence II (préférences, espaces de travail, barre d'outils, écran d'accueil) | ✅ livrée |
| 4 | 3.18.0 | Refonte de l'outil Texte | ✅ livrée |
| 5 | 3.19.0 | PSD I | ✅ livrée |
| 5 bis | 3.19.1 | Traceur de plantage + correctif (hors plan) | ✅ livrée |
| 5 ter | 3.19.2 | Retours d'utilisation (remplissage, filtres, styles, sélection auto) | ✅ livrée |
| 6 | 3.19.3 | PSD II | ✅ livrée |
| 7 | 3.20.0 | Vectoriel I (PDF/AI, + EPS et SVG en avance) | ✅ livrée |
| 8 | 3.20.1 | Vectoriel II (Placer, objets dynamiques, aperçus) | ✅ livrée |
| 9 | 3.20.2 | Vectoriel III (SVG natif, export SVG) | ✅ livrée |
| 10 | 3.21.0 | Base I | ✅ livrée |
| 11 | 3.21.1 | Base II | ✅ livrée |
| 12 | 3.21.2 | Base III | ✅ livrée |
| 13 | 3.22.0 | IA locale | ✅ livrée |
| 14 | 3.23.0 | Dessin I « Confort » | ✅ livrée |
| 15 | 3.23.1 | Dessin II « Peintre » | ✅ livrée |
| 16 | 3.23.2 | Dessin III « Atelier / BD » | ✅ livrée |
| 17 | 3.24.0 | Revue finale | ✅ livrée |
| 18 | 3.24.1 | Optimisation « légèreté » et nettoyage en profondeur | ✅ livrée |

## 3.16.2 — fin de la revue de code

- **Panneaux** :
  - un panneau a maintenant sa propre fenêtre : la partie coupée d'un groupe réduit ne capte plus les clics du groupe d'en dessous ;
  - réduire la fenêtre n'écrase plus les groupes du bas sous leur barre d'onglets ;
  - la zone de dépôt ne recouvre plus un dernier groupe réduit ;
  - le bouton « vignettes recadrées » est synchronisé entre panneaux Calques.
- **Vignettes** : le recadrage se fait sur la transparence. Avant, il se faisait sur la couleur des coins, d'où une vignette vide pour une forme pleine. Le même correctif protège le recadrage automatique fait avant une transformation, qui pouvait rogner un calque opaque à bords unis.
- **Styles de calque** : l'aperçu ne laisse plus de trace dans l'historique, Annuler rend les filtres d'origine à l'identique, et une seule étape est créée à la validation. Appliquer un style de texte pendant l'édition crée aussi une seule étape.
- **Texte** :
  - texte sur tracé : on vérifie le nom du tracé (copie dans une autre image) ;
  - tirets et extrémités du contour respectés sur un texte déformé ;
  - guillemets typographiques corrects en mode refrappe.
- **Raccourci Maj+C** renommé « Perspective (transformation) » ; le vrai recadrage en perspective arrive à l'étape 10.
- **Banc de test graphique** : la vue d'ensemble GNOME est fermée par D-Bus (commande `nooverview`), et `CHOPGIMP_GUITEST_FLATPAK_ARGS` permet de passer des variables à l'application.

**Bugs connus restants** : Ctrl+poignée dérive légèrement sur un texte transformé (sera revu avec la refonte du Texte, étape 4).

## 3.17.0 — Apparence I

- **Thème « ChopGimp »**, généré par `tools/build_themes.py` à partir de `themes/src/` :
  - 7 variantes de couleurs : Sombre (Photoshop), Gris moyen, Gris clair, Clair, Contraste élevé, Anthracite (Affinity), Gris bleuté (Krita) ;
  - plus aucune couleur codée en dur dans la surcouche, vérification automatique (`--check`) ;
  - l'ancien nom « PS-Dark » renvoie vers ChopGimp.
- **Tailles en rem** : la taille de police des Préférences et la « Taille de l'interface » s'appliquent partout.
- **Menu Affichage > Apparence**, appliqué à chaud :
  - variante ;
  - couleur d'accent (8 couleurs ou celle de la variante) ;
  - densité (compacte, normale, aérée) ;
  - police (Inter, Source Sans 3, système) ;
  - taille de l'interface (90 / 100 / 115 / 130 %).
- **Polices Inter et Source Sans 3 fournies** (OFL) ; sous Windows, enregistrées au démarrage (`AddFontResourceEx`) pour que l'interface ne retombe plus sur une police de secours.
- **La zone autour de l'image suit le thème** (fond clair dans les variantes claires).
- Réglages enregistrés dans `chopgimprc [appearance]`.

## 3.17.1 — Apparence II

- **Préférences > Interface > Apparence** : variante, accent, densité, police, taille de l'interface (mêmes réglages que le menu).
- **Fenêtres > Espace de travail** : Essentiel, Photographie, Peinture, Typographie, Illustration, et « Mon espace de travail » (Enregistrer l'espace de travail). Les dispositions sont générées par `tools/build_layout.py` (`config/workspaces/`) et appliquées à chaud.
- **Fenêtres > Modifier la barre d'outils…** : ouvre directement Préférences > Boîte à outils (outils visibles, groupes).
- **Écran d'accueil** :
  - affiché au démarrage ;
  - onglet Créer : 7 documents en un clic (Par défaut, A4, Instagram, Story, Bannière, 4K, Toile), vignettes plus grandes pour les images récentes.

## 3.18.0 — Refonte de l'outil Texte

- **Sélection** : un seul surlignage bleu par ligne, au lieu d'un carré par caractère.
- **Plus de barre de style flottante sur le canevas** (désactivée par défaut). Ses réglages sont dans la barre d'options :
  - police et taille ;
  - couleur ;
  - gras, italique, souligné, barré (G / I / S / B) ;
  - alignement ;
  - approche et interlignage ;
  - cadre ;
  - déformation ;
  - panneaux.
- **Poignées** : sur un texte de point (cadre dynamique), elles mettent le texte à l'échelle. Sur un texte de paragraphe, elles redimensionnent le cadre, et Ctrl met à l'échelle.
- **Sélecteur de polices avec aperçu complet** (bouton ▾ du panneau Caractère) :
  - chaque police est dessinée dans sa propre face, avec le texte du calque comme échantillon ;
  - recherche et filtre par catégorie ;
  - aperçu en direct sur le calque au survol et aux flèches.
- **Nouveaux panneaux** :
  - « Polices » : toutes les polices en rendu réel ;
  - « Textes du document » : la liste des calques de texte ; un clic sélectionne le calque et passe en édition.
- **Effets en un clic** dans le panneau Caractère : style de calque, contour, dégradé.
- L'espace de travail Typographie affiche ces panneaux.

**Reporté** :
- curseurs des axes des polices variables. Les instances nommées sont déjà listées. Reporté à l'étape 17 ;
- dérive de Ctrl+poignée sur un texte avec effets.

## 3.19.0 — Import PSD I

- **Nouveau plug-in `chopgimp_psd`**, prioritaire pour les .psd et .psb :
  - l'import de GIMP charge d'abord les pixels, les groupes, les masques et les modes ;
  - `psdparse.py`, en Python pur, relit ensuite la section des calques (370 Mo lus en 0,2 s, sans toucher aux pixels) ;
  - chaque calque est retrouvé par son identifiant Photoshop.
- **Textes → calques de texte modifiables** :
  - police (nom PostScript retrouvé via fontconfig), taille, couleur, approche, interlignage, alignement ;
  - plusieurs styles dans un calque, en balises ;
  - texte de point ou cadre de paragraphe ;
  - rotation, inclinaison et étirement en transformation modifiable ;
  - déformation de Photoshop vers les 15 styles ChopGimp.
- **Formes → calques vectoriels** (fond uni, contour avec épaisseur, extrémités, angles et tirets).
- **Masques vectoriels** → masque de calque, plus un chemin du même nom.
- **Effets (lfx2) → styles ChopGimp** : ombre portée, ombre interne, lueurs, biseau, incrustation couleur, contour, incrustation de dégradé. Les anciens effets posés par l'import de GIMP sont retirés pour éviter le doublon.
- **Originaux** : les calques pixellisés remplacés sont gardés dans le groupe masqué « ⟲ Originaux ».
- **Polices absentes** : fenêtre de remplacement ; la correspondance est mémorisée dans `chopgimp-psd.json`.
- **Rapport** de ce qui est repris, approximé ou ignoré. Il est aussi enregistré dans le parasite d'image `chopgimp-psd-report`.
- **Couleurs des styles de calque** : elles étaient traitées en RVB linéaire, donc rendues trop claires. Elles sont maintenant en sRGB (`chopgimp_fx`).
- **PSD de test** généré par `tools/fixtures/make_psd.py` ; 8 tests ajoutés.

**Limites**, traitées en 3.19.1 :
- calques de réglage et de remplissage ;
- objets dynamiques ;
- contour intérieur ou extérieur d'une forme, rendu centré.

## 3.19.1 — Traceur de plantage (hors plan)

- **Journal de session** : la sortie de ChopGimp et de ses plug-ins est copiée, horodatée, dans `<dossier GIMP>/logs/session-AAAAMMJJ-HHMMSS.log`. Les 10 dernières sessions sont gardées. Les actions, les plug-ins lancés et les images ouvertes y sont notés.
- **Rapport de plantage fiable** (`app/chopgimp-crash.c`) :
  - il est écrit pour SIGSEGV, SIGBUS, SIGFPE, SIGILL et SIGABRT, quel que soit le fil, avant le traitement de GIMP ;
  - il n'utilise que des appels sûrs dans un signal, et une pile de secours ;
  - il contient le signal, le fil, la pile des plug-ins en cours, les 16 dernières actions, les images ouvertes, la mémoire, la pile d'appels et la fin du journal ;
  - il est enregistré dans `CrashLog/chopgimp-crash-*.txt`.
- **Au démarrage suivant**, une fenêtre « ChopGimp s'est arrêté brutalement » propose de copier le rapport ou d'ouvrir le dossier.
- **`tools/crash_symbolize.sh <rapport> [commit Debug]`** traduit la pile en fonction, fichier et ligne, avec les symboles de l'extension `org.cen_na.ChopGimp.Debug` (via eu-addr2line).
- **Test** : `CHOPGIMP_CRASH_TEST=N` (ou `tN` pour un fil de calcul) fait planter volontairement, pour le banc de test uniquement.
- **Plantage corrigé** : Ctrl ou Maj pendant une transformation, après le passage Déplacement → Transformation. Une ancienne grille restait liée aux réglages de l'outil et appelait son outil détruit (`gimp_transform_grid_tool_widget_changed`). Les grilles sont maintenant toujours libérées et débranchées.
- **Import PSD** :
  - procédure de vignette propre au plug-in (l'erreur au démarrage disparaît) ;
  - une police de remplacement mémorisée qui est un alias (Sans-serif) est reconnue.
- **Barre d'options de la transformation** : libellés lisibles pour les contraintes.

## 3.19.2 — Retours d'utilisation (livrée)

Signalés le 2026-11-13 en utilisant ChopGimp sur une affiche (scan 2480×3510) :

1. **Calques sans bords pour le remplissage et la peinture** : Édition > Remplir, le pot de peinture et les pinceaux agrandissent automatiquement le calque pour couvrir la sélection ou le trait. Aujourd'hui, une sélection hors des limites du calque ne se remplit pas : c'est le cas dans afficheDANY.xcf, où des calques sont décalés de (-1046, -1301).
2. **Réglages du menu Couleurs fusionnés par défaut** (Désaturer, Luminosité-Contraste, Teinte-Saturation, Niveaux, Courbes…), comme dans Photoshop, avec une case « Garder modifiable ». Aujourd'hui, ils restent en filtres actifs, et peindre ou remplir s'affiche alors filtré et rame.
3. **Avertissement dans la barre d'état** quand on peint ou remplit un calque très transparent (opacité < 50 %), masqué, ou qui porte des filtres actifs.
4. **Erreurs internes du journal** : `gimp_tool_set_active_modifier_state: assertion 'display == tool->focus_display'` (touche modificatrice pendant un collage ou un remplissage).
5. **Styles et contours avec fenêtre de réglage** :
   - Style de calque > Contour, Lueur externe et Ombre interne ouvrent la fenêtre « Style de calque… » avec l'effet coché ;
   - Tracé > Contour à l'intérieur / à l'extérieur ouvrent une petite fenêtre (épaisseur, couleur, aperçu) ;
   - le bouton Contour du panneau Caractère ouvre la même fenêtre ;
   - les libellés prennent des points de suspension « … ».
6. **Sélection automatique du calque (outil Déplacement)** :
   - le calque cliqué devient le calque actif et est mis en surbrillance dans le panneau Calques, comme dans Photoshop ;
   - un clic dans le vide garde le calque actuel ;
   - Maj+clic ajoute le calque à la sélection.

**Fait en 3.19.2** :
1. **Remplissage et peinture** :
   - Édition > Remplir et le pot de peinture agrandissent le calque jusqu'à la sélection, ou jusqu'à l'image entière (`core/chopgimp-layer-grow.c`) ;
   - les pinceaux ont « Agrandir les calques » activé par défaut.
2. **Réglages Couleurs et Filtres** : « Appliquer directement au calque » est coché par défaut ; décoché, le réglage reste un filtre modifiable.
3. **Avertissements dans la barre d'état**, une fois par calque : calque masqué, opacité < 50 %, filtres actifs.
4. **Assertion `focus_display`** : une touche modificatrice destinée à une autre image est ignorée.
5. **Fenêtres de réglage** :
   - Contour…, Lueur externe… et Ombre interne… ouvrent Style de calque avec l'effet coché, en gras et en aperçu ; le contour et l'incrustation couleur sont à 100 % par défaut ;
   - Contour à l'intérieur… / à l'extérieur… demandent l'épaisseur et la couleur ;
   - le bouton Contour… du panneau Caractère passe aussi par Style de calque.
6. **Sélection automatique** : le calque cliqué devient le calque actif (`move-tool-changes-active` activé par défaut). Maj+clic n'est pas modifié : il sert déjà à basculer le mode de l'outil.

**Également corrigé** :
- **Plantage pendant « Déformer le texte »** : double libération dans `chopgimp_text_fx_moves_glyphs`, à chaque redessin d'un texte déformé en cours d'édition.
- **Fenêtres de plug-ins passant derrière ChopGimp** (par exemple « Polices absentes » à l'ouverture d'un PSD), qui donnaient l'impression d'un logiciel figé. Toutes sont maintenant rattachées à la fenêtre de l'image (`libgimp/gimpui.c`).
- **Rapport de plantage** : les plug-ins terminés ne restent plus « en cours ».
- **Barre d'options de la sélection rectangulaire** : libellés lisibles.

## 3.19.3 — Import PSD II et export PSD

- **Calques de réglage → filtres modifiables** :
  - Niveaux (par couche, avec gamma) et Courbes (vraie courbe par couche) ;
  - Luminosité/Contraste, Teinte/Saturation, Coloriser, Balance des couleurs (tons foncés, moyens, clairs) ;
  - Négatif, Isohélie, Seuil, Exposition, Mélangeur de couches ;
  - Noir et blanc (3 couleurs sur 6) et Vibrance, rendus de façon approchée.
- **Placement des réglages** :
  - comme dans Photoshop, un réglage agit sur ce qui est en dessous : il devient un groupe « ◐ nom » contenant les calques du dessous, avec le filtre ;
  - un réglage écrêté devient un filtre sur son calque de base ;
  - l'opacité et la visibilité du réglage sont reprises.
- **Calques de remplissage** : la couleur unie devient un calque vectoriel couvrant l'image ; un dégradé ou un motif garde ses pixels, avec une mention dans le rapport.
- **Objets dynamiques incorporés** (`lnk2`/`lnkD`) : le fichier est extrait dans `<dossier GIMP>/psd-objets/<fichier>/` et devient un **calque lié**, placé d'après les 4 coins de la transformation.
- **Identifiants Photoshop** : quand l'import de GIMP donne le même identifiant à son groupe d'écrêtage qu'au calque, c'est le vrai calque qui est retenu.
- **Export PSD** (`plug-ins/file-psd/psd-chopgimp.c`) :
  - les calques vectoriels sont écrits comme **calques de forme** Photoshop (tracé, fond uni, contour) ;
  - option « **Textes modifiables (expérimental)** », désactivée par défaut : les calques de texte sont écrits comme calques de texte Photoshop, avec une mise en forme simple ;
  - nombres écrits avec un point, quelle que soit la langue (l'export en français écrivait « 36,0 »).
- **6 nouveaux tests**, dont l'aller-retour PSD (forme et texte relus modifiables) : 72 tests.

**À vérifier dans Photoshop** : l'export des textes, que je ne peux pas tester ici.

## 3.20.0 — Vectoriel I : PDF, Illustrator, EPS, SVG

- **Approche** (plus simple et portable que l'OutputDev C++ prévu) :
  - poppler (accessible depuis Python grâce à l'introspection activée dans le manifeste) et librsvg dessinent sur une surface **CairoScript** ;
  - `plug-ins/chopgimp_pdf/cairoscript.py` relit cet enregistrement : tracés de Bézier, couleurs, contours (épaisseur, extrémités, angles, tirets), dégradés, images incorporées.
- **PDF / AI moderne** (`file-chopgimp-pdf-load`, prioritaire) :
  - chaque **calque PDF (OCG, calques d'Illustrator)** devient un groupe : la page est rendue une fois par calque, et les objets propres à chaque calque sont séparés de ceux de la base ; la visibilité est reprise ;
  - tracés → **calques vectoriels** (fond, contour) ; les objets consécutifs de même style sont réunis, avec un plafond réglable (1 500 objets) au-delà duquel la page est importée en image ;
  - **images** → calques d'image placés sur leurs 4 coins ;
  - **textes** → calques de texte modifiables, ligne par ligne, avec police (polices standard Helvetica/Times/Courier ramenées à leur famille), taille et couleur ; ou contours vectoriels ;
  - **dégradés** → pixels exacts du rendu, masqués par la forme ;
  - **rendu de référence** de la page, masqué, pour comparer ;
  - fenêtre d'options (calques modifiables ou image comme avant, pages, texte, résolution, plafond, calques masqués) et rapport.
- **EPS / PS / ancien AI** (`file-chopgimp-eps-load`) : la bibliothèque Ghostscript du paquet (`libgs`, sans commande `gs`) convertit en PDF, puis même import.
- **SVG** (`file-chopgimp-svg-load`) : librsvg dessine chaque calque Inkscape séparément (groupes, visibilité) ; les textes sont relus dans le XML (position, taille, police, gras/italique, couleur) et deviennent modifiables ; dégradés en pixels.
- **Corrigé** :
  - signature de fichier de même longueur que celle de GIMP, sinon la priorité ne compte pas ;
  - procédure de vignette déclarée avant l'import (PSD aussi).
- **5 nouveaux tests** (`tools/fixtures/make_pdf.py`, `make_vector.py`) : 77 tests.

**Limites** :
- les découpes (masques d'écrêtage) ne sont pas appliquées aux vecteurs : voir le rendu de référence ;
- les calques PDF imbriqués sont mis à plat ;
- un texte situé dans un calque PDF va dans le groupe « Textes ».

## 3.20.1 — Vectoriel II : Placer et objets dynamiques

- **Fichier > Placer (lié)…** (Ctrl+Alt+Maj+O) et **Placer (incorporé)…** (Ctrl+Alt+O) : les actions « Ouvrir comme calque lié / comme calques » de GIMP, renommées comme dans Photoshop. Un calque lié est surveillé : il se met à jour quand son fichier change.
- **Calque > Objet dynamique** (`plug-ins/chopgimp_smart`) :
  - **Convertir en objet dynamique** : les calques sélectionnés sont enregistrés dans un XCF (`<dossier GIMP>/objets-dynamiques/<image>/`) et remplacés par un calque lié, à la même place ;
  - **Modifier le contenu** : ouvre le fichier lié ; il suffit de l'enregistrer pour mettre à jour l'objet ;
  - **Remplacer le contenu…** : lie le calque à un autre fichier.
- **Vignettes** dans la fenêtre d'ouverture : SVG (rendu par librsvg ; l'import SVG de GIMP n'en avait pas), EPS/PS/AI et PDF (vignettes d'origine).
- **2 nouveaux tests** : 79 tests.

## 3.20.2 — Vectoriel III : export SVG et aller-retour

- **Export SVG** (`plug-ins/common/file-svg.c`, celui de GIMP, enrichi) :
  - **nombres avec un point quelle que soit la langue** : en français, l'export d'origine écrivait `opacity="1,000000"`, un SVG invalide ;
  - les **calques masqués** sont exportés masqués (`display:none`), au lieu d'être perdus ;
  - les groupes deviennent des **calques Inkscape** (`inkscape:groupmode="layer"`) ;
  - chaque élément garde le **nom de son calque** (`inkscape:label`).
- **Import SVG** : les formes sont rendues depuis une copie sans `<text>`, car librsvg dessine le texte en tracés, qui faisaient doublon avec les calques de texte modifiables.
- **Aller-retour SVG** testé : import, export, réimport (groupes, visibilité, texte).
- **3 nouveaux tests** : 82 tests.

## 3.21.0 — Base I

- **Enregistrement automatique et récupération** (`app/gui/chopgimp-autosave.c`) :
  - toutes les 5 minutes (`chopgimprc [autosave] minutes`, 0 pour désactiver), copie XCF de chaque image modifiée dans `<dossier GIMP>/autosave/` ;
  - la copie est écrite par `xcf_save_stream`, donc sans changer l'état de l'image ni les documents récents, et jamais pendant un coup de pinceau ;
  - la copie est effacée quand l'image est enregistrée ou fermée, et toutes à la fermeture normale ;
  - après un plantage, une fenêtre « Récupération » propose de rouvrir les copies (sous leur nom d'origine, marquées modifiées), de les supprimer, ou de décider plus tard.
- **Aligner / répartir** dans la barre d'options de l'outil Déplacement : 6 alignements et 2 répartitions.
  - Un seul calque s'aligne sur la sélection ou la zone de travail ; plusieurs calques, sur leur ensemble.
  - Le calcul porte sur le contenu visible (transparence), pas sur le cadre du calque.
  - Une seule étape d'annulation.
- **Recherche universelle** : Ctrl+F ou `/` ouvre la recherche de commandes, filtres et menus de GIMP.
- **Repères intelligents** : l'aimantation de GIMP aux bords et centres des calques et aux espacements égaux (déjà active par défaut dans ChopGimp) est renommée ainsi dans le menu Affichage.
- **Image > Recadrage en perspective…** : un chemin de 4 points sur les coins est redressé en rectangle par une homographie, sur tous les calques, puis l'image est recadrée.
- **Image > Redresser…** : avec un chemin de 2 points, l'image tourne vers l'horizontale ou la verticale la plus proche, puis est recadrée sur le plus grand rectangle sans bord vide. Le bouton « Redresser » de l'outil Mesure existe aussi.
- **Image > Mise à l'échelle selon le contenu…** : Liquid Rescale (liblqr ajoutée au paquet, compilée en C17), avec option pour protéger la sélection.
- **3 nouveaux tests** : 85 tests. Récupération testée au banc, en tuant ChopGimp.

## 3.21.1 — Base II

- **Calque > Nouveau calque de réglage** (15 réglages : Niveaux, Courbes, Luminosité/Contraste, Exposition, Vibrance, Teinte/Saturation, Balance des couleurs, Noir et blanc, Filtre photo, Mélangeur de couches, Coloriser, Négatif, Isohélie, Seuil, Tons foncés/Tons clairs) :
  - un groupe « ◐ nom » reçoit le calque sélectionné et tous ceux du dessous, puis **la vraie fenêtre de réglage de GIMP s'ouvre sur ce groupe**, avec aperçu en direct ;
  - un filtre sur un groupe reste toujours modifiable (icône fx) ;
  - l'opacité, la visibilité et le masque du groupe font office de ceux du réglage.
  - Un vrai type « calque de réglage » demanderait un nouveau format XCF, illisible par GIMP.
- **Calque > Nouveau calque de remplissage** :
  - couleur unie : calque vectoriel couvrant l'image, couleur modifiable ;
  - dégradé : incrustation de dégradé modifiable ;
  - motif.
- **Calque > Style de calque > Options de fusion « Si »…** : plages « Ce calque » et « Calque du dessous », avec rampes comme les curseurs scindés de Photoshop. Le résultat est un masque de calque, recalculé en relançant la commande (réglages mémorisés).
- **Image > Instantané** : créer un instantané (copie de l'image, dans le panneau Images) et revenir à un instantané.
- **Filtres > Camera Raw…** : exposition, contraste, hautes lumières, ombres, clarté, vibrance, saturation, température, vignettage, grain. Chaque réglage devient un filtre modifiable « Camera Raw : … », avec aperçu en direct, une seule étape d'annulation, et Réinitialiser.
- **Épreuve écran en un clic** : Ctrl+Y (couleurs d'impression), Ctrl+Maj+Y (couleurs non imprimables).
- **2 nouveaux tests** : 87 tests.

## 3.21.2 — Base III

- **Édition > Actions** : « Enregistrer une action » (démarrer / arrêter) et « Rejouer l'action ».
  - Les commandes qui modifient l'image (menus, filtres, calques, plug-ins…) sont enregistrées dans `chopgimprc [macro]`, puis relancées dans l'ordre.
  - Une commande avec fenêtre la rouvre.
  - Ne sont pas enregistrés : affichage, fenêtres, outils, fichiers.
- **Fichier > Exporter > Traitement par lots…** : sur un dossier, côté maximal, accentuation, conversion sRGB, filigrane texte, format (JPEG, WebP, PNG, AVIF) et qualité.
- **Fichier > Exporter > Exporter pour le web…** : JPEG, WebP, AVIF ou PNG, qualité, taille, et aperçu avant/après avec le poids du fichier, recalculé à chaque réglage.
- **Fichier > Exporter > Générer les ressources** :
  - les calques nommés comme des fichiers (« logo.png », « vignette.jpg 50% », « icône.png 200% », plusieurs séparés par des virgules) sont exportés dans `<image>-ressources/` ;
  - « Générer les ressources à chaque enregistrement » le fait à chaque Ctrl+S (`app/file/file-save.c`).
- **Fenêtres > Compositions de calques…** : nouvelle, mettre à jour, appliquer (double-clic), supprimer, exporter tout. Une composition mémorise la visibilité, la position et l'opacité ; elle est enregistrée dans le XCF.
- **1 nouveau test** : 88 tests. La génération à l'enregistrement et les actions ont été vérifiées au banc graphique.

## 3.22.0 — IA locale

- **Moteur** : numpy 2.5.4 et onnxruntime 1.32.0 (paquets précompilés pour Python 3.14) ajoutés au paquet, qui passe de 58 à 92 Mo. Exécution hors ligne, sur le processeur.
- **Modèles téléchargés à la première utilisation**, après accord : une fenêtre indique la taille et la source. Ils sont rangés dans `<dossier GIMP>/ia-modeles/` et vérifiés par empreinte SHA-256. Les images ne quittent jamais l'ordinateur.
- **Sélection > Sujet (IA)** : détourage automatique, qui devient une sélection.
- **Image > Supprimer l'arrière-plan (IA)** : le détourage devient un masque de calque, donc réversible.
- **Image > Agrandir (IA)…** ×2, ×3 ou ×4 :
  - réseau de super-résolution (sub-pixel CNN, 240 Ko) appliqué à la luminance, par tuiles de 224 px avec recouvrement ;
  - chrominance et transparence agrandies en cubique ;
  - le résultat s'ouvre dans une nouvelle image.
- **Filtres > Améliorer > Réduire le bruit…** : filtre DCT de GEGL, non destructif. Ce n'est pas un réseau de neurones : aucun modèle de débruitage léger et fiable n'était disponible.
- **Fichier > Modèles d'IA…** : choix du modèle de détourage, modèles installés, suppression.
  - Rapide : U²-Net p, 4,5 Mo.
  - Équilibré : Silueta, 44 Mo (par défaut).
  - Précis : IS-Net, 178 Mo.
- **3 nouveaux tests** : 91 tests. Essai sur `face.psd` : le bâtiment est bien isolé.

## 3.23.0 — Dessin I « Confort »

- **Stabilisateur « corde »** (pinceau paresseux de Krita / StreamLine de Procreate), dans la barre d'options du pinceau et du crayon :
  - la pointe ne suit le curseur qu'au-delà de la longueur de corde (30 px par défaut, réglable), ce qui supprime les tremblements ;
  - « Rattrapage » : en fin de trait, la pointe rejoint le curseur ;
  - code dans `gimp_paint_core_smooth_coords`.
- **Courbe de pression rapide** dans la barre d'options : linéaire, douce, ferme ou légère, appliquée au stylet actif. Le réglage fin reste dans Édition > Périphériques d'entrée.
- **Réglage du pinceau à la volée** (Alt + clic droit glissé), comme dans Photoshop : à l'horizontale la taille, à la verticale la dureté, avec les valeurs dans la barre d'état.
- **Palette contextuelle** (Maj + clic droit, modificateur personnalisable) : une bulle sous le curseur avec les 10 derniers pinceaux, la taille, les couleurs récentes et un sélecteur de couleur.
- **Gestes** : pincer pour zoomer et faire pivoter à deux doigts existent déjà dans GIMP 3.2. Les tapes à deux ou trois doigts (annuler, rétablir) ne sont pas faites : sans écran tactile pour les tester, je n'ai pas voulu toucher à la gestion des événements du stylet.
- Vérifié au banc graphique : traits avec et sans stabilisateur, rattrapage, palette contextuelle. 91 tests automatiques.

## 3.23.1 — Dessin II « Peintre »

- **Texture de papier** (Corel Painter), dans le moteur de pinceau (`gimpbrushcore.c`) :
  - le masque du pinceau est multiplié par la luminance du motif actif (papier, papier froissé, toile…), lue dans les coordonnées de l'image : le grain reste fixe sur la feuille ;
  - réglages « Texture de papier », motif, « Grain » (intensité) et échelle, dans la barre d'options du pinceau.
- **QuickShape** (Procreate), pour le pinceau, le crayon, l'aérographe et la plume :
  - garder le stylet immobile 0,8 s en fin de trait le remplace par une ligne (trait presque droit), une ellipse ou un cercle (trait presque fermé) ;
  - même pinceau, une étape d'annulation ;
  - option « QuickShape » dans la barre d'options.
- **Préréglages d'outils** (panneau Préréglages d'outils, dossier PhotoGIMP) :
  - Huile (toile de jute), Gouache, Aquarelle sèche (papier froissé), Fusain, Pastel sec, avec texture de papier et dynamiques de pression ;
  - Pinceau mélangeur humide et sec (outil Barbouiller avec débit de couleur, sans effacement).
- **Pinceau mélangeur** : c'est l'outil Barbouiller de GIMP avec ses options « débit » (mélange de la couleur de premier plan) et « sans effacement ». Pas de nouveau moteur.
- **Aperçu de trait des préréglages** : non fait. Le panneau montre l'icône de l'outil.
- Vérifié au banc graphique : un cercle tremblé devient une ellipse nette. 93 tests.
- **Correctif après le tag** : `tools/build_documents.py` vidait tout le dossier des préréglages en régénérant les « PS-… », ce qui effaçait les nouveaux préréglages de peinture. Il ne supprime plus que ses propres fichiers. Le paquet 3.23.1 a été reconstruit avec la correction.

## 3.23.2 — Dessin III « Atelier / BD »

Nouveau greffon `plug-ins/chopgimp_atelier/` et deux ajouts dans le cœur.
- **Calque de croquis bleu** (Calque > Nouveau calque de croquis) :
  - calque teinté en bleu par un filtre non destructif, marqué « croquis » ;
  - **ignoré à l'export** (masqué pendant l'export, réaffiché ensuite) ;
  - Affichage > Croquis : afficher / masquer.
- **Aplats sous l'encrage** (Calque > Aplats…) : une couleur par zone fermée du calque d'encrage, avec fermeture des petites ouvertures. Le calque « Aplats » est créé sous l'encrage.
- **Outils BD** (Filtres > BD) :
  - **Cases** : planche découpée en N × M cases vectorielles avec gouttières et marge ;
  - **Bulle** : ellipse et queue unies en une seule forme vectorielle (opération booléenne ChopGimp), avec un calque de texte centré ;
  - **Trame** : demi-teintes non destructives (`gegl:newsprint`) ;
  - **Lignes de vitesse** et **lignes concentriques**, en calque vectoriel.
- **Gomme vectorielle** (Calque > Effets de tracé) : retire la sélection de la forme vectorielle. Le résultat reste vectoriel et garde son style.
- **Guides de perspective** (Affichage) : 1, 2 ou 3 points de fuite, sur un calque de croquis verrouillé à 50 %. Il n'y a pas d'aimantation des traits.
- **Harmonies de couleurs** (Couleurs) : complémentaire, triade, analogues, tétrade, complémentaires adjacentes, à partir de la couleur de premier plan. Elles peuvent être enregistrées en palette.
- **Références** (Fenêtres) : une fenêtre toujours au premier plan, avec des onglets d'images ajustées à la taille.
- **Enregistrement en accéléré** :
  - Affichage > Enregistrer en accéléré capture l'image toutes les 2 s si elle a changé (`gimpdir/timelapse/image-N/`) ;
  - Fichier > Exporter > Exporter le timelapse… encode les captures en WebM (VP8, 12 images/s).
- **Tests** : 7 nouveaux tests, 100 au total. Au banc graphique, 3 traits peints pendant l'enregistrement ont donné 2 captures (une toutes les 2 s). L'encodage WebM a été vérifié dans le Flatpak.
- **Correctif pendant les tests** : la forme gommée perdait son nom (GIMP renomme le calque d'après le chemin à l'insertion).
- **Limites** :
  - la capture se fait toutes les 2 s plutôt qu'à chaque trait ;
  - les guides de perspective sont visuels seulement ;
  - les références ne proposent pas de pipette.

## 3.24.0 — Revue finale

Relecture complète du code ajouté, en 4 lots parallèles : cœur C (peinture, affichage, interface), texte et formes (C), import PSD/PDF/SVG (Python), autres greffons et scripts. Environ 110 points relevés et corrigés.

- **Corrections importantes** :
  - l'**enregistrement automatique** ne copiait une image qu'une fois par période de modification (GIMP ne note que la première modification). Un compteur de changements par image le remplace, et le **timelapse** en profite : une capture par changement ;
  - un seul enregistrement automatique par passage (le plus ancien d'abord), pour ne plus figer l'interface avec plusieurs grosses images ;
  - QuickShape : minuteur arrêté quand l'outil change (risque de plantage) ;
  - palette contextuelle : pinceaux et couleurs retenus par référence (plantage si un pinceau était supprimé) ; suivi des pinceaux dès le démarrage ;
  - texture de papier ancrée sur le canevas (elle sautait quand le calque s'agrandissait) et calculée plus vite ;
  - pot de peinture : l'agrandissement du calque et le remplissage forment une seule étape d'annulation ; transformation annulée : le recadrage automatique est annulé aussi ;
  - macros : plus d'actions enregistrées en double, et une macro rejouée s'annule en une fois ;
  - **texte** : la dérive avec Ctrl+poignée sur un texte à effets est corrigée ; l'échelle H/V et le faux italique respectent la rotation ; une mise à l'échelle de l'image change la taille de police au lieu de déformer le texte ; contour en motif conservé avec les effets ; aperçu de police en direct restauré sur le bon calque ;
  - formes : plus de chemins orphelins dans le panneau Chemins après le constructeur de formes, la division, les effets de tracé ou la gomme vectorielle ;
  - export PSD : taille de police en pt/mm convertie, longueurs du texte en UTF-16 (emoji) ;
  - **import PSD** : un fichier tronqué ou malformé ne peut plus bloquer ni planter l'import (essai sur 400 fichiers corrompus). Le fichier est lu par projection mémoire : un PSD de 400 Mo n'occupe plus 400 Mo pour lire ses calques ;
  - import PDF : les pages trop chargées ou en erreur sont vraiment importées en image ; taille de rendu limitée à 16 384 px de côté ;
  - SVG : images liées conservées (la copie sans texte gardait un mauvais dossier de base), rotation autour d'un centre et inclinaisons, plafond d'objets ;
  - « Supprimer l'arrière-plan » et « Options de fusion Si » ne détruisent plus un masque peint par l'utilisateur ;
  - styles de calque : historique jamais laissé gelé après une erreur ; l'opacité s'applique à l'incrustation de couleur et au biseau (le biseau passe à 75 % par défaut) ;
  - Couleurs des styles PS (photogimp_ps) corrigées (sRGB) ;
  - export web, lots, compositions : plus d'images temporaires ni de dossiers laissés derrière ; « Exporter tout » ne modifie plus l'image ouverte ;
  - agrandissement IA : mémoire fortement réduite (traitement par bandes) ; mise à l'échelle selon le contenu et aplats nettement plus rapides ;
  - BD : la bulle et les lignes concentriques prenaient toute l'image quand il n'y avait pas de sélection (test de sélection inversé) ;
  - export timelapse : chemin du fichier passé proprement à GStreamer.
- **Nettoyage** : code mort, imports inutiles, doublons (actions de réglage, redessin des outils), traces du journal de session qui sortaient aussi dans le terminal, injecteur de plantage sans fuite.
- **Compilation** : plus aucun avertissement dans le code ChopGimp (dont un format `printf` décalé dans le panneau Caractère, et une lecture d'un octet de trop dans l'export SVG).
- **Construction** : le dépôt OSTree (`flatpak/repo`, plusieurs Go) n'est plus recopié à chaque compilation.
- 100 tests verts ; vérifié au banc : 3 traits pendant l'enregistrement en accéléré donnent maintenant 4 captures.
- **Restent ouverts** (notés pour la suite) :
  - axes des polices variables (curseurs graisse/chasse…) : non faits, c'est un chantier à part ;
  - un calque SVG masqué est importé vide ;
  - le panneau texte se rafraîchit encore par minuteur (mais plus quand il est caché) ;
  - nettoyage en profondeur (scripts v1 en doublon, anciens scripts, module commun aux greffons) : à valider à l'étape 18.

## 3.24.1 — Légèreté et nettoyage en profondeur

Sauvegarde préalable : tag `backup-avant-nettoyage-3.24.1` (dépôt et sources GIMP, poussé) et archive `.backups/avant-nettoyage-3.24.1.tar.gz`.

**Mesures avant / après**

| Mesure | 3.24.0 | 3.24.1 |
|---|---|---|
| Paquet à télécharger | 96 Mo | 83 Mo |
| Taille installée | 402 Mo | 328 Mo |
| Réveils au repos (fil principal) | ≈ 5,6 /s | ≈ 1 /s |
| Processeur au repos (30 s) | < 0,1 % | < 0,1 % |
| Mémoire au repos (interface, une image) | 186 Mo | 184 Mo |
| Démarrage console (à chaud / premier lancement) | 2,3 s / 17 s | inchangé |

- **Paquet allégé** :
  - traductions limitées au français et à l'anglais (84 autres langues retirées, ≈ 55 Mo) ;
  - numpy sans ses tests ni f2py, onnxruntime sans ses outils de développement (≈ 28 Mo) ;
  - en-têtes et fichiers pkg-config retirés.
- **Plus d'interrogation périodique** :
  - les panneaux Caractère, Paragraphe, Glyphes et Textes du document se mettent à jour sur signaux (changement d'image, de calque, de texte, annulation) au lieu de minuteurs à 0,4–0,7 s. Un panneau caché ne suit plus rien ; il se met à jour quand il réapparaît ;
  - le suivi des images ouvertes du traceur de plantage ne tourne plus qu'après un changement.
  - Il ne reste au repos que l'enregistrement automatique (toutes les 5 min).
- **Nettoyage** :
  - module commun `plug-ins/_common/chopgimp_common.py` (couleurs sRGB, parasites, copie du style vectoriel, suppression d'un calque et de ses chemins, appels PDB, parcours des calques), copié dans chaque greffon à l'installation et utilisé par les 12 greffons. Les copies divergentes (source de plusieurs bugs) disparaissent ;
  - scripts v1 en doublon retirés, chacun remplacé par l'équivalent ChopGimp : compositions de calques, mise à l'échelle selon le contenu, texte déformé et effets de texte, lorem ipsum, développement RAW (Camera Raw), export des calques, export par lots, processeur d'images. Les effets « néon », « chrome » et « 3D » en un clic n'existent plus ; on les obtient par les styles de calque ;
  - 27 scripts v1 désactivés depuis longtemps retirés du dépôt, avec leur liste ;
  - ancien installeur Snap, lanceur et outils d'audit v1 retirés ; branches « v2 » des générateurs supprimées ;
  - recherche de commandes : entrées pointant vers les commandes ChopGimp, et seules les commandes réellement présentes sont proposées ;
  - code mort et imports inutiles.
- **Non fait, volontairement** :
  - fusion des 90 patchs : sans gain à l'exécution, et risque de casser l'historique des corrections ;
  - plafonds mémoire de GIMP (cache de tuiles, historique) laissés tels quels : ce sont des maxima, utilisés seulement si besoin ; les réduire ralentirait les grosses images ;
  - un pic de mémoire très bref (≈ 0,1 s, ≈ 350 Mo) au démarrage du cœur, dont l'origine n'est pas identifiée. Il n'a pas d'effet ensuite (55 Mo en console).
- 100 tests verts ; vérifié au banc : panneau Caractère à jour après création d'un texte, réveils au repos mesurés.

## 3.24.2 — Retours d'utilisation

- **Ctrl + clic sur la vignette d'un calque** (contour des pixels, comme Photoshop) : le calque cliqué n'est plus retiré de la sélection des calques. Avant, il fallait le resélectionner, et le pinceau n'affichait plus son cercle, faute de calque où peindre.
- **Tampon de duplication** : pendant le choix d'une nouvelle source, plus de croix à l'ancienne source.
- **Style de calque (Contour…)** : la fenêtre se fermait aussitôt ouverte chez l'utilisateur, sans erreur (non reproduit au banc). Une fermeture reçue moins d'une seconde après l'ouverture est maintenant ignorée, et chaque réponse est notée dans le journal de session (« [style de calque] réponse … »).
- **Banc graphique** : l'arrêt tue aussi les services de sa session privée. Ils s'accumulaient à chaque essai (environ 800 processus) et ont saturé les connexions D-Bus de l'utilisateur, ce qui empêchait d'installer le paquet.
- Restent à traiter : lenteur du Ctrl + clic sur un calque très détaillé.

## 3.24.3 — Fenêtres des greffons refermées aussitôt

- **Cause** : sous Ubuntu, GNOME accroche les fenêtres modales à leur parent (`attach-modal-dialogs`, activé par défaut). Une fenêtre de greffon modale, rattachée à la fenêtre de ChopGimp (un autre processus), était refermée dès son ouverture, plus de 2 000 fois par seconde. Étaient touchés : Style de calque (Contour, Lueur externe, Ombre interne), Camera Raw, Exporter pour le web, Harmonies, outils BD, IA, import PDF… Les fenêtres de réglage standard de GIMP (Ombre portée) n'étaient pas touchées.
- **Correction** (libgimp) : les fenêtres de greffons rattachées à ChopGimp ne sont plus modales. Le marquage n'avait aucun effet entre deux processus.
- Le traceur provisoire de la fenêtre Style de calque est retiré.
- **Banc graphique** : il active désormais `attach-modal-dialogs` comme Ubuntu. Son arrêt ne laisse plus de processus.
- Vérifié au banc avec le réglage d'Ubuntu : Camera Raw et Style de calque > Contour restent ouverts.

## 3.24.4 — Styles de calque cohérents : une fenêtre de filtre par effet

Demande de l'utilisateur : chaque style s'ouvre « dans le même style que l'ombre portée », en réutilisant et en améliorant ce qui existe au lieu de le réinventer.
- **Calque > Style de calque** (et le même sous-menu dans le panneau Calques) : Ombre portée, **Contour…**, **Lueur externe…**, **Ombre interne…**, **Lueur interne…**, Biseau, Incrustation couleur, Ombre longue, Estampage. Tous ouvrent la fenêtre de filtre de GIMP : aperçu en direct, préréglages, « Appliquer directement au calque », modifiable ensuite par l'icône fx.
- Contour, Lueur externe, Ombre interne et Lueur interne sont de nouvelles actions `filters-chopgimp-*`, qui ouvrent la fenêtre du filtre GEGL avec des réglages de départ :
  - Contour : ombre portée sans décalage ni flou, épaisseur 3, noir, opacité 1 ;
  - Lueur externe : flou 18, jaune clair ;
  - Ombre interne : lueur interne noire décalée de 4 px ;
  - Lueur interne : jaune clair, flou 10.

  Pour cela, une action de filtre interactive accepte maintenant « opération\n(réglages) », un format que GIMP savait déjà lire pour ses filtres préréglés.
- **Amélioration de l'existant** : le filtre GEGL « lueur interne » ne rend que la lueur. Appliqué en mode Remplacer (le défaut de GIMP), il rendait l'intérieur du calque transparent. Ombre interne et Lueur interne l'appliquent en mode Normal.
- Panneau Caractère : les boutons Ombre… et Contour… ouvrent ces mêmes fenêtres.
- La fenêtre ChopGimp qui regroupe tous les effets reste dans le sous-menu, sous le nom « Style de calque (fenêtre)… ». Elle sert aussi aux scripts et à l'import PSD. Les entrées par effet n'y mènent plus.
- Vérifié au banc : les quatre fenêtres s'ouvrent avec leurs réglages et leur aperçu. 100 tests.

## 3.24.5 — Vrai filtre Contour et fenêtres au style de GIMP

- **Calque > Style de calque > Contour…** est un vrai filtre GEGL, `chopgimp:stroke`. Il reste réglable par l'icône fx, est enregistré dans le XCF et suit l'objet quand on le retouche. Il reprend les options d'Édition > Tracer la sélection :
  - position extérieur / centre / intérieur, épaisseur, couleur, opacité, anticrénelage ;
  - pointillés (les préréglages de GIMP), extrémités, jointures (arrondies par défaut), limite d'onglet ;
  - seuil d'opacité du bord.

  Le contour est calculé à partir du bord des pixels avec le code de GIMP (`gimp_boundary_find`, motifs de tirets), puis tracé avec cairo et composé en virgule flottante.
  - La fenêtre est celle, native, des filtres GIMP (même présentation que l'Ombre portée).
  - **Non repris** : le motif (la fenêtre automatique des filtres n'a pas de sélecteur de motif) et le tracé avec un outil de peinture (impossible dans un filtre). Pour ces cas, Édition > Tracer la sélection reste disponible.
  - Les deux listes du filtre (Position, Pointillés) sont dans libgimpbase, comme GimpCapStyle et GimpJoinStyle : greffons et scripts peuvent lire et régler ce filtre (`Gimp.ContourPosition`, `Gimp.ContourDash`).
- **Fenêtres des greffons ChopGimp au style de GIMP** : curseurs GimpSpinScale (libellé dans la barre), boutons de couleur GIMP, cadres titrés, marges de GIMP.
  - Fenêtres concernées : Style de calque (fenêtre), largeur et position du contour, Camera Raw, instantanés, Options de fusion « Si », calque de couleur, outils BD, harmonies, export web, lots, compositions, effets vivants, mise à l'échelle selon le contenu, effets de texte, IA, import PDF, polices absentes et rapport PSD.
  - Éléments communs dans `chopgimp_common.py` : `spin_scale`, `color_button`, `frame`, `check_frame`…
- 3 nouveaux tests (contour extérieur, intérieur, pointillés) : 103 tests.
- Vérifié au banc : fenêtre Contour avec aperçu, Style de calque, Camera Raw, Cases de BD. Non vérifié : enregistrement XCF puis réouverture d'un calque avec Contour.

## 3.24.6 — Peinture fluide sur les calques avec effets

- **Symptôme** : gommer ou peindre sur un calque portant un effet (ombre portée, contour…) rendait tout lent, avec un curseur saccadé.
- **Mesure** (journal de performance de GIMP, affiche de 2480 × 3508 avec ombre portée, même coup de gomme) : le fil principal passait 41 de ses 59 échantillons actifs dans `gimp_projection_flush_now`. GIMP y recalcule l'image sur place, effet compris, toutes les quelques millisecondes pendant le trait, et le curseur attend la fin de chaque calcul.
- **Correction** (`gimppainttool-paint.c`) : quand un calque visible de l'image porte des effets, le rendu pendant le trait passe par le rendu en morceaux de GIMP (`gimp_projection_flush`), qui rend la main entre deux morceaux et répartit le travail sur les fils de calcul. Sans effet, rien ne change. Après correction : 0 échantillon dans le recalcul immédiat.
- **Vignettes recadrées** : le cadrage était calculé sur tout le calque en pleine résolution après chaque trait (≈ 0,6 s mesurée sur l'affiche). Il est maintenant estimé sur une copie réduite (512 px de côté au plus, en virgule flottante pour ne rater aucun pixel pâle), avec une marge d'un échantillon. Les outils (recadrage au contenu…) gardent le calcul exact.
- 103 tests verts ; vérifié au banc : trait de gomme, ombre portée et vignette à jour.

## 3.24.7 — Effets de calque : peinture fluide

Constat de l'utilisateur : peindre ou gommer sur un calque avec effets est lent, même sur l'écran du portable (DisplayLink écarté). Confirmé après correction : « c'est mieux, le problème vient du calcul de l'effet ».
- **Flou des ombres et lueurs limité à la zone touchée** (patch GEGL `0002-layer-styles-fir-blur`) :
  - en mode AUTO, le flou gaussien de GEGL passe en IIR dès σ ≥ 1, et l'IIR exige des lignes et colonnes entières (`gblur-1d.c`, `get_required_for_output`), donc tout le calque à chaque touche ;
  - `gegl:dropshadow` (Ombre portée, Lueur externe, ancien Contour) passe en FIR jusqu'à σ 40 ; `gegl:inner-glow` et `gegl:bevel` toujours en FIR (rayons ≤ 40 et ≤ 8) ;
  - environ 12 fois plus rapide sur une zone de 64 px, pour une différence invisible (≤ 8/255 sur les bords).
- **Rendu des effets mis en mémoire par calque** : un nœud `gegl:cache` est placé après les filtres et avant opacité, mode et masque, et actif seulement s'il y a des effets. Peindre sur un calque ne recalcule plus les effets des autres calques.
- **« Effets à la fin du trait »** (option des outils de peinture, activée par défaut, aussi dans la barre d'options) : pendant un trait, les effets du calque peint sont court-circuités dans le graphe de rendu (pas de modification du filtre, de l'historique ni du fichier). Ils sont recalculés une fois au relâchement. Ils sont aussi rétablis à l'annulation, au changement d'outil, à la fermeture et en cas d'échec.
- Mesure sur la session de l'utilisateur pendant qu'il peint : le fil du curseur reste léger la plupart du temps. Il reste un à-coup de 0,5 à 1 s à chaque relâchement (recalcul des effets), à traiter.

## 3.24.8 — Traits sans paliers : la peinture n'est plus aimantée

- **Symptôme** : des paliers horizontaux dans les traits, toujours à la même hauteur (le milieu du document), même dans une image neuve.
- **Cause** : dans GIMP, les outils de peinture suivent l'aimantation (guides, bords et milieu du canevas, bords des calques, espacements), et ChopGimp l'active par défaut pour les guides intelligents. Sur un trait en biais, la hauteur restait collée à la ligne d'accroche pendant que la main avançait : un palier. Confirmé par l'utilisateur en décochant une aimantation.
- **Correction** : comme dans Photoshop, les outils de peinture (pinceau, crayon, aérographe, gomme, tampon, correcteur, doigt, plume, MyPaint…) ne sont plus jamais aimantés. Déplacement, sélections, formes, transformations et guides le restent.
- 103 tests verts ; vérifié au banc : traits en biais à travers le milieu, sans palier.

## 3.24.9 — Menus : les cases à cocher laissent le menu ouvert

- Un clic sur une case à cocher ou un choix d'option (Affichage > Afficher…, Aligner sur…, etc.) bascule l'option **sans refermer le menu**. On peut en régler plusieurs d'affilée. Les commandes ordinaires et le clavier ferment toujours le menu (`gimpmenu.c`, interception du relâchement du clic gauche).
- Vérifié au banc : « Afficher la grille » puis « Aligner sur la grille » dans le même menu ouvert.
- L'utilisateur confirme que QuickShape et l'à-coup de fin de trait ne se manifestent plus : c'étaient des effets de l'aimantation, corrigée en 3.24.8.

## 3.24.10 — Barre d'espace comme Photoshop, croix sur les petites brosses

- **Espace** (réglage « déplacer la vue », par défaut) :
  - l'appui affiche aussitôt la **main** ; bouger la souris ne déplace plus rien ;
  - **Espace + clic maintenu + glisser** déplace la vue, sans trace de pinceau ; on peut relâcher le bouton et recommencer tant qu'Espace est enfoncé ;
  - au relâchement d'Espace, l'outil et son curseur reviennent ;
  - Espace + Maj / Ctrl (rotation, zoom) fonctionnent au glisser ; le bouton du milieu marche comme avant ; Espace se tape toujours dans un texte.
- **Petites brosses** : sous 10 px à l'écran, une croix de visée (11 px, contrastée) s'affiche au centre du cercle de la brosse.
- Vérifié au banc : main dès l'appui sur Espace, vue déplacée par Espace + glisser sans trace, cercle rétabli au relâchement, croix sur une brosse de 4 px. 103 tests.

## 3.24.11 — Copier / coller le style de calque

- **Calque > Style de calque** (et menu clic droit du panneau Calques) :
  - **Copier le style de calque** : mémorise tous les effets du calque actif, avec leurs réglages, opacité, mode, région et visibilité. C'est un instantané : modifier ou supprimer le calque source ensuite ne change rien. Il marche d'une image à l'autre.
  - **Coller le style de calque** : remplace les effets de tous les calques sélectionnés par ceux copiés, en une seule étape d'annulation (comme Photoshop).
  - **Coller le style de calque (en ajoutant)** : garde les effets existants et ajoute les copiés par-dessus.
- **Liste des effets (icône fx)** : un bouton **Copier** ne met que l'effet choisi dans le presse-papiers.
- Repose sur le mécanisme de GIMP qui recopie les effets lors de la duplication d'un calque. La création des effets collés suit la duplication et le chargement XCF.
- Vérifié au banc : style copié de « Haut », collé sur « Milieu » (ombre portée visible), annulé en une fois ; entrées du menu présentes. 103 tests.

## 3.25.0 — Passe de performance, styles de calque complets, traduction

**Mesures sur la copie de l'affiche de l'utilisateur** (`tools/dev/bench-all.sh`, médiane de 3, avec effets) :

| Geste | CPU total 3.24.11 → 3.25.0 | Blocage max de l'interface |
|---|---|---|
| Ouverture | 3,58 s → 2,15 s | 229 → 113 ms |
| Trait | 0,87 → 0,80 s | 41 → 25 ms |
| Déplacer un calque | 4,18 → 3,46 s | ~300 → ~285 ms |
| Masquer un calque | 0,66 → 0,58 s | ~310 → ~285 ms |
| Ctrl+clic vignette | 1,34 → 1,27 s | ~970 → ~960 ms |

Restent à traiter (identiques avec ou sans effets) : blocages au déplacement, au masquage et au Ctrl+clic.

- **Affichage** : rendu de la projection par tranches de 8 ms pendant l'action ; « Aperçu rapide » (barre d'options) : seule la zone visible est rendue pendant l'action, le reste 200 ms après ; mise à jour du trait calée sur l'horloge d'affichage.
- **Effets** : flou de l'ombre et des lueurs sur l'alpha seul (patch GEGL 0004, ×2,5 à ×3,5) ; Contour calculé sur la zone demandée ; cache des effets préservé (translate/crop non réécrits à l'identique) ; seule la zone peinte recalculée au relâchement ; groupes à effets mis à jour localement ; texte non rendu s'il n'a pas changé ; réglages des fenêtres de filtre regroupés ; doublon de cache supprimé ; correctif amont buffer-source-validate.
- **Panneaux** : copie réduite (512 px) du rendu des effets pour les vignettes, mise à jour par zones ; vignettes et Navigation limitées à 2 rafraîchissements/s ; histogramme non bloquant (échantillon pendant le travail) ; panneau Calques mis à jour au plus toutes les 250 ms ; contour de sélection (gimpboundary) et fourmis rapides ; Tableau de bord : groupe « Réactivité ».
- **Système** : mimalloc (lanceur `/app/bin/chopgimp`, `CHOPGIMP_NO_MIMALLOC=1` pour couper) ; babl et GEGL en -O3 + LTO (`make build LTO=0` pour revenir) ; PGO en option (`make build PGO=1`, non essayé) ; sauvegarde automatique repoussée pendant le travail ; mesures `tools/dev/bench-all.sh`.
- **Styles de calque façon Photoshop** : Contour avec remplissage Couleur / Dégradé (6 styles dont éclat de forme) / Motif, mode de fusion, surimpression ; glisser sur l'image pour déplacer ombre, ombre interne, lueurs, dégradé ou motif ; lueurs : bruit, source dégradé, courbes de contour, plage (patch GEGL 0005, `gegl:glow-map`) ; « Ajouter un autre contour » et numérotation dans la liste fx ; « Définir par défaut » / « Rétablir ». Non fait : mode de fusion de l'ombre portée et de la lueur externe (demande le fond sous le calque), « Aligner sur le calque », technique précise.
- **Traduction** : ~650 libellés de menus et de filtres (gimp, plug-ins, GEGL : patch 0003) ; liste dans `docs/dev/archive/traductions-3.25.0.tsv`. **Pixelliser le style de calque** (Calque > Style de calque).
- Vérifié : 103 tests ; fenêtre Contour au banc (dégradé linéaire et éclat de forme).

## 3.25.1 — Fin de la passe de performance (blocages, cache XCF, rendu en arrière-plan, styles fusionnés, babl)

**Mesures** (`tools/dev/bench-all.sh`, copie de l'affiche avec effets, médiane de 3 ; machine parfois chargée, comparaisons faites en alternance) :

| Geste | Blocage 3.24.11 | 3.25.0 | 3.25.1 |
|---|---|---|---|
| Déplacer un calque | ~300 ms | ~285 ms | 11–22 ms |
| Masquer un calque | ~310 ms | ~285 ms | 7–13 ms |
| Ctrl+clic vignette | ~970 ms | ~960 ms | 18–60 ms |
| Trait | 41 ms | 25 ms | 6–12 ms |
| Ouverture (CPU total) | 3,58 s | 2,15 s | 2,1–2,4 s ; **0,78 s** si le fichier a été enregistré par la 3.25.1 (cache des effets) |

- **Blocages** (cause : l'outil Déplacement recalculait les bords du calque à chaque étape d'annulation, via une conversion babl lente ; et le Ctrl+clic attendait un verrou global de babl) : bords du calque en cache, lecture directe de l'alpha (`chopgimp-alpha-bounds.c`), extraction directe dans `gimp_channel_new_from_alpha`.
- **babl** (patchs `patches/babl-0.1.128/`, nouveau mécanisme dans `make_manifest.py`) : 48 conversions directes vers « A <type> » (×30 à ×300, identiques au bit près), verrou de la conversion de référence restreint (`BABL_REFERENCE_FULL_LOCK=1` pour revenir).
- **Cache des effets dans le XCF** (`chopgimp-fx-cache.c`, propriété privée « CHOP », ignorée par GIMP standard) : les effets déjà calculés sont enregistrés et réutilisés à l'ouverture si rien n'a changé (clé SHA-256). Coupure : `[xcf] fx-cache=false` dans chopgimprc ou `CHOPGIMP_NO_XCF_FX_CACHE=1`. Fichier +2 Mo sur l'affiche.
- **Styles de calque fusionnés** (`chopgimp:layer-style-fused`) : ombre, contour, lueurs et ombre interne consécutifs calculés en une passe (−30 à −40 % sur 4 effets). Coupure : `CHOPGIMP_NO_FUSED_STYLES=1`.
- **Rendu en arrière-plan** (fil de rendu + verrou du graphe, patch GEGL 0006) : case « Rendu en arrière-plan », **désactivée par défaut** (ouverture plus légère pour l'interface, mais trait 2× plus coûteux pour le fil principal) ; aucun gel sur 24 essais par geste. Coupure : `CHOPGIMP_NO_THREADED_RENDER=1`.
- **Brouillons** : pendant une action à la souris/stylet, zones modifiées rendues en résolution réduite puis affinées (cache GEGL rendu compatible avec les niveaux). Les brouillons au repos quand on dézoome ont été retirés : ils doublaient le travail à l'ouverture (+80 % mesuré). Coupure : `CHOPGIMP_NO_DRAFT=1`.
- **Banc** : `BENCH_GIMPRC` pour régler une préférence du banc.
- **Reporté en 3.25.2** : GIMP compilé avec LTO + PGO (version compilée et 103 tests réussis, pas encore mesurée).
- Vérifié : 103 tests.

## 3.26.0 — Barre d'options compacte

- Maquette validée par l'utilisateur : `docs/maquettes/barre-options.html`.
- **Champ compact** (`app/widgets/chopgimp-value-field.c`) pour tous les réglages chiffrés de la barre : « 51 px ▾ », « Dureté 50 % ▾ ». ▾ ouvre un petit curseur (même courbe que l'ancien curseur, gamma 1,7 pour la taille) ; glisser sur le libellé change la valeur (Maj = fin) ; saisie (virgule acceptée, Entrée / Échap) ; molette ; ↑/↓ (Maj ×10).
- **Plus de défilement** : la barre n'est plus dans une fenêtre défilante. Ce qui ne tient pas passe dans « ⋯ N » (priorité par réglage : taille, police, mode, opacité gardés en dernier), et revient quand la fenêtre s'élargit. Dernière ligne de ⋯ : « Toutes les options de l'outil… ».
- **⚡** : Aperçu rapide et Rendu en arrière-plan dans un menu (en bleu si l'un est actif).
- Séparateurs entre groupes (« | » dans `bar_specs[]`), sélecteur de police élargi, liste Mode réduite (12 caractères), libellés lisibles.
- Correctif : le Flux de l'aérographe (déjà 0–100) était affiché ×100.
- Banc : `CHOPGIMP_GUITEST_SIZE=1280x800` pour tester une largeur de portable.
- Vérifié au banc : Pinceau et Texte à 1600 et 1280 px (aucun défilement, ⋯ 5 / ⋯ 7), curseur de Dureté, menu ⋯ ; 103 tests.
- Restes connus : pas de calcul dans la saisie (« 2*5 ») ; unités de l'approche et de l'interlignage non affichées ; le reste de la modernisation (curseurs des fenêtres, styles de calque unifiés, panneaux, icônes, styles d'interface) est gardé pour plus tard (plan).

## 3.26.1 — Curseurs façon Photoshop, Style de calque unifié, panneaux modernisés

- **Curseurs façon Photoshop partout** (`GimpSpinScale` amélioré) : libellé, curseur fin à poignée ronde, valeur + unité ; plus de − / + ; glisser sur la piste ou le libellé, Maj = fin. `CHOPGIMP_CLASSIC_SPIN_SCALE=1` pour l'ancien curseur.
- **Fenêtres de filtres** : boutons en bas (Réinitialiser à gauche, Annuler / Valider à droite), « ? » pour l'aide, options techniques dans « Avancé » (replié, mémorisé).
- **Fenêtre « Style de calque » unifiée** (Calque > Style de calque > Options de fusion…, bouton fx, double-clic dans la liste fx) : effets à gauche avec cases à cocher, réglages à droite, « + » pour un second Contour / Ombre portée, une seule étape d'annulation.
- **Mode de fusion de l'ombre portée et de la lueur externe** sur les calques du dessous (Produit / Écran par défaut ; patch GEGL 0007 ; `CHOPGIMP_NO_BEHIND_MODES=1`). Anciens fichiers identiques. Limites : groupe « Traverser », pixelliser / fusionner (ombre figée en Normal), pas de cache XCF pour ces ombres.
- **Panneaux** (`CHOPGIMP_CLASSIC_PANELS=1` pour revenir) : onglets icône + nom (soulignement accent, ⋮), barres de boutons regroupées, panneau Calques (Mode + Opacité sur une ligne, vignettes arrondies, œil / cadenas discrets, bande « Effets » du calque actif), panneau Couleur compact.
- **Cache des effets XCF** : clé stable (`CHOPGIMP_FX_RENDER_VERSION` dans `app/core/chopgimp-fx-render-version.h`) — **à incrémenter à chaque changement du rendu d'un effet** — au lieu de l'identifiant de compilation ; il survit donc aux mises à jour.
- **Rendu en arrière-plan** : contrôle du graphe au plus toutes les 250 ms (cause du surcoût pendant un trait), petites zones sur le fil principal. Toujours désactivé par défaut, **à mesurer**.
- **Finitions** : calculs dans les champs de la barre (« 2*5 »), unités (approche px, interligne, Déformation %), « Aide », unités dans les fenêtres des greffons, ombres « Produit » visibles dans les vignettes, Contour « Aligner sur le calque » / « Lier au calque », opacités des styles en %.
- Vérifié : 103 tests ; banc : fenêtre Style de calque, panneaux, onglets (après correction des noms réduits à « … »).
- Non fait / à surveiller : pipette sur le calque sans les effets (comportement GIMP) ; pendant la fenêtre Style de calque, une action sur l'image va dans la même étape d'annulation ; mesure du rendu en arrière-plan.

## 3.27.0 — Objets vectoriels (lots V1, V2 et repères du plan docs/PLAN-VECTEURS.md)

- **Calque vectoriel multi-objets** (`app/path/chopgimp-vobject.c`) : chaque objet a son tracé, fond (couleur, dégradé linéaire/radial, motif), contour (couleur, épaisseur, alignement intérieur/centre/extérieur, tirets…), opacité, mode, transformation, visibilité, verrou ; groupes, masque d'écrêtage. Rendu cairo par objet (cache, zone modifiée seule). XCF : parasite `chopgimp-vobjects` ; GIMP standard voit le rendu et toute la géométrie (tracé du calque = tous les sous-tracés). Anciens fichiers identiques au pixel (rendu GIMP tant que le calque n'est pas modifié en objets). Annulation : une étape par action. `CHOPGIMP_NO_VOBJECTS=1` pour revenir à 3.26.
- **Commandes** : Fusionner en un calque vectoriel, Dissocier en calques, Décomposer les sous-tracés en objets (les trous restent avec leur contour).
- **Outil Déplacement (V) en mode objets** sur un calque multi-objets : clic, Maj+clic, rectangle de sélection, cadre à 8 poignées (Maj proportions, Alt depuis le centre), rotation (Maj 15°), Alt+glisser duplique, flèches (Maj ×10), double-clic entre dans un groupe, Échap, Suppr.
- **Repères commentés** (`app/tools/chopgimp-vsnap.c`) : aimantation aux bords, centres, nœuds des objets, autres calques, canevas, repères, grille ; lignes magenta, distances, espacements égaux ; Ctrl désactive. Nouveau : Affichage > « Aligner sur les pixels ».
- **Sélection directe (A)** : nœuds de l'objet cliqué seulement. **Forme (U) et Plume** : option « Ajouter au calque vectoriel actif » (par défaut).
- **Bâtisseur de formes et Pathfinder** sur les objets sélectionnés (PDB `chopgimp-vobjects-pathfinder`, `chopgimp-vobjects-command`).
- **Menu Objet** (après Calque) : Grouper / Dissocier, Disposition, Aligner et répartir, Verrouiller / Masquer, Masque d'écrêtage (Ctrl+7), Pathfinder, Pipette de style, Sélectionner tous les objets, Supprimer, et les 3 commandes ci-dessus. Raccourcis : Ctrl+G et Ctrl+] [ agissent sur les objets quand des objets sont sélectionnés ; Maj+Ctrl+G, Ctrl+2/3/7 (+Alt).
- **Barre d'options en mode objet** : Fond, Contour, Épaisseur, Opacité, X / Y / L / H, Rotation.
- Vérifié : 103 tests ; tests gimp-console (booléens, masque d'écrêtage + XCF, alignements, groupes, verrous) ; banc : 3 formes dans un calque, sélection et déplacement d'une seule.
- Limites connues : Plume = 2 étapes d'annulation pour un nouvel objet ; redimensionner met aussi à l'échelle l'épaisseur du contour ; la sélection d'objets n'est pas enregistrée ; pour déplacer tout un calque multi-objets, passer par le panneau Calques ; modes de fusion rares approchés.
- Suite du plan : 3.27.1 (panneaux Objets / Aspect / Contour, import-export par objet, couleurs globales, Redéfinir les couleurs), 3.27.2 (Vectoriser), 3.27.3 (Largeur, Peinture dynamique, Symboles, Distorsion).

## 3.27.1 — Correctif : mode objets sur tout calque vectoriel

- Signalé par l'utilisateur : formes dessinées, « Créer un calque vectoriel » (barre de la Plume), puis V ne manipulait pas les formes séparément.
- Causes : le mode objets de V exigeait ≥ 2 objets ; « Créer un calque vectoriel » mettait tous les sous-tracés dans un seul objet ; l'option « Ajouter au calque vectoriel actif » de la Plume ne se déclenchait jamais (clic dans le vide vu comme « ajout de point »).
- Corrections : V passe en mode objets sur **tout** calque vectoriel (une forme seule a son cadre) ; « Créer un calque vectoriel » crée **un objet par forme séparée** (trous conservés) ; la Plume crée bien un nouvel objet sur un clic dans le vide. Sélectionner ne change pas le rendu (tant qu'on ne modifie pas). PDB `gimp-vector-layer-new` inchangé pour les scripts.
- Vérifié : 103 tests ; tests console (2 rectangles → 2 objets, carré troué + rectangle → 2 objets, rendu inchangé après sélection) ; banc : une forme seule sélectionnée avec poignées.

## 3.27.2 — Panneaux Objets / Aspect / Contour, couleurs globales, import-export par objet

- **Liste « Objets »** sous les calques : sélection synchronisée avec le canevas, œil, verrou, renommer (double-clic), glisser-déposer (ordre, groupes), « (vide) » / « (masque d'écrêtage) ».
- **Aspect** : plusieurs fonds et contours par objet (couleur, dégradé, motif, opacité, mode, visibilité, ordre). Format XML des objets **version 2** (la version 1 reste lue).
- **Contour** : épaisseur, alignement, extrémités, angles, limite, tirets, flèches (triangle, flèche, cercle, carré, barre), profils d'épaisseur.
- **Couleurs globales** (`app/path/chopgimp-vcolors.c`, parasite d'image `chopgimp-global-colors`) : panneau « Couleurs globales » (nouvelle, modifier en direct, renommer, supprimer, appliquer au fond / contour, délier), section dans les listes de couleurs de la barre d'options et d'Aspect (◆ = couleur liée).
- **Objet > Redéfinir les couleurs…** : couleurs groupées par teinte, actuelle → nouvelle, harmonies, Réduire à N (k-means Lab), Assigner les couleurs globales, curseurs TSL, aperçu, une seule annulation.
- **Import SVG** (lecture XML directe) : un calque vectoriel par calque Inkscape, un objet par forme, groupes, noms, transformations, dégradés vectoriels, masques d'écrêtage, opacités, flèches reconnues. **PDF / AI / EPS** : un objet par élément, masques et dégradés vectoriels. Plus de plafond à 1 500 objets (sécurité 50 000). Option « Fusionner les objets de même style ».
- **Export SVG** : un `<path>` par objet, groupes, `<clipPath>`, dégradés, piles Aspect, marqueurs (flèches), profils en contour plein, couleurs globales en nuances Inkscape.
- **Correctifs** : dupliquer un calque ou une image ne remplace plus le dégradé du premier objet par sa couleur ; décalage d'un demi-pixel à l'aller-retour SVG.
- Vérifié : 106 tests (dont aller-retour SVG dans GIMP) ; tests console t4–t7 ; banc : liste Objets, panneau Aspect, Redéfinir les couleurs.
- Limites : panneau Aspect tassé dans son emplacement par défaut ; boutons de la fenêtre Redéfinir en haut ; glisser une couleur globale sur le canevas et réordonner les couleurs : non faits ; masques SVG, filtres et motifs SVG non importés ; les profils d'épaisseur ignorent l'alignement et les tirets.

## 3.27.3 — Vectoriser (lot V5) et vectorisation dynamique (lot V6 point 4)

- **Correctifs de la 3.27.2** : la fenêtre « Redéfinir les couleurs » a ses boutons en bas (plus de barre d'en-tête, même si GNOME la demande) ; la liste du panneau Aspect fait au moins 150 px de haut, l'emplacement du dock s'agrandit au lieu de la tasser.
- **Calque > Vectoriser…** et **Objet > Vectorisation** (`app/dialogs/chopgimp-trace-dialog.c`), comme la Vectorisation dynamique d'Illustrator :
  - paramètres prédéfinis (Par défaut, Photo haute / basse fidélité, 3 / 6 / 16 couleurs, Niveaux de gris, Logo noir et blanc, Croquis, Silhouettes, Dessin au trait, Dessin technique, Pixel art) ;
  - Vue (Résultat, Contours, Contours + source), Mode (Couleur, Niveaux de gris, Noir et blanc), Palette (Automatique, Limitée, Couleurs globales du document, Nuancier actif), Couleurs / Fidélité / Seuil ;
  - Avancé : Chemins, Angles, Bruit, Lissage, Méthode (Adjacent / Superposé), Fonds / Contours (épaisseur max., longueur min.), Arrondir les courbes en lignes, Ignorer le blanc, Ignorer la transparence, Inverser, Grouper par couleur, Moteur (potrace, tracé central, pixel art) ;
  - **aperçu vectoriel sur le canevas** (net à tout zoom), calculé dans un fil séparé 250 ms après le dernier réglage (le calcul précédent est annulé), barre de progression et « Arrêter » pour les longs calculs, statistiques chemins · couleurs · points d'ancrage ;
  - « Sélection seulement », « Masquer l'original », fenêtre non modale (on peut zoomer pendant l'aperçu).
- **Résultat** : un nouveau calque vectoriel au-dessus de la source, un objet par forme, un groupe par couleur ; une seule annulation.
- **Vectorisation dynamique** (`app/core/chopgimp-trace-layer.c`) : le calque garde l'image source (PNG, sélection dans l'alpha) et les réglages (parasite `chopgimp-trace`, gardé par le XCF et la copie du calque). « Options de vectorisation… » (menu Objet, bouton « Vectorisation… » de la barre d'options en mode objet) revectorise sur place ; si les objets ont été retouchés depuis, la fenêtre prévient que « Appliquer » les remplace (« Décomposer » les garde). « Décomposer » oublie la source : objets ordinaires. Choix : retoucher les objets ne décompose pas automatiquement (comme Illustrator, la vectorisation reste réglable jusqu'à « Décomposer »).
- **PDB** : `chopgimp-image-trace` (calque, préréglage + réglages, sélection seulement, dynamique) et `chopgimp-image-trace-command` (options, edited, expand, retrace).
- `CHOPGIMP_NO_VOBJECTS=1` masque Vectoriser.
- Vérifié : 115 tests (dont 9 nouveaux : logo noir et blanc, couleurs groupées, sélection seulement, options relues, objets non modifiés, revectoriser, aller-retour XCF, copie du calque, Décomposer) ; banc : fenêtre (boutons en bas), aperçu sur le canevas (Résultat, Contours + source), préréglage 6 couleurs, calque créé et original masqué, Options de vectorisation rouvertes avec les réglages, Décomposer.
- Corrigé avant livraison : « Angles » → alphamax quadratique (50 % = défaut de potrace, 75 % garde les cercles ronds) ; singulier / pluriel dans les statistiques.
- Limites : une vectorisation dynamique ne suit pas une mise à l'échelle de l'image (la source garde sa taille) ; Pixel art refusé au-delà de 1 Mpx ; une photo en haute fidélité peut dépasser 700 000 points (⚠ dans la fenêtre).

## 3.27.4 — Fenêtre d'accueil

- Page « Créer » façon accueil Photoshop (`app/dialogs/welcome-dialog.c`) : colonne d'actions à gauche (« Nouveau… », « Ouvrir… », « Afficher au démarrage » en bas), à droite les 7 documents en un clic sur une ligne puis les fichiers récents en grille (2 lignes de 5, vignette, nom, taille, date, dossier au survol, un clic ouvre). Retirés : le bouton « Créer » en double et « Ouvrir les images sélectionnées ».
- La fenêtre prend la hauteur de l'onglet affiché (pile non homogène en hauteur) au lieu de celle de l'onglet le plus grand.
- Titre « Bienvenue dans ChopGimp », onglets Accueil / Personnaliser / Contribuer / Créer.
- Vérifié : 115 tests ; banc graphique (onglet Créer : tout tient, la fenêtre s'arrête sous la grille).
- Reste en anglais : les textes de l'onglet Accueil (« GIMP is Free Software… », « Community Tutorials »).

## 3.27.5 — Vectoriser : correctifs, accueil en français

- **Plus de liseré entre formes adjacentes** (`app/path/chopgimp-trace.cc`, option « Masquer les jointures », activée par défaut) : en mode Adjacent, chaque forme passe 1 pixel sous ses voisines dessinées au-dessus (masque dilaté vers les couleurs supérieures seulement, rien ne déborde sur le transparent ni sur le blanc ignoré) ; en pixel art, un filet de 0,6 px de la couleur de la forme. Mesuré : alpha minimal sur le bord d'un disque 253/255 avec, 0 sans.
- **La vectorisation dynamique suit le calque et l'image** (`app/core/chopgimp-trace-layer.c`, `app/path/gimppath.c`) : nouvelle matrice « tracé → image » (parasite `chopgimp-trace-matrix`, avec annulation) mise à jour par les transformations du chemin du calque vectoriel (déplacer, mettre à l'échelle, recadrer, taille du canevas, retourner, faire pivoter, transformer — les opérations sur l'image passent par le chemin, pas par le calque) ; « Revectoriser » et l'aperçu passent par elle. « Objets modifiés » ne se trompe plus après une transformation : l'empreinte (« sig ») ramène les points dans le repère du tracé (sommes pondérées, tolérance des flottants 32 bits du XCF) et ignore le style propre du calque (`options-style`).
- **Fenêtre Vectoriser à côté du canevas** (`app/dialogs/chopgimp-trace-dialog.c`) : les options s'ouvrent en panneau dans la fenêtre d'image, à droite du canevas (qui se rétrécit : rien de l'image n'est caché ; sous Wayland une fenêtre ne peut pas être placée) ; si la zone tracée n'est pas entièrement visible, la vue la cadre, et revient comme avant à la fermeture. Bouton « Détacher » : les mêmes options dans une fenêtre (retenu pour la session). Une boîte « sur le canevas » (GimpOverlayDialog) a été essayée puis écartée : ses listes déroulantes s'ouvrent au mauvais endroit.
- **Pixel art agrandi** : la taille des blocs (pgcd des changements de couleur en lignes et en colonnes, avec leur décalage) est détectée, l'image tracée à sa taille d'origine puis remise à l'échelle (cellules du bord coupées au cadre). Refus seulement si l'image dépasse encore 1 Mpx, avec un message qui propose « Contours remplis (potrace) ». Mesuré : 1280 × 960 (blocs de 8) tracé en 0,3 s.
- **Alléger les résultats lourds** (option activée par défaut) : au-delà de 150 000 points d'ancrage, jusqu'à 4 passes de lissage des bords (filtre majoritaire 3 × 3 sur les couleurs), fusion des petites zones (bruit × 4) et chemins simplifiés (−12 %). Mesuré sur une photo 1280 × 981 en « Photo haute fidélité » : 839 923 → 109 941 points, tracé 3,2 → 2,0 s, déplacement du calque 2,28 → 0,31 s ; 2560 × 1962 : 2 612 106 → 385 953 points, déplacement 14,3 → 0,9 s. La bulle des statistiques dit quand le résultat a été allégé.
- **Arrêter** : l'aperçu garde le résultat précédent, marqué « Arrêtée — aperçu précédent », rien ne repart tout seul ; « Vectoriser » relance le tracé des réglages actuels puis applique (avant : il appliquait l'ancien résultat).
- **Palette « Nuancier actif » / « Couleurs globales »** : une ligne dit d'où viennent les couleurs et combien (le nuancier actif d'un profil neuf est l'historique des couleurs, souvent 1 couleur).
- **Fenêtre d'accueil** : textes des onglets Accueil, Personnaliser, Contribuer et Nouveautés en français (absents du fr.po de GIMP 3.2.8), « Bienvenue dans ChopGimp, basé sur GIMP 3.2.8 ! ».
- Vérifié : 126 tests (11 nouveaux : jointures, pixel art agrandi, refus clair, allègement, suivi de l'échelle / du déplacement / du retournement / du recadrage, modification détectée après transformations, aller-retour XCF transformé, en couleurs) ; banc graphique : panneau à droite du canevas, listes déroulantes au bon endroit, Arrêter pendant un tracé de 20 Mpx puis Vectoriser, avertissement « objets modifiés », nuancier actif, Détacher, aperçu aligné sur un tracé mis à l'échelle et déplacé, onglets de l'accueil en français.
- Limites : déplacer le chemin lui-même avec l'outil Chemin (et non le calque) puis annuler peut laisser la vectorisation dynamique décalée ; une très grande photo en haute fidélité peut rester au-dessus de 150 000 points après 4 passes (⚠ et bulle d'aide) ; le filet anti-jointures du pixel art garde l'ancienne couleur si on ne change que le fond d'un objet dans Aspect (Redéfinir les couleurs change les deux).

## 3.27.6 — Outil Largeur, Distorsion d'objets (lot V6 points 5 et 8)

- **Outil Largeur** (Maj+W, groupe Forme de la boîte à outils, `app/tools/chopgimp-widthtool.c`) : sur le contour d'un objet d'un calque vectoriel, un clic pose un point de largeur et le glisser élargit ou affine le trait (les deux côtés ; Alt : le côté du pointeur seulement) ; les poignées d'un point changent sa largeur, son losange le déplace le long du tracé (les extrémités restent aux bouts), Suppr le supprime, double-clic : fenêtre « Point de largeur » (côté 1 / côté 2 en px) ; une seule annulation par geste, Échap / clic droit annule. Le résultat est le profil de largeur du contour (format « t:w » des préréglages, étendu à « t:gauche/droite » pour les largeurs asymétriques, > 1 possible), dessiné par le powerstroke de `chopgimp-geom.cc` (côtés séparés) ; l'export SVG le dessine en contour plein, asymétrie comprise.
- **Profils réutilisables** (`app/widgets/chopgimp-width-profile-box.c`) : dans les options de l'outil et la barre d'options (« Profil de largeur ») : liste des profils (préréglages + profils de l'utilisateur), « Enregistrer… » (nom → `<dossier GIMP>/chopgimp-width-profiles`), « Uniforme ». Le panneau Contour liste aussi les profils enregistrés et affiche « Personnalisé (outil Largeur) » pour un profil fait à la main. Les limites du calque tiennent compte des largeurs > 1.
- **Objet > Distorsion** (`app/path/chopgimp-vdistort.c`, effet « distort » de `chopgimp-geom.cc`) :
  - **Déformation…** : 15 modèles (Arc, Arc inférieur, Arc supérieur, Arche, Renflement, Coquillage inférieur / supérieur, Drapeau, Onde, Poisson, Montée, Œil de poisson, Gonflement, Compression, Torsion), Horizontal / Vertical, Courbure, Distorsion horizontale et verticale, aperçu en direct sur le canevas, Réinitialiser ; rouvrir la fenêtre sur un objet déformé reprend ses réglages ;
  - **Créer d'après une maille…** (lignes × colonnes, lissage Catmull-Rom entre les points), **Créer d'après l'objet du dessus** (l'objet sélectionné le plus haut devient l'enveloppe des autres, puis disparaît, comme dans Illustrator), **Distorsion libre** (4 coins, perspective) ;
  - **outil Enveloppe** (groupe Forme, `app/tools/chopgimp-envelopetool.c`) : on tire les points de la maille, les objets suivent en direct ; barre d'options « Distorsion » (créer, modifier le contenu, décomposer) ;
  - **Modifier l'enveloppe** (outil Enveloppe) / **Modifier le contenu** (Sélection directe sur le tracé d'origine), **Décomposer la distorsion** (la forme déformée devient le tracé), **Annuler la distorsion**.
  - Une distorsion est un effet vivant par objet (dernier groupe de son « lpe » : enregistrée dans le XML des objets et le XCF, une étape d'annulation par commande) ; plusieurs objets sélectionnés partagent la même boîte ; le XML des fichiers et des greffons porte le tracé aplati (`d-effective`), que l'export SVG écrit.
- **PDB** `chopgimp-vobjects-command` : `distort-warp:style:courbure:h:v:vertical`, `distort-mesh:lignes:colonnes`, `distort-mesh-point:k:dx:dy`, `distort-top`, `distort-free`, `distort-expand`, `distort-release`, `width-profile:<profil>`, `save-profile:<nom>`.
- **Restes de la 3.27.5 corrigés** :
  - **vectorisation dynamique déplacée par l'outil Chemin** (et annulation) : la signature des objets garde aussi la somme des poids ; une translation d'ensemble des objets sans la matrice est reconnue et la matrice remise d'aplomb (`chopgimp_trace_layer_sync_matrix()`), à l'ouverture des options et avant de revectoriser ;
  - **filet anti-jointures du pixel art** : il suit le fond de son objet (`follow-fill` dans le XML) : changer seulement le fond dans Aspect change aussi le filet.
- **Corrigé en passant** : les effets vivants sur un tracé ouvert (onde, zigzag, profils de largeur…) ajoutaient un segment de retour vers le début (lib2geom compte le segment de fermeture même sur un tracé ouvert).
- **Raccourci** : Maj+W passe à l'outil Largeur (comme Illustrator) ; la Sélection de premier plan n'a plus de raccourci (groupe W de la boîte à outils, menu Outils).
- Vérifié : 137 tests (11 nouveaux : profil asymétrique, profil enregistré, 15 déformations, distorsion gardée et aplatie, maille, distorsion libre, XCF, Décomposer, d'après l'objet du dessus, filet qui suit le fond, vectorisation suivie après déplacement des objets) ; banc graphique : outil Largeur (point posé et tiré), fenêtre Déformation (aperçu puis Valider), Distorsion libre et outil Enveloppe (coin tiré, perspective).

## 3.28.0 — Réorganisation des menus I : Vecteur, Calque, Image / Couleurs

Objectif : rester proche de Photoshop, une seule place par commande, plus de doublons. Étapes suivantes : Texte, Filtres, puis Fichier / Édition / Sélection / Affichage / Fenêtres / Aide.
- **Menu « Vecteur »** (ex-« Objet ») : tout le vectoriel au même endroit. Grouper, Disposition, Aligner, Verrouiller / Masquer, Masque d'écrêtage, **un seul Pathfinder** (celui du plug-in : objets sélectionnés, sinon calques vectoriels), **Contours**, **Nœuds**, **Effets de tracé** (avec la Gomme vectorielle), **Distorsion** (3.27.6), Aspect / Contour / Couleurs globales / Pipette de style / Redéfinir les couleurs, Vectorisation, **Convertir** (Fusionner en un calque vectoriel, Dissocier en calques, Décomposer les sous-tracés, Séparer les formes), Sélectionner tous les objets, Supprimer les objets.
- **Calque** : toutes les créations en tête (Nouveau calque, groupe, depuis le visible, calque de réglage, **calque de remplissage**, **calque de croquis**) ; Dupliquer / Ancrer / Supprimer ; fusions (dont **Fusionner les calques visibles** et **Aplatir l'image**, venus d'Image, et Aligner les calques visibles) ; Style de calque, masque d'écrêtage, Objet dynamique ; texte et pixellisation ; Pile / Masque / Transparence / Transformer ; tailles ; Vectoriser…, Aplats. Plus de commandes vectorielles en double.
- **Le menu Couleurs disparaît, fondu dans Image > Réglages** (sans doublons) : réglages essentiels, Virage partiel, inversions, Postériser / Seuil / Tramage / Clip RVB, puis Auto, Composants, Désaturation, Carte, Tonalités chromatiques, Informations (histogramme, palettes, Harmonies de couleurs).
- **Image** dans l'ordre Photoshop : Mode / Codage / Gestion des couleurs ; Réglages ; **Tons auto, Contraste auto, Couleur auto** (libellé « Contrastee auto » corrigé) ; tailles et Transformer ; recadrages (+ perspective, Redresser) ; Mise à l'échelle selon le contenu, IA ; Dupliquer, Instantané ; Propriétés, Métadonnées.
- **Affichage** : Guides et Configurer la grille (venus d'Image), après les « Afficher… ».
- **Patch 0139** (`app/plug-in/plug-in-menu-path.c`, `plug-in-rc.c`) : `<Image>/Colors…` → `<Image>/Image/Réglages…`, `<Image>/Image/Guides` → `<Image>/View/Guides`, `<Image>/Image/[Arrange]` → `<Image>/Layer/[Arrange]`, aussi pour les chemins relus d'un pluginrc existant (sinon GIMP recréerait les anciens menus).
- **Méthode** : `tools/build_menus.py` place les commandes des plug-ins ChopGimp par leur nom (`app.<procédure>`) ; ces plug-ins ne déclarent plus de chemin dans la barre de menus (clic droit du panneau Calques inchangé). **Garde-fou** : la génération s'arrête si une action d'origine de GIMP disparaît des menus.
- **Doublon retiré des menus** : « Harmonie des couleurs… » (PhotoGIMP), remplacée par « Harmonies de couleurs… » de ChopGimp ; la procédure reste appelable par script.
- Vérifié (Windows, build C:\cg327) : génération des menus sans action perdue ; les 670 actions des menus existent (GIMP ou plug-in) ; après enregistrement, plus aucun chemin `<Image>/Colors` ni `<Image>/Image/Guides`, avec un profil vierge et avec un ancien pluginrc (17 chemins redirigés) ; scripts Script-Fu (Guides, palette) redirigés ; démarrage et sortie de l'interface (instance séparée). Vérifications faites sur une base 3.27.3 avant de rattraper la 3.27.6 (sous-menu Distorsion ajouté au menu Vecteur pendant la fusion, non recompilé). Pas encore vu à l'écran par l'utilisateur.
- Reste : sous-menu Calque > Texte en double avec le menu Texte (étape Texte).

## 3.28.1 — Peinture dynamique et Symboles (lot V6 points 6 et 7)

- **Vecteur > Peinture dynamique** (`app/path/chopgimp-vlivepaint.c`, géométrie `chopgimp_geom_planar` dans `chopgimp-geom.cc`) : **Créer** (Ctrl+Maj+Alt+X) fait des objets sélectionnés un groupe de peinture dynamique. Leurs tracés (ouverts ou fermés) découpent le plan en **zones** et en **segments** (morceaux de tracé entre deux croisements), coloriés séparément sans opération booléenne. Les tracés restent dans un sous-groupe masqué « Tracés » ; zones et segments sont des objets ordinaires (dessinés, enregistrés, exportés à plat ; un ChopGimp plus ancien voit un groupe).
  - Dynamique : quand un tracé bouge (Sélection directe, qui vise les tracés et non les zones, mode objets, scripts, annulation), zones et segments sont recalculés au prochain changement du calque ; chaque zone garde le style de l'ancienne zone qui la recouvre le plus, chaque segment celui de l'ancien segment du même tracé au même endroit. Signature des tracés dans le XML : rien n'est recalculé si rien n'a bougé.
  - **Ajouter au groupe**, **Options d'écarts…** (les bouts des tracés ouverts sont prolongés de N px pour fermer les petites ouvertures), **Décomposer** (les zones et segments peints deviennent un groupe ordinaire), **Libérer** (les tracés reviennent avec leur style d'origine).
  - **Outil Pot de peinture dynamique (K)** : la zone survolée est soulignée, clic = couleur de premier plan, Maj+clic = segment, Alt+clic = prendre la couleur. **Outil Sélection de peinture dynamique (Maj+K)** : clic / Maj+clic sur zones et segments ; barre d'options (mode objets), panneau Aspect, ou boutons « Fond / Contour ← premier plan », « Aucun fond » dans les options de l'outil.
- **Symboles** (`app/path/chopgimp-vsymbols.c`, panneau `app/widgets/chopgimp-symbols-editor.c`) : définitions gardées par l'image (parasite `chopgimp-symbols`, XCF, annulable) ; une occurrence est un groupe `symbol="<id>"` avec sa propre transformation.
  - **Nouveau symbole** (les objets sélectionnés deviennent le symbole et sa première occurrence), **Placer une occurrence** (bouton ou double-clic, au centre de l'image, dans le calque vectoriel actif ou un nouveau), **Modifier le symbole** (ouvre l'occurrence : ce qu'on y change s'applique au symbole et à toutes les occurrences, dans tous les calques), **Rompre le lien**, **Renommer**, **Supprimer** (les occurrences restent en groupes). Vignettes sur damier, nombre d'occurrences en info-bulle. Menu Vecteur > Symboles, Fenêtres > Symboles, espace de travail Illustration.
  - Seules les modifications faites **dans** l'occurrence ouverte (Modifier le symbole) changent le symbole ; les autres occurrences suivent sans étape d'annulation propre (annuler la modification les ramène toutes). Une occurrence modifiée de l'extérieur (distorsion, style appliqué au groupe…) **quitte le symbole** (comme Rompre le lien ; annuler rétablit le lien) — constaté au banc : sans cette règle, une Distorsion libre sur une occurrence déformait toutes les autres.
  - **Import SVG** : `<use>` d'un `<symbol>` → occurrences et symbole « svg-<id> » (si toutes les occurrences ont le même contenu ; sinon groupes ordinaires). **Export SVG** : aplati (groupes), pas de `<symbol>` / `<use>`.
- **Raccourcis** (catégorie Vecteur) : K, Maj+K ; Ctrl+Maj+Alt+X (Créer), Distorsion : Ctrl+Maj+Alt+A (Déformation), Ctrl+Maj+Alt+M (maille), Ctrl+Maj+Alt+C (objet du dessus). Les raccourcis d'Illustrator sans Maj sont déjà pris par Photoshop (Ctrl+Alt+X Recadrer, Ctrl+Alt+M Masque, Ctrl+Alt+C Taille de la zone de travail, Ctrl+Maj+Alt+W Exporter sous) ; Maj+L reste au lasso magnétique ; **K n'est plus le raccourci de l'outil Plume (ink) de GIMP**.
- **PDB** `chopgimp-vobjects-command` : `livepaint-make|add|expand|release`, `livepaint-gap:<px>`, `livepaint-fill:<x>:<y>:#rrggbb|none`, `livepaint-stroke:…`, `livepaint-select:<x>:<y>`, `symbol-new[:<nom>]`, `symbol-place:<id>`, `symbol-edit`, `symbol-break`, `symbol-rename:<id>:<nom>`, `symbol-delete:<id>`.
- **Corrigé en passant** : un chemin ouvert produit par le moteur géométrique (contours, segments…) recevait un segment de retour vers son début.
- Vérifié : tests automatiques (15 nouveaux : 4 zones d'un rectangle coupé par une croix, pot sur une seule zone, segment, zones qui suivent un tracé déplacé, écarts, aller-retour XCF, décomposer ; symbole, occurrence, occurrence modifiée de l'extérieur qui quitte le symbole, modification dans « Modifier le symbole » propagée, XCF, rompre, supprimer, import SVG) ; banc graphique : outil K (zone soulignée, Alt+clic prend le rouge, clic remplit la zone), panneau Symboles (vignette, Placer), outil Enveloppe après Distorsion libre (cadre serré sur l'objet, coin tiré en perspective).
- Limites : la zone survolée est soulignée avec la couleur de surbrillance de GIMP, pas en rouge ; pas de glisser-déposer du panneau Symboles vers le canevas (bouton ou double-clic) ; une occurrence placée deux fois au centre se superpose à la précédente ; la Sélection de peinture dynamique ne sélectionne pas d'un double-clic les zones voisines de même couleur ; Ajouter au groupe ne prend que des objets du même niveau que le groupe ; un très grand nombre de tracés croisés rend le recalcul lent (chaque déplacement recalcule l'arrangement) ; double-clic / Suppr de l'outil Largeur et enregistrement d'un profil depuis l'interface : couverts par les tests automatiques (PDB) de la 3.27.6, pas revus au banc.

## 3.28.2 — Petits défauts restants

Correctifs des « Limites » notées de 3.26.1 à 3.28.1 (patch 0141).
- **Vectoriel** :
  - **Plume** : un nouvel objet et son premier point = une seule étape d'annulation (« Ajouter un objet »).
  - **« Mettre à l'échelle les contours et effets »** (comme Illustrator) : case « Contours à l'échelle » dans la barre d'options du mode objet et Préférences > Options des outils > Objets vectoriels (`chopgimprc [vector] scale-strokes`, cochée par défaut = comportement d'avant). Décochée, un objet redimensionné garde l'épaisseur de son contour (et le décalage des tirets). Les effets de calque ne sont pas concernés.
  - **Sélection d'objets gardée par le XCF** (attribut `selection` du parasite `chopgimp-vobjects`, ids vérifiés au chargement).
  - **Déplacer tout un calque multi-objets** : **Ctrl+Maj+glisser** avec l'outil Déplacement (l'outil Déplacement de GIMP prend le relais).
- **Aspect et couleurs** :
  - **Couleurs globales** : glisser une nuance du panneau sur un objet du canevas = son fond la suit (Maj au dépôt : son contour) ; glisser une nuance sur une autre = la réordonner.
  - **Profils d'épaisseur** : ils suivent maintenant l'**alignement** (intérieur / extérieur) et les **tirets** du contour (rendu et zone de clic). Export SVG : toujours un contour plein centré.
  - **Import SVG** : un **masque simple** (formes blanches opaques) devient un masque d'écrêtage ; un **motif** devient sa couleur moyenne (pondérée par l'aire), signalé « approché » dans le rapport. Les filtres SVG et les masques en dégradé restent signalés « non repris ».
- **Distorsion** :
  - **Décomposer** ne fige plus que la distorsion : les autres effets vivants de l'objet restent modifiables (ils s'appliquent désormais après elle).
  - **Convertir en maille** (Vecteur > Distorsion, barre d'options de l'outil Enveloppe) : une Déformation devient une enveloppe 4 × 4 passant par les mêmes points, modifiable avec l'outil Enveloppe (approchée entre les points).
  - **Plusieurs objets tournés distordus ensemble** : leur transformation passe d'abord dans leur tracé (même étape d'annulation), la boîte commune est donc juste. Pas pour l'aperçu de la fenêtre Déformation (approché pour des objets tournés).
- **Peinture dynamique et Symboles** :
  - Survol du **Pot de peinture dynamique en rouge** (couleur propre d'un élément du canevas, `chopgimp-rgb`).
  - **Glisser un symbole du panneau sur le canevas** = une occurrence à l'endroit du dépôt ; une occurrence placée au centre là où il y en a déjà une est **décalée de 10 px**.
  - **Double-clic de la Sélection de peinture dynamique** : les zones (ou segments) voisines de même couleur.
  - **Ajouter au groupe** accepte des objets de niveaux différents.
  - **Recalcul** : boîtes des tracés triées (balayage) et grille pour les sommets au lieu de comparaisons de toutes les paires ; pendant qu'on déplace un tracé d'un gros groupe (calcul > 60 ms), recalcul au plus toutes les 2 × sa durée, puis une dernière fois (`CHOPGIMP_LP_NO_THROTTLE=1` pour couper). Mesure (avant) : 60 + 60 tracés croisés, 3 481 zones en 0,44 s.
  - **Outil Largeur**, testé au banc : le **double-clic** sur un point n'ouvrait pas ses largeurs (doubles-clics non demandés à GIMP) → corrigé ; **Suppr** supprimait tout l'objet au lieu du point → il retire d'abord le point sélectionné ; **Enregistrer…** un profil : vérifié (fichier `chopgimp-width-profiles`).
- **Styles de calque** :
  - **Pipette** : case « Calque avec effets » (cochée par défaut, comme Photoshop), active quand « Échantillonner sur tous les calques » est décochée : la couleur du calque tel qu'il est affiché (ombre, contour, lueur…).
  - **Fenêtre Style de calque ouverte** : une action faite ailleurs sur l'image (menu, panneau…) ferme d'abord l'étape « Style de calque » et reste séparée. Dans ce cas, Annuler dans la fenêtre ne retire plus les réglages faits avant cette action (Ctrl+Z les retire).
  - **Pixelliser le style de calque** : une ombre portée ou une lueur externe dans son propre mode (Produit, Écran…) devient **un calque à part, dans ce mode**, sous le calque (comme « Créer des calques » de Photoshop) au lieu d'être figée en Normal (`CHOPGIMP_NO_BEHIND_LAYERS=1` pour l'ancien comportement). Fusionner des calques : non modifié.
- **Corrigé en passant** : la source d'une vectorisation dynamique était enregistrée en PNG par gdk-pixbuf, qui passe dans le runtime GNOME 51 par les chargeurs glycin (processus à part, qui échouent parfois) : la vectorisation n'était alors pas dynamique (15 tests en échec par intermittence). PNG par cairo désormais.
- **PDB** `chopgimp-vobjects-command` : `distort-to-mesh`, `scale-strokes:0|1`, `scale-objects:<facteur>`.
- Vérifié : 158 tests (5 nouveaux : épaisseur conservée, sélection dans le XCF, convertir en maille, décomposer seulement la distorsion, ombre en Produit pixellisée en calque Produit) ; banc graphique : outil Largeur (point posé et élargi, double-clic, Suppr, enregistrer un profil), case « Contours à l'échelle ».
- Non vérifié au banc : glisser-déposer des couleurs globales et des symboles, surbrillance rouge, double-clic de la Sélection de peinture dynamique, Ctrl+Maj+glisser, pipette avec effets, garde d'annulation de la fenêtre Style de calque.
- Limites : avec l'outil Largeur et un objet sélectionné, le profil de largeur passe dans « ⋯ » de la barre d'options (place) ; « Fusionner les calques » avec une ombre en Produit : non vérifié.

## 3.28.3 — Boîte à outils par familles, Lasso magnétique, Sélection rapide, croix de la brosse, Sélection directe sur plusieurs objets

- **Boîte à outils réorganisée par familles** (`tools/build_layout.py`) :
  - Sélection / composition : Déplacement, Rectangle, **Lasso (magnétique par défaut)**, Baguette / **Sélection rapide**, Recadrage, Transformation, Pipette ;
  - Peinture : Pinceau, **Gomme juste dessous**, Dégradé, Goutte d'eau, Densité ;
  - Retouche : Correcteurs, Tampons ;
  - Vectoriel / texte : Plume, Texte, Forme, Largeur, Peinture dynamique, en 3 groupes ;
  - Navigation : Main, Zoom.
  
  Les raccourcis ne changent pas. Pas de trait entre les familles : la palette de GIMP range ses outils dans un seul groupe, par position.
- **Lasso magnétique** (L, outil `gimp-magnetic-lasso-tool`, les Ciseaux intelligents de GIMP en mode magnétique) :
  - un clic pose le départ, puis le tracé suit le bord pendant qu'on déplace la souris, sans bouton ;
  - des points sont posés tout seuls selon la **Fréquence** ; options **Largeur** et **Contraste** (10, 10, 57 par défaut, comme Photoshop), dans la barre d'options ;
  - un clic force un point, Retour arrière retire le dernier, double-clic, Entrée ou clic sur le départ ferment **et sélectionnent**, Échap annule, Alt trace un segment droit ;
  - les Ciseaux intelligents restent dans le groupe ; leur recherche du bord est maintenant centrée sur le pointeur aussi au bord de l'image (identique ailleurs).
- **Sélection rapide** (W) : l'outil Paint Select de GIMP n'est plus expérimental.
  - On peint et la sélection s'étend jusqu'aux bords ; Alt retire ; `[` et `]` changent la taille ; croix au centre de la brosse.
  - Options : **Échantillonner tous les calques**, **Améliorer le contour** (flou de 1,2 px puis seuil), **Calcul autour du trait** (graphe limité à la zone du trait), bouton **Sélectionner et masquer…**.
  - GEGL est compilé avec ses opérations « workshop » pour `gegl:paint-select` (avec maxflow) ; les autres opérations expérimentales sont retirées du paquet.
- **Croix au centre de la brosse** : Préférences > Périphériques d'entrée > Outils de peinture, **Toujours** (par défaut), Petites brosses seulement (3.24.10) ou Jamais (`brush-crosshair` dans le gimprc, appliqué à chaud).
- **Sélection directe (A) sur plusieurs objets** : un rectangle tracé depuis le vide, même sans objet en cours, sélectionne les points de **tous** les objets visibles et non verrouillés du calque vectoriel actif ; ils se déplacent ensemble en **une** étape d'annulation. Maj ajoute, Alt retire, un clic dans le vide désélectionne.
- **Corrigé en passant (reste de la 3.28.0)** : les opérations GEGL suivent maintenant les mêmes redirections de menus que les greffons. `gegl:local-threshold` recréait un menu anglais « Colors » ; « Seuil local… » est désormais dans Image > Réglages.
- Vérifié : 162 tests (4 nouveaux : croix réglée sur Toujours, `gegl:paint-select` présent, ordre de la boîte à outils, Lasso magnétique affiché dans le groupe L). Banc graphique :
  - boîte à outils dans le nouvel ordre, groupe W (Baguette, Sélection rapide, Premier plan, Par couleur) ;
  - croix au centre d'une brosse de 51 px ;
  - Lasso magnétique : le tracé suit le bord d'un cercle, Retour arrière, double-clic qui ferme et sélectionne (corrigé : le double-clic n'arrivait pas à l'outil), barre d'options (ajoutée : elle était vide) ;
  - Sélection rapide : un petit trait sélectionne tout un rectangle, Alt+trait le retire ;
  - Sélection directe : rectangle sur 2 objets, déplacement des deux, une seule annulation ;
  - restes de la 3.28.2 : Ctrl+Maj+glisser déplace tout le calque vectoriel (le calque pris est celui sous le pointeur, comme Ctrl = sélection automatique), survol rouge du Pot de peinture dynamique ;
  - menu Image > Réglages avec « Seuil local… », plus de menu « Colors ».
- Non vérifié au banc : glisser-déposer des couleurs globales et des symboles, pipette avec effets (vérifiés par les tests automatiques de la 3.28.2).
- Limites :
  - Lasso magnétique : des mouvements de souris très rapides (sauts de plus de 100 px) peuvent poser des points hors du bord, que Retour arrière retire ;
  - dans la Sélection directe sur plusieurs objets, un nouveau sous-tracé dessiné à la Plume n'appartient à aucun objet et n'est pas gardé ;
  - le raccourci L active le Lasso libre (action de l'outil), pas l'outil affiché du groupe.

## 3.29.0 — Vectoriel « complet » I : outils de dessin et transformations précises

Blocs 1 et 2 validés par l'utilisateur le 2026-11-25 (dessin et édition,
transformations précises), comme Illustrator.

- **Outil Courbure** (Maj+P, groupe Plume, `app/tools/chopgimp-vpentools.c`) :
  chaque clic pose un point, la courbe passe par tous en douceur (poignées de
  Catmull-Rom) ; Alt+clic : point d'angle ; double-clic sur un point : lisse ↔
  angle ; glisser un point le déplace ; clic sur le premier : fermer ; Entrée /
  Échap : terminer ; Retour arrière : retirer le dernier point ; changer d'outil
  garde la courbe. Le résultat est un objet du calque vectoriel actif (option
  « Ajouter au calque vectoriel actif ») ou un nouveau calque vectoriel.
- **Crayon vectoriel** (N, groupe avec Lissage) : tracé à main levée ajusté en
  courbes de Bézier (algorithme de Schneider de lib2geom, option « Fidélité »)
  ; partir de l'extrémité du tracé sélectionné le prolonge (« Garder la
  sélection »), finir sur le point de départ le ferme. Le crayon de GIMP garde
  Maj+B.
- **Lissage** : frotter les objets sélectionnés lisse leur tracé autour du
  pointeur (options Rayon et Force), une étape d'annulation par geste.
- **Ciseaux** (groupe Ciseaux / Cutter / Jonction, sans raccourci : C est au
  Recadrage) : un clic coupe un tracé (fermé : ouvert à cet endroit ; ouvert
  et seul : deux objets).
- **Cutter** : glisser à main levée tranche les formes traversées en morceaux
  fermés (arrangement planaire de la Peinture dynamique), même style.
- **Jonction** : frotter par-dessus deux extrémités ouvertes les relie (bouts
  confondus à moins de 0,5 px, sinon un segment) ; deux objets deviennent un.
- **Angles dynamiques** : avec l'outil Déplacement en mode objets, un seul
  objet sélectionné montre un petit cercle dans chaque angle ; le tirer vers
  l'intérieur arrondit tous les angles (Alt : seulement celui-ci). Effet vivant
  « corners » par objet (arrondi, arrondi inversé, chanfrein ; rayon commun et
  rayons par angle), gardé par le XCF, aplati à l'export SVG. Vecteur >
  Transformer > Retirer les angles dynamiques.
- **Nouvelles formes** (outil Forme) : Spirale (tours, décroissance), Arc
  (ouvert ou fermé, convexe ou concave), Grille rectangulaire (lignes,
  colonnes, cadre), Grille polaire (cercles, séparateurs) ; tracées sans fond.
- **Panneau Transformation** (Fenêtres, Maj+F8) : point de référence à 9 cases,
  X / Y (coordonnées de ce point), L / H avec proportions liées, angle et
  inclinaison (d'un objet seul ; saisir une valeur tourne ou incline de la
  différence), « Contours à l'échelle », retournements H / V ; une étape
  d'annulation par saisie.
- **Répéter la transformation** (Vecteur > Transformer, et Ctrl+D quand aucune
  sélection de pixels n'est active) : refait le dernier déplacement, la
  dernière mise à l'échelle ou rotation d'objets ; après Alt+glisser, une
  série de copies.
- **Transformer chaque…** (Ctrl+Alt+D ; Alt+Maj+Ctrl+D est déjà « Dupliquer
  l'image ») : échelle H / V, déplacement H / V, rotation, symétries X / Y,
  point de référence, aléatoire, copier, aperçu.
- **Objet clé** : en mode objets, un clic sur un objet déjà sélectionné en fait
  l'objet clé (contour et cadre en surbrillance) ; Aligner s'aligne sur lui
  sans le bouger ; nouveau clic ou Vecteur > Aligner > Annuler l'objet clé
  pour le retirer. **Aligner sur** : la sélection, l'objet clé, le plan de
  travail (l'image).
- **PDB** (`chopgimp-vobjects-command`) : transform-again, transform-record,
  transform-each, key, key-none, align-to, box, flip-h / flip-v, corners,
  cut-at, knife, join-at.
- Vérifié : 170 tests (8 nouveaux : angles dynamiques, Ciseaux + Jonction, Cutter, objet clé et Aligner sur, Répéter, Transformer chaque, panneau, outils présents) ; banc graphique : Courbure (4 clics → courbe lisse, objet « Courbure »), Crayon vectoriel (tracé à main levée ajusté en courbes), Ciseaux puis Jonction (2 objets → 1), Cutter (rectangle tranché en 2 objets), angles dynamiques (poignée tirée → angle arrondi), Spirale, Arc, grilles rectangulaire et polaire, panneau Transformation (point de référence en haut à gauche, L = 70 → mise à l'échelle proportionnelle ancrée en haut à gauche), glisser puis Ctrl+D ×2 (3 pas identiques), Alt+glisser puis Ctrl+D ×2 (série de 3 copies), Ctrl+D avec une sélection de pixels (désélectionne, objets immobiles), Transformer chaque (rotation 30° de chaque objet en aperçu, Annuler rend l'état d'origine), objet clé (contour doré) et Aligner à gauche sur lui.
- Corrigé à l'intégration : compilation (`End` déjà défini → `VJoinEnd`, appel ambigu de `is_corner`, `Geom::Rect::expandedBy` absent de lib2geom 1.4) ; **Lissage** sans effet visible (moyenne des voisins immédiats d'échantillons serrés) : rééchantillonnage régulier du tracé (1,5 px), puis moyenne glissante sur 0,4 × le rayon le long du tracé (pas de cassure au bord de la brosse), 1 à 9 passes selon la Force ; vérifié au banc : une crête frottée s'aplatit.
- Limites connues : les angles dynamiques ne s'affichent pas en
  Sélection directe (A), seulement en mode objets (V) ; leur rayon n'est pas
  dans la barre d'options (poignées et Retirer seulement) ; un objet sans
  effets propres qui suivait les effets du calque (parasite « chopgimp-lpe »)
  ne les suit plus une fois ses angles arrondis ; « Aligner sur l'objet clé »
  sans objet clé aligne sur la sélection ; le Cutter ignore les tracés
  ouverts ; Répéter refait la transformation autour du même point de l'image
  (rotation de copies autour d'un centre : la série tourne bien autour de lui) ;
  la poignée d'un angle dynamique reste au sommet de l'angle (elle ne suit pas le
  rayon pendant qu'on la tire).

## 3.29.1 — Vectoriel « complet » II : couleur et matière

Bloc 3 validé par l'utilisateur le 2026-11-25, comme Illustrator. Le moteur est
dans `app/path/chopgimp-vmaterial.c`, et les fenêtres dans
`app/dialogs/chopgimp-material-dialogs.c`.

- **Transition** :
  - commande Vecteur > Transition > Créer (Ctrl+Maj+Alt+B), et outil
    Transition : un clic sur un objet, puis un clic sur un autre ;
  - les objets clés d'un groupe reçoivent des étapes intermédiaires. Les
    formes sont interpolées point par point quand elles ont la même
    structure, sinon rééchantillonnées sur 64 points. Les couleurs unies, les
    épaisseurs et les opacités sont interpolées aussi ;
  - espacement : couleur lissée (un pas par 1/128 d'écart de couleur, ou un
    par 4 px), nombre d'étapes, ou distance ;
  - la transition est **dynamique** : les étapes sont recalculées quand un
    objet clé change, comme la peinture dynamique (signature des clés) ;
  - commandes Libérer, Décomposer, Inverser l'ordre, Options… ;
  - attribut XML `blend` sur le groupe, `blend="step"` sur les étapes, qui
    sont verrouillées.
- **Filet de dégradé** :
  - peinture `mesh` : une grille de points colorés, rendue en patchs de Coons
    par cairo ;
  - Vecteur > Filet et dégradés > Créer un filet de dégradé… : rangées,
    colonnes, aspect plat, vers le centre ou vers le bord, lumière ;
  - **outil Filet** (Maj+U) : glisser un point pour le déplacer, Maj+clic pour
    lui donner la couleur de premier plan, clic ailleurs pour ajouter une
    rangée et une colonne. Un objet de couleur unie devient un filet au
    premier clic.
- **Dégradé libre** : peinture `freeform`, des points de couleur posés
  librement, interpolés par pondération inverse de la distance et rendus en
  maillage fin. On le crée par Vecteur > Filet et dégradés > Dégradé libre ; on
  le modifie **avec l'outil Filet**, pas avec l'outil Dégradé : clic pour
  ajouter un point, glisser pour le déplacer, Maj+clic pour le colorer,
  Alt+clic pour le retirer.
- **Dégradé du contour** : dans le contour, le long du contour, ou en travers.
  Le réglage est dans le panneau Aspect (ligne « Dégradé ») et dans le menu
  Vecteur > Filet et dégradés.
- **Masque d'opacité** :
  - Vecteur > Masque d'opacité > Créer, Libérer, Découpe, Inverser le masque ;
  - l'objet du dessus masque les autres par sa luminance : le blanc montre, le
    noir cache. La découpe est active par défaut, comme dans Illustrator ;
  - attribut XML `opmask` ; l'export SVG écrit un `<mask>`.
- **Motifs vectoriels** :
  - Vecteur > Motif > Créer un motif : les objets sélectionnés deviennent un
    motif, rangé dans la liste de l'image (parasite `chopgimp-vpatterns`, gardé
    par le XCF) ;
  - Options de motif… : pavage en grille, briques par ligne ou par colonne, ou
    hexagonal ; taille de tuile, espacement (un espacement négatif fait
    chevaucher), copies estompées, avec un aperçu ;
  - Appliquer un motif… ;
  - Modifier le motif, Terminer le motif : mode isolé, puis mise à jour des
    objets du calque qui utilisent le motif ;
  - peinture `vpattern`, pavée dans l'espace de l'image. Le texte de la
    peinture contient les objets du motif, donc une copie dans une autre image
    garde son motif.
- **Restes de la 3.29.0** :
  - poignées d'angles dynamiques en Sélection directe (A), pour l'objet en
    cours de modification (Alt : un seul angle) ;
  - champ « Rayon » dans la barre d'options du mode objets.
- **PDB** (`chopgimp-vobjects-command`) : select-at, select-add-at, blend-*
  (dont blend-spine), mesh-make, mesh-insert, freeform-make, stroke-gradient,
  opmask-*, pattern-*.

- **Finition (avant livraison)** :
  - **Transition** : les dégradés sont interpolés aussi (arrêts mélangés un à
    un s'ils sont en même nombre, sinon échantillonnés aux arrêts du dégradé le
    plus riche ; une couleur unie face à un dégradé devient un dégradé) ;
    **Vecteur > Transition > Remplacer le tracé de base** : le tracé
    sélectionné hors du groupe devient le tracé de base, les étapes suivent sa
    courbe (écart du tracé à sa corde, les objets clés restent en place), le
    tracé, échantillonné en polyligne, est enregistré dans l'attribut `blend`
    (`spine=`) et n'existe plus comme objet séparé.
  - **Dégradé du contour** sur un contour à profil de largeur, à tirets ou
    aligné à l'intérieur / extérieur : le dégradé est peint dans un groupe qui
    sert de source au dessin habituel du contour, qui garde donc sa forme.
  - **Export SVG** : motifs vectoriels en vrai `<pattern>` (objets du motif une
    fois, `<use>` pour les copies, pavage grille / briques / hexagonal comme le
    rendu) ; option « Inverser » du masque d'opacité (filtre `feColorMatrix`
    qui inverse la luminance) ; espace de noms `xlink` déclaré.
  - **Restes de la 3.29.0** : la poignée d'un angle dynamique suit le rayon
    pendant qu'on la tire (mode objets et Sélection directe) ; un objet aux
    angles arrondis suit toujours les effets du calque (après ses angles) ; le
    **Cutter** tranche aussi les tracés ouverts (morceaux entre les
    croisements).
  - Corrigés : après « Créer un masque d'opacité », le groupe reste
    sélectionné (Inverser / Libérer agissent dessus) ; `pattern-type` trouve le
    motif dans les feuilles d'un groupe sélectionné.

**Limites**

- Export SVG : le filet de dégradé et le dégradé libre restent écrits avec leur
  couleur principale (SVG 1.1 n'a pas de filet ; le `<meshgradient>` de SVG 2
  n'est lu ni par les navigateurs ni de façon fiable par Inkscape).
- Le dégradé libre se modifie avec l'outil Filet, pas avec l'outil Dégradé, et
  n'a que le mode Points (pas de mode Lignes).
- Les lignes du filet sont droites : pas de poignées de tangente.
- Transition : un groupe comme objet clé n'est pas interpolé ; le tracé de base
  ne déplace pas les objets clés eux-mêmes (ils restent où ils sont) ; l'option
  « orienter le long du tracé » ne fait pas tourner les étapes.
- Dégradé « en travers » d'un contour à profil : il suit l'épaisseur moyenne,
  pas l'épaisseur locale.
- Poignées d'angles dynamiques : vérifiées à l'écran en mode objets (V), où
  elles suivent le rayon ; en Sélection directe (A), seuls les nœuds du tracé
  se sont affichés au banc (poignées d'angles non vues, à revoir). Le champ
  « Rayon » de la barre d'options passe dans le menu « ⋯ » à 1600 px.

**Vérifié** : 180 tests automatiques sur 180 (dont tracé de base de la
transition et Cutter sur un tracé ouvert) ; scène de démonstration rendue et
relue (transition cercle rouge → carré bleu en 5 étapes, filet 3 × 3 avec un
nœud recoloré et déplacé, dégradé libre, dégradé le long d'un contour épais et
d'un contour à tirets, masque d'opacité noir → blanc, motif en briques, angles
arrondis) ; export SVG relu (`<pattern>` avec `<use>`, `<mask>`) ; banc
graphique : poignées d'angles en mode objets.

## 3.29.2 — Vectoriel rapide (performance)

Mesures et plan : `docs/PLAN-PERF-VECTEUR.md` (banc `tools/dev/bench_vector.sh`).
- **Ouverture XCF** : 22,5 s → 1,0 s sur une vectorisation de 3 595 objets
  (5,8 s → 0,27 s pour 2 000 triangles) : l'ancien tracé n'est plus dessiné
  avant les objets (`CHOPGIMP_NO_FAST_LOAD`).
- **Glisser** (outil V) : rendus en cache et boîtes décalés, « sprite » du
  reste et des objets déplacés, ancien tracé et panneaux mis à jour une fois au
  relâchement, rendu exact à la fin (`CHOPGIMP_NO_FAST_DRAG`,
  `CHOPGIMP_NO_DRAG_SPRITE`) : 0,5 – 0,9 ms par image sur 2 000 objets.
- **Annulation** par copie de l'arbre (caches partagés) au lieu du XML
  (`CHOPGIMP_NO_FAST_UNDO`) ; calque qui s'agrandit sans tout redessiner.
- PDB de test : commandes `drag-sim`, `bench-undo`, `bench-redo`.

**Vérifié** : 184 tests sur 184 (4 nouveaux : pixels identiques après glisser,
annuler, rétablir, XCF rouvert) ; banc avant / après.

**Limites** : glisser d'une très grosse sélection (vectorisation lourde) encore
~300 ms par image : la conversion de pixels de babl (cairo → calque) passe par
la conversion de référence, prochaine étape ; recoloration et rendu complet
peu changés ; pas encore mesuré au banc graphique.


## 3.29.3 — Sélection directe, nettoyage et couleurs façon Illustrator

Patch 0149 (le code écrit en brouillon, `docs/dev/archive/SUIVI-3.29.3-brouillon.md`,
plus ce qui restait).
- **Sélection directe (A)** : ne crée jamais de point ; dans le vide, un appui
  trace un rectangle de sélection ; un clic sur un segment prend ses deux
  nœuds (Maj : ajoute). Corrigé à l'intégration : sans glisser, l'annulation
  dépilée remettait l'ancienne sélection (les nœuds sont maintenant
  sélectionnés avant l'ouverture de l'étape).
- **Clic direct** (V) : la forme sous le pointeur même dans un groupe,
  double-clic : son groupe ; fond / contour = couleurs de premier plan /
  d'arrière-plan (`CHOPGIMP_NO_FG_RECOLOR`) ; pipette d'objets ; Ctrl+Alt+clic
  et Objet suivant dessus / dessous ; mode isolation ; clic droit = menu
  Vecteur.
- **Survol** : barre d'état et **info-bulle flottante** (nom, couleur, groupe ;
  `CHOPGIMP_NO_HOVER_TIP=1` pour la couper).
- **Vecteur > Sélectionner / Nettoyer / Couleurs** ; **Simplifier…** avec
  **aperçu en direct** (nombre de points avant → après, Annuler remet les
  tracés, Valider = une annulation) ; panneau **« Couleurs du dessin »**
  (couleurs unies du calque et leurs usages, nuancier = remplacer partout en
  une annulation, « Sélectionner »).
- **Filet** : **poignées de tangente** du nœud sélectionné (lignes courbes,
  rendu et tracé dans l'outil ; tangentes facultatives dans la spec, filets
  droits inchangés) ; **export SVG en `<meshgradient>`** (SVG 2, lu par
  Inkscape ; les navigateurs prennent la couleur de repli).
- PDB : `simplify-preview:`, `replace-color:` en plus des commandes du
  brouillon.
- Corrigé à l'intégration : plantage à la sélection de l'outil Déplacement
  (le contexte Fond / Contour était lu avant que l'outil ait son
  `tool_info` ; branché au premier événement).
- **Non fait ici** : la conversion de pixels babl (glisser lourd ~300 ms par
  image) est confiée à un autre chantier (`next-babl`, sans commit au moment
  de cette livraison) : pas de mesure avant / après dans cette version.

**Vérifié** : 195 tests sur 195 (11 nouveaux : petits objets, même fond,
fusion par couleur, ordre de la boîte à outils, objet suivant, Simplifier,
petits trous, aperçu de Simplifier annulé, remplacement d'une couleur,
tangentes du filet, export `<meshgradient>`) ; banc graphique : Sélection
directe qui trace un rectangle dans le vide sans créer de point, ordre des
outils vectoriels, sur des formes importées un objet recoloré (premier plan)
puis un autre supprimé, info-bulle au survol.

## 3.29.4 — Rendu vectoriel accéléré (performance)

Patchs 0150 à 0152 (repris de la branche d'essai `next-babl`, puis corrigés).

- **Conversion rapide cairo-ARGB32 → calque** : babl n'avait pas de conversion
  directe et passait par sa conversion de référence (~300 ms par image de glisser).
  Les pixels sont dépremultipliés sur place, en parallèle, par table, vers
  R'G'B'A u8 de l'espace du calque (`CHOPGIMP_NO_FAST_BABL=1`).
  **Correctif** : limité aux calques 8 bits ; les calques 16 et 32 bits gardent la
  conversion babl (sinon leurs bords semi-transparents passaient par 8 bits).
- **Rastérisation en parallèle** : les objets sans rendu en cache qu'un rendu va
  dessiner sont d'abord rastérisés par les fils de GEGL (aplats, dégradés
  linéaires / radiaux, contours uniformes sans flèches) (`CHOPGIMP_NO_PAR_RENDER=1`).

Mesures (`tools/dev/bench_vector.sh`, ms ; « avant » = même paquet avec les deux
interrupteurs coupés). Cas A : vectorisation 2000 × 2000, 3 595 objets ; cas B :
2 000 triangles.

| Mesure | A avant | A après | B avant | B après |
|---|---|---|---|---|
| Glisser, par image | 373,5 | **13,7** | 1,4 | 0,4 |
| Déplacement non interactif | 413,0 | 179,6 | 30,9 | 15,2 |
| Annuler | 383,1 | 136,0 | 346,1 | 23,4 |
| Recolorer tout | 799,3 | 265,6 | 414,4 | 59,8 |
| Rendu complet | 1 197,4 | 647,5 | 582,3 | 159,2 |
| Ouverture du XCF | 1 149,1 | 832,9 | 522,2 | 154,7 |

Tests : smoke 195 OK / 0 échec ; banc graphique : vectoriser, glisser un objet,
recolorer, annuler deux fois, sans plantage.


## 3.29.5 — Finitions vectorielles (lot 1 du plan final) — compilé et vérifié (3.99.0)

Patchs 0153 à 0158. Code écrit et relu, **ni compilé ni testé** : la
compilation, les tests (smoke, banc de performance, banc graphique) et la
livraison se feront en une fois au lot 6 (4.0.0). VERSION inchangée (3.29.4).

- **Objets** : « Aligner sur : l'objet clé » sans objet clé = l'objet du dessus
  devient l'objet clé (contour doré), comme Illustrator (`CHOPGIMP_NO_AUTO_KEY`).
- **Sélection directe (A)** : un sous-tracé dessiné pendant l'édition de
  plusieurs objets devient un nouvel objet (style du dernier objet édité) au
  lieu d'être perdu (`CHOPGIMP_NO_MULTI_NEW_PATH`) ; poignées d'angles
  dynamiques redessinées quand l'objet change et pendant qu'on tire le rayon ;
  barre d'options de A : les objets en premier, le champ « Rayon » ne passe
  plus dans « ⋯ ».
- **Transition** : un **groupe** sert d'objet clé (formes appariées dans
  l'ordre, chaque étape est un groupe ; `CHOPGIMP_NO_BLEND_GROUPS`) ;
  **orienter le long du tracé** fait tourner les étapes selon la tangente
  (`CHOPGIMP_NO_BLEND_ORIENT`, PDB `blend-steps:N:1`) ; **Remplacer le tracé de
  base** place les objets clés sur le tracé (début, fin, répartis ;
  `CHOPGIMP_NO_SPINE_KEYS`) ; avec plus de deux clés, chaque tronçon suit sa
  portion du tracé.
- **Dégradé libre** : **mode Lignes** (points reliés, la couleur suit la ligne ;
  spec `x,y,#rrggbbaa,l`) ; modifiable à l'**outil Dégradé** sur un calque
  vectoriel (clic : point, glisser, Maj+clic : colorer, Alt+clic : retirer ;
  option « Dégradé libre : Lignes » ; un objet sans dégradé libre en reçoit un ;
  code partagé avec l'outil Filet ; `CHOPGIMP_NO_GRADIENT_FREEFORM`).
- **Dégradé en travers d'un contour à profil** : il va du bord gauche au bord
  droit à l'épaisseur locale (profil lissé comme le contour ;
  `CHOPGIMP_NO_LOCAL_ACROSS`).
- **Peinture dynamique** : recalcul **incrémental** — zones et segments
  inchangés retrouvés par leur forme (sans échantillonnage), les autres
  comparés seulement aux anciennes zones dont la boîte les touche (au lieu de
  toutes) (`CHOPGIMP_LP_NO_INCREMENTAL`).
- **Lasso magnétique** : un saut de souris de plus de 100 px suit le bord par
  des positions intermédiaires tous les 40 px (`CHOPGIMP_NO_LASSO_STEPS`).
- **Mise en page** : Redéfinir les couleurs (bouton « Assigner les couleurs
  globales » sur sa ligne, fenêtre 520 × 640) ; espaces Essentiel et
  Illustration : groupe de panneaux du milieu (Aspect, Contour…) plus haut.
- **Déjà fermés avant ce lot** (vérifiés dans le code, tests existants) :
  Plume = une annulation par nouvel objet, contours non mis à l'échelle
  (option), sélection d'objets dans le XCF (3.28.2) ; glisser-déposer et
  réordonner les couleurs globales, glisser un symbole sur le canevas et
  occurrences décalées, double-clic de la Sélection de peinture dynamique,
  Ajouter au groupe depuis d'autres niveaux (3.28.2) ; vectorisation
  dynamique qui suit la mise à l'échelle de l'image (3.27.5, test « suit
  Mettre l'image à l'échelle ») ; boutons de Redéfinir en bas (3.27.x).
- **Tests ajoutés** (tools/smoke_test.py, bloc 3.29.5) : objet clé automatique,
  transition de groupes, tracé de base qui déplace les clés, orientation des
  étapes, dégradé libre en lignes, dégradé en travers à l'épaisseur locale,
  peinture dynamique incrémentale (couleur gardée, plus rapide).
- **À vérifier à la compilation (lot 6)** : compilation de l'ensemble ; outil
  Dégradé sur calque vectoriel (initialisation, préservation pendant le
  glisser, tracé des points) ; poignées d'angles en A au banc graphique ;
  nouveau sous-tracé en A multi-objets ; lasso magnétique rapide ;
  gain mesuré de la peinture dynamique et `bench_vector.sh` sans régression.
- **Limites acceptées** : aucune.

## 3.29.6 — Performance vectorielle complète (lot 2 du plan final) — compilé et vérifié (3.99.0)

Patch 0159. Code écrit et relu, **ni compilé ni testé** (compilation, tests,
bancs et livraison au lot 6). VERSION inchangée (3.29.4).

- **Calques 16 / 32 bits** : les pixels ARGB32 de cairo sont dépremultipliés
  en R'G'B'A flottant (c / a exact, en parallèle), que babl convertit par ses
  chemins rapides vers le format du calque, au lieu de sa conversion de
  référence (`CHOPGIMP_NO_FAST_FLOAT`).
- **Rastérisation parallèle étendue** : filets, dégradés libres, motifs
  (bitmap et vectoriels), flèches, dégradés le long / en travers des contours
  et contours à profil de largeur. Ce qui se fabriquait à la demande depuis un
  état partagé l'est avant, sur le fil principal : contours des profils (ce
  sont des chemins de l'image) et cellules des motifs vectoriels (cache
  protégé par un verrou, jamais vidé pendant le rendu)
  (`CHOPGIMP_NO_PAR_RENDER_EXT` : le jeu de 3.29.4).
- **Annulation partielle** : un instantané ne copie que les feuilles changées
  depuis le précédent et partage les autres (même révision — chaque
  changement du rendu en crée une —, mêmes attributs, même matrice monde) ;
  annuler / rétablir échange les feuilles inchangées des deux états au lieu de
  les copier ; mémoire d'annulation comptée une fois par feuille partagée
  (`CHOPGIMP_NO_PARTIAL_UNDO` : copie de tout l'arbre).
- **Ancien tracé réécrit paresseusement** après annuler / rétablir : une fois
  pour plusieurs pas, avant les événements suivants ; écrit tout de suite si
  un changement, l'enregistrement XCF ou un ancien tracé remplacé le lit
  (`CHOPGIMP_NO_LAZY_LEGACY`).
- **Tests ajoutés** (tools/smoke_test.py, bloc 3.29.6) : calques 16 bits et
  32 bits linéaires (rendu à 1 près du 8 bits), rendu parallèle stable
  (profils, flèches, dégradés libres), annuler / rétablir exacts sur deux
  pas, nouveau changement après annulation.
- **À vérifier à la compilation (lot 6)** : voir docs/dev/archive/A-VERIFIER-4.0.md,
  section « Lot 2 » ; mesures au banc (`bench_vector.sh`, cas A et B en
  16 bits, annuler, rendu complet) et test de charge du rendu parallèle.
- **Limites acceptées** : contours de profil préparés pour rien quand moins de
  8 objets sont à dessiner (rendu alors un par un).

## 3.32.0 (compilé et vérifié en 3.99.0) — Interface (lot 5 du plan final)

Patch 0164. Code écrit, relu et vérifié à la syntaxe (gcc -fsyntax-only dans le SDK
GNOME), **ni compilé ni testé dans ChopGimp** (compilation, tests et livraison au lot 6).
VERSION inchangée.

- **Lot D — boîte à outils et icônes** : Main, Rotation de la vue et Forme sont enregistrés
  sous `gimp-tool-hand` / `rotate-view` / `shape`, absents de tout thème (icône manquante
  dans les options d'outil, Fenêtres > Outils, préréglages) : alias PS-Line, copiés aussi dans
  hicolor avec les `chopgimp-tool-*` (autre thème d'icônes) ; icônes PS-Line de Niveaux,
  Courbes, Luminosité-contraste, Seuil (`icons/build_icons.py`).
- **Lot E — barre d'état** : zoom en premier, puis « Doc : 2,6 Mo / 7,9 Mo ▸ » ; un clic
  choisit l'information (taille du document, dimensions, profil, résolution, calques, outil
  actif), retenue dans chopgimprc (`app/display/chopgimp-statusbar-info.c`).
  `CHOPGIMP_CLASSIC_STATUSBAR=1`.
- **Lot F — onglets et styles** : onglets de documents façon Photoshop (petite vignette,
  « nom @ 66,7 % (Calque, RVB/8)* », chemin en info-bulle, croix sur chaque onglet, onglet
  actif souligné d'accent ; `CHOPGIMP_CLASSIC_TABS=1`) ; styles : focus à l'accent, menus et
  fenêtres surgissantes aérés, barres de défilement fines qui s'épaississent au survol, cases
  cochées à l'accent (`themes/src/ps-overrides.css`).
- **Restes** :
  - sous-menu Calque > Texte (plug-in chopgimp_text) retiré : tout est dans le menu Texte ;
  - onglet Accueil : déjà en français depuis la 3.27.5 (vérifié dans le code, plus aucun
    texte anglais) ;
  - la touche d'un outil (lettre seule : L, M, W…) active l'outil affiché par son groupe ;
    un outil du groupe qui a sa propre lettre la garde ; les menus ne changent pas
    (`CHOPGIMP_NO_GROUP_KEY=1`) ;
  - profil de largeur : priorité la plus haute de la barre d'options, il ne part plus dans « ⋯ ».
- **Menus façon Photoshop (suite de la 3.28.0)** : Fichier (Ouvrir, Importer, Ouvrir récent ;
  Fermer ; Enregistrer ; Exporter ▸ avec plans de travail, web, PDF multi-pages, timelapse ;
  Générer ▸ ; Automatisation ▸ ; Informations ; Quitter), Édition (pas à pas, Collage
  spécial, Effacer, Rechercher Ctrl+F, Remplir d'après le contenu, Actions, Barre d'outils,
  Modèles d'IA), Sélection (Plage de couleurs, Sujet, Sélectionner et masquer, Masques de
  luminosité, Modifier dans l'ordre de Photoshop, Mode Masque), Affichage (croquis, guides de
  perspective), Fenêtres (Compositions de calques, Références), Aide. **Une seule place par
  commande** : les panneaux et les outils dans Fenêtres, Ombre longue / Estampage dans Filtres,
  Vectoriser et Attacher à la perspective dans Vecteur ; doublons de plug-ins retirés
  (Recherche de commande, « Style de calque (fenêtre) », chemins `<Image>/…` placés par
  `tools/build_menus.py`). Garde-fous : aucun doublon, ancrages des plug-ins gardés.
- **Ajout : Satin et Incrustation de motif** (`app/operations/gimpoperationinnereffects.c`),
  sous-classes du Contour (remplissages, mode, opacité, niveaux de mipmap, compositing
  « dans le calque », alpha gardé) : Satin (angle, distance, taille, contour, inverser ;
  Produit noir 50 % par défaut), Incrustation de motif (motif, angle, échelle, lier au calque,
  décalage glissé sur l'image). Dans la fenêtre Style de calque (ordre de Photoshop) et
  Calque > Style de calque ; un nouvel effet se place sous le contour, le biseau et les
  effets internes. Export PSD : ChFX et patternFill, motif dans le bloc Patt du document ;
  import : repris depuis lfx2 (motif lu dans Patt) ou cgFX. `CHOPGIMP_NO_INNER_STYLES=1`.
- Tests : 8 nouveaux (rendu satin et motif, PSD exporté / relu par psdparse / réimporté,
  menus sans doublon et façon Photoshop, plug-ins sans chemin en double, icônes).
- **À vérifier à la compilation (lot 6)** : docs/dev/archive/A-VERIFIER-4.0.md, section « Lot 5 ».

## 3.31.0 (compilé et vérifié en 3.99.0) — partie 2 : exports PDF, EPS et PSD (lot 4b du plan final)

Patch 0163. Code écrit, relu et vérifié à la syntaxe (gcc -fsyntax-only dans le SDK
GNOME), **ni compilé ni testé dans ChopGimp** (compilation, tests et livraison au lot 6).
Les formats écrits ont été relus hors du paquet : descripteurs d'effets, tracés,
contours et EngineData par psd-tools, calques PDF par pypdf et Ghostscript. VERSION
inchangée.

- **Restes du lot 4a** :
  - Alt+glisser un plan de travail copie aussi les objets vectoriels qu'il contient
    (copies au-dessus des originaux, une étape d'annulation) ;
  - Sélection de perspective : un calque de pixels déplacé plusieurs fois est
    recalculé depuis son original (parasite `chopgimp-persp-source` : pixels
    d'origine compressés et matrice cumulée, invalidé si les pixels ont changé),
    aussi par la commande PDB (`CHOPGIMP_NO_PERSP_SOURCE`) ;
  - le canevas ne redessine que la zone des plans de travail et de la grille avant et
    après le changement (`CHOPGIMP_FULL_REDRAW=1` : toute la vue).
- **Export PDF vectoriel** (Fichier > Exporter, PDF) : les objets des calques
  vectoriels sont dessinés par cairo en vecteurs (tracés, groupes avec opacité et mode,
  découpes, fonds et contours de toute sorte : couleur, dégradés linéaires et radiaux,
  filets et dégradés libres en maillages PDF, motifs vectoriels en motifs PDF, motifs
  GIMP, alignement du contour, tirets, profils de largeur, pointes de flèche) ; textes
  en texte (polices incorporées) ; modes de fusion des calques en modes PDF, opacité,
  masques, groupes. Seuls les masques d'opacité (luminance) sont pixellisés (cairo n'a
  que des masques alpha). Les effets sont pixellisés calque par calque par les options
  d'export (ombres « derrière » en calques à part).
- **Plans de travail** : « Image entière », « Une page par plan de travail » (défaut)
  ou « Un fichier par plan de travail » (`nom-01-Plan.pdf`) ; Fichier > Exporter les
  plans de travail propose aussi PDF et EPS.
- **Calques PDF** (option, défaut oui) : chaque calque est un calque PDF (OCG), les
  groupes imbriqués, les calques masqués présents mais éteints, le panneau Calques
  ouvert à l'ouverture (Acrobat, Illustrator). cairo n'écrit pas d'OCG : l'export
  dessine chaque calque sur une page d'un PDF 1.4 intermédiaire, puis la procédure
  `chopgimp-pdf-ocg-layers` (plug-in chopgimp_pdf, module `ocg.py`, sans dépendance :
  pikepdf n'est pas nécessaire) en fait des XObjects marqués `/OC`, groupes de
  transparence pour l'opacité et le mode des groupes. En cas d'échec : PDF sans
  calques. `CHOPGIMP_NO_PDF_VECTOR=1` : l'export PDF de GIMP.
- **Export EPS vectoriel** (`file-chopgimp-eps-export`, prioritaire sur l'EPS de
  GIMP) : même dessin sur une surface PostScript, un fichier par plan de travail ;
  cairo pixellise ce que PostScript ne sait pas faire (transparence, modes).
- **Export PSD façon Photoshop** :
  - **styles de calque** : Ombre portée, Lueur externe, Ombre interne, Lueur interne,
    Contour, Biseau et estampage, Incrustation couleur et Incrustation de dégradé
    (le calque écrêté de chopgimp_fx devient l'effet) en effets Photoshop (lfx2) :
    modes, couleurs, opacités, angle, distance, taille et étendue / grossi, contours
    prédéfinis, bruit, effets désactivés gardés ;
  - un style sans équivalent (second effet du même type, mode inconnu, contour en
    dégradé…) est **pixellisé dans un calque séparé** (sous le calque, ou au-dessus
    et écrêté) ; les autres filtres (flou, couleurs…) sont fusionnés dans les pixels,
    l'original étant gardé masqué ; tout est noté dans un **rapport** (fenêtre en
    mode interactif, parasite `chopgimp-psd-export-report`) ;
  - **calques de forme** (vmsk, vscg SoCo ou GdFl, vstk) quand un fond et un contour
    dessinent tous les objets ; sinon pixels avec masque vectoriel (désactivé si un
    contour dépasse) ;
  - **textes modifiables** (TySh, EngineData : polices, tailles, couleurs par
    passage, paragraphes, approche, interligne) ; texte vertical ou au contour : en
    pixels, signalé, le texte gardé dans le calque ;
  - **retour sans perte dans ChopGimp** : blocs privés ignorés par Photoshop (cgFX
    filtres exacts, cgVX objets, cgTX texte, cgPX calques faits par l'export) ; l'import
    PSD (chopgimp_psd) les relit, retire les calques d'effets pixellisés et remet les
    originaux ; pour les PSD de Photoshop, les styles deviennent les filtres de la
    fenêtre Style de calque (contour en `chopgimp:stroke`, modes, étendue, contours).
- **Tests** : 11 tests ajoutés à `tools/smoke_test.py` (source de perspective, PDF
  par plan, calques PDF, vecteurs et texte, fichiers par plan, EPS, PSD exporté et
  relu, rapport) ; `tools/dev/check_psd_tools.py`, lancé par `tools/dev/smoke.sh`,
  relit le PSD avec **psd-tools** (environnement virtuel de `$CHOPGIMP_DEV`).
- Points à vérifier : `docs/dev/archive/A-VERIFIER-4.0.md`, section « Lot 4b ».

## 3.31.0 (compilé et vérifié en 3.99.0) — partie 1 : plans de travail et grille de perspective (lot 4a du plan final)

Patch 0162. Code écrit, relu et vérifié à la syntaxe (gcc -fsyntax-only dans le SDK
GNOME), **ni compilé ni testé** (compilation, tests et livraison au lot 6). VERSION
inchangée.

- **Plans de travail** (Illustrator) : liste ordonnée de rectangles nommés de l'image,
  parasite XCF `chopgimp-artboards` (texte : `x y largeur hauteur nom`, annulable).
  L'image n'est pas changée : le canevas sert de plan de montage ; les plans sont
  dessinés sur le canevas avec leur nom (`01 - Nom`, le plan actif en bleu) et suivent
  Taille du canevas, Recadrer, Échelle, Retourner, Rotation et Transformer comme les
  repères (`chopgimp_image_overlays_transform`).
- **Outil Plan de travail** (Maj+O, groupe C) : glisser = nouveau plan ; dans un plan =
  le déplacer avec son contenu (calques contenus, objets vectoriels contenus ; Alt :
  copie) ; poignées = redimensionner (Maj : proportions) ; double-clic = renommer ;
  Suppr ; flèches (Maj × 10). Options : formats (A3…A5 à la résolution de l'image,
  Lettre, HD, 4K, réseaux sociaux…), orientation, nom, X / Y / L / H, Nouveau,
  Dupliquer, Supprimer, Exporter ; « Déplacer l'illustration avec le plan »,
  « Agrandir le canevas pour contenir les plans ».
- **Panneau Plans de travail** (Fenêtres, espace Illustration) : liste, plan actif,
  renommer, ordonner, afficher dans la fenêtre, plan d'après la sélection, agrandir le
  canevas, exporter.
- **Fichier > Exporter les plans de travail…** : un fichier par plan (PNG, JPEG, WebP,
  TIFF ; dossier, préfixe, plage « 1-3, 5 »). API pour l'agent des exports :
  `chopgimp_artboards_get()` (core), PDB `chopgimp-artboards-command` (« list »),
  `plug-ins/common/chopgimp-artboards-parse.h` pour les greffons.
- Vecteur > Aligner sur le plan de travail : le plan des objets (avant : le canevas).
- **Grille de perspective** à 1, 2 ou 3 points de fuite : modèle de caméra (points de
  fuite + niveau du sol), trois plans (gauche, droit, horizontal) avec décalages,
  parasite XCF `chopgimp-perspective-grid`. Affichage > Grille de perspective
  (afficher Ctrl+Maj+Alt+I, magnétisme, verrouiller, 1 / 2 / 3 points, réinitialiser,
  attacher / libérer) ; Affichage > Afficher les plans de travail.
- **Outil Grille de perspective** : widgets façon Illustrator (points de fuite, horizon,
  niveau du sol, étendues gauche / droite, hauteur, taille de cellule, position des
  plans), cube de choix du plan en haut à gauche, touches 1 / 2 / 3 / 4 ; options
  (type, tailles, couleurs, opacité, magnétisme, verrous) gardées par les préréglages.
- **Outil Sélection de perspective** : un calque ou un objet vectoriel glissé se pose
  sur le plan actif (1 px = 1 unité au niveau du sol) ou se déplace sur son plan ; Alt :
  copie (calques) ; flèches ; Attacher au plan actif / Libérer de la perspective.
- **Formes (U) sur le plan actif** : dessinées dans les coordonnées du plan (magnétisme
  de la grille) puis projetées ; l'objet ou le calque créé est attaché au plan.
- Générateurs : `build_layout.py` (outils, panneau), `build_shortcuts.py` (Maj+O,
  Ctrl+Maj+Alt+I), `build_menus.py` (Fichier, Affichage, Vecteur > Perspective,
  Fenêtres), `icons/build_icons.py` (4 icônes) ; tests smoke 3.31.0.
- Points à vérifier : `docs/dev/archive/A-VERIFIER-4.0.md`, section « Lot 4a ».

## 3.30.0 (compilé et vérifié en 3.99.0) — Blocs vectoriels 4 et 5 (lot 3 du plan final)

Patchs 0160 et 0161. Code écrit et relu, **ni compilé ni testé** (compilation,
tests, bancs et livraison au lot 6). VERSION inchangée (3.29.4).

- **Pinceau goutte** (outil `gimp-vblob-tool`, groupe N de la boîte à outils) :
  chaque coup (pinceau rond de la taille choisie, lissé par « Fidélité »)
  devient une forme remplie de la **couleur du contour** des options (celle du
  fond s'il n'y a pas de contour), comme Illustrator, fusionnée avec les
  objets libres de même fond uni et sans contour qu'il touche (« Fusionner
  avec la sélection », « Garder la sélection ») ; sans calque vectoriel actif,
  un nouveau calque. Maj+B (Illustrator) est pris par le Crayon de GIMP : pas
  de raccourci, seule limite acceptée (`CHOPGIMP_NO_BLOB_MERGE` : jamais de
  fusion).
- **Formes de pinceau** (Vecteur > Formes de pinceau) :
  - Calligraphique : plume elliptique (angle, arrondi, diamètre), somme exacte
    faite comme le contour rond du tracé dans l'espace de la plume ; chaque
    réglage **Fixe, Aléatoire** (une valeur par sous-tracé, tirage fixe) **ou
    Pression** (pression enregistrée dans les points : enveloppe des plumes
    le long du tracé, plumes d'extrémité en bouts) ;
  - Art (illustration étirée) ; Motif avec **tuiles de côté, d'angle
    extérieur, d'angle intérieur, de début et de fin** (angles : virage de
    plus de 30°, tuile posée sur la bissectrice, côtés ajustés entre les
    angles) ; Dispersion (espacement, écart, rotation, taille, tirage fixe) ;
  - le tracé devient la clé d'un groupe dynamique (comme la Transition) : son
    contour, masqué, pilote la forme, refaite quand le tracé ou les options
    changent ; Options, Retirer, Décomposer l'aspect (`CHOPGIMP_NO_VBRUSHES`).
- **Panneau Formes** (Fenêtres, espace de travail Illustration) : appliquer
  (double-clic), modifier (les tracés de l'image qui l'utilisent suivent),
  définir une tuile de motif depuis la sélection, dupliquer, renommer,
  supprimer. Bibliothèque enregistrée dans `<dossier GIMP>/chopgimp-brushes`
  (comme les profils de largeur) et gardée dans le XCF (parasite
  `chopgimp-brushes`, repris dans la bibliothèque à l'ouverture de l'image).
  « Définir l'illustration » y ajoute une forme Art.
- **Répétitions** (Vecteur > Répétition) : radiale, en grille (retournement
  d'une rangée / colonne sur deux), en miroir ; la source reste modifiable
  (entrer dans le groupe), les instances suivent ; **poignées sur le canevas**
  avec l'outil Déplacement (V) : radiale — centre, rayon, nombre d'instances ;
  grille — espacements horizontal et vertical, colonnes et rangées ; miroir —
  axe déplaçable et orientable ; Options, Libérer, Décomposer
  (`CHOPGIMP_NO_REPEAT`).
- **Clic** sur une forme : son tracé ; sur une instance : la répétition
  entière (`CHOPGIMP_NO_PART_HIT`).
- **XCF et export SVG** : groupes ordinaires avec leur spec (attribut
  `blend` du XML, `chopgimp:dynamic` en SVG).
- **Tests** : 19 tests ajoutés à `tools/smoke_test.py` (commandes PDB
  `repeat-*`, `repeat-handle`, `brush-*`, `brush-lib-*`, `blob:`).
- **À vérifier à la compilation (lot 6)** : docs/dev/archive/A-VERIFIER-4.0.md,
  section « Lot 3 ».

## 3.99.0 — Lots 1 à 5 compilés, corrigés et vérifiés (lot 6, partie 6a)

Livraison intermédiaire avant la 4.0.0 (LTO + PGO et recette finale).

- **Compilation** de tout ce qui avait été codé sans compiler (patchs 0153 à
  0164) ; corrections en nouveaux patchs, sans réécrire les anciens :
  - 0165 : `par_outlines` déclaré avant usage ; includes gio / gdk-pixbuf de
    `chopgimp-vrepeat.c` et `chopgimp-vbrush.c` ;
  - 0166 : `project` / `unproject` de la grille écrits en « C » (virgule
    française) ; export des plans de travail sans recadrer les calques (un
    plan hors de tout calque faisait planter file-png) ; type de remplissage
    et style de dégradé du contour, contour du satin en énumérations GEGL
    (illisibles par libgimp : export PSD et configs des filtres en échec) ;
  - 0167 : grille de perspective relue avec la taille du parasite lue avant
    `g_strndup` (argument non séquencé : la grille revenait au hasard à ses
    valeurs par défaut) ;
  - 0168 : onglets de documents à 20 caractères au moins (ils n'affichaient
    que « … ») ;
  - 0169 : plan de travail sans calque visible exporté avec un calque vide.
- **Greffons** : import PSD, l'original repris garde son nom (plus de
  « Flou #1 ») ; sous-menus de Filtres en français (Couleur, Mise en page,
  Typographie, Production, Vectoriel).
- **Tests** : 272 / 272 (smoke) ; tests faux corrigés (variables
  d'environnement posées dans le greffon au lieu du cœur, octets signés des
  parasites, calques d'un seul objet jamais modifié, positions de pixels,
  noms des styles importés).
- **Mesures** (`tools/dev/bench_vector.sh`, ms, vectorisation lourde de
  3 595 objets ; 3.29.4 → 3.99.0) :

| Mesure | 3.29.4 | 3.99.0 | 16 bits (2 886 objets) |
|---|---|---|---|
| Glisser, par image | 13,7 | **9,1** | 27,7 |
| Recolorer | 266 | **171** | 161 |
| Rendu complet | 648 | **552** | 505 |
| Annuler | 136 | **66** | 95 |
| Annulation partielle (un objet) | — | 75 (rétablir 112) | 94 (120) |
| 40 annuler + 40 rétablir | — | 8 282, rendu identique | 10 099, rendu identique |

  2 000 objets simples : glisser 0,3 ms / image, rendu complet 109 ms,
  annuler 12 ms, rafale 1 309 ms (rendu identique).
- **Vérifications** (docs/dev/archive/A-VERIFIER-4.0.md, chaque point annoté) :
  annulation partielle (opérations variées, tout annuler / rétablir,
  alternances : XML et pixels identiques) ; 16 / 32 bits à 1 près du 8
  bits ; plans et grille suivent rotation, miroir, échelle, recadrage ;
  PDF vectoriel (courbes, textes en vecteurs, calques OCG) relu par
  Ghostscript ; PSD relu par psd-tools ; banc graphique sur la
  vectorisation lourde 8 / 16 bits, le PSD et le PDF : barre d'état
  « Doc », onglets, menus, touches L / U, Pinceau goutte.
- **Reste** : contrôle dans Photoshop / Acrobat / Illustrator ; 3
  avertissements `gimp_image_undo_group_end` dans le journal du smoke
  (origine non isolée, sans effet visible) et avertissements GTK de
  file-pdf-export en mode console ; mémoire des caches d'objets (≈ 616 Mo
  pour 3 595 objets sur 2 000 × 2 000) à alléger ; aperçu du Pinceau goutte
  au style du canevas (pas à la couleur) ; un calque d'un seul objet jamais
  modifié refuse le clic de sélection / le Pinceau goutte par la PDB.

## 4.0.0 — Version finale (lot 6, partie 6b)

Patchs 0170 à 0173 (nouveaux commits, aucun patch réécrit).

- **Restes de la 3.99.0 fermés** :
  - les 3 avertissements `gimp_image_undo_group_end` venaient de GIMP lui-même :
    `gimp_item_parasite_attach` sans annulation fermait le groupe de
    l'appelant (vectorisation dynamique qui suit un déplacement, forme posée
    sur un plan de perspective). Le groupe n'est fermé que s'il a été ouvert ;
  - export PDF sans interface : la couleur d'un calque uni était demandée au
    moniteur (`gimp_cairo_set_source_color` sans widget), d'où 21
    avertissements GTK. La couleur est maintenant prise telle quelle (sRVB) ;
  - **mémoire des caches** : un objet d'une seule couleur unie (tous les
    objets d'une vectorisation) garde sa seule couverture (A8) au lieu de
    RVBA, et il est peint dans sa couleur à travers elle : 4× moins de
    mémoire par cache, et plus rapide (moins d'octets à composer).
    Vectorisation lourde de 3 595 objets : mémoire du cœur 3 077 → 1 366 Mo
    (16 bits : 3 452 → 1 652 Mo). Les caches restent limités à la boîte de
    l'objet ; pas d'éviction LRU, inutile à ce niveau
    (`CHOPGIMP_NO_A8_CACHE`) ;
  - **aperçu du Pinceau goutte** à la couleur du résultat (couleur du
    contour, ou du fond sans contour, avec son opacité) ;
  - **calque d'un seul objet jamais modifié** : la sélection au clic
    (`select-at`, `select-add-at`) et le Pinceau goutte (`blob:`) passent
    par la PDB comme par les outils (test ajouté) ;
  - **thèmes** : les 7 variantes vues au banc graphique. Le texte posé sur
    la couleur d'accent (survol des menus, bouton par défaut, sélection,
    cases cochées) était blanc partout : illisible sur le jaune du
    Contraste élevé (1,4:1) et faible sur le cyan d'Affinity et de Krita
    (2,4:1). Il devient noir quand le blanc tombe sous 3:1, y compris pour
    un accent choisi dans Affichage > Apparence (`ps-on-accent`) ;
  - **CI** : actions en Node 24 (checkout v5, cache v5, upload-artifact v6,
    action-gh-release v3 ; setup-msys2 v2 y est déjà).
- **Recette au banc graphique** :
  - les 67 outils activés et utilisés sur le canevas, sans plantage. Les
    outils vectoriels émettaient 6 avertissements GTK à leur premier
    choix : les couleurs Fond / Contour de la barre des objets étaient
    déclarées en couleurs GEGL, et le bouton caché du sélecteur de couleur
    n'était pas créé. Elles sont maintenant déclarées en couleurs GIMP ;
  - les 11 menus de premier niveau ouverts, sans défaut ;
  - scénario complet : photo 1 280 × 981 vectorisée (« Photo haute
    fidélité », 1 413 objets), un groupe de couleur isolé puis recoloré,
    répétition radiale, forme de pinceau calligraphique, deux plans de
    travail, puis export PDF en calques (2 pages, 2 calques OCG), PSD
    (relu par psd-tools : calque vectorisé avec masque vectoriel) et SVG
    (1 380 tracés, groupes dynamiques gardés). Le XCF (17 Mo) se rouvre avec
    ses objets, sa répétition et ses plans ;
  - les boîtes d'export PDF, PSD et SVG et les options de métadonnées
    étaient en partie en anglais (chaînes absentes du fr.po de GIMP
    3.2.8) : traduites.
- **Compilation optimisée** (`make build LTO=all PGO=1`, 1 170 profils) :
  l'entraînement du profil (`tools/dev/pgo_train.py`) commence par du
  vectoriel (vectorisation, sélection, glisser, annuler / rétablir,
  recoloration, rendu complet, XCF). Il tournait ~50× plus lentement que le
  code normal (compteurs atomiques du profil) et la passe 1 était coupée au
  délai de 30 minutes : images de 1 000 px et 2 fils de calcul pendant
  l'entraînement, chaque passe dure maintenant ~5 minutes.
- **Mesures** (`tools/dev/bench_vector.sh`, ms ; vectorisation lourde de
  3 595 objets en 8 bits, 2 886 en 16 bits) :

| Mesure | 3.99.0 | 4.0.0 LTO=1 | 4.0.0 LTO=all + PGO |
|---|---|---|---|
| Glisser, par image | 9,4 | 8,6 | **8,6** |
| Recolorer | 149 | 120 | **104** |
| Rendu complet | 459 | 401 | **420** |
| Annuler | 67 | 51 | **53** |
| 40 annuler + 40 rétablir | 7 607 | 6 311 | **6 297** |
| Vectoriser | 887 | 755 | **742** |
| Mémoire du cœur (Mo) | 3 077 | 1 366 | **1 371** |
| 16 bits : rendu complet / mémoire | 467 / 3 452 | 431 / 1 652 | **435 / 1 639** |

  Le gain vient des caches A8 (moins d'octets à écrire et à composer) ;
  LTO + PGO sur GIMP ne change presque rien au vectoriel (±5 %, dans le
  bruit) : le temps se passe dans cairo, pixman, babl et GEGL. Le paquet
  publié par la CI reste en LTO=1 (babl et GEGL) ; le paquet LTO + PGO est
  `dist/ChopGimp-4.0.0.flatpak`.
- **Nettoyage** : fonction morte `d_free` (import PSD), accolades
  explicites dans le clic sur les répétitions et formes, bornes du Pinceau
  goutte initialisées ; notes de développement terminées rangées dans
  `docs/dev/archive/` ; `bench_vector.sh` quitte à la fin (il attendait la
  fin du délai de 30 minutes) et mesure la mémoire du cœur ; le journal du
  smoke repère chaque test (un avertissement se relie à son test).
- **Documentation** : README à jour pour la 4.0 (section « Interrupteurs
  `CHOPGIMP_*` » : la liste complète et l'effet de chacun) ; nouveau guide
  de l'utilisateur `docs/GUIDE.md`.
- **Tests** : 273 / 273 (smoke), plus aucun avertissement critique dans le
  journal (le dernier, `gimp_image_undo_thaw`, venait de l'agrandissement
  IA qui réactivait l'historique d'une image dupliquée).
- **Reste à valider par l'utilisateur** : ouvrir le PSD dans Photoshop
  (styles, calques de forme, textes), le PDF en calques dans Acrobat et
  Illustrator (calques OCG, vectoriel), le SVG dans Illustrator ; essayer
  le paquet LTO + PGO au quotidien.

## 4.0.1 — CI Windows : version portable

- La CI Windows de la v4.0.0 échouait à l'étape « Version portable » :
  `make_windows_portable.ps1` vérifiait que les données ChopGimp étaient
  installées en cherchant le thème « PS-Dark » dans le gimprc du dossier
  autonome, or le thème s'appelle « ChopGimp » depuis la 3.25 (PS-Dark
  n'est plus qu'un alias). Le test accepte les deux noms. Le code de
  ChopGimp est celui de la 4.0.0.

## 4.0.2 — Panneau Calques : la ligne du calque n'est plus cachée

- Dans un panneau Calques peu haut, les bandes « fx » et « Objets »
  (placées sous la liste à leur hauteur naturelle) prenaient toute la
  place : la liste se réduisait à son en-tête (œil, verrou, fx) et la ligne
  du calque vectoriel actif passait dessous. La liste garde désormais au
  moins son en-tête et une ligne (hauteur recalculée avec la taille des
  vignettes et le thème) ; le panneau ne descend plus en dessous.
  Reproduit et vérifié au banc graphique (SVG importé en calque vectoriel,
  panneau réduit). Patch 0174.

## 4.1.0 — Allègement du code — patchs 0175 à 0177

- **Interrupteurs retirés** avec l'ancien code qu'ils gardaient (fonctions livrées jusqu'à
  la 3.29.4) : `CHOPGIMP_NO_FAST_LOAD`, `NO_FAST_DRAG`, `NO_DRAG_SPRITE`, `NO_FAST_UNDO`,
  `NO_FAST_BABL`, `NO_PAR_RENDER`, `NO_FG_RECOLOR`, `NO_HOVER_TIP`, `NO_FUSED_STYLES`,
  `NO_BEHIND_MODES`, `NO_BEHIND_LAYERS`, `NO_XCF_FX_CACHE` (reste `[xcf] fx-cache=false`
  dans chopgimprc), `NO_DRAFT` (reste la préférence d'aperçu rapide), `LP_NO_THROTTLE`.
  Gardés : ceux des lots 1 à 5 (3.29.5 et suivantes), ceux qui rendent le code de GIMP
  (`CLASSIC_*`, `NO_VOBJECTS`, `NO_PDF_VECTOR`, `PSD_PLAIN`), `NO_THREADED_RENDER`
  (rendu en arrière-plan encore expérimental), diagnostic et système.
- **Code mort** : 8 fonctions exportées jamais appelées.
- **Doublons** : `app/path/chopgimp-vutil.c` (lecture / écriture des specs, signature,
  nombres, tracé d'un objet dans un groupe, coordonnées, boîte des ancres, couleurs sRGB),
  autrefois copiés dans vbrush, vrepeat, vmaterial, vcolors, vobject, vlivepaint, vrecolor
  et les outils Forme et Plume.
- **smoke_test.py** : 8 aides communes au lieu de ~30 copies par section (mêmes tests).
- **Patchs** : proposition de regroupement en 21 thèmes, `docs/dev/archive/PLAN-PATCHS-4.1.md`.
- Compilé (LTO + PGO) sur la base de la 4.0.2, aucun nouvel avertissement ; smoke : 273 OK,
  0 échec (les scènes du bloc 3.30.0 gardent leurs réglages : sans contour, épaisseur 4).
- **Banc vectoriel** (`bench_vector.sh`, ms, cas A) : meilleure mesure 4.1.0 glisser 8,7,
  recolorer 109,5, rendu complet 404,8, mémoire 1 345 – 1 377 Mo (4.0 : 8,6 / 104 / 420 /
  1 371). Machine bruitée (±20 % d'une passe à l'autre) : en passes alternées avec le paquet
  4.0.2, la 4.1.0 est égale ou plus rapide (glisser 10,4 contre 10,2 – 12,9 ; recolorer 125
  contre 140 – 155 ; rendu 515 contre 525 – 545). Pas de régression.

## 4.1.1 — Une seule sélection d'objets ; plantage des PSD CMJN — patchs 0178, 0179 (+ babl 0003)

- **Bug 1** (couleur choisie après avoir dessiné B : c'est A qui change) : les options
  Fond / Contour de la Plume (et des outils fondés sur l'outil Chemins) écrivaient dans la
  « vue héritée » du calque vectoriel, c'est-à-dire l'objet n° 1 (le plus bas). Elles vont
  désormais à la sélection.
- **Bug 2** (deux objets sélectionnés en A, un seul modifié) : le cadre de la Sélection
  directe sélectionnait des nœuds sans changer la sélection d'objets. Les objets
  propriétaires des nœuds sélectionnés deviennent la sélection (+ l'objet cliqué, + la
  sélection précédente avec Maj ; clic dans le vide : rien) ; Maj+clic ajoute un objet ;
  les nœuds restent sélectionnés après un changement de style.
- **Un seul point de vérité** : `chopgimp_vobjects_style_targets()` (feuilles visibles et
  déverrouillées de la sélection, groupes compris) pour la barre d'options, Aspect, les
  couleurs, les options des outils ; `chopgimp_vobjects_style_undo()` : une étape
  d'annulation par modification (rafale fusionnée). Un observateur unique
  (`chopgimp-tools.c`) : PP / AP suivent l'objet sélectionné sans le modifier et recolorent
  la sélection avec tout outil vectoriel (V, A, U, Plume, Courbure, Crayon, Pipette…) ;
  changer de calque désélectionne les objets de l'ancien ; un calque vectoriel ajouté par
  l'utilisateur a ses objets sélectionnés. Ctrl+A / Ctrl+Maj+A (et Ctrl+D) : tout / aucun
  objet avec un outil vectoriel. Barre d'options : « mixte » (épaisseur, opacité ; fond et
  contour estompés) quand les objets diffèrent.
- **Plantage PSD CMJN** (« Matslogo copier.psd », profil d'entrée `scnr` avec seulement
  A2B0) : lcms ouvre le profil mais ne crée pas la transformation RVB → CMJN ; babl appelait
  `cmsDoTransform()` avec NULL (sélecteur CMJN). Patch babl 0003 : repli sur la conversion
  naïve, transformation vérifiée avant usage. L'import ChopGimp échouait aussi sur un PSD
  aplati (section calques vide) : corrigé dans `psdparse.py`. Matslogo.psd (gris) s'ouvre.
- **Tests** : 10 nouveaux dans smoke_test.py (dont un PSD CMJN fabriqué avec un profil sans
  B2A, qui plantait avant le correctif) — smoke : 283 OK, 0 échec.
- **Banc graphique** : 3 formes dessinées à la suite puis recolorées une par une (Plume) et
  ensemble (A au cadre, V + Ctrl+A), annulation (une étape, sélection gardée), vectorisation
  puis sélection et recoloration ; PSD CMJN et gris ouverts, onglets du sélecteur sans
  plantage.
- **Reste / non fait** : pas d'outil « Lasso direct » dans ChopGimp ; pas de copier-coller
  d'objets (le collage crée un calque) ; « mixte » des panneaux Aspect / Contour non affiché
  (ils montrent le premier objet, mais modifient bien tous les objets) ; le calque issu de
  la Vectorisation ne sélectionne pas ses objets automatiquement.

## 4.2.0 — CMJN façon Photoshop ; finitions vectorielles — patchs 0180, 0181

- **Profils ECI** (licences vérifiées) : *ISO Coated v2 (ECI)* (FOGRA39, licence Heidelberg :
  redistribution gratuite avec le texte de licence) est fourni (module `chopgimp-icc` de
  `make_manifest.py`, licence dans `data/icc/`). *PSO Coated v3* et *PSO Uncoated v3* portent
  « may not be distributed … without written permission of ECI » : non fournis,
  **téléchargés en un clic** depuis eci.org (somme SHA-256 vérifiée ;
  Image > Gestion des couleurs > Télécharger les profils CMJN PSO v3, proposé une fois au
  premier passage en CMJN), puis PSO Coated v3 devient le profil CMJN préféré (au
  démarrage aussi, s'il est présent). Sans lui : ISO Coated v2.
- **Image > Mode > CMJN (impression)** (`app/core/chopgimp-cmyk.c`) : parasite
  `chopgimp-cmyk-mode`, profil de simulation = profil CMJN de travail (ou celui de l'image),
  épreuvage activé sur les vues (aussi après annulation et à la réouverture du XCF), exports
  TIFF / JPEG / PSD en CMJN par défaut (`libgimp/gimpprocedureconfig.c`), onglet
  « CMJN/8 » et `%t` du titre. RVB ou décocher : retour (une étape d'annulation).
- **Conversion de profil** : *Image > Gestion des couleurs > Convertir en profil CMJN…*
  (dialogue de GIMP, mode de rendu, compensation du point noir) : chaîne lcms
  RVB → CMJN source → CMJN cible → RVB sur les calques de pixels (texte et vectoriel gardent
  leurs couleurs, converties à l'export). **À l'import** : fenêtre façon Photoshop
  Garder / Convertir / Ignorer + « Toujours » (`chopgimprc [color] cmyk-import`) ; la fenêtre
  RVB de GIMP gagne « Ignorer » (et « toujours ignorer » : `[color] rgb-import`). **À
  l'export** : conversion vers le profil cible de l'export pour l'imprimeur.
- **Fichier > Exporter > Exporter pour l'imprimeur…** (`plug-ins/chopgimp_pdf/printer.py`) :
  PDF/X-4 vectoriel (export PDF du lot 4b repris : couleurs unies en CMJN du profil cible,
  noir pur en 100 % K au choix, images et dégradés en RVB balisé sRGB, transparence ; repli
  en image CMJN si la reprise échoue), PDF/X-1a:2001 (image CMJN par l'export TIFF CMJN de
  GIMP), TIFF CMJN ; intention de sortie avec profil intégré, fond perdu, traits de coupe en
  repérage, TrimBox / BleedBox, plans de travail (image, une page ou un fichier par plan).
- **Robustesse** : `chopgimp_cmyk_check_profile()` refuse tout profil qui n'est pas CMJN ou
  dont lcms ne sait pas construire les transformations (profil d'entrée sans B2A, fichier
  illisible) : message et repli sur le profil de travail, jamais de plantage.
- **Restes de la 4.1.1** : Aspect et Contour affichent « mixte » (épaisseur, opacité,
  limite, tirets, flèches ; couleur estompée ; boutons et listes vides) ; Ctrl+C / Ctrl+V
  d'objets vers un calque vectoriel crée des objets (en place) qui deviennent la sélection ;
  le calque vectorisé sélectionne ses objets ; outil **Lasso direct** (groupe de A, sans
  raccourci : Q est le masque de Photoshop) : contour à main levée sur les nœuds de tous les
  objets, leurs objets deviennent la sélection (Maj ajoute, Alt retire).
- **Tests** : 17 nouveaux dans smoke_test.py (profils, mode, robustesse avec un profil
  illisible et un profil sans B2A, conversion, couleurs CMJN, PSD CMJN à profil inutilisable,
  PDF/X-4, PDF/X-1a, fond perdu, TIFF CMJN relu, un fichier par plan, collage d'objets,
  vectorisation sélectionnée, menus et outil) — smoke : **300 OK, 0 échec**.
- **Banc graphique** : copie de « Matslogo copier.psd » (CMJN, profil scanner sans B2A) :
  message puis ouverture en CMJN avec ISO Coated v2, onglet « CMJN/32 » ; Convertir en profil
  CMJN ; Exporter pour l'imprimeur (PDF/X-4 écrit, TrimBox vérifiée). Vectoriel : 3 formes
  recolorées une par une avec V (rouge, vert, bleu : chacune seule) ; Ctrl+C / Ctrl+V : un
  objet de plus, sélectionné ; Lasso direct sur les nœuds du bas de deux formes : leurs objets
  sélectionnés, fond « mixte » (estompé) dans la barre et dans Aspect ; vectorisation d'une
  image en couleur (3 couleurs) : objets sélectionnés, fond de l'ellipse bien rouge (#f27d59),
  pas de défaut (le préréglage noir et blanc donnait 0 tracé car les deux couleurs sont au-dessus
  du seuil : normal).
- **Reste** : PDF/X non validé par un contrôleur officiel (Acrobat Preflight / veraPDF n'ont
  pas de profil PDF/X libre) — à faire vérifier par l'imprimeur ; le collage d'objets se fait
  en place (pas au centre de la vue) et ne lit pas le SVG d'une autre application ; la barre
  d'état du Lasso direct parle encore de « cadre ».

## 4.2.1 — Coller un SVG d'Inkscape / Illustrator ; rapport de plantage ; patchs regroupés en 23 thèmes

- **Coller un SVG** (Ctrl+V) copié depuis Inkscape ou Illustrator : presse-papiers
  `image/svg+xml`, ou texte qui contient un `<svg>`. Le SVG passe par l'import SVG existant
  (`vobjects.SvgImport`, nouvelle procédure `plug-in-chopgimp-svg-to-vobjects` de
  `chopgimp_pdf.py`) : un objet par forme, calques et groupes SVG gardés en groupes. Les
  objets vont dans le calque vectoriel actif, sinon dans un nouveau calque « SVG collé », et
  deviennent la sélection. Ctrl+V les centre sur la vue, Ctrl+Maj+V (Coller sur place) les
  garde à leur position SVG. Une seule annulation, « Coller le SVG ». Les copies de GIMP
  lui-même et le collage d'objets interne de la 4.2.0 ne changent pas. Le greffon tourne
  dans une copie du contexte : un greffon change les couleurs du contexte qu'il reçoit, et la
  nouvelle couleur de premier plan recolorait les objets sélectionnés (vu au banc).
- **Lasso direct** : la barre d'état a son propre texte (« entourer des nœuds à main levée ;
  au relâchement, leurs objets sont sélectionnés… »), plus de « cadre ».
- **Rapport de plantage simplifié** : la fenêtre de plantage de GIMP (« données de
  débogage ») enregistre aussitôt son rapport dans `<dossier GIMP>/crash-reports/
  chopgimp-crash-AAAAMMJJ-HHMMSS.txt` et l'indique ; boutons « Copier le rapport » et
  « Ouvrir le dossier ». Au démarrage suivant, un message discret dans la barre d'état
  signale le rapport ; il remplace la fenêtre « ChopGimp s'est arrêté » de la 3.19.1 (le
  rapport du traceur reste dans `CrashLog/`).
- **Patchs regroupés** (plan `docs/dev/archive/PLAN-PATCHS-4.1.md`, adapté) : 182 patchs
  (0001–0181 et le commit 4.2.1) → **23** (22 thèmes + l'icône Windows, ancien 0045, gardé
  octet pour octet). Un fichier = un thème (`docs/dev/patchs-4.2-fichiers.tsv`, 491
  fichiers). Branche `photogimp-v2` dans `build/gimp-src`, ancienne branche renommée
  `photogimp-legacy` ; arbre **identique** (`git diff` vide, même arbre
  `9b4536bb…`). `make patches` réexporte toute la série ; `tools/dev/regroup_patches.py`
  refait le regroupement ; organisation décrite dans `docs/dev/PATCHS.md` et le README.
- **Tests** : 5 nouveaux dans smoke_test.py (SVG de 3 formes sans calque vectoriel actif :
  nouveau calque, 3 objets sélectionnés ; centrage ; texte contenant le SVG collé sur place
  dans le calque actif ; texte sans SVG ; procédure présente) — smoke : **305 OK, 0 échec**.
- **Banc graphique** : presse-papiers `image/svg+xml` (posé par GNOME Shell) puis Ctrl+V :
  calque « SVG collé », Rectangle / Cercle / Tracé sélectionnés, centrés sur la vue ; texte
  contenant un SVG collé avec le Lasso direct actif : 3 objets de plus, sélectionnés, les
  anciens gardent leurs couleurs ; barre d'état du Lasso direct ; plantage provoqué
  (`CHOPGIMP_CRASH_TEST`) : fenêtre avec « Copier le rapport », « Ouvrir le dossier » et le
  chemin du rapport (89 lignes, pile comprise) ; au redémarrage, message dans la barre d'état.

## 4.2.2 — Menus et boîte à outils plus nets

- **Menus** : l'élément survolé gardait une autre marge (12/22 px au lieu de 8) et une autre hauteur (18 au lieu de 22 px) que les autres, d'où un léger saut. Même boîte au repos et au survol, sans transition : seul le surlignage change (`themes/src/ps-overrides.css`).
- **Groupes d'outils** (`gimptoolbutton.c`, thème T03) :
  - maintien avant ouverture : 120 ms au lieu de 250 ;
  - clic sur le triangle du coin (tiers en bas à droite du bouton) : la liste s'ouvre aussitôt ;
  - glisser de plus de 4 px en gardant le bouton enfoncé : la liste s'ouvre aussitôt ;
  - inchangé : clic sur un groupe déjà actif ou clic droit = ouverture immédiate.

## 4.2.3 — Enregistrer en quittant

- **Quitter / Fermer tout** (`quit-dialog.c`, thème T21) : nouveau bouton **Enregistrer**. Il enregistre les images une à une ; une image sans fichier XCF (nouvelle ou importée) ouvre « Enregistrer sous ». Quand il ne reste rien à enregistrer, ChopGimp quitte (ou ferme tout) de lui-même, comme avant. Annuler un « Enregistrer sous » arrête la chaîne ; un nouveau clic la reprend. La disquette par image reste.
- **Libellés façon Photoshop**, ici et à la fermeture d'une image (`gimpdisplayshell-close.c`, T21) : **Enregistrer**, **Ne pas enregistrer** (au lieu de « Abandonner les modifications »), **Annuler** ; **Entrée = Enregistrer** (avant : Annuler). Ctrl+D garde « Ne pas enregistrer ». Traduction dans `po/fr.po` (T22).

## 4.2.4 — Icône tête de loup ; écran de démarrage avec la version

- **Icône** : la tête de loup fournie par l'utilisateur (`branding/source/loup.png`, liseré blanc, fond transparent) remplace le monogramme « Cg » partout : icônes hicolor 16 à 512 px, SVG, logo « À propos », logo du thème d'icônes, `.ico` Windows (refait par `windows_branding.py` en CI). Icône symbolique : silhouette du loup.
- **Écran de démarrage** : fond noir-brun à grain, loup en grand à gauche, yeux rouges lumineux, titre, filet rouge, sous-titre, **« Version x.y.z »** et la base GIMP. Le bas reste libre pour le texte de progression.
- `tools/make_branding.py` est lancé par `make manifest` : l'écran suit le fichier `VERSION` à chaque livraison.

## 4.2.5 — « Sélecteur de couleur… » réparé

- **Barre d'options**, menu déroulant Fond / Contour / couleur de texte : le bouton « Sélecteur de couleur… » n'ouvrait rien. Le bouton couleur caché qu'il déclenche (`GimpColorPanel`) n'avait pas de contexte, et `gimp_color_dialog_new` refusait de créer la fenêtre (avertissement critique seulement). Il reçoit maintenant le contexte utilisateur (`gimpoptionsbar.c`, T04).
- **Grille de perspective** : même défaut sur les trois boutons de couleur des plans, corrigé avec le contexte des options d'outil (`chopgimp-pgridtools.c`, T18).


## 4.2.6 — Affichage des effets pendant le trait ; nettoyage et optimisations (audit)

- **Peinture et gomme sur un calque à effets** : des traits gris fins (bouts d'ancienne ombre aux bords droits) restaient affichés pendant le trait. Seuls les rectangles des touches de pinceau étaient redessinés, alors que les effets (décalage et flou de l'ombre, contour…) changent bien au-delà. `gimp_drawable_flush_paint` redessine maintenant aussi la zone invalidée par les effets (`gimp_drawable_pop_filters_invalidated`, comme les groupes depuis le T11) ; la zone est remise à zéro au début du trait (`gimpdrawable.c`, T11).

- **Thème** : coche des menus de nouveau visible (fond accent, coche contrastée : la règle des cases à cocher ne vise plus les `menuitem`) ; doublons fusionnés dans `ps-overrides.css` (menus, séparateurs, barres de défilement, fenêtres surgissantes : une définition, valeurs inchangées ; correctif 4.2.2 gardé).
- **Export PSD** : le rapport ne s'écrit plus sur la sortie d'erreur (`g_debug`, T19).
- **Avertissements C** : déclaration en milieu de bloc (`chopgimp-vobject.c`), tailles d'allocation non signées (`chopgimp-vbrush.c`).
- **Python** : imports et variables inutiles retirés (pyflakes), `color_name` en double remplacé par `vobjects._color_name` ; numpy importé à la première utilisation (`chopgimp_base`, `chopgimp_studio`), présence de numpy / onnxruntime testée par `importlib.util.find_spec` (`chopgimp_ia`).
- **Vestiges « PhotoGIMP Pro »** dans les textes et commentaires → ChopGimp (noms de procédures, dossier `tool-presets/PhotoGIMP` et identifiants inchangés).
- **Docs** : anciens plans rangés dans `docs/dev/archive/`, liens corrigés (`patchs-4.2-fichiers.tsv`, moteur de vectorisation `app/path/chopgimp-trace.cc`).
- **Masque d'opacité en luminance** : calcul en entiers sur les composantes prémultipliées (`chopgimp-vmaterial.c`, T15).
- **Variables d'environnement** relues une seule fois (`chopgimp_env_flag`, `chopgimp-vutil.c`) dans les chemins chauds (T11, T13, T15).
- **Factorisation** (`chopgimp-vutil.c`, T16) : `chopgimp_vlayer_selected_siblings` (tri par table de hachage, plus de O(n²)) et `chopgimp_vlayer_group_of_selection` remplacent les copies de `chopgimp-vmaterial.c`, `chopgimp-vrepeat.c`, `chopgimp-vbrush.c` ; les feuilles via `chopgimp_vobjects_leaves_of` ; Peinture dynamique : source d'un segment par tableau au lieu de `g_list_nth_data`.

## 4.2.7 — Plus de traits gris pendant le trait avec l'aperçu rapide ; icône loup et lune

- **Cause (reproduite au banc)** : à 100 % de zoom, l'aperçu rapide dessinait pendant le trait un *brouillon* rendu au niveau 1 (demi-résolution) puis agrandi ×2, affiné ensuite. Sur un calque à effets, ce brouillon couvre toute la zone des effets autour de la brosse (et tout le calque au début et à la fin du trait avec « Effets à la fin du trait ») : chaque bord net sur un pixel impair devient une bande de 2 px mélangeant ses deux côtés, et l'ombre est en plus décalée d'1 px (décalage arrondi au niveau). Ce sont les traits gris droits qui clignotaient. Mesure (capture vidéo du banc, image à ombre nette, 6 traits gomme/pinceau) : lignes transitoires dans 6 traits sur 6 avant, valeurs = moyenne 2×2 des rangées pleine résolution.
- **Correctif** : à 100 % (niveau d'affichage 0), un graphe avec effets ou flous (`chopgimp:layer-style-fused`, `stroke`, `satin`, `pattern-overlay`, `gegl:gblur-1d`, `median-blur`) n'est plus dessiné en brouillon mais directement au niveau 0. Le brouillon n'y faisait rien gagner : sans cache de plans au niveau 1, il coûtait presque autant que le niveau 0 (2,9 contre 3,4 ms / 100 kpx) et l'affinage doublait le travail. Brouillons inchangés en vue dézoomée et pour les graphes sans effets. `gimp_gegl_graph_is_draftable (graph, &exact)` (`gimp-gegl-graph-lock.c`), `gimp_projection_job_new` (`gimpprojection.c`), thème T11. Retour à l'ancien comportement : `CHOPGIMP_DRAFT_EFFECTS_100=1`.
- Vérifié : banc (0 ligne transitoire sur 6 traits, temps de rendu total −27 %), 305 tests.
- **Icône et écran de démarrage** : nouvelle image de l'utilisateur, le loup devant la pleine lune (`branding/source/loup.png`). `make_branding.py` cadre le dessin sans le halo presque transparent (alpha < 20) et place la lueur des yeux selon la nouvelle image.

## 4.2.8 — Logo de la fenêtre vide

- La fenêtre d'image vide (au démarrage, sans image) dessinait encore l'ancien badge « Cg » en dur dans le code. Elle affiche maintenant l'icône de l'application, le loup et la lune (`images/chopgimp-logo.png`, copie de `branding/png/chopgimp-512.png` installée par `install_data.sh`), chargée une fois ; clignotement au glisser-déposer conservé (`gimpdisplayshell-callbacks.c`, T01).
- Vérifié : plus aucune trace de l'ancien logo (« À propos », icônes de l'application et du thème, écran de démarrage, installateur Windows : tous tirés de `branding/`). Le thème d'icônes « Legacy » de GIMP garde son Wilber d'origine, volontairement.

## 4.2.9 — Sélection directe : sélectionner et déplacer les formes

- Bogue : une forme étant en édition, un clic sur une autre forme du même calque vectoriel ne la sélectionnait pas (il fallait d'abord cliquer dans le vide). En mode Conception, le widget chemin répond « touché indirect » même dans le vide (cadre de sélection) ; seuls les nœuds, poignées et segments réels (`GIMP_HIT_DIRECT`) de la forme en cours gardent maintenant la priorité (`gimppathtool.c`, T13).
- Glisser sur le fond ou le contour d'une forme la déplace (avec les autres formes sélectionnées si elle en fait partie) ; glisser sur un nœud déplace toujours le nœud. Maj : horizontal / vertical / 45°, Alt : déplace une copie, Ctrl : sans magnétisme, une étape d'annulation. Le déplacement réutilise celui du mode objets de V (`chopgimp_vsel_begin_move`, `chopgimp-vobjecttool.c`) : repères commentés, rendu rapide « vectoriel rapide » ; les nœuds suivent le pointeur. Curseur « déplacer » au survol d'une forme. Un clic sans glisser sur l'une de plusieurs formes sélectionnées la sélectionne seule.
- Flèches (outil A) : avec des nœuds sélectionnés, elles déplacent les nœuds (comme avant) ; sinon les formes sélectionnées, 1 px (Maj : 10 px), une étape d'annulation par appui, comme V.
- Aide de l'outil mise à jour (T12).

## 4.2.10 — Barbouillage et Filet

- Barbouillage : le Flux mélangeait la couleur de premier plan à chaque empreinte, si bien qu'au-delà de 1–2 % le trait devenait de la peinture. Le Flux est maintenant une quantité par largeur de pinceau, sur une courbe quadratique, convertie par empreinte selon l'espacement (`gimpsmudge.c`, T06) : 10–30 % = mélange avec une pointe de couleur, 50 % = moitié, 100 % = presque un pinceau. `CHOPGIMP_SMUDGE_LEGACY=1` rétablit l'ancien calcul.
- Barbouillage : option « Peinture au doigt » (Photoshop) : le trait commence chargé de la couleur de premier plan (`gimpsmudgeoptions.c`, `gimpsmudgetool.c`, barre d'options).
- Libellés : « Force » au lieu de « Débit » pour le taux du Barbouillage et de Flou/Netteté dans la barre d'options (T04) ; « Force » / « Flux » dans le panneau d'options (fr.po, T22). L'Aérographe garde « Débit ».
- Filet : avec le Filet actif, changer la couleur de premier plan remplaçait le filet de l'objet par une couleur unie (synchronisation sélection → couleurs, `chopgimp-tools.c`, T05). Elle colore maintenant uniquement les points sélectionnés (`chopgimp_vmaterial_foreground_changed`) ; sans point sélectionné, l'objet ne change pas.
- Filet : clic sur un point = sélection (sa couleur passe en premier plan) et glisser ; Maj+clic = sélection multiple (ne colore plus) ; rectangle tracé hors de l'objet = sélection des points ; Ctrl+clic = pipette dans l'image ; un point ajouté est sélectionné ; Échap désélectionne. Clic sur un autre objet : il devient l'objet modifié (avant, il fallait Échap). Pas d'étape d'annulation pour un clic sans déplacement ; objets verrouillés respectés (`chopgimp-materialtools.c`, T15).
- Outil Dégradé sur un dégradé libre : mêmes règles de sélection et de couleur que le Filet ; textes d'aide à jour (T15).
- Non fait : l'outil Pipette (I) remplace toujours le filet d'un objet sélectionné par une couleur unie (comme Illustrator) — utiliser Ctrl+clic dans le Filet ; pas de rectangle de sélection dans l'outil Dégradé.

## 4.5.4 — Aplatir des affiches PDF

Reprise en greffon de l'outil `aplatir-affiches.sh` (Documents/06-Tech/aplatir-affiches, inchangé), fenêtre validée (`options-fenetre.py`) reprise à l'identique.

- **Greffon `plug-ins/chopgimp_aplatir/`** : procédure `chopgimp-pdf-flatten` sans image (INTERACTIVE : fenêtre ; NONINTERACTIVE : paramètres `folder`, `recursive`, `mode` traces|image, `dpi`, `quality` impression|ecran, `scale` %, `margin` mm, `output-name`, `suffix`, `open-results` ; retours `output-folder`, `n-ok`, `n-failed`). Installé par la boucle de `tools/install_data.sh` (rien à changer dans `make_manifest.py`).
- **Ghostscript par ctypes** (libgs.so.10 du paquet, pas de binaire `gs`) : une instance par fichier (`gsapi_new_instance`, `set_stdio`, `set_arg_encoding` UTF-8, `init_with_args`, `exit`, `delete_instance`), mêmes arguments que le script (`-dPrinted=false` : calques masqués supprimés ; `-dUseCropBox`, `-dFIXEDMEDIA`, `BeginPage` translate/scale). **Ajout : `-dPreserveMarkedContent=false`** — sans lui, Ghostscript 10 (10.06 du système comme 10.08 du paquet) recopie le contenu d'un calque masqué dans un calque OCG éteint au lieu de le supprimer (le script a ce défaut). Messages de Ghostscript → `rapport.txt.err`. `%` d'un nom de fichier doublé dans `-sOutputFile` (le script l'aurait pris pour un numéro de page).
- **Poppler GI** (typelib présente) à la place de `pdfinfo` / `pdffonts` : CropBox de la 1re page, polices non incluses (`FontInfo.scan`).
- Sortie jamais écrasée (`aplaties`, `-2`, `-3`…), marqueur `.aplatir-affiches`, dossiers marqués ignorés ; `rapport.txt` au même format que le script, affiché à la fin ; progression `Gimp.progress` ; « Ouvrir les résultats dans ChopGimp » (20 au plus, signalé au-delà) ; options mémorisées.
- libgs ou Poppler introuvable (Windows) : « Aplatir des affiches PDF : indisponible — … ».
- Menu : Fichier, sous Automatisation (`tools/build_menus.py`).
- Test (`tools/smoke_test.py`, bloc 4.5.x) : PDF A4 généré avec un calque OCG masqué, non interactif, échelle 50 %, marge 10 mm → 125 × 168,5 mm ; calque masqué absent au rendu, visible gardé, plus de `/OCProperties` ; rapport ; second passage → `aplaties-2`, ancienne sortie ignorée, original intact ; entrée de menu.

## 4.6.3 — Fusionner les calques sélectionnés, Ctrl+G, supprimer les calques masqués

- **Calque > Fusionner les calques sélectionnés** (`layers-merge-selected`, aussi au clic droit du panneau Calques et du canevas) : les calques ou groupes sélectionnés (au moins deux visibles) deviennent un seul calque, à la place du plus haut et sous son nom ; modes, opacités, masques et effets rendus comme ensemble (le résultat est composé isolément, comme « Fusionner vers le bas » et Photoshop). Les calques masqués de la sélection sont ignorés et gardés tels quels. Une seule annulation. Réutilise GIMP : un groupe temporaire (mode Normal) à la place du plus haut, puis `gimp_image_merge_group_layer()` (`core/gimpimage-merge.c`, `gimp_image_merge_selected_layers`).
- **Ctrl+E** : avec au moins deux calques sélectionnés, fusionne les sélectionnés ; sinon Fusionner vers le bas (`layers_merge_down_cmd_callback`, aussi le bouton du panneau ; l'action reste active à plusieurs calques) — `CHOPGIMP_NO_MERGE_SELECTED`.
- **Ctrl+G** (`layers-new-group`) : objets vectoriels d'abord (inchangé) ; rien de sélectionné → groupe vide comme avant ; sinon un seul groupe à la place du plus haut sélectionné, tous les sélectionnés dedans dans leur ordre, comme Photoshop (`gimp_image_group_selected_layers`) — `CHOPGIMP_NO_GROUP_SELECTED` (un groupe au-dessus de chacun, comme GIMP).
- **Calque > Supprimer ▸ Calques masqués** (comme Photoshop ; `layers-delete-hidden`, aussi au clic droit du panneau) : tous les calques masqués de l'image, dans les groupes compris, en une annulation, sauf ce que l'animation montre et cache : cellules et calques animés (et leur contenu), états d'un commutateur, calques en mouvement, effets animés, objets vectoriels animés, os d'un pantin (parent d'un calque en mouvement), et tout groupe qui en contient (`chopgimp_anim_layer_is_driven`).
- **Animation (choix)** :
  - Une cellule sélectionnée compte pour son calque animé entier (fusion et Ctrl+G : le calque animé est rangé entier dans le groupe, sa structure n'est jamais coupée).
  - Fusion avec au moins un calque animé : **image par image**. Le résultat est un calque animé dont chaque cellule est le composite des calques fusionnés à cette image ; une cellule à chaque début de clé des calques animés (et des commutateurs), plus l'image 0 s'il y a un calque fixe ; le mouvement interpolé est figé à ces images (`chopgimp_anim_merge_frames`, cellules rognées si le rognage automatique est actif).
  - **Refusé avec message** (rien n'est modifié) : un calque en mouvement / commutateur / effet animé / objet vectoriel animé sans aucun calque image par image dans la fusion (la fusion figerait son animation en une image, `CHOPGIMP_NO_MERGE_ANIM_CHECK` pour l'autoriser) ; une pièce de pantin dont le parent n'est pas fusionné avec elle (ou l'inverse) ; un état de commutateur sélectionné seul (fusion et Ctrl+G) ; calque verrouillé ; sélection flottante.
- Menu Calque limité à 30 entrées (test 4.3.0) : « Supprimer » devient un sous-menu (Calques / Calques masqués, comme Photoshop) et « Recadrer le calque » regroupe « … à la sélection » et « … au contenu ».
- Traductions : `po/fr.po` (T22). Menus : `tools/build_menus.py`. Fichiers : `core/gimpimage-merge.c/.h` (ajoutés au thème T23 du TSV), `core/chopgimp-animation.c/.h` (T23), `actions/layers-commands.c/.h` (T10), `actions/layers-actions.c` (T15), `pdb/chopgimp-cmds.c` (T12 : commandes `merge-selected`, `group-selected`, `delete-hidden`).
- **« À propos » et `--version`** (bug signalé : la fenêtre affichait 3.2.8) : « ChopGimp 4.6.3 » en version, « basé sur GIMP 3.2.8 » en dessous ; `--version` : « ChopGimp 4.6.3 — basé sur GIMP 3.2.8 » (aussi la ligne de version du tableau de bord et de la fenêtre d'erreur, non traduite : « based on GIMP »). Version lue dans `share/chopgimp/VERSION` (installé depuis `VERSION`), fonction `chopgimp_version()` de `app/chopgimp-crash.c` (T01, comme `about-dialog.c` et `gimp-version.c` ajoutés au TSV).
- Tests : bloc « 4.6.3 » de `tools/smoke_test.py` (5 tests : fusion de 2 calques + 1 masqué gardé + refus d'un mouvement seul ; Ctrl+G ; supprimer les masqués ; fusion de 2 calques animés image par image ; À propos / --version).

## 4.6.2 — Animation à l'usage (audit 4.6.1, lots 1 à 3)

Source : [`docs/dev/AUDIT-4.6.1-ANIMATION.md`](dev/AUDIT-4.6.1-ANIMATION.md) (sections 4 et 6). Messages non bloquants : barre d'info au-dessus de l'image (`display/chopgimp-anim-infobar.c`). Touches : V = Déplacement, M = Rectangle de sélection.

**Lot 1 — éléments animés** (audit 1, 2, 14, 15) : « Animer la sélection » (barre, clic droit, menu Sélection : élément rogné, accroché, pivot au centre, un seul Ctrl+Z), « Détacher cet objet ? » à l'outil Déplacement, « + Partie », noms automatiques, copie « Garder l'animation ? », pivot et cadre qui suivent le calque.

**Lot 2 — ergonomie** (audit 3 à 11, section 6) : clavier fiable (M, Maj+M repère, ← →), pelure d'oignon d'emblée, pantin (tronc, _g, _d, Cycle depuis une partie, message sans fenêtre), préréglages en un clic, boutons nommés et « + Animer un calque… », menu Animation en tête, clic droit allégé, propriétés utiles d'abord, poignée de durée au survol, barre allégée (rares dans Affichage ▾), résolution de lecture automatique.

**Lot 3 — export, légèreté, nouveautés** (un interrupteur par point) :
- Export (audit 12) : « GIF » et « Web (WebP) » dans « Pour quoi faire ? », « Réduire à 50 % » proposé pour un GIF de plus de 1000 px, poids mesuré sur 3 images réelles (sinon ordre de grandeur), Flou de mouvement / Sous-images / Obturation sous « Avancé » replié — `CHOPGIMP_NO_EXPORT_GIF_HALF`, `_MEASURE`, `_ADVANCED`.
- A4 léger (audit 13) : toute nouvelle image (cellule) est rognée à son dessin dès sa création (`chopgimp_anim_crop_keys`), une nouvelle partie fait un pixel au centre (pivot gardé) ; les deux grandissent au pinceau — `CHOPGIMP_NO_ANIM_NEW_CROPPED`.
- Formats de départ : Vidéo 1080p, 720p, Story 9:16, Carré 1:1 GIF (800 px), Réseaux 4:5, en 12 ou 24 i/s, dans Nouvelle image (« Animation : ») et sous « Format d'animation ▾ » de la ligne de temps sans image (image propre, premier calque image par image) — `CHOPGIMP_NO_ANIM_START_FORMATS`.
- Image de plus de 4 Mpx : au premier calque animé, la barre propose « Réduire à 1920 px pour l'animation ? » sur une copie (mouvement, pivots et os mis à l'échelle), « Retenir ce choix » — `CHOPGIMP_NO_ANIM_BIG_IMAGE`.
- Premiers pas : 3 bulles (dessiner, Alt+N, Espace), fermables, une seule fois (`first-steps-done` dans chopgimprc) — `CHOPGIMP_NO_ANIM_FIRST_STEPS`.
- Image suivante automatique (Affichage ▾, clic droit d'une cellule) : après chaque trait sur un calque image par image, une image vide suit et devient active, pelure d'oignon allumée — `CHOPGIMP_NO_ANIM_AUTO_NEXT`.
- Aperçu au survol de la règle : vignette 160 px composée des aperçus de calques (mouvement compris, os et déformations non), en cache jusqu'à la modification suivante — `CHOPGIMP_NO_ANIM_RULER_THUMBS`.
- Lecture courte « ±6 » : les 6 images avant et après, en boucle ; l'arrêt ramène à l'image courante — `CHOPGIMP_NO_ANIM_SHORT_LOOP`.
- « Partager » : MP4 avec les réglages du dernier export (parasite `chopgimp-anim-last-export`, sinon par défaut), rendu sur une copie en arrière-plan (procédure `chopgimp-anim-share`), puis ouverture du dossier ; jamais d'écrasement (« nom (2).mp4 ») — `CHOPGIMP_NO_ANIM_SHARE`.
- **Non fait : annulation par image.** L'historique de GIMP est une pile linéaire : défaire une action qui n'est pas au sommet supposerait de rejouer ou réordonner les actions suivantes (autres images, réglages, calques partagés), ce que les étapes d'annulation ne permettent pas sans risque de corrompre l'image. Une version « propre » demanderait un historique par calque, hors de portée de ce lot.
- Fichiers : `app/widgets/chopgimp-timeline-extras.c/.h` (nouveaux, T23), `chopgimp-timeline.c`, `core/chopgimp-animation*.c`, `dialogs/image-new-dialog.c` (T23), `paint/gimppaintcore.c`, `tools/gimppainttool-paint.c`, greffon `chopgimp_animation.py`. Tests : bloc « 4.6.2 — lot 3 » de `tools/smoke_test.py` (10 OK) ; gestes réels au banc graphique (A4 300 ppp : barre, bulles, image suivante, vignettes, ±6, copie réduite, Partager, export GIF 50 %, formats).
- ~~Points d'attention : pot de peinture / Remplir limités à une cellule rognée ; Ctrl+Z en « image suivante automatique » défait d'abord l'image créée.~~ Corrigés ci-dessous.

**Correctifs avant livraison et tour en gestes réels** (binaire de dev, banc graphique, GUIDE « 5 bis ») :
- Cellule ou partie rognée : le pot de peinture accepte un clic hors du calque (il était refusé), « détection du trait » avec « calque au-dessus » prend le calque animé au-dessus à l'image courante (et non la cellule d'une autre image) ; pot, dégradé et Édition > Remplir agrandissent d'abord le calque (toile ou sélection, transparent) dans la même étape ; un dégradé abandonné (Échap) ne laisse rien. Test pixel : identique au même remplissage sur calque pleine page. `CHOPGIMP_NO_ANIM_FILL_GROW`, `CHOPGIMP_NO_ANIM_LINEART_FRAME`.
- Image suivante automatique : trait + image créée = une étape (`chopgimp_image_undo_merge_since`, `core/gimpimage-undo.c`, `CHOPGIMP_NO_UNDO_MERGE`) ; Ctrl+Z ramène à l'image dessinée, Ctrl+Y à la nouvelle.
- Copie réduite : affiche bien l'image courante de l'original (vu : image 6) ; la barre « Réduire à 1920 px ? » ne venait pas pour un calque animé par mouvement (« Animer « Rond » ») : corrigé (`chopgimp_anim_has_animation`).
- Tour : S1 balle (Alt+N, ← sur le dessin, pelure, Espace) OK ; S2 ballon seul (« Animer la sélection », V, image 12) OK, cadre de l'outil Déplacement resté à l'ancienne place au changement d'image : corrigé (`gimpmovetool.c`, « frame-changed ») ; S3 titre en fondu OK, bouton « Animer « Ti » » figé pendant la frappe : corrigé (renommages suivis, `chopgimp-timeline.c`) ; S4 pantin + Cycle de marche OK ; S5 MP4 (H.264 24 images), GIF (24 images, boucle ; 81 Ko pour 42 Ko estimés), Partager (« pantin (2).mp4 », dossier ouvert) OK ; coloriage au pot sous des traits au pinceau, images 1 et 2 : OK après correctif — Calque > Monter / Descendre n'agissait que sur la cellule : avec une cellule sélectionnée, c'est le calque animé qui bouge (`layers-commands.c`, `layers-actions.c`, `CHOPGIMP_NO_ANIM_STACK_GROUP`) ; enregistrer, fermer, rouvrir : identique.
- Anciens fichiers : les XCF 4.4 ne se rendaient plus à l'identique (accrochage des mouvements aux pixels entiers de la 4.6.0 : décalage d'un pixel). Les fichiers sans la marque « chopgimp-anim-snap » (écrite par la 4.6.2 à l'enregistrement d'une image animée) gardent leurs mouvements au sous-pixel, sauf les calques à clés par propriété (4.6) : XCF 4.4 de nouveau identiques à l'octet (scene44, pantin44 : 22 images). Conséquence : un XCF 4.6.0 / 4.6.1 dont un calque n'a que des clés au format 4.4 bouge au sous-pixel (écart ≤ 1 px avec la 4.6.0 ; vu sur `lot5.xcf`, `bench/pantin.xcf`). `CHOPGIMP_NO_ANIM_SNAP_COMPAT`.
- Tests : bloc « 4.6.2 — correctifs » de `tools/smoke_test.py` (4 OK ; lot 3 : 10 OK).
- Banc : le binaire de dev lit les données du paquet installé (4.5.4 : ancien espace Animation, ancien greffon) ; pour le tour, `GIMP3_SYSCONFDIR` / `GIMP3_PLUGINDIR` vers `flatpak/build-dir` + greffons du dépôt.

## 4.6.0 — Animation complète, fluidité des effets, mémoire

Plan et cases : [`docs/PLAN-4.6-ANIMATION.md`](PLAN-4.6-ANIMATION.md) (lots 1 à 13, restes R1 à R13). Paquet LTO + PGO installé, 493 tests batch passés.

### Fait
- **Ligne de temps façon montage** (lot 1) : zone d'ancrage en bas sur toute la largeur, règle, zoom, plage, repères, une ligne par calque (œil, verrou, solo, couleur de type), propriétés dépliables, barre de propriétés, transport complet, démarrage guidé ; menu Animation réduit à l'import / export / caméra / pelure d'oignon ; BD toujours masquée.
- **Clés par propriété** (lot 2) : ⏱ par propriété et par réglage d'effet, ◆ adouci / ▲ linéaire / ■ maintenu, éditeur de courbes, ● Enreg. (cadre rouge), calques parents par laisse, reprise des clés 4.4.
- **Image par image** (lot 3), **vectoriel animé** objet par objet, morphing, tracé progressif, net sous les os (lot 4), **pantin avancé** (lot 5 : IK, points fixes, limites, contraintes, ressorts, maillage, os intelligents, influence peinte, contrôleurs, poses, pantins tout faits, 2,5D, reprise).
- **Automatismes et effets** (lots 6–7) : cycles (marche de face / de profil), physique, synchronisation labiale (Rhubarb 1.13.0), tremblement, 17 préréglages, texte animé, occurrences.
- **Son et export** (lot 8) : forme d'onde, écoute au glisser, flou de mouvement, MP4 / WebM transparent / GIF / WebP / APNG / sprites / réseaux, import dans l'image ouverte ; Windows : ffmpeg et greffons GStreamer H.264 / AAC embarqués.
- **Animations longues** (lot 10) : aperçu ½ / ¼, cache disque, export en arrière-plan, montage de scènes, images rognées à leur dessin.
- **Fluidité et mémoire** (lots 11–13, détail plus bas) ; Outil Zoom : clic rapide = clic (lot 9).
- Docs : GUIDE (chapitre Animation réécrit par tâches), README, CREDITS (FFmpeg, x264, Rhubarb / PocketSphinx).

### Contrôle final (paquet installé)
- **Banc graphique** (captures relues) : espace de travail Animation, zone du bas, ligne de temps (E1–E8), menu réduit, couleurs de type (ligne de temps et Calques), sous-lignes ⏱, démarrage guidé ; R2 vus : ⏱ d'un réglage d'effet jamais animé (pose la 1re clé), flèches du Déplacement en enregistrement (clé de position), clé de mode ■ posée depuis Calques en enregistrement, Ctrl+C / Ctrl+V de clés (pointeur sur la ligne de temps) ; R5b : os appliqués dès l'ouverture ; R4 : calque vectoriel plié par les os, net ; marche de face (plus de ciseaux).
- **Correctifs de cette passe** : réglages d'effet affichés sous leur nom traduit (« Taille X » au lieu de « std-dev-x » ; `chopgimp_fx_get_nick`, `chopgimp-animation-rig.c`, `chopgimp-timeline.c`, `CHOPGIMP_NO_FX_NICK`) ; dialogue « Importer une animation » plus haut que l'écran (900 px) : la case « Ajouter à l'image ouverte » était invisible → case sur la ligne de la cadence et hauteur bornée à l'écran (`chopgimp_animation.py`, `_fit_to_screen`).
- **Anciens fichiers 4.4** : scène construite et rendue par le binaire 4.4.0 (`dist/ChopGimp-4.4.0.flatpak`, lancé par `--app-path`) : image par image, mouvement avec pivot, parent, os, courbe Bézier, flou animé, plus `pantin.xcf` d'époque : 22 images rouvertes par la 4.6.0 **identiques à l'octet près**.
- **Mesures** (`heavy.xcf`, paquet LTO avec le patch GEGL 0008, `bench-all.sh`, CPU total s / délai p95 ms) : déplacement **1,35–1,41 / 2–3** (lot 13 : 2,22 / 3 sans le patch, 2,40 / 5 avec, sans LTO) ; trait 1,9–2,2 / 2 (2,43–2,71) ; curseur du Flou **26,9 / 14** (31,1 / 19 ; 28,1 / 15 sans LTO) sur la seule passe valide : le geste du banc rate la poignée 2 fois sur 3 (fenêtre du filtre lente à paraître ; à fiabiliser) ; zoom, défilement, masquer : inchangés (0,1–0,45 s).

### Non fait (voir restes R1–R13 du plan)
- R2 : aperçu de la grille de transformation sur calque animé, colonnes de panneaux défilables (zone du bas très haute → panneaux du haut coupés, constaté au banc en 1600 × 900).
- R3 : pot de peinture / dégradé sur image rognée, export en arrière-plan et montage non vus au banc, lecture ½ / ¼ avec projection en tâche de fond.
- R4 : copier / coller et courbe des clés d'objet, outil des indices de forme, clé automatique Aspect / opacité, redessin partiel.
- R5 / R5b : points fixes aux autres outils, IK de la partie tirée, maillage + os, maillage vectoriel, ligne des clés de maillage, etc.
- R6 : quadrupède / oiseau dans les cycles, physique avec parents ou murs, Rhubarb anglais seulement, pas d'aarch64.
- R8 : pistes son multiples. R11–R13 : cache par niveau, flou IIR vectorisé, rendu en arrière-plan par défaut, éviction par priorités, annulation sur disque, ouverture paresseuse, enregistrement en arrière-plan.
- Bascule multi-fenêtres non testée ; Windows : pas de script clangcheck dans le dépôt (vérification Windows = CI `windows.yml`) ; correctif du dialogue d'import non vu au banc (le greffon installé est l'ancien : à revoir après la compilation complète).

## 4.6.0 — Lot 13 : effets de calque (fusion, déplacement, curseur d'effet)

Détail et cases : `docs/PLAN-4.6-ANIMATION.md` (lot 13, reste R13). Diagnostic par échantillonnage gdb des gestes (le Lot 11 attribuait la lenteur au recalcul de l'effet : faux pour le déplacement).

| `heavy.xcf`, binaire de dev, `bench-all.sh` (médiane de 3) : CPU total s / délai p95 ms | Avant | Après | Après + patch GEGL 0008 | `CHOPGIMP_NO_DRAFT_AREA_OPS=1` |
|---|---|---|---|---|
| Déplacer le calque | 5,08 / 30 | **2,22 / 3** | 2,40 / 5 | 4,76 / 16 |
| Curseur du Flou gaussien | 43,8 / 60 | **31,1 / 19** | **28,1 / 15** | 45,7 / 65 |
| Trait (gomme) | 3,22 / 4 | 2,43 / 3 | 2,71 / 3 | 2,95 / 4 |
| Ouverture (bruit 40–53 s ce jour-là) | 42,5 / 241 | 40,6 / 194 | 51,2 / 235 | 53,3 / 230 |

- **Biseau brouillonnable** (`app/gegl/gimp-gegl-graph-lock.c`) : son graphe « chanfrein lisse » (`gegl:bilateral-filter`, `gegl:mean-curvature-blur`) rendait toute l'image non brouillonnable, donc chaque geste à pleine résolution ; déplacement −56 %.
- **Curseur d'effet en brouillon par défaut** : le filtre en cours d'édition tient l'image « en action » 1 s (`gimp_projection_note_activity_hold()`), brouillons pendant le glisser, pleine résolution au repos ; plus de brouillon à l'ouverture d'un fichier. `CHOPGIMP_NO_DRAFT_FILTER_EDIT=1`, `CHOPGIMP_DRAFT_FILTER_EDIT_MS`.
- **Patch GEGL 0008** : flou IIR par blocs de 32 lignes / colonnes (le verrou du tampon prenait la moitié du temps des fils) ; identique au bit près ; 54,8 → 46,3 s CPU par glisser (modules recompilés, `GEGL_PATH`) ; à valider dans le paquet LTO.
- **Fusion des effets** : existante (3.25.1) ; interrupteur `CHOPGIMP_NO_FX_FUSION=1` (et `CHOPGIMP_NO_FUSED_STYLES=1`, annoncé alors mais absent du code) ; plans gardés quand un autre filtre change (`CHOPGIMP_NO_FX_KEEP_PLANES=1`).
- **Déplacement sans recalcul** : déjà vrai (effets en coordonnées du calque, gardés avant le décalage) : pas d'interrupteur `CHOPGIMP_NO_FX_TRANSLATE_CACHE`.
- **Étude OpenGL** : `docs/dev/ETUDE-OPENGL.md` — recommandation : ne pas faire (zoom / défilement déjà à 0,1–0,4 s CPU et p95 ≤ 2 ms).
- Tests batch 4.6.0 « Lot 13 » (fusion = filtres un par un, réglages, déplacement, flou IIR) ; bloc 4.6.0 : 75 OK, 3 échecs d'environnement déjà connus.

## 4.6.0 — Lot 12 : gestion de la mémoire

Détail et cases : `docs/PLAN-4.6-ANIMATION.md` (lot 12, reste R12). Règle « risques réduits » : un interrupteur `CHOPGIMP_NO_…` par point, aucun ne peut abîmer un fichier de l'utilisateur.

| `heavy.xcf`, binaire de dev (batch : `l12_bench.py` ; gestes : `bench-all.sh`, médiane de 3) | Avant | Après | Interrupteurs coupés |
|---|---|---|---|
| Ouverture (batch) | 0,53 s | 0,50 s | 0,56 s |
| Rendu complet (batch, bruit de la machine) | 32–39 s | 24–32 s | 25 s |
| Enregistrement XCF (41 Mo) | 1,1–1,3 s | 2,2–2,5 s (relecture comprise) ; 1,1 s sans relecture | 1,0 s |
| Mémoire résidente après rendu / après enregistrement | 1,65–1,70 / 1,65–1,70 Go | 1,65–1,70 / 1,93–2,00 Go (relecture, réutilisée ensuite) | 1,66 / 1,66 Go |
| Gestes : trait / déplacer / curseur Flou / ouverture (CPU total s, p95 ms) | 2,08·3 / 5,73·23 / 43,3·26 / 24,8·118 (lot 11) | 2,12·3 / 4,64·17 / 43,7·27 / 26,6·137 | — |

- **Indicateur mémoire** (`app/display/chopgimp-statusbar-memory.c`) : « Mém. … » dans la barre d'état, détail par poste, **Libérer** (vu au banc : cache 67,9 → 33,6 Mo, 7,5 Mo rendus), **Analyser la précision** (image 32 bits issue de 8 bits : « 8 bits, −23 Mo », puis le dialogue de conversion de GIMP).
- **Enregistrement sûr** (`app/xcf/xcf.c`) : temporaire → relecture → `.xcf~` → renommage ; **sauvegarde automatique** toutes les 5 min dans `<données>/ChopGimp/autosave` (vu au banc : copie écrite, image toujours « modifiée », fichier d'origine intact ; copie supprimée à l'enregistrement).
- **Veille mémoire**, rattachement du cache de lecture d'animation, **vignettes différées** pendant les gestes / la lecture, **dossier d'échange** vérifié (`app/core/chopgimp-memory.c`, `app/gegl/gimp-gegl.c`).
- **AVX2** (`app/operations/layer-modes/chopgimp-layermodes-avx2.c`) : Normal + composition union, identique au bit près au repli forcé (`tools/dev/avx2-compare.sh`), gain non mesurable.
- Tests batch 4.6.0 : copie à l'écriture (4 cas), enregistrement sûr (relu, `.xcf~`, droits, lien, dossier absent), pyramide ½ ¼ ⅛ ; bloc 4.6.0 : 72 OK, 3 échecs d'environnement déjà connus (espace / menus Animation, Rhubarb absent du binaire de dev).
- Non faits (R12) : priorités d'éviction, annulation déportée, ouverture à la demande, enregistrement en arrière-plan.

## 4.6.0 — Lot 11 : fluidité des effets et des gros fichiers

Détail et cases : `docs/PLAN-4.6-ANIMATION.md` (lot 11, reste R11). Fichier de mesure : `tools/dev/make_heavy_xcf.py` (4000×3000, 30 calques, 10 à effets) ; `bench-all.sh` : geste `curseur-fx`.

| Geste (`heavy.xcf`, médiane de 3) | CPU total avant → après | Fil principal | Délai p95 |
|---|---|---|---|
| Trait sur le calque à effets | 9,72 → **2,08 s** | 1,78 → 0,91 s | 9 → 3 ms |
| Déplacer le calque | 5,96 → 5,73 s | 0,90 → 0,66 s | 12 → 23 ms |
| Curseur du Flou gaussien | 44,2 → 43,3 s | 4,84 → 4,69 s | 28 → 26 ms |
| Ouverture | 26,1 → 24,8 s | 3,80 → 3,66 s | 106 → 118 ms |

- **Cache de l'empilement** (`app/core/chopgimp-stack-cache.c`, `gimp_filter_stack_set_cached_below()`) : le rendu des calques sous le calque sélectionné est gardé ; exact (test batch 17 étapes au pixel près). `CHOPGIMP_NO_STACK_CACHE=1`.
- **Brouillons** : biseau, emboss, distance… acceptés en brouillon approché pendant un geste (affinage inchangé). `CHOPGIMP_NO_DRAFT_AREA_OPS=1`. Brouillon pendant l'édition d'un filtre : optionnel (`CHOPGIMP_DRAFT_FILTER_EDIT=1`), mesuré pire.
- Vérifiés sans code : cache des effets (visibilité, zoom), réglages mémoire (GIMP adapte déjà à la machine), LTO + PGO prêt. Rendu en arrière-plan laissé désactivé (ouverture 47 s sur le fichier lourd).

## 4.5.2 — Plantage « Effets de calque », numérotation des effets

- **Plantage** (rapport de l'utilisateur, après l'import d'un PDF ; trace : `gtk_cell_layout_set_cell_data_func` ← `_gimp_drawable_tree_view_filter_editor_show`) : à l'ouverture de la fenêtre « Effets de calque » (icône fx d'un calque), le code ChopGimp de numérotation traitait la liste comme un GtkTreeView, alors que celle de GIMP 3.2 est un GtkListBox (`GimpContainerListView`) : lecture de mémoire au hasard, sans effet ou plantage selon les cas. La numérotation n'y avait donc jamais marché.
- **Numérotation refaite** dans la ligne d'effet elle-même (`app/widgets/gimprowdrawablefilter.c`, T11) : « Flou gaussien (1) », « (2) »… depuis le premier appliqué ; recalculée quand un effet est ajouté, supprimé ou déplacé (signal « filters-changed » du calque). Interrupteur : `CHOPGIMP_NO_FILTER_NUMBERS=1`. L'ancienne fonction de `gimpdrawabletreeview-filters.c` est retirée.
- Vérifié au banc graphique : calque avec 3 flous gaussiens + bruit, clic sur fx : la fenêtre s'ouvre sans plantage, numéros (1) (2) (3) ; suppression d'un flou : (1) (2), recalés.

## 4.5.1 — Brosses : réglages par brosse, échelle de « Peinture »

Retours d'utilisation de la 4.5.0 (2026-12-01) : « à 90 % c'est déjà presque vide, l'échelle n'est pas du tout bonne » ; « je veux que les brosses aient des réglages par défaut » ; « où sont les nouvelles brosses ? ».

- **« Peinture » (Pinceau MyPaint, mode Mélange)** (`app/paint/gimpmybrushcore.c`, T06) :
  - la distance est mesurée **à l'écran** (× zoom de la vue), plus en pixels de l'image : une grande image vue en petit vidait la brosse en quelques centimètres ;
  - nouvelle échelle : longueur `70 px × 1,05^Peinture%`, ×1,63 tous les 10 % : 10 % ≈ 115 px, 30 % ≈ 300, 50 % ≈ 800, 70 % ≈ 2 100, 90 % ≈ 5 600 (environ quatre largeurs d'écran) ; 100 % ne s'épuise jamais ;
  - brosse vide : elle pose encore la moitié de sa peinture et mélange moitié plus (avant : 20 % et pur barbouillage).
- **Chaque brosse MyPaint retient Mélange, Peinture et Fluidité** (`app/paint/gimpmybrushoptions.c`, T06) : changés sur une brosse, ils reviennent avec elle (`<gimpdir>/chopgimp-mybrush-mix.ini`, clé = nom interne de la brosse). Une brosse jamais réglée part de valeurs tirées d'elle-même : son « smudge » donne le Mélange ; une brosse qui ne fait qu'étaler (smudge ≥ 0,9) Fluidité 50 % ; aquarelle / water / wet : Peinture 55 %, Fluidité 85 % ; estompe / blend / knife : Mélange ≥ 75 % ; huile / acrylique / paint : Peinture 85 % ; crayon / encre / fusain : Fluidité 10 %. Le `toolrc` lu au démarrage n'est pas retenu comme réglage d'une brosse (`gimp_mybrush_options_hold_mix`, `app/tools/gimp-tools.c`, T15). « Type ▾ > Rétablir les réglages de la brosse » oublie ce que la brosse a retenu. `CHOPGIMP_NO_BRUSH_MIX=1` : comportement 4.2.18 (les réglages du peintre, gardés d'une brosse à l'autre).
- **Couvrance / Peinture / Épaisseur** (retour : « airbrush, j'ai beau tout mettre à 100 % ça ne couvre pas ») : Mélange 100 % = on étale seulement et Fluidité 100 % = opacité × 0,35, donc « tout à 100 % » ne posait rien. Les curseurs vont maintenant tous dans le même sens — 100 % = la brosse telle qu'elle est conçue, chargée et couvrante : « Couvrance » = 100 % − Mélange, « Épaisseur » = 100 % − Fluidité (propriétés `coverage` / `thickness` de `GimpMybrushOptions`, non enregistrées : `mix` / `fluidity` restent dans toolrc, préréglages et mémoire par brosse). Valeurs par défaut et d'usine : Épaisseur 100 % (aquarelle 40 %, estompes 50 %), Couvrance d'après la brosse. Vérifié au banc : « 100% Opaque » à 100 / 100 / 100. Un aérographe reste léger par touche (comme dans MyPaint, Krita, Photoshop) : il couvre en repassant (guide).
- **Réglages repensés** (retour : « je ne trouve pas les réglages intuitifs, leur sensibilité laisse à désirer, on ne voit pas de différence » ; choix de l'utilisateur : types + 1 curseur) : la barre montre **Peinture ▾** (Couvrante, Huile, Acrylique, Gouache, Aquarelle, Estompe ; vignette du trait de chaque type avec la brosse actuelle ; « Personnalisée » sinon ; « Rétablir les réglages de la brosse »), un curseur **Mélange** « couvre ●━━○ étale » et **Réglages ▾** : Mélange / Charge / Épaisseur, chaque bout nommé, crans à 0-25-50-75-100 %, au-dessus d'un **aperçu du trait** (`gimp_mybrush_core_preview` : surface fixe de libmypaint, mêmes réglages et même épuisement que sur le canevas, trait d'environ 1 200 px d'écran sur ivoire / bleu ; redessiné au repos quand un réglage, la brosse ou la couleur change). « Couvrance » (essai du matin) retirée : Mélange avec ses deux bouts nommés la remplace ; « Épaisseur » = propriété `thickness` (1 − fluidity), non enregistrée.
- **Sensibilité** : Mélange linéaire (avant 1 − (1 − m)² : rien de visible au-dessus de 70 %) ; Épaisseur : opacité × (0,06 + 1,04 · épaisseur^1,6) — 100 % ×1,1, 75 % ×0,70, 50 % ×0,40, 25 % ×0,19, 0 % ×0,06 ; brosse vide : 25 % de peinture (avant 50 %). Épuisement factorisé (`gimp_mybrush_core_deplete`, trait et aperçu). Valeurs d'usine : Mélange = « smudge » de la brosse.
- Vérifié au banc : barre, fenêtre Réglages alignée en %, aperçu aux extrêmes de chaque curseur (couvre / étale, se vide, diluée), mémoire par brosse retrouvée après redémarrage. Valeurs intermédiaires : voir « Curseurs bloqués à 0 ou 100 % » ci-dessous (défaut, corrigé).
- **Mélange étalonné par brosse** (retour avec capture : « le mélange ne se fait pas bien, je suis obligé de monter le curseur au max, et encore ») : le « smudge » de MyPaint agit par touche, et un point reçoit de nombreuses touches qui se superposent — la couleur de la brosse s'accumule en 1 − smudge^N. Banc d'essai hors ChopGimp (libmypaint, vraie brosse « Oil 01 paint », trait rouge sur bandes vertes et blanches) : de 0 à 50 % le trait était identique, rouge couvrant ; le mélange n'apparaissait qu'au-dessus de 75 %. Désormais **Mélange = ce qui reste de la couleur déjà peinte après le passage** (50 % : moitié-moitié) : smudge d'une touche = Mélange^(1/N), N **mesuré sur la brosse** (`gimp_mybrush_core_brush_dabs` : trait d'essai noir sur blanc dans une surface libmypaint, smudge 0,8, N = ln(blanc restant)/ln 0,8, × 1,5 ; une fois par brosse, gardé sur la brosse) — « Oil 01 paint » ≈ 7, « 100% Opaque » ≈ 7, « Round » ≈ 1,2 (une estimation d'après les réglages de la brosse se trompait d'un facteur 3). Vérifié au banc d'essai sur les deux brosses : 0 / 25 / 50 / 75 / 100 % se distinguent nettement ; vignettes du menu Peinture différentes d'un type à l'autre. Types recalés : Huile 25 %, Acrylique 10 %, Gouache 35 %, Aquarelle 50 %. Valeur d'usine d'une brosse : son smudge converti (`gimp_mybrush_core_mix_from_smudge`).
- **Curseurs bloqués à 0 ou 100 %** (retour avec capture : « impossible de régler le curseur finement ») : les curseurs de la barre et de « Réglages ▾ » étaient créés avec 0 décimale sur une valeur de 0 à 1 — GTK arrondissait à 0 ou 1. Passés à 2 décimales (affichage en % inchangé). Vérifié au banc : arrêt à 25 % puis 3 %, l'aperçu suit (c'était aussi la cause des « sauts aux extrémités » du banc, attribués à tort au banc).
- **EXE Windows absent de la v4.5.0** (le Flatpak, lui, est sorti) : l'étape « Compiler ChopGimp » a échoué au bout de 4 min (contre 12 à 17 min d'habitude), puis la relance prévue pour le fichier bison perdu n'a pas démarré — `2_build-gimp-msys2.ps1` change de dossier et la relance ne le trouvait plus (« not recognized »). L'erreur du compilateur elle-même n'apparaît pas dans les annotations publiques (sortie d'un programme natif, absente de steps.log), et le journal complet demande un compte GitHub.
  - `.github/workflows/windows.yml` : retour dans `C:\gimpshop\gimp` avant la relance ; en cas de second échec, `ninja -k 0` refait les cibles en erreur, sortie gardée dans `build.log`, publiée dans les annotations (lignes « error » en tête).
  - Recherche locale de la cause : les 299 fichiers C modifiés par ChopGimp passés à clang 22 (Windows compile avec clang 23, le Flatpak avec gcc) : aucune erreur ; puis avec les macros et types de `windows.h` forcés (`near`, `far`, `small`, `TEXT`, `BOOL`, `OPAQUE`…) : par précaution, `near` (`chopgimp-operationbones.c`, T23) et les macros `NUM/BOOL/COLOR/TEXT/END` (`chopgimp-vfx.c`, T13, devenues `VFX_*`) sont renommées. Ce n'était pas la cause (le même `near` existe depuis la 4.2.x dans un fichier qui compilait sous Windows).
  - **Cause réelle** (journal du job lu par l'utilisateur) : `app/core/chopgimp-animation-rig.c:2146: call to undeclared function 'TerminateProcess'`. Le fichier testait `#ifdef G_OS_WIN32` **avant** d'inclure GLib (c'est glibconfig.h qui définit `G_OS_WIN32`) : `windows.h` n'était jamais inclus, puis l'arrêt du son, plus bas, prenait la branche Windows. Corrigé : inclusion déplacée après GLib (T23). Aucun autre fichier ChopGimp ne teste `G_OS_WIN32` avant GLib.
- **Le mélange ne faisait que « changer l'alpha »** (retour : « la couleur présente reste au même endroit sans s'étaler avec la nouvelle ») — deux causes, correctif validé par l'utilisateur (« Traîne » + « Garder l'opacité pleine ») :
  - **pas de traîne** : la longueur de frottis valait 1 − 0,9 × mélange, donc plus on mélangeait, plus la brosse reprenait aussitôt la couleur sous elle — rien n'était entraîné. Nouveau curseur **Traîne** (Réglages ▾ ; propriété `drag` = 1 − `wetness`, l'« Humidité » existante, qui n'était plus utilisée) : la distance d'entraînement va de 0,15 à 6 rayons de brosse, convertie par touche avec les touches par rayon de la brosse (`gimp_mybrush_core_smudge_length`, T06). Retenue par brosse (`wetness` dans `chopgimp-mybrush-mix.ini`) ; réglages d'usine 50 %, frottis/estompe 80 %, aquarelle 60 %.
  - **opacité baissée** : l'épuisement de la charge multipliait l'opacité (jusqu'à ×0,25) et Huile, Acrylique, Gouache, Estompe et les brosses de frottis avaient une Épaisseur < 100 %. Désormais une brosse qui se vide mélange davantage sans devenir transparente, et ces genres ont Épaisseur 100 % ; seule Aquarelle reste transparente.
  - Genres (T04) — Mélange / Charge / Épaisseur / Traîne : Couvrante 0/100/100/0, Huile 35/85/100/55, Acrylique 15/75/100/30, Gouache 40/60/100/40, Aquarelle 50/50/35/60, Estompe 100/100/100/85.
  - Vérifié au banc libmypaint (« Oil 01 paint » sur bandes vert/blanc, Mélange 50 %) : Traîne 0 → 100 % passe de « sur place » à un vert nettement entraîné dans le blanc, puis fondu. Sensation au stylet : à juger à la main.
- **Types de peinture recalés** sur la nouvelle échelle (`app/display/gimpoptionsbar.c`, T04) : Huile 85 %, Acrylique 75 %, Gouache 65 %, Aquarelle 55 %.
- **Liste « Brosse » du Pinceau classique par catégories** (T04) : un sous-menu par dossier, les 8 catégories ChopGimp en tête (« ChopGimp-Huile… » affiché « Peinture à l'huile »), un séparateur, puis celles de GIMP (Basic, Media, Sketch…), « Mes brosses », « Générées et presse-papiers ». Vérifié au banc graphique.
- Vérifié au banc : liste par catégories et aperçus ; « 100% Opaque » arrive à Mélange 0 / Peinture 100 / Fluidité 30, « Smudge » à 100 / 100 / 50 ; Type Aquarelle puis Huile retenus dans le fichier pour leur brosse ; rien d'enregistré au démarrage. Non vérifié au banc : le retour sur une brosse déjà réglée (le gnome-shell sans écran du banc s'arrête à la 4e ouverture de sous-menu — défaut du banc, ChopGimp ne plante pas) ; la sensation du trait à chaque cran de « Peinture » : à juger à la main.

## 4.5.0 — Vectoriel façon Illustrator

Plan complet et cases cochées : [`docs/PLAN-4.5-VECTEUR.md`](PLAN-4.5-VECTEUR.md). Fiche des agents : [`docs/dev/AGENT-BRIEF-4.5.md`](dev/AGENT-BRIEF-4.5.md).

### Calques et objets (lot 1)
- Tout calque vectoriel contient des objets dès sa création (plus de conversion à valider) ; anciens fichiers lus tels quels.
- Objets glissés d'un calque à l'autre (bande « Objets », carré de sélection à droite du calque), Vecteur > Disposition > Envoyer vers le calque… / Nouveau calque avec la sélection ; Ctrl+X / Ctrl+V / Ctrl+Maj+V d'objets sans pixelliser.
- La bande « Objets » est **rattachée à son calque** (lot 4, A2) : en retrait, barre à la couleur du calque, titre « Objets de « Calque » », suit le calque principal d'une sélection sur plusieurs calques. `CHOPGIMP_NO_STRIP_INDENT=1` : à plat.
- Non fait (A2) : les objets ne sont pas des lignes **imbriquées** de la liste des calques. Les lignes de `GimpContainerTreeView` sont des `GimpViewable` tenus par `GimpContainerTreeStore` (une table viewable → ligne) ; chaque fonction de rendu (œil, chaîne, verrou, vignette, couleur), la sélection (lignes → calques de l'image), le glisser-déposer, la recherche, l'état déplié (`gimp_viewable_get_expanded`) et la reconstruction sur les signaux du conteneur supposent un viewable par ligne. Des lignes d'objets (sans viewable) demanderaient un garde dans chacune de ces fonctions de GIMP et casseraient la reconstruction à chaque ajout / suppression de calque : trop risqué pour un gain visuel. La bande en retrait sous la liste donne les mêmes gestes (œil, verrou, renommer, groupes, glisser).

### Effets, aspect, styles graphiques (lot 2)
- Un seul système : **effets vivants par objet** (`app/path/chopgimp-vfx.c`, `o->lpe`), panneau Aspect avec lignes « fx » (modifier, masquer, réordonner, supprimer), Décomposer l'aspect ; **effets d'image par objet** (ombre portée, lueurs, flou, biseau : `app/path/chopgimp-vrfx.c`, `o->rfx`, `CHOPGIMP_NO_RFX`) ; panneau **Styles graphiques** (`<gimpdir>/chopgimp-graphic-styles.xml`).

### Sélection sur plusieurs calques, isolation (lot 3)
- Sélection d'objets à travers les calques (clic, Maj+clic, rectangle), calque « principal » pour les panneaux, déplacer / aligner / grouper / supprimer ensemble (`CHOPGIMP_NO_VMULTI`) ; mode isolation (double-clic, Échap ; `CHOPGIMP_NO_VISOLATE`) ; Sélectionner > Même épaisseur / opacité / mode / aspect ; Ctrl+Alt+clic objet du dessous ; couleur de calque pour la sélection ; Affichage > Vue tracés.

### Lot 4
- **Style sur toute la sélection** : quand la sélection couvre plusieurs calques, fond / contour / épaisseur / opacité de la barre d'options, couleurs PP/AP, panneau Aspect, styles graphiques, opacité et mode de la bande « Objets », effets vivants et effets d'image changent les objets sélectionnés de **tous** les calques, en une étape d'annulation (`chopgimp_vobjects_style_layers`, `chopgimp_vobjects_style_undo_layers`, `chopgimp_vobjects_push_undo_layers`). Le panneau Aspect montre le calque principal (il était vide).
- **Isolation** : le reste est voilé de **blanc** comme Illustrator (`CHOPGIMP_NO_WHITE_VEIL=1` : noir 40 %).
- **Modes de dessin** (D3) : Dessin normal / **Dessiner derrière** (juste derrière l'objet sélectionné, sinon tout en bas) / **Dessiner à l'intérieur** (l'objet sélectionné devient le masque d'un groupe d'écrêtage, sa copie garde son aspect dessous ; les objets suivants vont dans le même groupe). Liste « Dessin » dans la barre d'options de Forme, Plume, Courbure, Crayon vectoriel, Pinceau goutte ; Vecteur > Mode de dessin ; **Maj+D** fait tourner les modes (Maj+D était Densité dans GIMP, qui est sur O). Coins autour de l'objet visé pendant le tracé (pleins, pas en tirets).
- **Modification globale** (D4) : Vecteur > Sélectionner > Modification globale… : objets de même forme (n'importe où, toute taille ou même taille), même aspect, tolérance en pixels, dans le calque ou tout le document ; la modification suivante les change tous. Rotation et symétrie non reconnues (formes « identiques » à la même orientation seulement).
- **Glisser entre documents** (G1) : la bande « Objets » et le carré de sélection portent les objets en XML (`CHOPGIMP_VOBJECT_XML`) : déposés sur le **canevas** d'un autre document (calque vectoriel actif, sinon nouveau ; centrés sous le pointeur), sur une ligne de sa **liste des calques** (même place), ou dans sa **bande « Objets »** ; une copie, comme Illustrator. Un **SVG glissé** depuis Inkscape / Illustrator sur le canevas devient des objets (comme Ctrl+V ; `CHOPGIMP_NO_SVG_DROP_OBJECTS=1` : ancien import en chemins). Ctrl+V d'un SVG va bien dans le calque vectoriel actif (vérifié, testé).
- Verbes PDB de `chopgimp-vobjects-command` : `draw-mode:0|1|2`, `draw-mode-cycle`, `add-rect:x:y:w:h`, `global-edit:flags:doc:tol`, `drag-copy-to:<image>[:x:y]`.
- Tests : 21 nouveaux tests « 4.5.0 » dans `tools/smoke_test.py` (bloc lot 4).

### Non fait (à dire)
- Objets imbriqués dans la liste des calques (voir lot 1) ; la barre d'options X / Y / L / H / rotation agit sur le calque principal seulement quand la sélection couvre plusieurs calques.
- Modification globale : pas d'objets tournés ou retournés, pas de groupes entiers (les tracés feuilles).

### Brosses libres (ajoutées à la 4.5.0)
- 57 brosses choisies dans **GIMP Paint Studio** (Ramon Miranda, CC-BY-SA 3.0) et le kit **Chaos & Evolutions** (David Revoy / Blender Foundation, CC-BY 3.0), rangées par usage en 8 catégories (`ChopGimp-…` : huile, couteau et estompe, crayon et esquisse, aérographe et nuages, textures, nature, poussière, étincelles), 11 préréglages « Libre — … », crédits dans `share/licenses/chopgimp-brushes/CREDITS.txt`. Module Flatpak `chopgimp-brushes` (sources figées), sélection dans `tools/install_brush_packs.py`.
- Non fait : brosses de grain CC0 (papier, toile, crayon, fusain), remises à plus tard ; anciens préréglages GPS / Revoy (format GIMP 2, non lus par GIMP 3).

### Retours d'utilisation (fin de la 4.5.0)
- **Nouveau calque vectoriel vide** : Calque > « Nouveau calque vectoriel » et clic droit du panneau Calques (`layers-new-vector-layer`, `chopgimp_vobjects_new_empty_layer`) : un calque « Calque vectoriel N » sans objet, au-dessus du calque actif, prêt à recevoir formes, plume, collages. Verbe de test `new-empty-layer`.
- **Panneau « Objets de … » → canevas** : un clic sur un objet le sélectionne sur le canevas **quel que soit l'outil**. Le calque de la bande devient le calque actif ; l'outil Sélection suit (cadre et poignées) ; avec un autre outil, le canevas trace le contour et le cadre de la sélection dans la couleur du calque (`chopgimp-outline-view.c`, `CHOPGIMP_NO_SEL_OVERLAY=1`). Vérifié au banc avec Pinceau, Sélection, Plume.
- **Magnétisme : interrupteur général** : Affichage > Magnétisme > « Activer le magnétisme » (Ctrl+Maj+; — « Magnétisme des repères » n'a plus de raccourci) et aimant cliquable dans la barre d'état (icône `chopgimp-magnet`). Coupé, plus rien ne s'aimante : repères, grille, canevas, tracés, calques, équidistance, pixels, objets vectoriels (guides commentés), grille de perspective ; les cases du sous-menu gardent leur état. Option `snap-enabled` des options d'affichage (enregistrée comme les autres).
- **Barre d'options sur deux lignes en permanence** : la 2e ligne est toujours là (vide si tout tient), les deux lignes ont la même hauteur, et la barre ne redescend jamais : le canevas ne bouge plus en changeant d'outil (`CHOPGIMP_NO_BAR_FIXED=1` : comportement d'avant).

### Menus Animation et BD masqués
- À la demande de l'utilisateur (« on verra une autre fois ») : `MONTRER_ANIMATION_BD = False` dans `tools/build_menus.py`. Le code 4.4.0 reste en place.

## 4.4.0 — Animation et mode BD

Plan complet et cases cochées : [`docs/PLAN-4.4-ANIMATION.md`](PLAN-4.4-ANIMATION.md).

### Animation dessinée (image par image)
- **Calques animés** (thème T23, `app/core/chopgimp-animation.c`) : un groupe (parasite `chopgimp-anim`) dont chaque calque est une image clé (parasite `chopgimp-anim-start`) qui dure jusqu'à la suivante ; réglages de l'image en parasite `chopgimp-animation`. Un GIMP standard voit des groupes et des calques.
- **Brouillon d'animation** (+ Brouillon, Animation > Nouveau brouillon) : calque animé bleu, à 60 %, jamais exporté.
- **Types d'images** (clé ●, extrême ◆, rupture ■, intervalle •) et étiquettes de couleur, au clic droit.
- **Pelure d'oignon** (`app/display/chopgimp-canvasonion.c`) : 0 à 10 avant / après, couleurs, opacité dégressive ; **en dessins ou en images** ; **référence épinglée** (en or, quelle que soit l'image) ; **fantômes des calques en mouvement** (le calque à ses positions voisines) ; écran seulement, masquée pendant la lecture. `CHOPGIMP_NO_ONION`.
- **Feuilletage** (Maj+Alt+F, bouton ⇆) : les images autour de l'image courante en aller-retour, jusqu'au clic suivant.
- **Exposer en 1 / en 2 / en 3**, **inverser**, **répéter**, **aller-retour** d'une plage (sélection de clés ou plage de lecture).

### Mouvement, pantin, os
- **Mouvement interpolé** d'un calque ordinaire : position, rotation, échelle, **miroir ↔ ↕ (étirement)**, opacité. Correctif : `gegl:transform` ne lit que la première transformation d'une chaîne SVG (la rotation et l'échelle étaient ignorées) ; le mouvement passe maintenant par une matrice complète.
- **Courbes de vitesse** : linéaire, douce, accélère, ralentit, rebond, saut, et **courbe personnalisée (Bézier)** avec éditeur et préréglages (élan, dépasse puis revient, recule avant de partir).
- **Trajectoire courbe** (Hermite / Catmull-Rom par les clés) et **tangentes réglables** sur l'image (outil Animation, Alt+glisser une clé).
- **Suivre un tracé** vectoriel, orienté ou non selon la courbe.
- **Pantin articulé** (`app/core/chopgimp-animation-rig.c`) : chaque calque peut être **accroché à un parent** (ou à un **os** du parent) ; les transformations s'enchaînent (main → avant-bras → bras → corps). **Pantin automatique** : un groupe d'un calque par partie, chaque partie accrochée à celle qu'elle chevauche le plus, pivot au milieu du chevauchement.
- **Os** sur un calque d'un seul morceau : chaîne de 2 à 9 articulations, angle par clé, **pliage doux** (largeur réglable) par une opération GEGL dédiée **`chopgimp:bones`** (`app/operations/chopgimp-operationbones.c`, calcul par tuile, sur plusieurs cœurs, emprise libre).
- **Poses** : copier, coller, **coller en miroir** (« … gauche » ⇄ « … droit(e) », left/right, .L/.R, G/D ; rotations inversées).
- **Effets animés** : n'importe quel réglage numérique d'un effet ou d'un style du calque (flou, ombre, couleur…) entre des clés (ligne « effets » dans la ligne de temps).
- **Calques de substitution** : un groupe devient une bibliothèque de dessins (bouches, mains…), le dessin de chaque image se choisit au clic droit — synchro labiale.
- **Caméra** : cadre exporté (taille, travelling, zoom, rotation) entre des clés ; dessinée sur l'image (extérieur assombri).
- **Outil Animation** (`app/tools/chopgimp-animtool.c`, groupe de Déplacement) : modes Pantin, Trajectoire, Caméra ; **clé auto** ; glisser = déplacer (dans l'espace du parent), autour = tourner (Maj : 15°), coin = échelle (Maj : étirer), articulation verte = plier l'os, **Ctrl+clic = pivot**, **Maj+clic = ajouter une articulation**, flèches = décaler ; Échap annule le geste.
- **À l'écran** (`app/display/chopgimp-canvasrig.c`, jamais exporté) : pivots, liens vers le parent, os, cadre et trajectoire (une marque par image, un point par clé) du calque sélectionné, **marges de sécurité** (action 90 %, titre 80 %, 9:16). `CHOPGIMP_NO_RIG_OVERLAY`.

### Ligne de temps et lecture
- **Panneau Animation** (`app/widgets/chopgimp-timeline.c`) : lignes des calques animés, des mouvements (◇, ↳ parent), des substitutions (⇄, noms des dessins), des effets, de la caméra, du son (forme d'onde) ; bande des **scènes** au-dessus de la règle.
- **Sélection multiple** de clés (Maj+clic, rectangle), **déplacement groupé** (Alt : copies ; Alt+← / →), Suppr ; **œil et verrou** par ligne.
- **Scènes** : plages nommées, colorées ; lire une scène, renommer, échanger avec la voisine (tout leur contenu suit), exporter une scène ou toutes dans l'ordre.
- **Lecture en cache** : chaque image rendue une fois est gardée à la taille de la vue (jusqu'à 1 Go) ; les tours suivants ne recalculent plus les calques (trait vert sous les images prêtes). Toute modification vide le cache. `CHOPGIMP_NO_ANIM_CACHE`.
- **Piste son** (Son ▾, Animation > Importer un son…) : WAV, MP3, OGG, FLAC, M4A ; forme d'onde ; joué pendant la lecture (petit lecteur GStreamer lancé et arrêté avec la lecture) ; départ réglable (« le son commence ici ») ; inclus dans l'export vidéo.
- **Menu Animation** (barre de menus) et raccourcis : Maj+Entrée, `,` `.`, Alt+`,` Alt+`.`, Alt+N, Maj+Alt+N, Alt+O, Maj+Alt+F. **Espace de travail Animation**.

### Export et import
- **Exporter l'animation…** (greffon `chopgimp_animation`) : GIF, WebP, APNG, séquence PNG, **planche de sprites (PNG + JSON)**, vidéo **MP4 H.264** (lue partout), MP4 AV1, WebM VP9, WebM AV1, **avec le son** (AAC / Opus) ; plage de lecture, toute l'animation, **une scène ou toutes les scènes** ; **cadrage par la caméra** ; **formats réseaux** 1:1, 9:16, 16:9, 4:5 (bandes autour) ; les brouillons ne sont jamais exportés. Vidéo par GStreamer (x264, svtav1enc / av1enc, vp9enc), comme le timelapse : `gegl:ff-save` plante sans piste audio, il n'est pas utilisé.
- **Importer une animation…** : GIF, WebP, **PNG animé (APNG)** (images partielles complétées selon leurs règles), séquence d'images.

### Mode BD (menu BD)
- **Nouvelle planche…** : franco-belge, comics, manga, A4, A5, strip, webtoon ; 300 à 600 dpi ; planches côte à côte ; fond perdu, zone sûre ; cases ; calques. **Couverture** (4e, dos, 1re à plat) : épaisseur du dos selon le nombre de pages et le papier, cartonnée (rabats).
- **Chemin de fer…** : les planches en vignettes ; glisser pour réordonner, le contenu suit (calques d'une planche déplacés, pixels des calques communs permutés).
- **Cases…** (bandes « 3,2,3 »), **Cutteur avec gouttière**, **Bulle…** (parole, pensée, cri, chuchotement, narration ; la pointe de la queue se tire à la Sélection directe), **Onomatopée…**, **Ordre de lecture des bulles…** (numéros non exportés, sens BD ou manga, bulles hors des cases signalées), trame, lignes de vitesse.
- **Perspective dans une case** : Affichage > Guides de perspective… se limite à la sélection ou à la case sélectionnée.
- Styles et polices de lettrage (Comic Neue, Bangers), préréglages d'encrage, **export PDF / CBZ / PNG / JPEG / webtoon**, espace de travail BD.

### Correctifs trouvés en route
- Lecture des parasites de l'animation : `g_strndup (gimp_parasite_get_data (p, &len), len)` lisait `len` avant qu'il soit rempli (ordre d'évaluation des arguments) : réglages ou scènes relus de travers selon les cas.

### Non fait (à dire)
- Interpolation automatique entre deux dessins (« bras levé → bras baissé » dessinés) : hors de ce chantier (IA, plus tard). Les os et le pantin couvrent le cas des membres découpés.
- La ligne de temps reste dans un panneau (GIMP n'a pas de dock en bas) ; l'espace Animation l'élargit.

## 4.3.0 — Menus allégés

Réorganisation des menus (`tools/build_menus.py`), option « regrouper et alléger » : 738 → 685 entrées, et surtout au plus une trentaine d'entrées de premier niveau par menu, deux niveaux de profondeur. Aucune fonction supprimée du logiciel.

- **Vecteur** (154 entrées dans 23 sous-menus) : 18 entrées de premier niveau — Grouper, Dissocier ; Disposition, Aligner et répartir, Transformer, Verrouiller et masquer ; Combiner (Pathfinder, masque d'écrêtage, masque d'opacité), Tracés et nœuds ; Effets de tracé, Distorsion et transition, Répétition et motif, Formes de pinceau ; Couleur et aspect, Peinture dynamique, Symboles ; Sélectionner, Convertir et nettoyer (vectorisation incluse) ; Supprimer. Les panneaux sont dans Fenêtres, la perspective dans Affichage > Grille de perspective ; « Arrondir les coins » en double retiré des Nœuds.
- **Affichage** : « Afficher ▸ » (sélection, bords, guides, grille, points, barres) et « Magnétisme ▸ » ; zooms fixes 1600 %, 800 %, 400 %, 25 %, 12,5 %, 6,25 % retirés (raccourcis, Zoom > Autre) ; l'apparence et la couleur de fond du canevas passent dans Fenêtres > Interface.
- **Fenêtres** : Espace de travail, Mode Toile ; panneaux rangés par thème (Calques et objets, Couleur et peinture, Texte, Informations, Fenêtres ancrables pour le reste), Boîte à outils ; **Interface ▸** (thèmes, couleur d'accent, densité, police, taille, fond du canevas, masquer / réinitialiser les panneaux, onglets, fenêtre unique). La liste des outils (ancien menu Outils de GIMP) n'est plus dans les menus.
- **Édition** : Annulation forcée et presse-papiers nommé dans « Avancé ▸ ».
- **Image** : Auto-niveaux / Auto-contraste / Auto-couleur en double retirés (Réglages > Auto).
- **Fichier** : Débogage passe dans **Aide**.
- **Texte** : « Convertir en formes vectorielles », « Convertir en formes, lettre par lettre », « Créer un tracé de travail (texte gardé) ».
- Garde-fous du générateur : les actions de GIMP retirées sont listées explicitement (zooms fixes, outils) ; ancrages des greffons conservés. Nouveau test (premier niveau ≤ 30, Débogage dans Aide, apparence dans Fenêtres).
- **Clic droit sur l'image selon le contexte** (au lieu de toute la barre de menus) : objets vectoriels (outils vectoriels : couper / copier / coller, grouper, disposition, aligner, combiner, transformer, pipette de style, verrouiller, supprimer), sélection (désélectionner, intervertir, adoucir, agrandir, réduire, bordure, couper / copier / coller / effacer, remplir, contenu, tracer, recadrer, en chemin, enregistrer, masque rapide), peinture (annuler, Classique ⇄ Mélange, couleurs par défaut, échanger, panneaux de brosses et préréglages, nouveau calque, fusionner), général (annuler, presse-papiers, tout / aucune, calques, style, tailles, zoom, plein écran). **Maj+clic droit** : la barre de menus complète ; interrupteur `CHOPGIMP_NO_CONTEXT_MENU=1`. Menus dans `image-context-menu.ui` (générés par `tools/build_menus.py`), choisis dans `gimpdisplayshell-tool-events.c` ; ils ne reçoivent pas les entrées des greffons (`gimp_menu_model_set_plug_in_items`). Les outils qui ont leur propre menu (Texte…) le gardent.
- **Boîte à outils : 23 cases** (28) : les outils vectoriels en 7 cases par intention — Sélection directe ; Tracer (Plume, Courbure, Crayon vectoriel, Lissage, Pinceau goutte) ; Forme ; Construire et colorier (Concepteur de formes, peinture dynamique, Filet, Transition) ; Modifier les tracés (Largeur, Enveloppe, Ciseaux, Cutter, Jonction) ; Plan de travail et perspective ; Texte. Outils rares masqués dans leur groupe (Transformation 3D, par poignées, Cage, Décalage ; « Modifier la barre d'outils » les réaffiche). Raccourcis inchangés.
- **La boîte à outils d'usine arrive chez tout le monde** : numéro de disposition (`CHOPGIMP_TOOLBOX_LAYOUT` = 2, `gimp-tools.c`) ; quand il change, le `toolrc` d'usine remplace une fois le `toolrc` personnel (sinon une nouvelle disposition n'atteignait jamais les utilisateurs existants, ce qui explique le Lasso direct de la 4.2.0 absent chez eux). Une boîte à outils personnalisée est donc réinitialisée une fois.
- **Panneaux** : un seul « Polices » (le sélecteur de ChopGimp ; la liste de GIMP devient « Liste des polices (GIMP) », dans Fenêtres ancrables) ; « Formes » → « Formes de pinceau », « Pointeur » → « Infos », « Contour » → « Contour (objets) ».
- **Espaces de travail** : au plus 5 onglets par groupe. Essentiel : Couleurs, Harmonies, Palettes, Dégradés, Motifs / Historique, Aspect, Brosses, Infos / Calques, Canaux, Chemins (les panneaux de texte dans Typographie, Contour dans Illustration). Illustration : 4 / 5 / 3 onglets. Une disposition déjà enregistrée chez l'utilisateur n'est pas touchée : Fenêtres > Espace de travail > Essentiel l'applique.
- **Infobulles des outils** : déjà riches (nom, phrase d'explication, raccourci, autres outils du groupe) : rien à changer.
- **Non fait** : Image > Mode / Encodage / Gestion des couleurs restent trois sous-menus (ce sont des points d'ancrage des greffons) ; Filtres gardent la structure de GIMP.

## 4.2.19 — Pression du Pinceau MyPaint, barre d'options sur deux lignes

- **Pinceau MyPaint : boutons « pression → taille » et « pression → opacité »** à côté de Rayon et d'Opacité (options `pressure-size`, `pressure-opacity`, cochées par défaut). Les boutons de la barre pilotaient les dynamiques de GIMP, ignorées par MyPaint : celui de la taille n'apparaissait pas, celui de l'opacité ne faisait rien. Désormais, décochés, ils retirent la réaction de la brosse à la pression ; cochés, ils gardent la courbe de la brosse ou en ajoutent une simple si elle n'en a pas.
- **Barre d'options sur deux lignes** (tous les outils) : ce qui ne tient pas sur la première ligne passe, dans l'ordre, sur une deuxième ligne alignée sous les réglages ; seul ce qui ne tient pas sur deux lignes va dans « ⋯ ». Interrupteur `CHOPGIMP_NO_BAR_WRAP=1` (une ligne et « ⋯ », comme avant).
- Pinceau MyPaint : « Nettoyer / Charger après chaque trait » retirés de la barre (effet minime ; toujours dans le panneau des options d'outil).

## 4.2.18 — Pinceau mélangeur simplifié

- **Mélange dès le contact** : la réserve de mélange du pinceau démarre vide (elle était remplie de la couleur pure, ce qui retardait le mélange jusqu'en fin de trait). « Charger après chaque trait » recharge désormais la Peinture (la charge), « Nettoyer » vide la réserve.
- **Modèle simplifié, en mots de peintre** (mode Mélange) : **Mélange** (courbe 1 − (1 − m)² : le bas du curseur mélange déjà nettement ; l'humidité est calculée à partir du Mélange), **Peinture** (longueur du trait avant épuisement : ≈ 40 px à 0, jamais à 100 %), **Fluidité** (épaisse et couvrante → diluée, transparente, fondu plus large), **Pression** (effleurer pose par-dessus, appuyer mélange). Les réactions propres de la brosse (pression, vitesse… sur le mélange) sont neutralisées : seuls les curseurs décident. Ils ne changent plus quand on change de brosse.
- **Type ▾** : Huile, Acrylique, Gouache, Aquarelle, Seulement mélanger, Valeurs de la brosse. Flux et Humidité ne sont plus dans la barre ; Nettoyer, Charger, Tous les calques et Pigment sont dans « ⋯ ».
- Planche de test (banc graphique, jaune à travers le bleu) : la gradation Acrylique < Gouache < Huile < Aquarelle est visible ; Seulement mélanger étale le bleu dans le jaune.

## 4.2.17 — Classique | Mélange, Pinceau mélangeur, souris et stylet

- **« Classique | Mélange »** (remplace le bouton Gouache) au début de la barre d'options du Pinceau et du Pinceau MyPaint : passe d'un pinceau à l'autre, chacun garde sa brosse et ses réglages. La première fois seulement, le Pinceau MyPaint reçoit la brosse acrylic 03 with water et Pigment 100 % (`chopgimprc` : `paint/mix-initialized`). Raccourci **²** (action `tools-mix-toggle`). Dans la liste Brosse ▾ : « 🎨 Brosse de mélange conseillée ». Le préréglage « Gouache (mélange) » devient « Mélange (acrylique) ».
- **Pinceau mélangeur** (Pinceau MyPaint, comme le Pinceau mélangeur de Photoshop), dans la barre d'options :
  - **Flux** (opacité de base de la brosse, 0 à 200 %), **Mélange** (smudge : 0 = la couleur couvre, 100 % = on étale seulement), **Humidité** (vitesse à laquelle la couleur de la toile est ramassée : 1 − smudge_length), **Charge** (le trait s'épuise : moins de peinture et plus d'étalement le long du trait ; 100 % = ne s'épuise jamais) ;
  - **Nettoyer après chaque trait** (sinon le pinceau garde la couleur ramassée au trait précédent), **Charger après chaque trait** (le trait commence chargé de la couleur de premier plan ; pas pour une brosse qui ne fait qu'étaler), **Tous les calques** (le mélange lit l'image affichée, pour peindre sur un calque vide au-dessus) ;
  - **Préréglage ▾** : Sec, Humide, Très humide, Seulement mélanger, Valeurs de la brosse (ne touche ni la brosse, ni la taille, ni les couleurs) ;
  - Mélange et Humidité reprennent les valeurs de la brosse quand on en change ; interrupteur `CHOPGIMP_NO_MIXER=1` (la brosse telle quelle).
  - Limite : avec « Charger après chaque trait », le pinceau est créé sans réserves de mélange multiples (smudge buckets), que seules quelques brosses utilisent.
- **Souris et stylet** : la souris et la pointe du stylet partagent l'outil et ses réglages ; seule la gomme du stylet garde les siens (`gimpdevicemanager.c`). Interrupteur `CHOPGIMP_NO_SHARED_POINTERS=1` (un outil par périphérique, comme GIMP). La case de GIMP « Partager l'outil… » partage tout, gomme comprise.

## 4.2.16 — Bouton Gouache

- **« 🎨 Gouache »** au début de la barre d'options du Pinceau et du Pinceau MyPaint : applique le préréglage « Gouache (mélange) », puis choisit la brosse acrylic 03 with water par son nom (le préréglage est lu avant les brosses MyPaint et ne la trouve pas) et règle Pigment à 100 %. Allumé (couleur d'accent) tant que la gouache est active ; un nouveau clic rend l'outil, la brosse et le Pigment d'avant.
- **« 🎨 Gouache (mélange) »** en tête de la liste Brosse ▾ du Pinceau MyPaint.
- Préréglage « Gouache (mélange) » : taille (rayon 2,9) et dureté fixées ; sans elles, la brosse était minuscule.
- Correction : le bouton Brosse de la barre d'options ne se mettait pas à jour quand la brosse changeait ailleurs (signal accroché à une structure au lieu du bouton).

## 4.2.15 — Mise à jour du logiciel

- **Aide > Rechercher une mise à jour…** (greffon `plug-ins/chopgimp_update`) : lit la dernière Release GitHub (`matred73-coder/ChopGimp`), compare à `share/chopgimp/VERSION`, affiche les notes de version ; « Mettre à jour » télécharge le paquet du système (barre de progression), vérifie le SHA-256 quand la Release fournit `SHA256SUMS-*`, puis :
  - Linux : `flatpak-spawn --host flatpak install --user|--system --reinstall --bundle` (permission `--talk-name=org.freedesktop.Flatpak` ajoutée au manifeste) ; sans cette permission, le paquet est ouvert par le gestionnaire de logiciels ;
  - Windows : l'installateur est lancé, il faut fermer ChopGimp.
- **Au démarrage** : 20 s après l'ouverture, au plus une fois par jour, en silence ; la fenêtre ne s'ouvre que si une version plus récente existe. Case « Rechercher les mises à jour au démarrage » dans la fenêtre (réglage dans `chopgimp-update.ini`), interrupteur `CHOPGIMP_NO_UPDATE_CHECK=1`. Aucune donnée envoyée (lecture de la page publique des Releases).
- **Sécurité** : la permission Flatpak permet à ChopGimp de lancer des commandes sur le système ; elle n'est utilisée que pour `flatpak install`.

## 4.2.14 — Sélecteur de polices

- **Barre d'options de l'outil Texte** : le choix de police est un bouton avec le nom de la police dans sa propre forme ; il ouvre le sélecteur (celui du panneau Caractère) sous le bouton. La police choisie va dans les options de l'outil. Interrupteur `CHOPGIMP_NO_FONT_PICKER` (ancienne boîte de GIMP).
- **Thèmes** : Avec empattement, Sans empattement, Manuscrites, Décoratives / fantaisie, Chasse fixe, Symboles, lus dans le fichier de la police (chasse fixe, PANOSE et classe IBM de la table OS/2, absence de lettres latines) par `chopgimp_font_get_category` (`gimpfont.c`), le nom ne servant plus qu'en dernier recours. **Thèmes personnels** : clic droit sur une police > Thèmes > cocher un thème ou « Nouveau thème… » (champ dans le sélecteur) ; ils apparaissent avec 🏷 dans la liste ; clic droit > « Supprimer le thème » quand il est affiché. Favorites aussi au clic droit.
- **Masquer les polices du système** : ne garde que les polices de `~/.local/share/fonts`, `~/.fonts`, du dossier de ChopGimp et celles fournies avec ChopGimp (`chopgimp_font_is_user`). Choix retenu.
- **Aperçu** : texte tapé (gardé pendant la session, sinon le texte du calque) et curseur de taille (10 à 48, retenu).
- **Polices gratuites ▾** : DaFont, Google Fonts, Font Squirrel, 1001 Fonts, Velvetyne, et comment installer une police (elle apparaît seule grâce à la surveillance des dossiers).

## 4.2.13 — Panneau Harmonies

- **Panneau « Harmonies »** (Fenêtres > Harmonies ; dans le mode Toile et l'espace de travail Peinture, à côté des couleurs) : `app/widgets/chopgimp-harmony-editor.c`.
  - type d'harmonie : Complémentaire, Triade (par défaut), Analogues, Tétrade, Complémentaires adjacentes (les mêmes que « Harmonies de couleurs… » et Redéfinir les couleurs) ;
  - roue chromatique avec un repère par couleur ; faire tourner un repère tourne toute l'harmonie, et la couleur de base devient la couleur de premier plan ;
  - grille : les couleurs de l'harmonie, 2 teintes plus claires au-dessus, 2 plus foncées en dessous ; clic = premier plan, Maj+clic = arrière-plan, code couleur en info-bulle ;
  - l'harmonie suit la couleur de premier plan, sauf quand c'est le panneau qui la change (elle ne se décale pas quand on prend une de ses pastilles) ;
  - « Enregistrer en palette » : palette « Harmonie — Triade » (couleurs et nuances, 5 colonnes), devient la palette active.

## 4.2.12 — Mode Toile, brosses par catégorie, gouache

- **Mode Toile** (Fenêtres > Mode Toile, Ctrl+Maj+F) : plein écran avec seulement la boîte à outils, la palette / les couleurs et les brosses (espace de travail `config/workspaces/toile.sessionrc`, généré par `tools/build_layout.py`). La disposition d'avant est gardée dans `chopgimp-toile-avant.sessionrc` et rétablie en sortant ; bouton « Quitter le mode Toile » (couleur d'accent) à droite de la barre d'options ; en quittant ChopGimp en mode Toile, la session garde les panneaux d'avant. Interrupteur `CHOPGIMP_NO_CANVAS_FULLSCREEN` (mode Toile sans plein écran).
- **Liste « Brosse » de la barre d'options** : bouton avec la vignette et le nom de la brosse, menu des brosses avec vignettes. Pinceau MyPaint : brosses rangées en 10 catégories (Mélange, Peinture couvrante, Fondre et étaler, Aquarelle, Crayon / fusain / pastel, Encre / stylo / feutre, Aérographe, Textures et effets, Pixel art, Gommes) avec une phrase qui dit à quoi elles servent ; les brosses ajoutées vont dans « Autres ». Catégories : `config/mybrush-categories.ini`, généré par `tools/build_mybrush_categories.py` (`--check` vérifie que les 196 brosses sont rangées). Les autres outils de peinture : même liste, sans catégories. Interrupteurs `CHOPGIMP_NO_BRUSH_MENU` (ancienne boîte de GIMP pour les brosses normales), `CHOPGIMP_NO_MYBRUSH_CATEGORIES` (liste à plat).
- **Pinceau MyPaint** : réglages « Pigment » (mélange réaliste des couleurs, calculé par GIMP mais jamais affiché) et « Pression » (gain) dans la barre d'options.
- **Préréglage « Gouache (mélange) »** : Pinceau MyPaint, brosse acrylic 03 with water, Pigment 1. L'ancien préréglage « Gouache » (pinceau normal, texture de papier) reste.
- `config/toolrc` régénéré : le Lasso direct (4.2.0) manquait dans la boîte à outils d'usine.
- **Non fait** : étiquettes de catégories dans le panneau Brosses MyPaint (il faudrait écrire dans `tags.xml` de l'utilisateur) ; éditeur des réglages internes des brosses MyPaint (GIMP n'en a pas).

## 4.2.11 — Déplacement multiple, polices, Enregistrer / Exporter

- Outil Déplacement (sélection automatique) : un texte est pris n'importe où dans son cadre, plus seulement sur ses pixels (un clic entre deux lettres prenait le calque du dessous) ; même règle pour les objets vectoriels (`chopgimp_pick_layer`, `chopgimp-tools.c`, T05 ; `chopgimp-vobjecttool.c`, T13). `CHOPGIMP_NO_TEXT_FRAME_PICK=1` revient aux pixels.
- Outil Déplacement : Maj+clic ajoute / retire un calque de la sélection ; un clic sur un des calques sélectionnés les garde tous pour les déplacer ensemble ; un glisser depuis une zone vide ou depuis le fond (calque du bas couvrant l'image, non sélectionné) trace un rectangle qui sélectionne les calques touchés, Maj pour ajouter (`gimpmovetool.c`, T05). `CHOPGIMP_NO_MOVE_MULTISEL=1` revient à un calque par clic.
- Panneaux Calques / Canaux / Chemins : après un clic sur une ligne, le clavier revient à l'image, les flèches déplacent les calques sélectionnés au lieu de changer la sélection dans la liste (pas pendant un renommage ; seulement si panneau et image sont dans la même fenêtre) (`gimpitemtreeview.c`, `gimpdisplayshell.c`, T11). `CHOPGIMP_NO_PANEL_FOCUS_RETURN=1` le désactive.
- Déplacement : un clic sans glisser ne laisse plus d'étape « Déplacer » vide dans l'historique (`chopgimp_image_undo_drop_last`, `gimpimage-undo.c`, T15 ; `gimpeditselectiontool.c`, T05) ; l'étape s'appelle « Déplacer 2 calques » quand plusieurs calques bougent. `CHOPGIMP_NO_DROP_EMPTY_MOVE=1` garde l'ancienne étape.
- Polices : les dossiers de polices (liste de fontconfig, dossiers de ChopGimp, `~/.local/share/fonts`, `~/.fonts`) sont surveillés ; une police ajoutée ou supprimée apparaît / disparaît 2 s après, sans redémarrer ni « Recharger la liste des polices » ; aucun calcul au repos (`gimpfontfactory.c`, T09). `CHOPGIMP_NO_FONT_WATCH=1` le désactive.
- Thème : survol des séparateurs de panneaux en gris à peine bleuté au lieu du bleu plein (`ps-overrides.css`).
- Enregistrer sous / Exporter : colonne de droite avec aperçu, nom du fichier (déplacé de la barre de titre), recherche de format (nom ou extension, Entrée prend le premier), boutons des formats courants à l'export (PNG, JPEG, WebP, PSD, PDF, TIFF, GIF, SVG), liste des formats toujours visible, options (compression, compatibilité, textes repliés), puis « ? », Annuler, Enregistrer regroupés en bas (`gimpfiledialog.c`, `gimpfileprocview.c`, `gimpsavedialog.c`, T19 ; `ps-overrides.css`). La fenêtre Ouvrir ne change pas. `CHOPGIMP_CLASSIC_FILE_DIALOG=1` remet la fenêtre de GIMP.
- Non fait : la fenêtre des réglages d'export (PNG, JPEG…) garde sa disposition ; la taille mémorisée de la fenêtre Enregistrer n'est pas modifiée (configuration de l'utilisateur).

## 4.5.5 — Release Windows réparée

- Contenu identique à la 4.5.4 (aplatissement des affiches PDF).
- CI Windows : `win_flex_bison` est installé avant `1_build-deps-msys2.ps1` avec le jeton du workflow ; l'appel anonyme à l'API GitHub du script échouait (« API rate limit exceeded ») et faisait tomber la release v4.5.4 (Windows).

## 4.6.7 — Correctif de la 4.5.10 (essai, sans tag)

- Portage de la 4.5.10 (branche master, voir son SUIVI) : un gros XCF s'ouvre et s'enregistre sans « ChopGimp ne répond pas ». Sans progression (« récent », Documents… avec une image affichée), la barre d'état de la fenêtre courante sert de progression et fait tourner la boucle principale ; la fenêtre Ouvrir / Enregistrer sous la fait tourner aussi (au plus toutes les 50 ms) ; pendant qu'un fichier est ouvert ou enregistré par le cœur (`Gimp::chopgimp_file_busy`), les entrées de l'utilisateur sont écartées (`gui.c`, T13), la sauvegarde automatique attend, les ouvertures D-Bus sont différées (`file-open.c`, `file-save.c`, `chopgimp-autosave.c`, T21 ; `gimp.h`, `gimpdbusservice.c`, T01 ; `gimpfiledialog.c`, T19). Interrupteur `CHOPGIMP_NO_RESPONSIVE_FILE=1`.
- Propre à la 4.6 : l'enregistrement sûr (4.6.0) relit le XCF écrit pour le vérifier, sans progression : 1 757 ms de blocage à l'enregistrement du XCF de test (59 ms sur la 4.5.10). La relecture a maintenant sa progression « Vérification de « … » » (`chopgimp_xcf_verify`, `xcf.c`, T11).
- CRITICAL « instance with invalid (NULL) class pointer » du pantin quand une image s'affiche dans une fenêtre dont l'image a été fermée : référence faible (`chopgimp-canvasrig.c`, T23).
- Tests : `tools/dev/load-stall-test.sh` (+ `make_big_xcf.py`, `stall_probe.py`), lancé par `smoke.sh` : ouverture avec une image affichée 344 ms, enregistrement 252 ms (1 757 avant la vérification avec progression), ouverture dans la fenêtre vide 403 ms, aucun CRITICAL ; smoke complet (CHOPGIMP_REF=…//beta) : 594 OK, 0 ÉCHEC. Lanceur d'essai renommé « ChopGimp Animation (essai 4.6.7) ».

## 4.6.6 — Correctifs de la 4.5.9 (essai, sans tag)

- Portage de la 4.5.9 (ci-dessous) : mêmes correctifs (T01, T13, T21, T22) et mêmes tests (smoke, `tools/dev/quit-test.sh`).

## 4.5.9 — Plantage en quittant, image orpheline

Rapport de l'utilisateur (4.5.8) : session avec ouvertures de fichiers récents, exports JPG, puis Quitter → « a stray image seems to have been left around by a plug-in: "[Sans titre]" » et erreur de segmentation.

- **Plantage en quittant** (pile symbolisée avec l'extension Debug de la 4.5.8 : `gimp_exit_idle_cleanup_stray_images` → `gimp_image_dispose` → `gimp_item_tree_dispose` → « selected-layers-changed » → `overlay_hook` (`chopgimp-outline-view.c`) → `tool_manager_get_active` sur un gestionnaire d'outils déjà détruit par `gimp_tools_exit`). Les hooks d'émission du cadre de sélection vectoriel sont globaux et n'étaient jamais retirés. Ils sont maintenant retirés au signal « exit » de Gimp (après `gui_exit_callback`, avant la libération des images orphelines), avec le gestionnaire « tool-changed » (T13) ; `tool_manager_get_active` rend NULL sans gestionnaire (T21).
- **Image « [Sans titre] » orpheline** : la copie de travail de `file-jpeg-export` (`gimp_export_options_get_image`, aplatie en 1 calque). Au 1er export, la fenêtre de face1.xcf a été fermée pendant que le greffon ouvrait sa fenêtre ; GDK (Wayland) a tué le greffon (« Error flushing display: Argument invalide » → `_exit`), qui n'a pas pu supprimer sa copie : elle restait sans affichage jusqu'à Quitter. Le cœur note maintenant les images créées par un greffon pendant une procédure d'export (`gimpplugin-message.c`) et supprime à la fin de la procédure celles qui n'ont pas d'affichage (`gimpplugin-cleanup.c`, T01 ; message « copie d'export laissée par … supprimée » dans le journal).
- **Gimp-Display-CRITIQUE `chopgimp_statusbar_info_set_image`** (à chaque fermeture d'image) : le pointeur vers l'info « Doc : … » survivait au widget détruit avec la barre d'état ; remis à NULL à sa destruction (`gimpstatusbar.c`, T22).
- **Gtk-CRITICAL `gtk_widget_destroy`** à l'ouverture d'un récent : un 2e clic sur la vignette de l'accueil pendant le chargement d'un gros XCF rouvrait le fichier (deux face1.xcf) et détruisait deux fois la fenêtre d'accueil. La fenêtre est masquée pendant l'ouverture et gardée par une référence, une seule ouverture (`welcome-dialog.c`, T21).
- **Gimp-Core-CRITIQUE `gimp_progress_get_window_id`** (fin du greffon tué) : `gimp_window_set_transient_for` gardait un pointeur nu vers la fenêtre parente ; le gestionnaire est maintenant lié à sa vie (`g_signal_connect_object`, `gimpwidgets-utils.c`, T01).
- Tests : `smoke_test.py` (3 exports JPG d'un XCF de 12 calques sans image en plus ; greffon de test `tools/fixtures/chopgimp_test_export_crash` qui duplique puis meurt : sa copie est supprimée) ; `tools/dev/quit-test.sh` (banc graphique sans écran : XCF ouvert puis rouvert deux fois par « récent », image orpheline laissée par un greffon, Fichier > Quitter : code 0, aucun rapport de plantage, aucun CRITICAL de la barre d'état ; échoue sur la 4.5.8). `smoke.sh` lance le smoke du dépôt qui le contient (worktree compris) et accepte `CHOPGIMP_REF`.
- Limite : le greffon tué par GDK quand la fenêtre de son image est fermée pendant l'export n'est pas évité (bibliothèque GTK du greffon) ; l'export en cours est perdu, mais plus rien ne reste derrière.

## 4.6.5 — « Préparer des PDF » de la 4.5.8 (essai, sans tag)

- Portage de la 4.5.8 (ci-dessous) : Fichier > Préparer des PDF… ; mêmes tests smoke.

## 4.5.8 — Préparer des PDF

Fichier > **Préparer des PDF…** remplace « Aplatir des affiches PDF… » (même place dans le menu, même greffon `plug-ins/chopgimp_aplatir/`).

- Procédure `chopgimp-pdf-prepare` (menu) ; `chopgimp-pdf-flatten` reste enregistrée hors menu avec les mêmes paramètres (les dix de la 4.5.4 d'abord, dans le même ordre ; sortie « aplaties » par défaut ; rapport « aplatie(s) ») : les tests 4.5.4 passent par elle.
- Fenêtre à onglets (Taille, Marges et impression, Contenu, Sortie) avec barre de préréglages et aperçu de la 1re page du 1er PDF dans le format cible (bandes, fond perdu en pointillés rouges, traits de coupe, gris simulé, taille finale en mm). Mise en page commune au traitement et à l'aperçu (`disposition()`).
- **Taille** : origine × échelle % (comme avant) ou format A5…A0, B1, 40 × 60, 60 × 80, 120 × 176 cm, sur mesure (mm) ; Ajuster (bandes) / Remplir (rogné) ; orientation auto (celle de l'original) / portrait / paysage ; position centre / haut / bas ; couleur des bandes blanc / noir / au choix. Les pages de tailles différentes d'un même PDF sont traitées par groupes (`-dFirstPage/-dLastPage`) puis fusionnées.
- **Marges et impression** : marge (ajoutée autour en taille d'origine, réservée dans le format sinon) ; **fond perdu 0–10 mm** : le contenu qui touche un bord du format est agrandi juste assez pour déborder du fond perdu (côtés opposés en place), rogné au fond perdu ; bandes et marges prolongées dans leur couleur. Choisi car c'est une seule passe vectorielle Ghostscript sans hypothèse sur le contenu ; le miroir/étirement des bords demanderait de rendre la page plusieurs fois (pas fiable avec l'interpréteur PDF). Perte au bord : au plus la largeur du fond perdu. **Traits de coupe** (5 mm, à 2 mm du fond perdu ; zone de 7 mm ajoutée au-delà du fond perdu). Les boîtes TrimBox/BleedBox ne sont pas écrites : `pdfmark` (BeginPage, EndPage ou /PAGES) échoue ou vide la page avec Ghostscript 10.08.
- **Contenu** : tracés / image (dpi) ; supprimer les calques masqués (case, cochée par défaut) ; couleurs garder / niveaux de gris (`ColorConversionStrategy=Gray`, `pdfimage8`) / CMJN (`ColorConversionStrategy=CMYK`, `pdfimage32`) avec **profil ICC** : profils CMJN de Ghostscript (default_cmyk.icc, ps_cmyk.icc, internes à libgs), puis ceux de /usr/share/color/icc (vu par le Flatpak dans /run/host grâce à `--filesystem=host` : aucune permission ajoutée), /usr/local/share/color/icc, ~/.local/share/color/icc, ~/.color/icc et, sous Windows, `System32\spool\drivers\color` ; « Autre fichier .icc… ». Le profil choisi est autorisé en lecture (`--permit-file-read`, -dSAFER). Aucun profil tiers n'est embarqué (licences ECI/FOGRA non vérifiées pour la redistribution) ; pages : toutes / première seulement.
- **Sortie** : dossier dans la source (« prepares », jamais écrasé), sous-dossiers, suffixe ; PDF et/ou PNG / JPG / les deux (dpi ou plus grand côté en px, `-g` + `-dPDFFitPage`) ; un seul PDF multipage (au lieu des PDF séparés) ; planche contact A4 (3 × 4 miniatures vectorielles, Poppler + cairo) ; qualité impression / écran ; ouvrir dans ChopGimp. rapport.txt : ligne « Préparation : … » en plus.
- **Préréglages** : enregistrer / rappeler / supprimer, fichier `chopgimp-pdf-preparer.json` dans le dossier de configuration ; fournis : « Affiches A3 imprimeur » (A3, ajuster, fond perdu 3 mm, traits de coupe, CMJN), « Web 1080 px » (JPG 1080 px, sans PDF), « Archive A4 gris ». Non interactif : paramètres `preset` (le préréglage remplace les paramètres correspondants) et `save-preset`.
- Windows : libgs-10.dll et Poppler sont dans l'installateur (`windows_bundle_extras.py`) ; sans eux, « Préparer des PDF : indisponible — … ». pycairo absent : seule la planche contact est refusée.
- Tests (`smoke_test.py`) : A4 → A3 ajuster et orientation auto (portrait et paysage), 40 × 60 ajuster (bandes noires) et remplir haut, fond perdu + traits de coupe (420 × 620) et fond perdu seul (303 × 426), gris (opérateurs `g`), CMJN (opérateurs `k`, image en DeviceCMYK), profil introuvable refusé, PNG seul (500 px), PDF regroupé (2 pages), planche contact A4, préréglage enregistré puis relu, préréglage « Affiches A3 imprimeur », originaux intacts, menu ; tests 4.5.4 inchangés via `chopgimp-pdf-flatten`.
## 4.6.4 — Correctifs de la 4.5.6 portés, version en français (essai, sans tag)

- Ligne de version « ChopGimp x — basé sur GIMP y » en français aussi dans le tableau de bord et la fenêtre d'erreur (`gimp-version.c`, T01). Lanceur d'essai renommé « ChopGimp Animation (essai 4.6.4) ».
- `tools/dev/fixup-themes.sh` : plus d'arrêt sur SIGPIPE (awk sans `exit` sous `pipefail`).
- Correctifs repris de la 4.5.6 :

- **Quadrillage de lignes claires** dans le trait avec « Texture de papier » (`gimpbrushcore.c`, T21). Causes : (1) en mode constant, GIMP ajoute chaque touche au canevas jusqu'à l'opacité ; le masque multiplié par le grain ne faisait que ralentir ce cumul : avec les touches superposées tout se remplissait sauf les pixels les plus sombres du motif, répétés à chaque tuile (seuil du grain → lignes/grille) ; (2) le grain était la luminance linéaire brute du motif (assombrie, peu de contraste sur les papiers) ; (3) les jointures des motifs (bords de planche de Pine, motifs décalés d'une demi-tuile). Correctifs : le grain plafonne la couverture du trait (le canevas tend vers opacité × (1 − grain% + grain% × grain), lu sous chaque touche ; `CHOPGIMP_NO_PAPER_CAP=1` revient à l'ancien cumul) ; luminance perçue, transparence = sommet du papier, contraste étiré entre les 2e et 98e centiles ; jointures repérées (rangée/colonne bien plus rugueuse que les autres, bord compris) et fondues en miroir ; échantillonnage bilinéaire (lissé quand l'échelle agrandit le grain).
- Avec le motif par défaut (Pine, qui n'est pas un papier), le trait prend le papier « Paper » ; le motif du pot de peinture ne change pas. Grain par défaut 40 % (`gimppaintoptions.c`, T06).
- Barre d'options du Pinceau : la vignette du motif manquait (propriété objet sans widget générique) ; elle revient entre « Texture de papier » et « Grain », suivie d'« Échelle » (`gimpoptionsbar.c`, T04).
- PDB `gimp-context-set-paper-texture` (activé, grain, échelle) pour les greffons et les tests (`context.pdb`, T06).
- CI : `branding/splash.png` est refait par `make_branding.py` avant la compilation (Flatpak ; tâche Linux « branding » reprise par la tâche Windows) et porte VERSION dans un bloc PNG `ChopGimp-Version` vérifié par un garde ; la 4.5.5 publiée affichait « Version 4.5.4 ». Les releases sont marquées « Latest » (`make_latest: true`).
- Tests (`smoke_test.py`) : trait large horizontal et vertical avec 6 motifs (dont Pine) : pas de marche aux jointures, grain présent ; aller-retour dans le même trait sans noircissement ; grain ×3 lissé ; barre du Pinceau (motif, Grain 40 %, Échelle).
