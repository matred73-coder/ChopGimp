# Audit animation ChopGimp 4.6.1 — intuitif, efficace, léger

Date : 7 décembre 2026. Version testée : 4.6.1, flatpak branche « beta », configuration vierge,
banc graphique sans écran (1600×900, rendu logiciel). Aucune modification de code.

Méthode : un débutant qui ne lit pas le guide. Cinq scénarios joués en vrais gestes (souris,
clavier, captures relues), sur une image 1920×1080 (« 1080p ») et une A4 à 300 dpi
(2480×3508). Captures : `docs/dev/audit-4.6.1/`.

> Limites : les temps viennent d'un banc sans carte graphique. Les actions déclenchées à distance
> rendent la main avant la fin du dessin à l'écran : leurs temps sont des minima. La lenteur
> ressentie en A4 n'a pas pu être reproduite en secondes, mais la mémoire, elle, double (voir
> « Légèreté »). Une mesure sur le poste réel reste à faire.

---

## 1. Résumé en 5 lignes

1. **« Tout le calque bouge » est confirmé.** On ne peut pas animer un objet dessiné dans un
   calque. Pour s'en sortir, il faut une dizaine de gestes et quatre notions de GIMP (sélection,
   couper, coller flottant, « vers nouveau calque »).
2. **Le clavier trahit le débutant.** Après un clic dans la ligne de temps, la touche **M**
   (outil Déplacement) ouvre « Nouveau repère ». Les flèches ← → ne changent pas d'image quand
   le pointeur est sur le dessin : trois dessins ont fini sur la même image.
3. **Les menus sont trop profonds.** Le clic droit compte environ 33 entrées, dont 12 grisées, et
   il faut faire défiler la liste. « Pantin automatique » est tout en bas. Ajouter ▾ ouvre
   8 sous-menus.
4. **Il y a des échecs silencieux.** Le cycle de marche répond « aucun pantin trouvé » sur un
   pantin qui vient d'être créé : les noms « tronc » et « bras_d » ne sont pas reconnus, alors
   que le guide lui-même cite « tronc ». Dans les préréglages, un simple clic ne fait rien.
5. **Au repos, la ligne de temps est légère** (CPU ≈ 0,1 %). En revanche, en A4, la mémoire passe
   de 0,5 à 1 Go dès qu'un seul calque est animé.

---

## 2. Constats par scénario

Légende : **G** = gestes (clic, glisser ou touche) ; **H** = hésitation (où un débutant chercherait).

### Scénario 1 — Balle qui rebondit, image par image

