#!/usr/bin/env bash
# fixup-themes.sh — range les changements non commités de build/gimp-src dans
# leurs thèmes T01…T23 (un « git commit --fixup » par thème, d'après
# docs/dev/patchs-4.2-fichiers.tsv), puis replie le tout par rebase autosquash
# sur GIMP_3_2_8. Un fichier sans thème arrête le script (à ajouter au TSV).
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
TSV="$ROOT/docs/dev/patchs-4.2-fichiers.tsv"
cd "$ROOT/build/gimp-src"

git checkout -q -- pdb/enums.pl 2>/dev/null || true   # réécrit par la compilation

mapfile -t files < <( { git diff --name-only; git ls-files --others --exclude-standard -- app libgimp* pdb plug-ins; } | sort -u)
[ ${#files[@]} -gt 0 ] || { echo "Rien à ranger."; exit 0; }

declare -A par_theme
for f in "${files[@]}"; do
  t=$(awk -F'\t' -v f="$f" '$1==f{print $2; exit}' "$TSV")
  [ -n "$t" ] || { echo "SANS THEME: $f"; exit 1; }
  par_theme[$t]+="$f "
done

for t in $(printf '%s\n' "${!par_theme[@]}" | sort); do
  cible=$(git log --format='%H %s' GIMP_3_2_8..HEAD | awk -v t="$t" '$3==t":" && !f{print $1; f=1}')
  [ -n "$cible" ] || { echo "Commit du thème $t introuvable"; exit 1; }
  echo "$t: ${par_theme[$t]}"
  # shellcheck disable=SC2086
  git add -- ${par_theme[$t]}
  git -c user.name=ChopGimp -c user.email=mathieu.redon@proton.me commit -q --fixup "$cible"
done

GIT_SEQUENCE_EDITOR=: git -c user.name=ChopGimp -c user.email=mathieu.redon@proton.me \
  rebase -q -i --autosquash GIMP_3_2_8
git status --short | grep -v '^?? style' || true
