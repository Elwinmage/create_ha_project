import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.request import urlopen

META_JSON_URL = "https://raw.githubusercontent.com/Templarian/MaterialDesign/master/meta.json"

# Codes de couleur ANSI
GREEN = "\033[92m"
RED = "\033[91m"
RESET = "\033[0m"

def get_git_root():
    """Trouve la racine du projet git courant."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=True
        )
        return Path(result.stdout.strip())
    except subprocess.CalledProcessError:
        return Path.cwd()

def load_valid_mdi_icons(verbose):
    """Télécharge et extrait la liste de toutes les icônes MDI valides depuis GitHub."""
    if verbose:
        print("Téléchargement du référentiel officiel des icônes MDI (meta.json)...")
    try:
        with urlopen(META_JSON_URL) as response:
            data = json.loads(response.read().decode("utf-8"))
            return {item["name"] for item in data}
    except Exception as e:
        print(f"{RED}[ERREUR]{RESET} Impossible de télécharger le fichier meta.json : {e}")
        return set()

def check_files_in_dir(root_dir, valid_icons, verbose):
    valid_extensions = {".py", ".json", ".ts"}
    mdi_pattern = re.compile(r'mdi:([a-z0-9-]+)')
    anomalies = []
    project_name = root_dir.name

    if verbose:
        print(f"\nAnalyse du projet : {project_name} ({root_dir})")
        print("-" * 50)

    for path in root_dir.rglob("*"):
        # Ignorer les dossiers cachés (.git, etc.) et node_modules
        if any(part.startswith('.') or part == 'node_modules' for part in path.parts):
            continue

        if path.is_file() and path.suffix in valid_extensions:
            try:
                content = path.read_text(encoding="utf-8")
                matches = mdi_pattern.findall(content)
                
                for icon_name in matches:
                    rel_path = path.relative_to(root_dir)
                    if icon_name not in valid_icons:
                        anomalies.append({
                            "icon": f"mdi:{icon_name}",
                            "file": str(rel_path)
                        })
                        if verbose:
                            print(f"[{RED}INVALIDE{RESET}] mdi:{icon_name} dans {rel_path}")
                    elif verbose:
                        print(f"[{GREEN}OK{RESET}] mdi:{icon_name} ({rel_path})")
            except Exception as e:
                print(f"[{RED}ERREUR{RESET}] Lecture impossible pour {path}: {e}")

    return anomalies, project_name

def main():
    parser = argparse.ArgumentParser(description="Vérifie la validité des icônes MDI dans le dépôt Git courant.")
    parser.add_argument(
        "--verbose", "-v",
        action="store_true", 
        help="Affiche le détail du traitement au fur et à mesure (mode résumé seul par défaut)."
    )
    args = parser.parse_args()

    valid_icons = load_valid_mdi_icons(args.verbose)
    if not valid_icons:
        print(f"{RED}[ERREUR]{RESET} Aucun dictionnaire d'icônes valide chargé. Arrêt du script.")
        sys.exit(1)

    if args.verbose:
        print(f"{len(valid_icons)} icônes MDI chargées avec succès.\n")

    git_root = get_git_root()
    anomalies, project_name = check_files_in_dir(git_root, valid_icons, args.verbose)

    if args.verbose:
        print("-" * 50)

    if anomalies:
        print(f"{RED}Des icônes MDI invalides ont été trouvées dans {project_name} :{RESET}\n")
        for anomaly in anomalies:
            print(f" - {RED}{anomaly['icon']}{RESET} dans {anomaly['file']}")
        sys.exit(1)
    else:
        print(f"{GREEN}Toutes les icônes MDI vérifiées dans {project_name} sont valides !{RESET}")

if __name__ == "__main__":
    main()
    