| Étape | Geste réel | G | Constat |
|---|---|---|---|
| Afficher la ligne de temps | Fenêtres > Espace de travail > Animation | 3 | **H** : le débutant ouvre d'abord le menu **Animation**, qui ne propose ni la ligne de temps ni l'espace Animation (seulement : pelure, caméra, son, import, export). |
| Recadrer | (aucun) | 0 | Après le changement d'espace, l'image est **coupée** (pas d'ajustement automatique à la fenêtre). |
| Démarrer | « Dessin image par image » | 1 | Clair. 0,86 s (A4 et 1080p). |
| Dessiner l'image 1 | 1 trait | 1 | OK. |
| Nouvelle image | Alt+N | 1 | Rapide : ≈ 0,05 s (la première en A4 : 0,5 s). |
| Revenir à l'image précédente | ← avec le pointeur sur le dessin | 1 | **Échec** : rien ne change, et l'on dessine sur la mauvaise image (3 dessins superposés, 3 Ctrl+Z). ← → ne marchent que si la ligne de temps a le clavier. |
| Pelure d'oignon | (attendue) | 0 | **Pas visible par défaut** : on dessine à l'aveugle, sans voir l'image d'avant. |
| Aller à une image | clic sur la règle | 1 | OK, c'est le seul moyen fiable. |
| Allonger une image | glisser le bord de la cellule | 1 | La poignée **existe mais reste invisible** : le pointeur ↔ n'apparaît qu'au survol d'une zone de 2 à 3 px, dans des cellules de 16 px. Le résultat est juste (les images suivantes se décalent). |
| Lire | ▶ ou Espace | 1 | Fluide. CPU ≈ 12 % d'un cœur (1080p comme A4). |

Bilan : environ 12 gestes pour 4 images. Il y a deux pièges (le clavier et l'absence de pelure).
Le reste est satisfaisant.

### Scénario 2 — Personnage dessiné, un seul objet bouge (« élément dans le calque »)

Image : un personnage sur un seul calque, qui tient un ballon rouge.

| Étape | Geste réel | G | Constat |
|---|---|---|---|
| Animer | « Animer un calque » | 1 | **H** : le bouton ne dit pas *quel* calque sera animé. 6 propriétés se déplient (Position, Échelle, Rotation, Opacité, Pivot, Mode de fusion). |
| Aller à l'image 12 | clic sur la règle | 1 | OK. |
| Enregistrement | ● Enreg. | 1 | Le cadre rouge est clair. |
| Outil Déplacement | touche **M** | 1 | **Piège** : la ligne de temps avait le clavier, donc M ouvre la fenêtre « Nouveau repère ». |
| Outil Déplacement | clic dans la boîte à outils | 1 | — |
| Glisser le ballon | glisser | 1 | **Tout le personnage part avec le ballon** (capture 1). Une clé de Position est posée sur le calque entier. L'ancien cadre du calque reste affiché à sa place d'origine, ce qui ajoute à la confusion. |

**Comment s'en sortir aujourd'hui** (capture 2) : sélection elliptique (1), tracer autour du
ballon (1), Ctrl+X (1), Édition > Coller en place (2), Calque > Vers nouveau calque (2), outil
Déplacement (1), Sélection > Aucune (1), glisser (1). Cela fait **≈ 10 gestes et 4 notions**.
Le résultat présente trois défauts :
- le nouveau calque s'appelle « Copie de Personnage » et a **hérité de l'animation** du calque
  d'origine ;
- son **pivot et sa trajectoire sont dessinés loin du ballon**, hors de l'image : le pivot est
  calculé comme pour un calque de la taille de l'image. Bogue à confirmer ;
- un trou reste dans le dessin d'origine. C'est normal, mais rien ne l'annonce.

### Scénario 3 — Titre qui apparaît en fondu puis glisse

| Étape | Geste réel | G | Constat |
|---|---|---|---|
| Texte | T, clic, taper, Échap | 4 | Le texte fait 24 pt par défaut : il est **minuscule** sur une image 1920 px. Il n'apparaît pas dans la ligne de temps tant qu'il n'est pas animé. |
| Fondu | Ajouter ▾ > Préréglages | 2 | Ajouter ▾ contient 1 action et 8 sous-menus. **H** : faut-il passer par « Effets » ou par « Préréglages » ? |
| Choisir « Fondu entrant » | simple clic | 1 | **Rien ne se passe** : pas de bouton Appliquer, et la consigne est écrite en petit en bas (capture 3). |
| | double-clic | 1 | Le fondu est posé à **l'image courante** (12 → 18), et non au début. « Durée (images) : 0 » induit en erreur. |
| Glissement ensuite | Ajouter ▾ > Préréglages > double-clic | 4 | « Glissement depuis… » est une *entrée*. Aucun préréglage « glisser d'ici à là » après le fondu : il faut passer par Enreg. et Déplacement. |

Bilan : environ 12 gestes. Le résultat est juste, mais le geste n'a rien d'évident (double-clic
caché, point de départ = image courante).

### Scénario 4 — Pantin automatique qui marche

Image : un groupe « Bonhomme » qui contient tete, tronc, bras_g, bras_d, jambe_g, jambe_d.

| Étape | Geste réel | G | Constat |
|---|---|---|---|
| Sélectionner le groupe | panneau Calques | 1-3 | Dans l'espace Animation, le panneau Calques n'affiche plus que **≈ 1,5 ligne**. Le groupe n'est pas dans la ligne de temps. Les 3 gros boutons de départ ne proposent pas « Pantin ». |
| Pantin automatique | clic droit dans la grille > défiler > dernière entrée | 3 | Menu de **≈ 33 entrées**, dont 12 grisées (capture 4). |
| Message | fenêtre modale « 6 parties accrochées… » > Valider | 1 | Cette fenêtre bloque l'écran sans raison. |
| Cycle de marche | clic droit sur une partie > Automatismes > Cycle | 3 | La fenêtre est bonne (aperçu animé, réglages lisibles). |
| Appliquer | Appliquer | 1 | **« Calque seul : seul le corps bouge (aucun pantin trouvé) »** (capture 5). Seul le tronc rebondit. |

Cause (lecture du code `chopgimp_cycle_role`) : « tronc » n'est pas reconnu (la liste accepte
seulement torse, corps et buste), et les suffixes « _g » et « _d » non plus (seuls « gauche »,
« droit », « _l » et « _r » le sont). Le pantin automatique, lui, a bien accroché les 6 parties :
les deux fonctions ne reconnaissent donc pas les mêmes noms.

### Scénario 5 — Export MP4 puis GIF

| Étape | Geste réel | G | Constat |
|---|---|---|---|
| Ouvrir | Animation > Exporter l'animation… | 2 | La fenêtre est claire, en 5 étapes. |
| MP4 | Vidéo (choisi par défaut) > Exporter | 1 | ≈ 6 s pour 24 images en 1080p. Le fichier est valide (H.264 1920×1080, 24 images). |
| GIF | « Web » | 1 | **H** : « Web » produit du **WebP**, pas du GIF. |
| | Format ▾ > GIF animé > Exporter | 3 | ≈ 7 s. Le GIF reste en pleine taille (1920 px), sans aucune suggestion de réduction. |
| Retour | barre d'état | — | « Animation exportée » s'affiche avec une **icône ⚠**, et rien ne permet d'ouvrir le dossier. |

Les estimations de taille sont fausses : **GIF annoncé 8,3 Mo, réel 175 Ko ; MP4 annoncé 681 Ko,
réel 9 Ko**.

---

## 3. Légèreté (mesures)

**Barre de la ligne de temps : 22 commandes visibles.**
- 11 pour le transport et la lecture : début, clé précédente, image précédente, lire, arrêter,
  image suivante, clé suivante, fin, ⟳, ⇄, feuilleter ;
- Image (avec ±), temps, i/s (avec ±), ● Enreg., 1:1 ;
- + Calque ▾, Ajouter ▾, ◐, Affichage ▾ ;
- zoom (−, curseur, +).

À cela s'ajoutent 2 lignes fixes « Scènes » et « Repères (M) ». Chaque calque porte 6 pictogrammes
(▸ œil cadenas S ◇ ◎), et ses propriétés dépliées occupent 6 sous-lignes.

**Profondeur des menus.**
- Ajouter ▾ : 3 niveaux (Ajouter > Préréglages > double-clic) ;
- clic droit : environ 33 entrées, 12 grisées, à faire défiler, avec 2 niveaux (Automatismes > Cycle) ;
- l'infobulle de la grille (4 lignes) **réapparaît à chaque arrêt du pointeur** et cache les cellules.

**Mémoire et processeur** (processus ChopGimp, ligne de temps ouverte) :

| | 1080p | A4 300 dpi |
|---|---|---|
| Ouverture du personnage (2 calques) | 476 Mo | 516 Mo |
| + 1 calque animé, 1 clé | 551 Mo | **1 004 Mo** |
| Image par image, 7 images | 662 Mo | 890 Mo |
| CPU au repos | ≈ 0,1 % | 0,1 à 2 % (calcul en arrière-plan) |
| CPU pendant la lecture | ≈ 12-15 % d'un cœur | ≈ 12-15 % |
| Taille d'un calque (barre d'état) | 30 Mo | 125 Mo |
| « Mém. » après export | 1,4 Go | 1,4 Go |

