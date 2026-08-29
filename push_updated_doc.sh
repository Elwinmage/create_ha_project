#!/bin/bash

# Parcourt tous les sous-dossiers du répertoire courant
for dir in */; do
    # Vérifie si le sous-dossier est un dépôt Git
    if [ -d "$dir/.git" ]; then
	echo "========================================"
	echo "Vérification de : $dir"

	# Se déplace dans le sous-dossier
	cd "$dir" || continue

	# Vérifie s'il y a des modifications locales sur des fichiers suivis
	if ! git diff --quiet || ! git diff --cached --quiet; then
	    echo "--> Modifications détectées. Traitement en cours..."
	    git commit -am "update Doc"
	    git push
	else
	    echo "--> Aucun changement détecté."
	fi

	# Retourne au dossier parent
	cd ..
    fi
done

echo "========================================"
echo "Terminé !"

