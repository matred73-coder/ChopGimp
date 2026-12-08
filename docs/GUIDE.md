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

- **Où sont les brosses** : outil Pinceau (B), liste « Brosse » de la barre d'options,
  rangée par catégories ; les 57 brosses libres de ChopGimp sont en tête (Peinture à
  l'huile, Textures, Nature…). Les brosses MyPaint sont dans l'outil Pinceau MyPaint.
- **Mode Mélange** (touche ²), Pinceau MyPaint :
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

## 5 bis. Animer (4.6)

Tout se fait dans la **ligne de temps**, en bas de la fenêtre. Le menu Animation
commence par **Ligne de temps** et **Espace Animation** ; il donne ensuite la pelure
d'oignon, la caméra, l'import (son, GIF, PNG animé) et l'export.

### Préparer l'écran
Animation > **Espace Animation** : la ligne de temps s'ancre en bas, sur toute la
largeur (tirez sa poignée pour la hauteur), le panneau Calques garde au moins 4 lignes,
et l'image est ajustée à la fenêtre (comme après tout changement d'espace). Si la
ligne de temps est fermée : Animation > **Ligne de temps**. Chaque calque animé occupe **une ligne** ; sa couleur dit son type :
bleu = image par image, vert = mouvement, violet = vectoriel, orange = texte.

### Une seule barre
Tout tient sur une barre au-dessus de la grille :
- transport (début, image précédente, lire, image suivante, fin, boucle ⟳), **Image**,
  temps, **i/s**, **● Enreg.** ;
- **+ Calque ▾** : **Animer ce calque**, calque animé, brouillon, convertir le calque
  sélectionné, substitution (aussi au clic droit dans la ligne de temps) ;
- **Ajouter ▾** : Animer ce calque, puis Mouvement, Effets, Caméra, Son, Pose,
  Automatismes, Préréglages, Contrôleurs, chacun en sous-menu (‹ pour revenir) ;
- **◐** pelure d'oignon, **Affichage ▾** (pivots et trajectoires, marges de sécurité,
  lecture en cache, **plage de lecture**, **Ajuster** : toute la plage dans la vue, et
  la ligne **Lecture** : clé précédente / suivante, arrêter, aller-retour ⇄, feuilleter,
  résolution **Auto** — ½ au-delà de 4 Mpx — puis 1:1, ½, ¼ ; raccourcis inchangés) ;
- le zoom horizontal, à droite.

