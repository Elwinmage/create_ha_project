#!/bin/bash

# --- Configuration ---
# Répertoire du dépôt Git (par défaut le dossier courant ".")
REPO_DIR="${1:-.}"

# On récupère le chemin absolu pour extraire proprement le nom du dossier
ABS_REPO_DIR=$(cd "$REPO_DIR" && pwd)

# Extraction du nom du dossier (ex: /home/user/mon-projet -> mon-projet)
FOLDER_NAME=$(basename "$ABS_REPO_DIR")

# Nom de l'archive basé sur le nom du dossier
OUTPUT_ARCHIVE="${FOLDER_NAME}.tgz"

# --- Vérifications ---
if [ ! -d "$ABS_REPO_DIR" ]; then
    echo "Erreur : Le dossier '$REPO_DIR' n'existe pas."
    exit 1
fi

echo "Dépôt à archiver : $FOLDER_NAME"
echo "Création de l'archive : $OUTPUT_ARCHIVE..."

# --- Création de l'archive avec tar ---
# -C permet de se placer dans le dossier pour éviter d'inclure les chemins absolus
tar --exclude='.git' \
    --exclude='*.png' \
    --exclude='*.jpg' \
    --exclude='*.jpeg' \
    --exclude='*.gif' \
    --exclude='*.xcf' \
    --exclude='*.webp' \
    --exclude='*.mp4' \
    --exclude='*.mov' \
    --exclude='*.avi' \
    --exclude='*.mkv' \
    --exclude='node_modules' \
    --exclude='dist' \
    --exclude='reports' \
    -czf "$OUTPUT_ARCHIVE" -C "$ABS_REPO_DIR" .

# Vérification du résultat
if [ $? -eq 0 ]; then
    echo "Succès ! L'archive a été créée avec succès : $(pwd)/$OUTPUT_ARCHIVE"
else
    echo "Une erreur est survenue lors de la création de l'archive."
    exit 1
fi