Au repos, la ligne de temps ne coûte presque rien. Le poids vient des **calques pleine page**,
presque vides : en A4, chaque image ou copie pèse 125 Mo, même si elle ne contient qu'un ballon.

---

## 4. Propositions classées

Impact, effort et risque sont notés de 1 (faible) à 3 (fort). L'ordre suit le rapport impact /
effort.

| # | Proposition | Geste actuel → geste proposé | Impact | Effort | Risque |
|---|---|---|---|---|---|
| 1 | **« Animer la sélection »** (voir section 5, modèle A) | ≈ 10 gestes (couper, coller, vers calque…) → sélectionner l'objet puis bouton ou clic droit « Animer la sélection » (2 gestes) | 3 | 2 | 2 |
| 2 | **Déplacement + Enreg. avec une sélection active** : proposer de détacher l'objet au lieu de déplacer tout le calque | glisser = tout bouge → glisser dans la sélection = bandeau « Cet objet fait partie de « Personnage ». Le détacher pour l'animer seul ? [Détacher] » | 3 | 1 | 1 |
| 3 | **Clavier fiable** : ← → et M toujours dirigés là où le débutant les attend | M ouvre « Nouveau repère » → M = outil Déplacement partout ; repère = Maj+M. ← → changent d'image dès que la ligne de temps est ouverte et qu'un outil de dessin est actif (comme Krita) | 3 | 1 | 2 |
| 4 | **Pelure d'oignon active** à la création d'un calque image par image (1 image avant, réglable) | Alt+O à découvrir → visible d'emblée | 3 | 1 | 1 |
| 5 | **Pantin : reconnaître « tronc », « _g » et « _d »**, faire trouver au Cycle le groupe parent depuis n'importe quelle partie, et remplacer la fenêtre modale par la barre d'état | échec « aucun pantin » → la marche fonctionne | 3 | 1 | 1 |
| 6 | **Préréglages : un simple clic applique**, avec la durée réelle affichée (6 images et non « 0 ») et une option « au début du calque / ici » | double-clic caché → clic | 2 | 1 | 1 |
| 7 | **Boutons qui nomment leur cible** : « Animer « Personnage » », et une ligne permanente « + Animer un calque… » en bas de la liste (le départ ne disparaît plus) | bouton de départ introuvable → toujours en bas de la liste | 2 | 1 | 1 |
| 8 | **Menu Animation** : en tête, « Ligne de temps / Espace Animation » ; ajustement automatique de l'image après le changement d'espace ; panneau Calques d'au moins 4 lignes | 3 clics par Fenêtres → 1 clic dans Animation | 2 | 1 | 1 |
| 9 | **Clic droit allégé** : masquer les entrées grisées, et un menu différent selon l'endroit cliqué (cellule, clé, zone vide) ; « Pantin » en tête quand un groupe est sélectionné | 33 entrées → 10 à 12 | 2 | 2 | 1 |
| 10 | **Propriétés « utiles d'abord »** (comme la touche U d'After Effects) : ne déplier que Position (ou les propriétés déjà animées), avec Pivot et Mode de fusion sous « Plus… » | 6 sous-lignes → 1 à 3 | 2 | 1 | 1 |
| 11 | **Poignée de durée visible** : un trait au bout de chaque cellule au survol, et un zoom par défaut « Ajuster » quand la séquence est courte | poignée invisible de 2 px → poignée visible de 6 px | 2 | 1 | 1 |
| 12 | **Export** : un choix « GIF » dans « Pour quoi faire ? » (et « Web (WebP) » dit clairement), une proposition de 50 % pour un GIF de plus de 1000 px, une estimation calculée sur quelques images réelles ou retirée, une icône ✓ et un bouton « Ouvrir le dossier » | 4 gestes pour un GIF → 2 | 2 | 1 | 1 |
| 13 | **A4 plus léger** : rogner automatiquement chaque nouvelle image ou partie à son dessin (la commande « Rogner les images à leur dessin » existe déjà, grisée et cachée), et lecture en ½ par défaut au-delà de 4 Mpx | 125 Mo par image → quelques Mo | 3 | 2 | 2 |
| 14 | **Bogues d'affichage** : pivot et trajectoire d'un petit calque dessinés hors de l'objet ; ancien cadre du calque laissé en place après le déplacement | — | 2 | 1 | 1 |
| 15 | **Copie d'un calque animé** : demander « Garder l'animation ? » et nommer « Élément de Personnage » | hérite sans prévenir → choix | 1 | 1 | 1 |