Les propriétés se déplient sous chaque calque avec **▸**, comme dans After Effects :
nom, **valeur** (un clic dessus pour la taper : une clé est posée à l'image courante)
et **⏱** ; leurs clés sont sur la même ligne de la grille. Seules **Position** et les
propriétés déjà animées se déplient ; **Toutes…** (sur la ligne du calque) montre les
autres (échelle, rotation, opacité, pivot, mode), **Moins** les replie. Les effets animés et la
caméra (centre du cadre, zoom, rotation) ont aussi leurs sous-lignes. Les images
(nouvelle, dupliquer, supprimer, insérer, retirer) sont au clic droit sur une cellule.
Le **clic droit** ne montre que ce qui sert là où l'on clique (les entrées grisées sont
masquées) : sur une **cellule**, les images ; sur une **clé**, les clés et passages ;
dans la **zone vide**, Animer ce calque, Mouvement, Effets, Préréglages, Caméra, Son, la
plage, les nouveaux calques ; sur le **nom** d'une ligne, tout ce qui concerne la ligne.
Avec un groupe sélectionné, **Pantin automatique « groupe »** vient en tête.
Sous les lignes, **+ Animer un calque…** liste les calques pas encore animés.
Les boutons nomment leur cible : **Animer « Personnage »**. Le **S** (solo) et la laisse
◎ n'apparaissent qu'au survol de la ligne (ou s'ils sont actifs) ; les bandes Scènes et
Repères n'apparaissent qu'une fois une scène ou un repère créé (clic droit > Nouveau
repère ici, ou **Maj+M**). Les messages s'affichent dans la barre au-dessus de l'image,
sans fenêtre à fermer.
La ligne du **calque actif** est surlignée (bandeau bleu, nom en gras) ; s'il n'est pas
encore animé, son nom s'affiche sous les lignes (« Calque actif : … (pas animé) ») :
vérifiez-le avant d'animer. L'infobulle de la grille résume les gestes en 4 lignes ;
sans image ouverte, la ligne de temps propose **Nouvelle image…**. L'infobulle de la grille
ne s'affiche sur les cellules qu'aux 3 premières ouvertures, ensuite sur la règle.
Une séquence courte remplit la largeur de la grille dès l'ouverture (zoom Ajuster).
Pour retrouver l'ancienne disposition (barre de propriétés et quatre rangées) :
lancer ChopGimp avec `CHOPGIMP_NO_TIMELINE_COMPACT=1`.

### Démarrer
Sur une image sans animation, trois gros boutons s'affichent au milieu de la grille
(ils disparaissent dès qu'un calque est animé) :
- **Dessin image par image** : un dessin par image, comme sur papier ;
- **Animer un calque** : on déplace, tourne, agrandit, estompe un calque existant ;
- **Animer du vectoriel** : chaque objet d'un calque vectoriel bouge seul, et reste net.

### Dessiner image par image
1. « Dessin image par image », puis dessinez la première image.
2. **Alt+N** : nouvelle image vide (**Maj+Alt+N** : la dupliquer) ; le dessin
   précédent apparaît en transparence. Ces raccourcis marchent aussi quand le
   curseur est sur le canevas.
3. La pelure d'oignon (1 image avant) est active dès le premier calque image par
   image ; **Alt+O** ou ◐ pour la masquer ou la régler (nombre d'images, couleurs).
4. **Espace** : lire / arrêter. **← →** : image par image, aussi avec le pointeur sur
   le canevas quand l'outil ne s'en sert pas (pinceau, gomme… ; pas Déplacement ni
   sélection). Les lettres des outils (V, M, B…) font la même chose dans la ligne de
   temps que sur le canevas ; repère : **Maj+M**.
Clic droit sur une cellule ▮ : exposer en 2 ou en 3, dupliquer, inverser, répéter,
brouillon (bleu, jamais exporté), convertir, substitution.
**Durée d'une image** : glissez la poignée au bout de sa cellule (blanche, bien
visible au survol de la ligne ; le pointeur devient ↔) ; les images suivantes se décalent (une seule annulation). Raccourcie, la
dernière image laisse une cellule vide : le calque disparaît ensuite. Clic droit >
**Prolonger jusqu'à la fin de la séquence**. Quand la séquence s'allonge (règle, Fin
de la plage), ChopGimp propose de prolonger la dernière image des calques qui
s'arrêtaient pile à la fin.
Le **▸** d'une ligne bleue (image par image) déplie Position, Rotation, Échelle et
Opacité : leur ⏱ crée le mouvement du calque animé entier dès le premier clic.
Un calque image par image peut aussi bouger : déplacer une de ses images (outil
Déplacement avec ● Enreg., valeurs de ses propriétés) pose la clé sur le calque
animé entier, jamais sur l'image seule.

### Faire bouger un calque
Le plus simple : sélectionnez le calque, puis **Animer ce calque** (+ Calque ▾ ou clic
droit) : une clé ◆ est posée et ses propriétés se déplient. En détail :
1. Sélectionnez le calque, placez la tête de lecture (cliquez sur la règle ; un clic
   au-delà de la plage de lecture l'agrandit jusque-là).
2. Cliquez le **⏱** de la propriété (Position, Rotation, Échelle, Opacité, effet…) :
   une première clé ◆ est posée à la valeur actuelle.
3. Allez plus loin dans le temps, changez la valeur (outil Déplacement, clic sur la
   valeur de la sous-ligne, ou réglage de l'effet) : nouvelle clé.
4. **● Enreg.** (cadre rouge autour de l'image) : tout geste pose la clé tout seul,
   flèches du clavier comprises ; changer le mode d'un calque pose une clé de mode.

Outil Déplacement en « Sélection automatique du calque » : si le clic prend un calque
non animé à la place du calque animé actif, la barre d'état le signale ; **Ctrl+glisser**
déplace le calque actif sans en changer (ou choisissez « Déplacer le calque actif »).

### Faire bouger un seul objet du dessin (4.6.2)
Le personnage est dessiné d'un bloc et seul le ballon doit bouger :
1. Entourez le ballon (lasso, ellipse ou baguette).
2. **Animer la sélection** : bouton de la ligne de temps (visible avec une sélection),
   clic droit sur l'image ou dans la ligne de temps, ou menu **Sélection**.

Le ballon devient un **élément** : un calque rogné à son dessin, juste au-dessus du
calque d'origine, qui **suit** ce calque comme une partie de pantin (si le personnage
bouge, le ballon suit). Son pivot est au centre de l'objet, sa ligne s'ouvre sur
**⏱ Position**. Allez à une autre image et glissez-le. Une barre au-dessus de l'image
propose de le nommer (sinon « Élément de Personnage ») ; un trou reste dans le dessin
d'origine ; **un seul Ctrl+Z** annule le tout. Sur un calque image par image, l'élément
part de l'image affichée et suit le calque animé.

Avec l'outil Déplacement, en **● Enreg.** ou ⏱ actif, glisser **dans une sélection**
ne déplace plus tout le calque : la barre demande « Détacher cet objet ? »
(**Détacher** ou **Déplacer tout le calque**, « Retenir ce choix » possible).

Pour prévoir une partie mobile dès le dessin : **+ Partie** (+ Calque ▾ ou clic droit
d'une ligne) crée un calque vide qui suit le calque animé sélectionné ; dessinez-y le
bras ou l'objet, sans trou.

**Dupliquer** un calque animé donne « Personnage copie » (jamais « #3 ») et la barre
demande **Garder l'animation** ou **Retirer l'animation**. Un calque animé rogné
garde son pivot sur le dessin, et le cadre de l'outil Déplacement suit le calque là où
l'animation le montre.

Les clés : glisser pour déplacer, **Maj** pour en prendre plusieurs, **Alt+glisser**
pour dupliquer, Ctrl+C / Ctrl+V (pointeur sur la ligne de temps ; ailleurs, ce sont
les pixels qui sont copiés). Leur forme dit le passage : ◆ adouci, ▲ linéaire,
■ maintenu (clic droit pour changer, « Accélération » pour rebond, élastique…).
Double-clic sur une clé : éditeur de courbe de vitesse. Le canevas montre la
trajectoire en pointillés (un point par image).

### Démarrer vite, dessiner vite (4.6.2)
- **Formats tout prêts** : Fichier > Nouvelle image, ligne **Animation :** (Vidéo 1080p,
  720p, Story 9:16, Carré 1:1 pour un GIF, Réseaux 4:5, en 12 ou 24 i/s), ou, sans
  image ouverte, **Format d'animation ▾** dans la ligne de temps : l'image arrive avec
  sa cadence et un premier calque image par image.
- **Image trop grande** (plus de 4 Mpx, un A4 par exemple) : au premier calque animé, la
  barre au-dessus de l'image propose **Réduire (copie)** à 1920 px ; l'original reste
  intact. Chaque nouvelle image ou partie ne pèse que son dessin.
- **Premiers pas** : trois bulles au premier affichage (dessiner, Alt+N, Espace), puis
  plus jamais.
- **Image suivante automatique** (Affichage ▾ ou clic droit d'une cellule) : chaque
  trait relâché crée l'image vide suivante, la pelure d'oignon montre le dessin d'avant.
- **Survol de la règle** : la vignette de l'image survolée. **±6** : relit en boucle
  les 6 images avant et après l'image courante (clic : arrêt, retour à l'image).
- **Partager** : une vidéo MP4 avec les réglages du dernier export, préparée en
  arrière-plan, puis son dossier s'ouvre.
- **Exporter** : « Pour quoi faire ? » propose **GIF** et **Web (WebP)** ; un GIF de plus
  de 1000 px propose **Réduire à 50 %** ; le poids est mesuré sur 3 images réelles ; le
  flou de mouvement est sous **Avancé**.

### Fusionner, grouper, faire le ménage (4.6.3)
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

### Animer du vectoriel
« Animer du vectoriel », puis sélectionnez un objet avec l'outil Objet : chaque objet
a ses clés (position, rotation, fond, contour, épaisseur, tracé progressif). Deux
formes différentes à deux clés se transforment l'une en l'autre. Les objets restent
nets, même pliés par des os.

### Pantin et personnage
1. Un calque par partie (tronc, tête, bras, avant-bras, main…) dans un groupe, puis
   clic droit sur sa ligne > **Pantin automatique** (ou un pantin de la bibliothèque).
2. **Outil Animation** (groupe du Déplacement) : glissez une partie pour la déplacer,
   autour pour la tourner, Ctrl+clic pour son pivot ; tirez une main, le bras suit.
3. Double-clic sur une partie : articulation (limites d'angle, point fixe, ressort
   pour les cheveux ou une queue, étirement).
4. Clic droit sur la ligne : **Cycle** (marche, course, saut, respiration ; vue de
   face ou de profil), **Bibliothèque de poses**, **Synchronisation labiale** sur le son.
   Le Cycle retrouve le pantin depuis n'importe quelle partie. Noms reconnus : tronc,
   torse, corps, buste, tête, bras, avant-bras, main, cuisse, jambe, pied, avec
   « gauche / droit », « _g / _d », « -g / -d », « .g / .d » (ou _l / _r, left / right).

### Effets tout faits
- **Ajouter ▾ > Préréglages** : fondu, glissement, zoom, rebond, secousse, pulsation…
  **Un clic** l'applique au calque sélectionné, **au début du calque** (ou **ici**, à
  l'image courante) ; sa durée réelle est affichée en images à droite (Durée 0 = durée
  propre). On peut aussi le glisser sur la ligne d'un calque, à l'image voulue.
- Clic droit sur une ligne : **Physique** (chute, rebonds), **Tremblement / oscillation**,
  **Texte animé** (lettre par lettre, machine à écrire…), **Occurrence** (réutiliser une
  animation ailleurs avec un décalage).

### Son, caméra, import
Animation > Importer le son (WAV, MP3, FLAC, OGG) : forme d'onde dans la ligne de temps,
glissez sur la règle pour l'écouter. Animation > Caméra : cadre de l'export, travelling,
zoom. Animation > Importer : un GIF, WebP ou PNG animé devient un calque animé ; cochez
« Ajouter à l'image ouverte » pour l'ajouter à votre image au lieu d'en ouvrir une autre.

### Exporter
Animation > **Exporter l'animation…** : MP4 (H.264) pour tout le monde, WebM (avec
transparence), GIF ou WebP pour le web, planche de sprites pour un jeu, formats réseaux
(1:1, 9:16, 16:9, 4:5), flou de mouvement en option. L'export se fait en arrière-plan :
on peut continuer à travailler. « Montage… » assemble plusieurs fichiers (scènes).

### Si c'est lent
Bouton **1:1 / ½ / ¼** du transport : lecture en basse résolution (l'export reste en
pleine qualité). Le trait vert sous la règle montre les images déjà calculées.

Le mode BD (planches, cases, bulles) existe mais reste masqué dans cette version.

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
