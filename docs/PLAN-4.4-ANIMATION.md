# ChopGimp 4.4.0 — plan complet animation et BD

Demande de l'utilisateur (2026-11-30) : « tu fais tout et proprement, tu codes d'abord ».
Cases cochées au fur et à mesure ([~] = codé, à compiler et tester ; [x] = testé) ; rien n'est écarté sans le dire.

## Déjà fait (4.4.0, testé : 325 tests OK)

- Calques animés, clés, lecture, pelure d'oignon, mouvement interpolé, panneau Animation.
- Menus Animation et BD de premier niveau, raccourcis.
- Export GIF / WebP / APNG / PNG / MP4 H.264 / MP4 AV1 / WebM VP9 / WebM AV1 (GStreamer).
- Import GIF / WebP / séquence.
- BD : planche, cases, Cutteur avec gouttière, bulles, onomatopées, lettrage, encrage, export PDF / CBZ / PNG / webtoon.

## À faire — mouvement et pantin

- [~] A1 Pivot placé d'un clic sur l'image, visible
- [~] A2 Pantin articulé : parent par calque, rotations en chaîne
- [~] A3 Os : articulations sur un calque d'un seul morceau, pliage doux
- [~] A4 Animer à la souris : outil Animation, clé auto (déplacer, tourner, échelle)
- [~] A5 Trajectoire, pivots, os dessinés sur l'image (écran seulement)
- [~] B7 Courbes de vitesse (Bézier par clé) + éditeur
- [~] B8 Trajectoire courbe, modifiable sur l'image
- [~] B9 Suivre un tracé vectoriel (orienter selon la courbe)
- [~] B10 Animer les effets (propriétés des filtres du calque) entre des clés
- [~] B11 Caméra animée (cadre exporté)
- [~] B12 Copier / coller une pose, pose en miroir
- [~] B13 Calques de substitution (bibliothèque : bouches, mains…)
- [~] B14 Pantin automatique depuis les calques

## À faire — ligne de temps et dessin

- [~] A6 Sélection multiple de clés, déplacement groupé, œil et verrou par ligne
- [~] A7 Pelure d'oignon par dessins ou par images
- [~] B1 Calque de brouillon d'animation (non exporté)
- [~] B2 Feuilletage
- [~] B3 Pelure de référence épinglée
- [~] B4 Exposition en 1 / en 2 / en 3
- [~] B5 Types de clés (clé, extrême, rupture, intervalle)
- [~] B6 Inverser, répéter, aller-retour d'une plage
- [ ] B15 Piste son (forme d'onde, lecture, export vidéo)
- [~] B16 Lecture en cache (fluide, indicateur)
- [~] B17 Scènes (plages nommées, réordonnables, export)
- [~] B19 Marges de sécurité à l'écran

## À faire — export / import

- [ ] A8 Import des PNG animés
- [ ] B18 Planche de sprites (+ JSON), formats réseaux sociaux (1:1, 9:16, 16:9, 4:5)
- [ ] Caméra, son, scènes et calques de brouillon pris en compte à l'export

## À faire — BD

- [ ] A9 Queue des bulles réglable à la souris
- [ ] B20 Ordre de lecture des bulles (affiché, vérifié, rangé)
- [ ] B21 Perspective par case
- [ ] B22 Couverture : 1re, dos (épaisseur selon les pages), 4e
- [ ] B23 Chemin de fer : vignettes des planches, réordonner

## Fin

- [ ] Tests automatiques de chaque point, build, banc graphique, docs (SUIVI, README, GUIDE)
- [ ] Revue, nettoyage, optimisation