---

## 5. « Élément dans un calque » : trois modèles

Le besoin : *« je veux que le ballon bouge, pas tout le personnage »*. Comparaison avec les
logiciels de référence :
- **Adobe Animate** : on sélectionne le dessin, puis F8 « Convertir en symbole » ; le symbole a
  sa propre interpolation ;
- **Toon Boom Harmony et Storyboard Pro** : chaque partie mobile vit sur son propre calque
  (souvent rattaché à un « peg » parent qui le fait suivre) ; on peut couper une sélection vers
  un nouveau calque ;
- **Procreate Dreams** : chaque élément est une piste ; on anime la piste ;
- **After Effects** : un calque par élément ; les propriétés se déplient sous chaque calque ;
  les masques animés servent aux effets, pas à déplacer un morceau.

Aucun de ces logiciels n'anime « un bout de pixels » à l'intérieur d'un calque sans le séparer.
Tous séparent l'objet, d'une manière ou d'une autre.

### Modèle A — « Détacher en élément animé » (à la façon d'Animate F8, recommandé)
Geste : on entoure l'objet (lasso, ellipse ou baguette), puis **« Animer la sélection »**
(bouton, clic droit, ou proposition automatique de l'outil Déplacement en Enreg.). ChopGimp :
- coupe les pixels vers un nouveau calque **rogné à l'objet**, nommé « Élément 1 », placé juste
  au-dessus et **rattaché au calque d'origine** : si le personnage bouge, le ballon suit ;
- met le pivot au centre de l'objet et pose une première clé ;
- annonce le trou : « Le dessin d'origine garde un trou à cet endroit », avec une option
  « Laisser une copie dessous ».

- Avantages : 2 gestes ; reprend l'existant (calques, accroche parent du pantin, clés) ; léger
  (calque rogné) ; même idée que chez Animate et Toon Boom.
- Inconvénients : le dessin est découpé (trou à reboucher à la main s'il faut voir derrière) ;
  multiplication des calques si l'on détache beaucoup.
- Effort moyen, risque faible : c'est un enchaînement de fonctions déjà présentes.

### Modèle B — « Zone animée » non destructive (masque mobile dans le calque)
L'objet reste dans le calque. On définit une zone (sélection enregistrée) qui reçoit sa propre
sous-piste Position / Rotation sous la ligne du calque.

- Avantages : rien n'est découpé ; on peut changer la zone après coup.
- Inconvénients : il faut quand même dessiner ce qui apparaît derrière ; deux notions à expliquer
  (calque et zone) ; rendu plus lourd (chaque image recalcule la découpe) ; il faut gérer les
  chevauchements ; aucun logiciel de référence ne procède ainsi. Effort fort, risque fort.

### Modèle C — « Partie mobile » dès le dessin (à la façon de Toon Boom / Dreams)
Sur la ligne d'un calque animé, un bouton **« + Partie »** crée un sous-calque vide déjà
rattaché, où l'on dessine le bras ou l'objet. C'est l'habitude des pros : on prévoit les parties
mobiles.

- Avantages : pas de trou ; propre ; mène naturellement au pantin.
- Inconvénients : ne sauve pas un dessin déjà fait d'un seul bloc ; le débutant doit anticiper.
- Effort faible, risque faible.

### Recommandation
**A, complété par C.** A répond à l'irritant tel qu'il est vécu (« j'ai déjà dessiné, je veux que
ça bouge »). C apprend la bonne habitude pour la suite. Les deux réutilisent l'accroche parent
du pantin, ce qui ajoute peu de code. B est à écarter : trop coûteux pour un gain que les
logiciels de référence n'offrent pas. Il faut aussi brancher la proposition n° 2 (Déplacement +
sélection → « Détacher ? ») : c'est là que le débutant tombe sur le problème.

---

## 6. Ce qu'on peut supprimer ou masquer

| Élément | Action proposée | Pourquoi |
|---|---|---|
| ⇄ aller-retour, Feuilleter, ■ Arrêter, clé précédente / suivante | Les déplacer dans Affichage ▾ ou un « … » (les raccourcis restent) | Peu utiles pour un débutant ; la barre passe de 22 à ≈ 14 commandes |
| 1:1 (résolution de lecture) | Réglage automatique (½ au-delà de 4 Mpx), le choix restant dans Affichage ▾ | Personne ne le comprend sans infobulle |
| Lignes « Scènes » et « Repères (M) » | Les masquer tant qu'il n'existe ni scène ni repère | Deux lignes vides en permanence |
| Pivot, Mode de fusion (sous-lignes) | Les ranger sous « Plus… » | Rarement animés |
| Entrées grisées du clic droit | Les masquer | 12 lignes inutiles sur 33 |
| Infobulle de 4 lignes de la grille | Ne l'afficher que les 3 premières fois, ou au survol d'un « ? » | Elle cache les cellules à chaque pause |
| Fenêtre modale « Pantin : 6 parties » | Message dans la barre d'état | Clic inutile |
| Export : Flou de mouvement, Sous-images, Obturation | Les ranger dans « Avancé » | Réglages d'expert |
| Pictogramme « S » (solo) et ◎ sur chaque ligne | Ne les afficher qu'au survol de la ligne | 6 pictogrammes par ligne, c'est chargé |

---

## 7. Captures

1. `audit-4.6.1/1-tout-le-calque-bouge.png` : on glisse le ballon, tout le personnage part.
   L'ancien cadre reste affiché.
2. `audit-4.6.1/2-contournement-pivot-decale.png` : ballon détaché à la main ; pivot et
   trajectoire dessinés hors de l'objet.
3. `audit-4.6.1/3-prereglages-double-clic.png` : liste des préréglages, « Durée 0 », double-clic
   obligatoire.
4. `audit-4.6.1/4-menu-clic-droit-33-entrees.png` : clic droit dans la grille, entrées grisées,
   défilement.
5. `audit-4.6.1/5-cycle-aucun-pantin-trouve.png` : cycle de marche, « aucun pantin trouvé »
   juste après « Pantin automatique ».

(Une sixième capture, la touche M qui ouvre « Nouveau repère », a été perdue au nettoyage du
banc. Le constat est confirmé par le code : `chopgimp-timeline.c`, `GDK_KEY_m` dans
`grid_key`, et la grille prend le clavier au clic.)
