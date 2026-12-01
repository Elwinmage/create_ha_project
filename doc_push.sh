#!/usr/bin/env bash
set -u

# Dossier racine à parcourir (dossier courant par défaut, ou chemin passé en argument)
ROOT_DIR="${1:-.}"

# Profondeur maximale de recherche (1 = sous-dossiers directs uniquement)
MAX_DEPTH="${2:-2}"

while IFS= read -r -d '' git_dir; do
  repo_dir="$(dirname "$git_dir")"
  echo "=== Dépôt détecté : $repo_dir ==="

  # Vérifie s'il y a des modifications ou des fichiers non suivis
  if [[ -n "$(git -C "$repo_dir" status --porcelain)" ]]; then
    if git -C "$repo_dir" add . \
       && git -C "$repo_dir" commit -am "Update doc" \
       && git -C "$repo_dir" push; then
      echo "OK : $repo_dir mis à jour."
    else
      echo "ERREUR : échec sur $repo_dir (conflit, branche distante ou authentification)." >&2
    fi
  else
    echo "Rien à commiter dans $repo_dir."
  fi
done < <(find "$ROOT_DIR" -maxdepth "$MAX_DEPTH" -name ".git" -type d -print0)
