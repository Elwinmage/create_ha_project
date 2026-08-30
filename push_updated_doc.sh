#!/bin/bash

# Interrompt le script en cas d'erreur de commande basique
set -e

# Codes de couleurs ANSI
RED='\033[0;31m'
NC='\033[0m' # No Color / Réinitialisation

# 1. Lancement des scripts Python
SCRIPTS_DIR="reeftank/scripts"
for script in "gen_ecosystem.py" "gen_site.py"; do
    SCRIPT_PATH="$SCRIPTS_DIR/$script"
    if [ -f "$SCRIPT_PATH" ]; then
        echo "Exécution de $SCRIPT_PATH..."
        python3 "$SCRIPT_PATH"
    else
        echo -e "${RED}Erreur : Le script $SCRIPT_PATH est introuvable.${NC}" >&2
        exit 1
    fi
done

# Désactivation de 'set -e' pour gérer la boucle et les erreurs manuellement
set +e

# 2. Parcours des dépôts Git
for dir in */; do
    if [ -d "$dir/.git" ]; then
        echo "========================================"
        echo "Vérification de : $dir"

        (
            cd "$dir" || exit 1

            # Récupération de tous les fichiers modifiés, indexés ou non suivis
            CHANGED_FILES=$(git status --porcelain | awk '{print $2}')

            if [ -n "$CHANGED_FILES" ]; then
                INVALID_FILES=()

                # Vérification de l'extension de chaque fichier
                while IFS= read -r file; do
                    if ! echo "$file" | grep -iE '\.(md|png|jpg|jpeg|gif|svg|webp)$' > /dev/null; then
                        INVALID_FILES+=("$file")
                    fi
                done <<< "$CHANGED_FILES"

                # Si des fichiers non autorisés sont trouvés
                if [ ${#INVALID_FILES[@]} -gt 0 ]; then
                    echo -e "${RED}--> ERREUR : Des fichiers non autorisés ont été modifiés/ajoutés dans $dir :${NC}" >&2
                    for invalid_file in "${INVALID_FILES[@]}"; do
                        echo -e "${RED}    - $invalid_file${NC}" >&2
                    done
                    echo -e "${RED}--> Seuls les fichiers .md et les images sont autorisés.${NC}" >&2
                    exit 1
                fi

                echo "--> Modifications autorisées détectées. Traitement en cours..."
                git add .
                git commit -m "update Doc"
                git push
            else
                echo "--> Aucun changement détecté."
            fi
        )

        # Si le subshell s'est terminé avec une erreur (exit 1), interruption du script principal
        if [ $? -ne 0 ]; then
            echo -e "${RED}Arrêt du script suite à des erreurs de validation.${NC}" >&2
            exit 1
        fi
    fi
done

echo "========================================"
echo "Terminé !"
