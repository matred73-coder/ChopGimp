# ChopGimp 4.5 — guide de l'utilisateur

Un guide court, rangé par tâche. Il suppose que vous connaissez Photoshop ou
Illustrator : ChopGimp en reprend les gestes et les raccourcis. Le détail de chaque
fonction se trouve dans le [README](../README.md) et dans le journal
[`SUIVI.md`](SUIVI.md).

---

## 1. Démarrer

- **Fichier > Nouveau** (Ctrl+N) ou la page **Créer** de la fenêtre d'accueil :
  formats prêts à l'emploi et fichiers récents.
- **Fenêtres > Espace de travail** : Essentiel, Photographie, Peinture, Typographie,
  Illustration. Choisissez **Illustration** pour le vectoriel : panneaux Objets,
  Aspect, Contour, Formes, Plans de travail.
- **Affichage > Apparence** : 7 variantes de thème, couleur d'accent, densité et
  police, appliquées à chaud.
- **Recherche universelle** (Ctrl+F) : tapez le nom d'une commande, d'un filtre
  ou d'un outil.

## 2. Vectoriser une image

1. Sélectionnez le calque de l'image.
2. Choisissez **Vecteur > Vectoriser…**, puis un préréglage :
   - « Photo haute fidélité » pour une photo ;
   - « Logo noir et blanc » pour un logo ;
   - « Pixel art » pour une image en gros pixels.
3. L'aperçu se met à jour en direct. Pour une grosse image, gardez « Alléger les
   résultats lourds » coché.
4. **Valider** crée un calque vectoriel. Ce calque reste **dynamique** : rouvrez
   Vectoriser pour changer les réglages. Le résultat suit aussi la mise à l'échelle
   et le recadrage de l'image.
5. **Décomposer** fige le résultat en objets ordinaires, qu'on modifie un à un.

