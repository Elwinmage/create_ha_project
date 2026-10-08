#!/bin/bash

# --- Vérification des arguments ---
if [ $# -lt 1 ]; then
    echo "Usage: $0 <dossier1> [dossier2 ...]"
    exit 1
fi

# Exclusions communes à tous les dépôts
EXCLUDES=(
    --exclude='.git'
    --exclude='*.png'
    --exclude='*.jpg'
    --exclude='*.jpeg'
    --exclude='*.gif'
    --exclude='*.xcf'
    --exclude='*.webp'
    --exclude='*.mp4'
    --exclude='*.mov'
    --exclude='*.avi'
    --exclude='*.mkv'
    --exclude='node_modules'
    --exclude='dist'
    --exclude='reports'
)

# --- Boucle sur chaque dossier passé en argument ---
for REPO_DIR in "$@"; do
    echo "--------------------------------------------------"

    # Vérification de l'existence du dossier
    if [ ! -d "$REPO_DIR" ]; then
        echo "Erreur : Le dossier '$REPO_DIR' n'existe pas. Ignoré."
        continue
    fi

    # Chemin absolu et nom du dossier
    ABS_REPO_DIR=$(cd "$REPO_DIR" && pwd)
    FOLDER_NAME=$(basename "$ABS_REPO_DIR")
    OUTPUT_ARCHIVE="${FOLDER_NAME}.tgz"

    echo "Dépôt à archiver : $FOLDER_NAME"
    echo "Création de l'archive : $OUTPUT_ARCHIVE..."

    # Création de l'archive tar
    tar "${EXCLUDES[@]}" -czf "$OUTPUT_ARCHIVE" -C "$ABS_REPO_DIR" .

    # Vérification du résultat
    if [ $? -eq 0 ]; then
        echo "Succès ! Archive créée : $(pwd)/$OUTPUT_ARCHIVE"
    else
        echo "Erreur lors de la création de l'archive pour '$FOLDER_NAME'."
    fi
done

echo "--------------------------------------------------"
echo "Traitement terminé !"
