# ChopGimp 4.5.0 — vectoriel façon Illustrator (plan complet)

Demande de l'utilisateur (2026-12-01) : « fais tout » (approche A + B + C validée, plus D à G).
Constats de départ : conversion à valider au premier objet ; impossible d'envoyer un objet
vers un autre calque ; Zigzag (ancien greffon) appliqué à tout le calque au lieu de l'objet.
Cases : [ ] à faire, [~] codé, [x] testé.

## A. Calques et objets
- [x] A1 Plus de conversion à valider : tout calque vectoriel contient des objets dès sa création ; anciens fichiers lus tels quels
- [~] A2 Objets dans le panneau Calques, dépliables sous leur calque : œil, verrou, renommer, groupes (lot 1 : bande « Objets » sous la liste gardée — les lignes de la liste GIMP sont des calques ; pas d'imbrication ; lot 4 : bande en retrait sous le calque, barre à sa couleur, « Objets de « Calque » », suit le calque principal, `CHOPGIMP_NO_STRIP_INDENT` ; imbrication jugée non sûre, raisons dans SUIVI 4.5.0)
- [x] A3 Glisser un objet d'un calque à l'autre (et réordonner) dans le panneau Calques
- [x] A4 Carré de sélection (Illustrator) à droite du calque : le glisser envoie la sélection vers un autre calque
- [x] A5 Vecteur > Envoyer vers le calque ▸ ; Nouveau calque avec la sélection (fenêtre « Envoyer vers le calque… » au lieu d'un sous-menu dynamique)
- [x] A6 Ctrl+X / Ctrl+V dans le calque actif ; Ctrl+Maj+V coller sur place

## B. Sélection
- [x] B1 Sélection d'objets sur plusieurs calques à la fois (clic, Maj, rectangle) : déplacer, aligner, grouper ensemble ; lot 4 : styles (barre, PP/AP, Aspect, styles graphiques, opacité / mode de la bande, effets) sur tous les calques, une étape (`chopgimp_vobjects_style_layers`) (lot 3 : calques sélectionnés de GIMP + sélection d'objets par calque, calque « principal » pour les panneaux ; `chopgimp_vobjects_get_multi` ; outil Sélection seulement, pas la Sélection directe ; CHOPGIMP_NO_VMULTI=1)
- [x] B2 Le calque actif suit l'objet cliqué (clic dans le vide : tout désélectionné, le calque reste)

## C. Effets
- [x] C1 Un seul système : effets vivants par objet (Zigzag, Rugosité, Ondulation, Torsion, Contracter/Dilater, Flèches…) sur la sélection (ou tout le calque sans sélection) (lot 2 : `app/path/chopgimp-vfx.c`, `o->lpe` de chaque objet ; l'ancien parasite de calque `chopgimp-lpe` passe dans les objets à la 1re modification ; Flèches / Contour intérieur-extérieur = réglages du contour de chaque objet)
- [x] C2 Panneau Aspect : liste des effets de l'objet (modifier, masquer, réordonner, supprimer) (lignes « fx … » + bouton « fx ▾ », fenêtre de réglages avec aperçu `app/widgets/chopgimp-effect-dialog.c`)
- [x] C3 Décomposer l'aspect (effet figé en tracé) (Vecteur > Effets, « fx ▾ » du panneau Aspect)
- [~] C4 L'ancien greffon « tout le calque » retiré du menu ; anciens fichiers toujours lus (menu à vérifier après `make build`)

## D. Travailler les objets
- [x] D1 Mode isolation (double-clic groupe / objet, reste voilé de blanc — lot 4, `CHOPGIMP_NO_WHITE_VEIL` —, Échap) (lot 3 : objet isolé = donnée du calque, « Isolation : … » dans la barre d'état, double-clic dehors ; CHOPGIMP_NO_VISOLATE=1)
- [x] D2 Sélectionner > Même (fond, contour, épaisseur, aspect, opacité, mode) ; Ctrl+Alt+clic objet dessous ; objet suivant dessus / dessous (à travers les calques)
- [x] D3 Dessiner à l'intérieur / derrière (lot 4 : `chopgimp_vobjects_draw_target`, liste « Dessin » de la barre d'options, Vecteur > Mode de dessin, Maj+D, coins autour de l'objet visé)
- [x] D4 Modification globale (objets identiques) (lot 4 : `chopgimp_vobjects_global_edit`, fenêtre même forme / taille / aspect, tolérance, calque / document ; pas de rotation ni symétrie)

## E. Aspect et effets
- [x] E1 Effets d'image par objet : ombre portée, lueur externe / interne, flou, biseau (`o->rfx`, élément `<rfx>`, rendu `app/path/chopgimp-vrfx.c` dans le cache de l'objet ; export SVG : ignorés ; CHOPGIMP_NO_RFX=1)
- [x] E2 Panneau Styles graphiques (aspects enregistrés, un clic, partagés entre documents) (`<gimpdir>/chopgimp-graphic-styles.xml`, 6 styles d'usine)
- [x] E3 Opacité et mode de fusion par objet, réglables dans le panneau Calques

## F. Voir et naviguer
- [~] F1 Couleur de calque : sélection tracée dans la couleur du calque (outil Sélection ; CHOPGIMP_NO_LAYER_COLOR=1)
- [~] F2 Vue tracés (Ctrl+Alt+Maj+Y : Ctrl+Alt+Y = Pathfinder soustraire) (`app/display/chopgimp-outline-view.c`, par fenêtre, écran seulement)
- [x] F3 Recherche / filtre dans le panneau Calques

## G. Échanges
- [x] G1 Glisser des objets d'un document à l'autre ; coller depuis Illustrator / Inkscape dans le calque voulu (lot 4 : cible `CHOPGIMP_VOBJECT_XML` vers canevas, liste des calques, bande « Objets » d'un autre document ; SVG glissé sur le canevas en objets ; Ctrl+V dans le calque actif vérifié)

## Fin
- [~] Tests automatiques de chaque point, build, banc graphique (dont démarrage avec menus), docs (lot 4 : tests et docs faits, banc graphique du mode de dessin et du voile ; reste `make build` et les tests de menus qui lisent les menus installés)
- [ ] Revue, nettoyage
