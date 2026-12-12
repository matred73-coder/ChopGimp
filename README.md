# ChopGimp

**GIMP 3.2.8 recompilé pour se manier comme Photoshop et Illustrator**, tout en
français, sous Linux et Windows.

> **Version actuelle : 4.5.10** — [Télécharger](https://github.com/matred73-coder/ChopGimp/releases/latest)

Ce n'est pas un thème ni un pack de raccourcis : le code de GIMP est modifié, puis
complété par des greffons, des thèmes et des données propres à ChopGimp. Le logiciel
reste **libre (GPL-3.0-ou-ultérieure)** et garde le format **XCF** : un fichier
ChopGimp s'ouvre dans un GIMP standard, qui y voit les pixels rendus.

## Installer

Téléchargez le fichier voulu dans la
[**dernière version**](https://github.com/matred73-coder/ChopGimp/releases/latest) :

| Fichier | Système | Installation |
|---|---|---|
| `ChopGimp-4.5.10.flatpak` | Linux | `flatpak install --user ChopGimp-4.5.10.flatpak` |
| `chopgimp-4.5.10-setup.exe` | Windows 10 / 11 | Double-clic |
| `ChopGimp-4.5.10-portable.zip` | Windows | À décompresser, sans installation |

- ChopGimp s'installe **à côté de GIMP** sans le toucher ; sa configuration est
  séparée.
- **Mises à jour** : Aide > Rechercher une mise à jour (vérification automatique au
  plus une fois par jour, sans donnée personnelle envoyée).
- **Parc de postes** : dépôt Flatpak privé avec mises à jour automatiques, voir
  [`docs/DEPLOIEMENT.md`](docs/DEPLOIEMENT.md).

## Ce que ChopGimp apporte

- **Interface Photoshop** : raccourcis et gestes (V, Ctrl+T, Espace, Alt+clic droit
  pour la taille du pinceau…), boîte à outils par familles, barre d'options,
  menus dans l'ordre de Photoshop, magnétisme avec interrupteur général, mode Toile,
  recherche universelle (Ctrl+F), écran d'accueil.
- **Calques** : styles de calque non destructifs (ombres, lueurs, biseau, contour…),
  calques de réglage et de remplissage, objets dynamiques, compositions de calques.
  Fusionner les calques sélectionnés (Ctrl+E), grouper (Ctrl+G), supprimer les
  calques masqués.
- **Vectoriel façon Illustrator** : calques vectoriels à objets indépendants,
  Sélection et Sélection directe, Pathfinder, Bâtisseur de formes, Plume, Courbure,
  Largeur, Pinceau goutte, effets vivants, panneau Aspect, Symboles, Peinture
  dynamique, plans de travail, grille de perspective.
- **Vectoriser** : potrace, autotrace et depixelize, 13 préréglages façon
  Illustrator, résultat modifiable.
- **Texte** : texte de point ou de paragraphe, sélecteur de polices, panneaux
  Caractère et Paragraphe, orthographe française.
- **Peinture** : Pinceau mélangeur (Huile, Acrylique, Gouache, Aquarelle…),
  stabilisateur, texture de papier, 57 brosses libres.
- **Retouche** : Camera Raw, remplissage d'après le contenu, IA hors ligne
  (sélection du sujet, suppression de l'arrière-plan, agrandissement) — les images ne
  quittent pas l'ordinateur.
- **Impression** : mode CMJN avec profils ECI, export PDF/X pour l'imprimeur, fond
  perdu et traits de coupe, Fichier > Préparer des PDF… (traitement par lots).
- **Fichiers** : PSD en import et export avancés, PDF / AI / EPS / SVG en objets
  modifiables, export pour le web, enregistrement automatique et récupération.

Tout est expliqué, tâche par tâche, dans le
[**guide de l'utilisateur**](docs/GUIDE.md).

## Raccourcis principaux

| Raccourci | Action |
|---|---|
| V / A | Sélection / Sélection directe |
| P / U / T | Plume / Forme / Texte |
| B / E / G | Pinceau / Gomme / Dégradé |
| L / M / W | Lasso / Rectangle de sélection / Baguette magique |
| H / R / Espace | Main / Rotation de la vue / Main temporaire |
| Ctrl+T | Transformation manuelle |
| Ctrl+E | Fusionner les calques sélectionnés |
| Ctrl+G / Ctrl+Maj+G | Grouper / Dissocier |
| Ctrl+Z / Ctrl+Maj+Z | Annuler / Rétablir |
| Alt+clic droit glissé | Taille et dureté du pinceau |
| Ctrl+F | Recherche universelle |
| Ctrl+Maj+F | Mode Toile |

La liste complète est dans Édition > Raccourcis clavier et dans le
[guide](docs/GUIDE.md#6-raccourcis-clés).

## En cas de problème

- Chaque nouveauté peut se couper par un
  [interrupteur `CHOPGIMP_*`](docs/INTERRUPTEURS.md).
- Un rapport de plantage est enregistré automatiquement (voir le guide).
- Les grandes étapes sont dans [`docs/HISTORIQUE.md`](docs/HISTORIQUE.md) ; le détail
  de chaque version est dans
  [`docs/SUIVI.md`](docs/SUIVI.md).

## Pour les développeurs

Compilation, tests et organisation du dépôt :
[`docs/dev/COMPILER.md`](docs/dev/COMPILER.md). Windows :
[`docs/COMPILATION-WINDOWS.md`](docs/COMPILATION-WINDOWS.md).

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