Pour une très grande image (plus d'un million de pixels), utilisez le moteur
« Contours remplis (potrace) ».

## 3. Travailler les objets

- **V (Sélection)** : un clic choisit un objet, un double-clic son groupe. Maj+clic
  ajoute un objet, un glisser trace un rectangle de sélection. Un clic droit ouvre
  le menu Vecteur.
- **A (Sélection directe)** : déplace les points. Les angles dynamiques s'arrondissent
  depuis leur poignée ; leur rayon se règle dans la barre d'options.
- **Recolorer** :
  - Vecteur > Sélectionner > Même couleur de fond, puis une couleur de premier plan ;
  - Vecteur > Couleurs > **Redéfinir les couleurs** pour une harmonie ou une
    réduction à N couleurs.
- **Isoler** : un double-clic entre dans un groupe ; Échap en sort.
- **Combiner** : Pathfinder (Ctrl+Alt+U pour réunir, Ctrl+Alt+Y pour soustraire) et
  Bâtisseur de formes.
- **Nettoyer** : Vecteur > Nettoyer (Simplifier, petits objets, petits trous, fusion
  par couleur).
- **Panneaux** : Objets (ordre, verrous, visibilité), Aspect (pile de fonds et de
  contours), Contour (tirets, flèches, profils de largeur).

### Objets et calques (4.5, comme Illustrator)

- **Nouveau calque vectoriel** : Calque > Nouveau calque vectoriel (ou clic droit
  dans le panneau Calques) crée un calque vide ; formes, plume et collages s'y
  ajoutent.
- **Sélectionner depuis le panneau** : un clic sur un objet de la bande le
  sélectionne sur le canevas, quel que soit l'outil actif.
- **Les objets sous leur calque** : la bande « Objets de « Calque » », en retrait sous
  la liste des calques, montre les objets du calque vectoriel actif (œil, cadenas,
  double-clic pour renommer, glisser pour réorganiser ou grouper, opacité et mode de
  fusion des objets sélectionnés).
- **Changer de calque** : glissez des objets de la bande (ou le petit carré coloré à
  droite du calque) sur une autre ligne de calque ; ou Vecteur > Disposition >
  Envoyer vers le calque…. Glissés sur le canevas ou la liste des calques d'un
  **autre document**, ils y sont copiés. Un SVG copié ou glissé depuis Inkscape ou
  Illustrator arrive en objets dans le calque vectoriel actif.
- **Plusieurs calques à la fois** : avec l'outil Sélection (V), Maj+clic ou un
  rectangle prend des objets de plusieurs calques ; couleur, contour, opacité, effets,
  styles graphiques, alignement, groupe s'appliquent à tous, en une seule annulation.
- **Isoler** : double-clic sur un groupe ou un objet, le reste est voilé de blanc ;
  Échap ou double-clic dehors pour sortir.
- **Modification globale** : Vecteur > Sélectionner > Modification globale… prend
  tous les objets identiques au sélectionné (même forme, même taille, même aspect,
  dans le calque ou tout le document) ; changez-en un, ils changent tous.
- **Effets par objet** : Vecteur > Effets (Zigzag, Ondulation, Ombre portée, Lueur…)
  ne touche que les objets sélectionnés ; le panneau Aspect les liste (« fx ») pour
  les modifier, les masquer ou les retirer ; Fenêtres > Styles graphiques les
  enregistre et les réapplique d'un clic.

### Dessiner

- **Mode de dessin** (liste « Dessin » de la barre d'options, ou **Maj+D**) :
  *Dessin normal* (au-dessus), *Dessiner derrière* (juste derrière l'objet
  sélectionné, sinon tout en bas du calque), *Dessiner à l'intérieur* (l'objet
  sélectionné devient un masque : ce que vous dessinez reste dedans). Des coins
  marquent l'objet visé pendant le tracé.
- **P (Plume)**, Courbure, Crayon vectoriel, Lissage.
- **U (Forme)** : rectangle, ellipse, polygone, étoile, spirale, grilles.
- **Maj+W (Largeur)** : faites varier l'épaisseur d'un contour.
- **Pinceau goutte** (groupe du Crayon vectoriel) : chaque coup devient une forme
  remplie de la couleur du contour, fusionnée avec les formes de même couleur qu'il
  touche.

### Peindre (brosses)

- **Un seul Pinceau, une seule liste (4.5.11)** : outil Pinceau (B), liste « Brosse »
  de la barre d'options. En tête, les **Essentielles** rangées par usage (Basic, Encres et
  grains, Mélange, Peinture couvrante, Fondre et étaler, Aquarelle, Crayon, Encre,
  Aérographe, Textures, Gommes), chacune montrée par son vrai tracé ; puis
  **Mes brosses** (celles que vous avez ajoutées) et **Plus de brosses…** (toutes les
  autres, rien n'a été retiré).
- **La brosse décide du mode** : une brosse marquée 💧 mélange la couleur à celle déjà
  peinte (moteur MyPaint) ; les autres couvrent (brosses de GIMP). Le Pinceau passe de
  l'un à l'autre tout seul : « Pinceau 💧 » et un liseré sous la barre d'options
  signalent le mélange, et la barre ne montre que les réglages utiles à la brosse.
  La **taille** suit d'une brosse à l'autre ; opacité et dureté restent propres à
  chaque mode. Lissage, stabilisateur, courbe de pression, QuickShape et effets à la fin
  du trait marchent avec toutes les brosses ; la texture de papier, le mode de fusion et
  l'angle seulement avec les brosses sans 💧.
- **Importer des brosses** : liste « Brosse » > **Importer des brosses…** (ou menu
  Édition). Formats : Photoshop (`.abr`), Procreate (`.brush`, `.brushset`), GIMP
  (`.gbr`, `.gih`, `.vbr`), MyPaint (`.myb`), seuls ou dans un `.zip`. Chaque pack
  Photoshop ou Procreate devient une catégorie de la liste, réglages compris : forme,
  taille, espacement, angle, arrondi, pression, hasard, dispersion, opacité, flux, mode
  et texture. Un rapport indique ce qui n'a pas d'équivalent (double forme, bords
  humides, variation de couleur…). Taille et échelle du grain sont approchées pour
  Procreate.
- **Pack « Encres et grains »** : 6 encres (Feutre usé, Plume effilée, Encre qui bave,
  Encre sèche, Pinceau encreur, Stylo qui coule) et 6 grains de papier (Grain fin, Grain
  épais, Craquelé, Poussière, Trame, Ombrage dense), créés pour ChopGimp. Les grains
  utilisent la texture de papier du Pinceau : le grain reste fixé sur la toile ; les 5
  textures (motifs « ChopGimp … ») servent aussi avec n'importe quelle brosse.
- **Mélange**, brosses 💧 :
  - **Peinture ▾** : le genre de peinture (Couvrante, Huile, Acrylique, Gouache,
    Aquarelle, Estompe) ; chaque choix montre son trait avec votre brosse.
  - **Mélange** (dans la barre) : ce qui reste de la couleur déjà peinte après le
    passage. 0 % : la couleur de la brosse couvre ; 50 % : moitié-moitié ; 100 % : on
    étale seulement. Le même réglage donne le même mélange avec toutes les brosses.
  - **Réglages ▾** : Mélange, **Traîne** (sur place ↔ entraîne : combien la brosse
    entraîne la peinture déjà posée le long du trait, comme un doigt dans la peinture
    fraîche), **Charge** (se vide ↔ ne se vide pas : peu chargée, la brosse se vide le
    long du trait, mesuré à l'écran) et **Épaisseur** (diluée ↔ épaisse), avec
    l'aperçu du trait qui change en direct.
  - Le mélange change la couleur, pas la couverture : une brosse qui se vide ne
    devient pas transparente. Seules Épaisseur (et le genre Aquarelle) rendent
    transparent.
  - Chaque brosse retient ses réglages ; « Rétablir les réglages de la brosse » revient
    à ceux d'origine.
  - Un aérographe pose la couleur par couches légères : il couvre en repassant.

### Répétitions et formes de pinceau

- **Vecteur > Répétition** : radiale, en grille ou en miroir. La source reste
  modifiable. Avec l'outil Déplacement (V), les poignées règlent le centre, le
  nombre d'instances, les espacements et l'axe.
- **Vecteur > Formes de pinceau** : Calligraphique, Art, Motif, Dispersion. Le
  panneau **Formes** applique une forme d'un double-clic et en définit de nouvelles
  depuis la sélection.

### Plans de travail et perspective

- **Maj+O (Plan de travail)** : tracez des pages de tailles différentes dans le même
  fichier. Le panneau Plans de travail permet de les renommer et de les réordonner.
- **Ctrl+Maj+Alt+I** affiche la grille de perspective (1, 2 ou 3 points de fuite).
  Les formes (U) dessinées s'y posent sur le plan actif ; les touches 1 à 4 changent
  de plan.

## 4. Exporter

| Format | Commande | À savoir |
|---|---|---|
| **PDF en calques** | Fichier > Exporter > Exporter sous… (Ctrl+Maj+Alt+W), `.pdf` | Le vectoriel reste vectoriel. Les calques deviennent des calques PDF, visibles dans Acrobat et Illustrator. Un plan de travail peut donner une page. |
| **PSD** | Exporter sous…, `.psd` (la boîte de dialogue propose styles, formes et textes modifiables) | Les styles de calque deviennent des styles Photoshop, les calques vectoriels des calques de forme, les textes restent modifiables. Un effet sans équivalent est pixellisé dans un calque à part et signalé. |
| **SVG** | Exporter sous…, `.svg` | Objets, dégradés, filets, motifs, symboles et répétitions. |
| **EPS** | Exporter sous…, `.eps` | Vectoriel, une page par plan de travail. |
| **Un fichier par plan** | Fichier > Exporter > Exporter les plans de travail… | PNG, JPEG, WebP ou TIFF. Pour un PDF ou un EPS, choisissez « Une page par plan de travail » à l’export. |
| **PDF/X, TIFF CMJN** | Fichier > Exporter > Exporter pour l'imprimeur… | Voir [Imprimer en CMJN](#5-imprimer-en-cmjn). |
| **XCF** | Fichier > Enregistrer (Ctrl+S) | Le format natif garde tout : objets, effets, plans, grille. Un GIMP standard l'ouvre et y voit les pixels. |

### Préparer des PDF (4.5.8)

Fichier > **Préparer des PDF…** (ex-« Aplatir des affiches PDF… », 4.5.4) traite tout un dossier de PDF (sous-dossiers compris, même arborescence en sortie) : les calques visibles sont fusionnés, les calques masqués disparaissent (case « Supprimer les calques masqués »), le texte passe en tracés (ou la page en image, au dpi choisi). La fenêtre montre à droite l'aperçu de la 1re page du 1er PDF dans le format choisi.

- **Préréglage** (en haut) : rappelle un jeu de réglages ; « Enregistrer… » garde les réglages actuels sous un nom, « Supprimer » retire un préréglage personnel. Fournis : « Affiches A3 imprimeur » (A3, ajuster, fond perdu 3 mm, traits de coupe, CMJN), « Web 1080 px » (JPG de 1080 px de grand côté, sans PDF), « Archive A4 gris ».
- **Taille** : garder la taille d'origine (échelle en %) ou harmoniser vers un format (A5 à A0, B1, affiches 40 × 60, 60 × 80, 120 × 176 cm, sur mesure en mm). *Ajuster* montre toute la page avec des bandes (blanches, noires ou de la couleur choisie) ; *Remplir* couvre tout le format et rogne ce qui dépasse. Orientation automatique (celle de chaque original), portrait ou paysage ; position centre, haut ou bas.
- **Marges et impression** : marge en mm (autour en taille d'origine, à l'intérieur du format sinon) ; fond perdu de 0 à 10 mm : ce qui touche le bord est légèrement agrandi pour déborder (perte au bord au plus égale au fond perdu), bandes et marges sont prolongées ; traits de coupe aux coins (le PDF grandit de 7 mm de chaque côté au-delà du fond perdu).
- **Contenu** : tracés ou image ; qualité des photos ; couleurs gardées, niveaux de gris ou CMJN avec le **profil ICC** de l'imprimeur : profils de Ghostscript, du système, de `~/.local/share/color/icc`, ou « Autre fichier .icc… » ; toutes les pages ou la première seulement.
- **Sortie** : sous-dossier créé dans le dossier des PDF (« prepares », jamais écrasé : « prepares-2 »…), suffixe facultatif ; PDF et/ou images PNG, JPG (résolution en dpi ou plus grand côté en pixels) ; un seul PDF multipage ; planche contact A4 de miniatures ; ouvrir les résultats dans ChopGimp (20 au plus).

Les originaux ne sont jamais modifiés ; un `rapport.txt` (réglages, tailles avant / après, échecs, polices non incluses remplacées) est écrit dans la sortie et affiché à la fin. Nécessite Ghostscript (inclus dans le paquet Linux et l'installateur Windows) : sinon la commande se dit indisponible.

## 5. Imprimer en CMJN

ChopGimp travaille en RVB comme GIMP, mais il gère le CMJN comme Photoshop : un
profil CMJN par image, l'aperçu à l'écran de l'impression et des fichiers CMJN pour
l'imprimeur.

### Les profils CMJN

- **ISO Coated v2 (FOGRA39)** de l'ECI est fourni (sa licence permet de le
  redistribuer ; elle est installée à côté du profil).
- **PSO Coated v3 (FOGRA51)** et **PSO Uncoated v3 (FOGRA52)**, les profils offset
  actuels de l'ECI, ne peuvent pas être fournis : leur licence l'interdit. Un clic
  les télécharge depuis eci.org : **Image > Gestion des couleurs > Télécharger les
  profils CMJN PSO v3 (ECI)…** (proposé aussi au premier passage en CMJN). PSO Coated
  v3 devient alors le profil CMJN de travail.
- Le profil CMJN de travail se change dans Préférences > Gestion des couleurs
  (« Profil CMJN préféré »).

### Passer une image en CMJN

**Image > Mode > CMJN (impression)** : l'image prend le profil CMJN de travail
(ou garde le sien), l'écran simule l'impression (épreuvage) et les exports TIFF, JPEG
et PSD proposent le CMJN par défaut. L'onglet du document affiche « CMJN/8 ». Pour
revenir : décochez CMJN ou choisissez Image > Mode > RVB (une étape d'annulation).

### Convertir vers un autre profil CMJN

**Image > Gestion des couleurs > Convertir en profil CMJN…** : par exemple de FOGRA39
vers PSO Coated v3, avec le mode de rendu et la compensation du point noir. Les
calques de pixels sont convertis ; les calques de texte et les calques vectoriels
gardent leurs couleurs (elles sont converties à l'export).

### Ouvrir un fichier CMJN

Un fichier CMJN (PSD, TIFF, JPEG) s'ouvre en mode CMJN. Si son profil n'est pas
votre profil de travail, ChopGimp demande, comme Photoshop :

- **Garder** : le document garde son profil ;
- **Convertir** : ses couleurs passent au profil de travail ;
- **Ignorer** : le profil de travail lui est attribué, sans conversion.

« Toujours faire ce choix » évite la question (le choix est gardé dans `chopgimprc`,
section `[color]`). La même fenêtre existe pour un profil RVB, avec un bouton Ignorer.
Un profil illisible ou inutilisable n'est jamais employé : un message le signale et le
profil de travail le remplace.

### Exporter pour l'imprimeur

**Fichier > Exporter > Exporter pour l'imprimeur…**

| Réglage | Choix |
|---|---|
| Format | **PDF/X-4** (vectoriel : tracés et textes en couleurs CMJN, transparence gardée, images en RVB balisé que l'imprimeur convertit), **PDF/X-1a** (chaque page en image CMJN), **TIFF CMJN** |
| Profil CMJN cible | celui de l'image, PSO Coated v3, PSO Uncoated v3 ou ISO Coated v2 : les couleurs sont converties s'il diffère, et il est intégré au fichier (intention de sortie) |
| Mode de rendu, compensation du point noir | comme pour la conversion |
| Fond perdu | 3 mm par défaut ; ce qui dépasse du plan de travail est gardé, sinon du blanc |
| Traits de coupe | en couleur de repérage, hors du fond perdu (PDF) |
| Plans de travail | image entière, une page ou un fichier par plan de travail |
| Noir pur en 100 % K | les tracés et textes noirs n'utilisent que l'encre noire (PDF/X-4) |

La résolution est celle de l'image (Image > Taille d'impression) : 300 ppp pour
l'impression offset.

## 5 bis. Animer et faire de la BD (4.4)

**Animation dessinée.** Fenêtres > Espace de travail > Animation, puis dans le panneau
Animation : « + Calque animé », dessinez, **Alt+N** pour l'image suivante (ou double-clic
dans la ligne de temps), **Alt+O** pour la pelure d'oignon, **Maj+Entrée** pour lire.
Un brouillon (« + Brouillon ») sert aux recherches : bleu, jamais exporté. Clic droit
sur la ligne de temps : types d'images, exposer en 2 ou en 3, inverser, répéter, scènes.

**Pantin.** Un calque par partie (corps, tête, bras, avant-bras, main…) dans un groupe,
puis Pose ▾ > « Pantin automatique ». Avec l'**outil Animation** (groupe de Déplacement) :
glissez une partie pour la déplacer, autour pour la tourner, Ctrl+clic pour placer son
pivot ; chaque geste crée la clé de l'image courante. Pour plier un bras d'un seul
morceau : Maj+clic à l'épaule, au coude, au poignet (les os), puis glissez l'articulation.

**Mouvement fin.** Mouvement ▾ : valeurs exactes, miroir, trajectoire courbe, « Courbe… »
pour la vitesse. Clic droit sur la ligne d'un calque : accrocher à un parent, suivre un
tracé. Effets ▾ anime le réglage d'un effet ; Caméra ▾ cadre l'export ; Son ▾ ajoute une
piste son.

**Exporter.** Animation > Exporter l'animation… : MP4 (H.264) pour tout le monde, GIF ou
WebP pour le web, planche de sprites pour un jeu, format 9:16 pour les réseaux.

**BD.** Menu BD > Nouvelle planche… (ou une couverture), Cases…, Bulle… (la pointe de la
queue se tire à la Sélection directe, A), Onomatopée…, Ordre de lecture des bulles…,
Chemin de fer… pour réordonner les planches, Exporter les planches… (PDF, CBZ, webtoon).

### Fusionner, grouper, faire le ménage (4.5.10)
- **Ctrl+E** avec plusieurs calques sélectionnés : ils deviennent un seul calque, à la
  place du plus haut (Calque > **Fusionner les calques sélectionnés**). Les calques
  masqués de la sélection ne sont pas touchés. Un seul Ctrl+Z.
- Avec des calques animés (ou une de leurs cellules) dans la sélection, la fusion se
  fait **image par image** : le résultat est un calque animé dont chaque image montre
  ce que montraient les calques fusionnés à cette image. Le mouvement est figé à
  chaque début d'image. Un calque en mouvement seul, ou une pièce de pantin séparée
  de son parent, n'est pas fusionné : un message l'explique.
- **Ctrl+G** range les calques sélectionnés dans un nouveau groupe (une cellule :
  tout son calque animé).
- Calque > Supprimer > **Calques masqués** : retire les calques masqués, sauf les
  cellules et tout ce que l'animation montre et cache.

## 6. Raccourcis clés

| Raccourci | Action |
|---|---|
| V / A | Sélection (Déplacement) / Sélection directe (le Lasso direct est dans son groupe, sans raccourci : Q reste le masque) |
| P / U / T | Plume / Forme / Texte |
| B / E / G | Pinceau / Gomme / Dégradé |
| L / M / W | Lasso (l'outil affiché du groupe) / Rectangle de sélection / Baguette magique |
| H / R / Espace | Main / Rotation de la vue / Main tant que la touche est enfoncée |
| Maj+W / Maj+O | Largeur / Plan de travail |
| K / Maj+K | Pot de peinture dynamique / Sélection de peinture dynamique |
| Ctrl+T | Transformation manuelle |
| Ctrl+D | Répéter la dernière transformation (objets) |
| Ctrl+G / Ctrl+Maj+G | Grouper / Dissocier |
| Ctrl+Z / Ctrl+Maj+Z | Annuler / Rétablir |
| Alt+clic droit glissé | Taille et dureté du pinceau |
| Ctrl+F | Recherche universelle |
| Ctrl+Maj+; | Magnétisme : tout activer / tout couper (aussi l'aimant de la barre d'état) |
| Ctrl+Maj+Alt+I | Grille de perspective |
| Ctrl+Maj+Alt+X | Peinture dynamique |
| Ctrl+Maj+Alt+W | Exporter sous |

L'outil actif se change aussi d'un clic sur son icône : la liste des outils de son
groupe s'ouvre.

## 7. En cas de problème

- **Plantage** : au redémarrage, ChopGimp propose le rapport (journal de session et
  pile d'appels). Joignez-le à votre signalement.
- **Revenir au comportement de GIMP** : chaque nouveauté a son interrupteur
  `CHOPGIMP_*`. La liste se trouve dans le README, section
  [Interrupteurs](../README.md#interrupteurs-chopgimp_).
  Exemple : `flatpak run --env=CHOPGIMP_NO_VOBJECTS=1 org.cen_na.ChopGimp`.
