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

# An icon name, possibly built in code with template placeholders:
# "mdi:home-floor-${level}", "mdi:battery-${pct}0", "mdi:${name}-outline"
MDI_PATTERN = re.compile(r"mdi:((?:[a-z0-9-]|\$\{[^}]*\})+)")
PLACEHOLDER = re.compile(r"\$\{[^}]*\}")


def get_git_root():
    """Trouve la racine du projet git courant."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=True,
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


def template_matches(icon_name, valid_icons):
    """Valid icons an icon name built with placeholders can produce.

    Each `${...}` stands for any non-empty part of a name: the template is
    valid when at least one real icon matches it.
    """
    parts = PLACEHOLDER.split(icon_name)
    regex = re.compile("[a-z0-9-]+".join(re.escape(p) for p in parts))
    return sorted(name for name in valid_icons if regex.fullmatch(name))


def check_icon(icon_name, valid_icons):
    """(valid, detail) for an icon name found in a file."""
    if PLACEHOLDER.search(icon_name):
        matches = template_matches(icon_name, valid_icons)
        if not matches:
            return False, "aucune icône ne correspond au modèle"
        shown = ", ".join(matches[:5]) + (", ..." if len(matches) > 5 else "")
        return True, f"modèle : {shown}"
    return icon_name in valid_icons, ""


def check_files_in_dir(root_dir, valid_icons, verbose):
    valid_extensions = {".py", ".json", ".ts"}
    anomalies = []
    project_name = root_dir.name

    if verbose:
        print(f"\nAnalyse du projet : {project_name} ({root_dir})")
        print("-" * 50)

    for path in root_dir.rglob("*"):
        # Ignorer les dossiers cachés (.git, etc.) et node_modules
        if any(part.startswith(".") or part == "node_modules" for part in path.parts):
            continue

        if path.is_file() and path.suffix in valid_extensions:
            try:
                content = path.read_text(encoding="utf-8")
                for icon_name in MDI_PATTERN.findall(content):
                    rel_path = path.relative_to(root_dir)
                    valid, detail = check_icon(icon_name, valid_icons)
                    note = f" ({detail})" if detail else ""
                    if not valid:
                        anomalies.append({"icon": f"mdi:{icon_name}", "file": str(rel_path), "detail": detail})
                        if verbose:
                            print(f"[{RED}INVALIDE{RESET}] mdi:{icon_name} dans {rel_path}{note}")
                    elif verbose:
                        print(f"[{GREEN}OK{RESET}] mdi:{icon_name} ({rel_path}){note}")
            except Exception as e:
                print(f"[{RED}ERREUR{RESET}] Lecture impossible pour {path}: {e}")

    return anomalies, project_name


def main():
    parser = argparse.ArgumentParser(description="Vérifie la validité des icônes MDI dans le dépôt Git courant.")
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Affiche le détail du traitement au fur et à mesure (mode résumé seul par défaut).",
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
            detail = f" ({anomaly['detail']})" if anomaly["detail"] else ""
            print(f" - {RED}{anomaly['icon']}{RESET} dans {anomaly['file']}{detail}")
        sys.exit(1)
    else:
        print(f"{GREEN}Toutes les icônes MDI vérifiées dans {project_name} sont valides !{RESET}")


if __name__ == "__main__":
    main()
