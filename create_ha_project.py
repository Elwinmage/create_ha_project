#!/usr/bin/env python3
"""
Home Assistant Project Scaffolding Script
Generates the git structure for HA integrations or custom cards.

Usage:
    python create_ha_project.py --type integration --name my_integration
    python create_ha_project.py --type card --name my_card
    python create_ha_project.py --type integration --name my_integration --author "John Doe" --email "john@example.com" --github "username"
"""

import argparse
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

# ============================================================================
# Helpers
# ============================================================================

def write(path: Path, content: str) -> None:
    """Write content to a file, creating parent dirs as needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def touch(path: Path) -> None:
    """Create an empty file."""
    write(path, "")


def make_executable(path: Path) -> None:
    """Make a file executable."""
    path.chmod(path.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)


def slugify(name: str) -> str:
    """Convert a name to a valid Python / HA domain slug (snake_case)."""
    return re.sub(r"[^a-z0-9_]", "_", name.lower()).strip("_")


def camel(name: str) -> str:
    """Convert snake_case to CamelCase."""
    return "".join(word.capitalize() for word in name.split("_"))


def kebab(name: str) -> str:
    """Convert snake_case to kebab-case."""
    return name.replace("_", "-")


# ============================================================================
# Shared / common files
# ============================================================================

def create_common_files(root: Path, cfg: dict) -> None:
    """Create files that are identical (or nearly so) for both project types."""

    # -- LICENSE (MIT) --------------------------------------------------------
    write(root / "LICENSE", f"""\
MIT License

Copyright (c) {cfg["year"]} {cfg["author"]}

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
""")

    # -- README ---------------------------------------------------------------
    write(root / "README.md", f"""\
# {cfg["display_name"]}

> TODO: describe this project.

## Installation

### HACS

Search for **{cfg["display_name"]}** in HACS.

### Manual

Copy the relevant files into your Home Assistant `custom_components` (or `www`) directory.

## License

MIT – see [LICENSE](LICENSE).
""")

    # -- GitHub Issue Templates -----------------------------------------------
    tpl_dir = root / ".github" / "ISSUE_TEMPLATE"

    write(tpl_dir / "bug_report.md", """\
---
name: Bug report
about: Create a report to help us improve
title: ''
labels: bug
assignees: ""

---

**Describe the bug**
A clear and concise description of what the bug is.

**To Reproduce**
Steps to reproduce the behavior:
1. Go to '...'
2. Click on '....'
3. See error

**Expected behavior**
A clear and concise description of what you expected to happen.

**Screenshots**
If applicable, add screenshots to help explain your problem.

**Environment:**
 - HA version:
 - Integration/Card version:

**Additional context**
Add any other context about the problem here.
""")

    write(tpl_dir / "feature_request.md", """\
---
name: Feature request
about: Suggest an idea for this project
title: ''
labels: enhancement
assignees: ""

---

**Is your feature request related to a problem? Please describe.**
A clear and concise description of what the problem is.

**Describe the solution you'd like**
A clear and concise description of what you want to happen.

**Describe alternatives you've considered**
A clear and concise description of any alternative solutions or features you've considered.

**Additional context**
Add any other context or screenshots about the feature request here.
""")

    # -- Dependabot -----------------------------------------------------------
    write(root / ".github" / "dependabot.yml", f"""\
version: 2
updates:
  # Update GitHub Actions
  - package-ecosystem: "github-actions"
    directory: "/"
    schedule:
      interval: "weekly"

  # Update npm / pip packages
  - package-ecosystem: "{cfg["pkg_ecosystem"]}"
    directory: "/"
    schedule:
      interval: "weekly"
""")

    # -- Common workflows: clone & todo ---------------------------------------
    _write_clone_workflow(root, cfg)
    _write_todo_workflow(root, cfg)

    # -- CLONE.md placeholder -------------------------------------------------
    write(root / "CLONE.md", """\
<!-- This file is automatically generated by the clone-count workflow. -->
<!-- It will appear here after the first run of the GitHub Action.     -->
""")

    # -- badges/ directory ----------------------------------------------------
    (root / "badges").mkdir(parents=True, exist_ok=True)

    # -- doc/ skeleton --------------------------------------------------------
    (root / "doc" / "img").mkdir(parents=True, exist_ok=True)
    write(root / "doc" / "ISSUES.md", "# Reporting Issues\n\nDescribe how to report issues here.\n")
    write(root / "doc" / "TRANSLATION.md", "# Contributing Translations\n\nDescribe how to add/edit translations here.\n")
    for lang in ("de", "es", "fr", "it", "pl", "pt"):
        write(root / "doc" / lang / f"README.{lang}.md", f"# {cfg['display_name']} ({lang.upper()})\n\n> TODO: translate.\n")


def _write_clone_workflow(root: Path, cfg: dict) -> None:
    """Workflow that tracks GitHub clone statistics via a secret Gist."""
    write(root / ".github" / "workflows" / "clone.yml", """\
name: GitHub Clone Count Update Everyday

on:
  schedule:
    - cron: "0 */24 * * *"
  workflow_dispatch:

jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6

      - name: gh login
        run: echo "${{ secrets.SECRET_TOKEN }}" | gh auth login --with-token

      - name: parse latest clone count
        run: |
          curl --user "${{ github.actor }}:${{ secrets.SECRET_TOKEN }}" \\
            -H "Accept: application/vnd.github.v3+json" \\
            https://api.github.com/repos/${{ github.repository }}/traffic/clones \\
            > clone.json

      - name: create gist and download previous count
        id: set_id
        run: |
          if gh secret list | grep -q "GIST_ID"
          then
              echo "GIST_ID found"
              echo "GIST=${{ secrets.GIST_ID }}" >> $GITHUB_OUTPUT
              curl https://gist.githubusercontent.com/${{ github.actor }}/${{ secrets.GIST_ID }}/raw/clone.json > clone_before.json
              if cat clone_before.json | grep '404: Not Found'; then
                echo "GIST_ID not valid anymore. Creating another gist..."
                gist_id=$(gh gist create clone.json | awk -F / '{print $NF}')
                echo $gist_id | gh secret set GIST_ID
                echo "GIST=$gist_id" >> $GITHUB_OUTPUT
                cp clone.json clone_before.json
                git rm --ignore-unmatch CLONE.md
              fi
          else
              echo "GIST_ID not found. Creating a gist..."
              gist_id=$(gh gist create clone.json | awk -F / '{print $NF}')
              echo $gist_id | gh secret set GIST_ID
              echo "GIST=$gist_id" >> $GITHUB_OUTPUT
              cp clone.json clone_before.json
          fi

      - name: update clone.json
        run: |
          curl https://raw.githubusercontent.com/MShawon/github-clone-count-badge/master/main.py > main.py
          python3 main.py

      - name: Update gist with latest count
        run: |
          content=$(sed -e 's/\\\\/\\\\\\\\/g' -e 's/\\t/\\\\t/g' -e 's/\\"/\\\\"/g' -e 's/\\r//g' "clone.json" | sed -E ':a;N;$!ba;s/\\r{0,1}\\n/\\\\n/g')
          echo '{"description": "${{ github.repository }} clone statistics", "files": {"clone.json": {"content": "'"$content"'"}}}' > post_clone.json
          curl -s -X PATCH \\
            --user "${{ github.actor }}:${{ secrets.SECRET_TOKEN }}" \\
            -H "Content-Type: application/json" \\
            -d @post_clone.json https://api.github.com/gists/${{ steps.set_id.outputs.GIST }} > /dev/null 2>&1

          if [ ! -f CLONE.md ]; then
            shields="https://img.shields.io/badge/dynamic/json?color=success&label=Clone&query=count&url="
            url="https://gist.githubusercontent.com/${{ github.actor }}/${{ steps.set_id.outputs.GIST }}/raw/clone.json"
            repo="https://github.com/MShawon/github-clone-count-badge"
            echo ''> CLONE.md
            echo '
            **Markdown**

            ```markdown' >> CLONE.md
            echo "[![GitHub Clones]($shields$url&logo=github)]($repo)" >> CLONE.md
            echo '
            ```

            **HTML**
            ```html' >> CLONE.md
            echo "<a href='$repo'><img alt='GitHub Clones' src='$shields$url&logo=github'></a>" >> CLONE.md
            echo '```' >> CLONE.md

            git add CLONE.md
            git config --global user.name "GitHub Action"
            git config --global user.email "action@github.com"
            git commit -m "create clone count badge"
          fi

      - name: Push
        uses: ad-m/github-push-action@master
        with:
          github_token: ${{ secrets.GITHUB_TOKEN }}
""")


def _write_todo_workflow(root: Path, cfg: dict) -> None:
    """Workflow that converts TODO comments to GitHub Issues."""
    extra_ignore = 'IGNORE: "dist/*"\n        ' if cfg["type"] == "card" else ""
    write(root / ".github" / "workflows" / "todo.yml", f"""\
name: "Run TODO to Issue"
on:
  push:
    branches:
      - main    
jobs:
  build:
    runs-on: "ubuntu-latest"
    permissions:
      contents: write
      issues: write
      pull-requests: write
    steps:
      - uses: "actions/checkout@v6"
      - name: "TODO to Issue"
        uses: "alstr/todo-to-issue-action@v5"
        with:
          AUTO_ASSIGN: "true"
          INSERT_ISSUE_URLS: "true"
          CLOSE_ISSUES: "true"
          {extra_ignore}
      - name: Set Git user
        run: |
          git config --global user.email "{cfg["email"]}"
          git config --global user.name "{cfg["github"]}"
      - name: Commit and Push Changes
        run: |
          git add -A
          if [[ `git status --porcelain` ]]; then
            git commit -m "Automatically added GitHub issue links to TODOs"
            git push origin main
          else
            echo "No changes to commit"
          fi
""")


# ============================================================================
# Integration-specific files
# ============================================================================

def create_integration(root: Path, cfg: dict) -> None:
    """Scaffold a full HA custom integration project."""

    domain = cfg["slug"]
    camel_name = camel(domain)
    repo_url = f"https://github.com/{cfg['github']}/{cfg['repo_name']}"

    # -- .gitignore -----------------------------------------------------------
    write(root / ".gitignore", """\
# Python bytecode
__pycache__/
*.py[cod]
*$py.class
*.so
*~

# Distribution / packaging
build/
dist/
*.egg-info/
.eggs/
MANIFEST

# Test / coverage
.tox/
.nox/
.coverage
.coverage.*
.cache
coverage.xml
.pytest_cache/
htmlcov/
reports/

# Environments
.env
.venv
env/
venv/

# Type checkers
.mypy_cache/
.pyre/
.pytype/
dmypy.json

# Tools
.ruff_cache/
.dev/
.private/
*.tar*
""")

    # -- mise.toml (Python version manager) -----------------------------------
    write(root / "mise.toml", """\
[tools]
python = "3.13"
""")

    # -- pytest.ini -----------------------------------------------------------
    write(root / "pytest.ini", """\
[pytest]
asyncio_mode = auto
testpaths = tests
# Add repo root to sys.path so `custom_components` is importable without install
pythonpath = .
""")

    # -- setup.cfg ------------------------------------------------------------
    write(root / "setup.cfg", f"""\
[coverage:run]
source =
  custom_components

[coverage:report]
exclude_lines =
    pragma: no cover
    raise NotImplemented()
    if __name__ == '__main__':
    main()
show_missing = true

[tool:pytest]
testpaths = tests
norecursedirs = .git
# pythonpath makes custom_components importable when running pytest from the repo root
pythonpath = .
addopts =
    --cov=custom_components

[flake8]
max-line-length = 88
ignore =
    E501,
    W503,
    E203,
    D202,
    W504

[isort]
multi_line_output = 3
include_trailing_comma=True
force_grid_wrap=0
use_parentheses=True
line_length=88
indent = "    "
not_skip = __init__.py
force_sort_within_sections = true
sections = FUTURE,STDLIB,INBETWEENS,THIRDPARTY,FIRSTPARTY,LOCALFOLDER
default_section = THIRDPARTY
known_first_party = custom_components,tests
forced_separate = tests
combine_as_imports = true
""")

    # -- .coveragerc ----------------------------------------------------------
    write(root / ".coveragerc", """\
[run]
source =
    custom_components

[report]
exclude_lines =
    pragma: no cover
    raise NotImplemented\\(\\)
    if __name__ == .__main__.:
    main\\(\\)
show_missing = True
""")

    # -- pyrightconfig.json ---------------------------------------------------
    write(root / "pyrightconfig.json", """\
{
  "$schema": "https://raw.githubusercontent.com/microsoft/pyright/main/packages/vscode-pyright/schemas/pyrightconfig.schema.json",
  "stubPath": "typings"
}
""")

    write(root / "pyrightconfig.precommit.json", """\
{
  "include": ["custom_components", "tests"],
  "exclude": ["**/node_modules", "**/__pycache__"],
  "extraPaths": ["."],
  "stubPath": "typings",
  "ignore": ["typings/pytest_homeassistant_custom_component/**"],
  "typeCheckingMode": "strict",
  "executionEnvironments": [
    {
      "root": "custom_components"
    },
    {
      "root": "tests",
      "reportMissingTypeStubs": "none",
      "reportPrivateUsage": "none",
      "reportUnknownArgumentType": "none",
      "reportUnknownLambdaType": "none",
      "reportUnknownMemberType": "none",
      "reportUnknownParameterType": "none",
      "reportUnknownVariableType": "none",
      "reportMissingParameterType": "none",
      "reportUnusedImport": "none",
      "reportUnusedClass": "none",
      "reportUnusedFunction": "none",
      "reportUnusedVariable": "none",
      "reportUnnecessaryCast": "error",
      "reportUnnecessaryComparison": "error",
      "reportUnnecessaryIsInstance": "error"
    }
  ]
}
""")

    # -- requirements ---------------------------------------------------------
    write(root / "requirements.txt", "# Add your runtime dependencies here\n")
    write(root / "requirements.test.txt", """\
pytest>=9.0.0
pytest-cov>=7.0.0
pytest-asyncio>=1.3.0
pytest-homeassistant-custom-component>=0.13.301
pre-commit>=3.7.1
coverage-badge>=1.1.2
colorama>=0.4.6
""")

    # -- .pre-commit-config.yaml ----------------------------------------------
    write(root / ".pre-commit-config.yaml", f"""\
repos:
  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v6.0.0
    hooks:
      - id: check-json
      - id: trailing-whitespace

  - repo: https://github.com/pre-commit/mirrors-prettier
    rev: v4.0.0-alpha.8
    hooks:
      - id: prettier
        types: [json]

  - repo: local
    hooks:
      - id: hassfest
        name: hassfest
        entry: env PYTHONPATH=/usr/src/homeassistant python3 -m script.hassfest
        language: system
        args: ["--integration-path", "custom_components/{domain}"]
        pass_filenames: false
        always_run: true

  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.15.5
    hooks:
      - id: ruff-check
        args: [--fix]
        files: ^(custom_components/.*\\.py|scripts/.*\\.py|tests/.*\\.py)$
      - id: ruff-format
        files: ^(custom_components/.*\\.py|scripts/.*\\.py|tests/.*\\.py)$

  - repo: local
    hooks:
      - id: check_translation
        name: Check Entities translations
        entry: python scripts/check_translation.py
        language: python
        additional_dependencies:
          - colorama>=0.4.6
        pass_filenames: false

      - id: pyright
        name: pyright
        entry: pyright
        language: python
        args: [--project, pyrightconfig.json]
        additional_dependencies:
          - pyright>=1.1.390
          - pytest-homeassistant-custom-component>=0.13.301
          - colorama>=0.4.6
        pass_filenames: false

      - id: pytest
        name: pytest (-q)
        entry: pytest -q --cov=custom_components.{domain} --cov-report=xml:reports/coverage.xml --cov-report=term-missing --cov-report=html:reports/htmlcov
        language: python
        always_run: true
        pass_filenames: false
        additional_dependencies:
          - pytest>=8
          - pytest-asyncio>=1.3.0
          - pytest-cov>=7.0.0
          - pytest-homeassistant-custom-component>=0.13.301
""")

    # -- hacs.json ------------------------------------------------------------
    write(root / "hacs.json", json.dumps({"name": cfg["display_name"]}, indent=2) + "\n")

    # -- custom_components/<domain>/ ------------------------------------------
    comp_root = root / "custom_components" / domain

    write(root / "custom_components" / "__init__.py", "")

    write(comp_root / "manifest.json", json.dumps({
        "domain": domain,
        "name": cfg["display_name"],
        "after_dependencies": ["frontend"],
        "codeowners": [f"@{cfg['github']}"],
        "config_flow": True,
        "dependencies": ["http"],
        "documentation": repo_url,
        "iot_class": "local_polling",
        "issue_tracker": f"{repo_url}/issues",
        "requirements": [],
        "version": "v0.1.0"
    }, indent=2) + "\n")

    write(comp_root / "__init__.py", f"""\
\"\"\"The {cfg['display_name']} integration.\"\"\"
from __future__ import annotations
""")

    write(comp_root / "const.py", f"""\
\"\"\"Constants for the {cfg['display_name']} integration.\"\"\"
DOMAIN = "{domain}"
""")

    write(comp_root / "config_flow.py", f"""\
\"\"\"Config flow for {cfg['display_name']}.\"\"\"
from __future__ import annotations
from homeassistant import config_entries
from .const import DOMAIN


class {camel_name}ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    \"\"\"Handle a config flow for {cfg['display_name']}.\"\"\"

    VERSION = 1

    async def async_step_user(self, user_input=None):
        \"\"\"Handle the initial step.\"\"\"
        return self.async_abort(reason="not_implemented")
""")

    write(comp_root / "coordinator.py", f"""\
\"\"\"DataUpdateCoordinator for {cfg['display_name']}.\"\"\"
from __future__ import annotations
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from .const import DOMAIN


class {camel_name}Coordinator(DataUpdateCoordinator):
    \"\"\"Manage data fetching for {cfg['display_name']}.\"\"\"
""")

    # Translations skeleton
    base_strings = {
        "config": {
            "step": {
                "user": {
                    "title": cfg["display_name"],
                    "data": {}
                }
            },
            "abort": {
                "not_implemented": "Not implemented yet."
            }
        }
    }
    write(comp_root / "strings.json", json.dumps(base_strings, indent=2) + "\n")
    for lang in ("en", "fr", "de", "es", "it", "nl", "pl", "pt"):
        write(comp_root / "translations" / f"{lang}.json", json.dumps(base_strings, indent=2) + "\n")

    write(comp_root / "services.yaml", "# Define your services here\n")

    # Brand placeholder files
    (comp_root / "brand").mkdir(parents=True, exist_ok=True)
    write(comp_root / "brand" / ".gitkeep", "# Place icon.png, icon@2x.png, logo.png, logo@2x.png here\n")

    # -- scripts/ -------------------------------------------------------------
    write(root / "scripts" / "check_translation.py", f"""\
#!/usr/bin/env python3
\"\"\"Verify that all entity keys defined in const.py have translations.\"\"\"
import json
import os
import re
import sys

from colorama import Fore, Style

script_dir = os.path.dirname(os.path.abspath(__file__))
repo_root = os.path.dirname(script_dir)
base_path = os.path.join(repo_root, "custom_components", "{domain}")

const_file = os.path.join(base_path, "const.py")
translations_path = os.path.join(base_path, "translations")
strings_file = os.path.join(base_path, "strings.json")

# TODO: implement translation key checks for your integration
print(Fore.GREEN + "Translation check passed (stub)" + Style.RESET_ALL)
sys.exit(0)
""")

    # -- tests/ ---------------------------------------------------------------
    write(root / "tests" / "conftest.py", f"""\
\"\"\"Shared pytest fixtures for {cfg['display_name']} tests.\"\"\"
import pytest


@pytest.fixture
def domain():
    \"\"\"Return the integration domain.\"\"\"
    return "{domain}"
""")

    write(root / "tests" / "test_init.py", f"""\
\"\"\"Basic smoke tests for {cfg['display_name']}.\"\"\"
from custom_components.{domain}.const import DOMAIN


def test_domain():
    \"\"\"Ensure the DOMAIN constant is correct.\"\"\"
    assert DOMAIN == "{domain}"
""")

    # Pyright typings stub
    (root / "typings" / "pytest_homeassistant_custom_component").mkdir(parents=True, exist_ok=True)
    write(root / "typings" / "pytest_homeassistant_custom_component" / "__init__.pyi", "")

    # -- GitHub Workflows -----------------------------------------------------
    _write_integration_workflows(root, cfg)


def _write_integration_workflows(root: Path, cfg: dict) -> None:
    domain = cfg["slug"]

    # ruff linter (quick gate)
    write(root / ".github" / "workflows" / "main.yml", """\
name: Ruff
on: [push, pull_request]
jobs:
  ruff:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
      - uses: astral-sh/ruff-action@v3
""")

    # HA + HACS validation + tests
    write(root / ".github" / "workflows" / "hass_and_hacs.yml", f"""\
name: HA and HACS

on:
  push:
  pull_request:
  schedule:
    - cron: "0 0 * * *"
  workflow_dispatch:

permissions:
  contents: write

jobs:
  validate-hassfest:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
      - name: Hassfest validation
        uses: home-assistant/actions/hassfest@master

  validate-hacs:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
      - name: HACS validation
        uses: hacs/action@main
        with:
          category: integration

  tests:
    runs-on: ubuntu-latest
    needs: [validate-hassfest, validate-hacs]
    strategy:
      fail-fast: false
      matrix:
        python-version: ["3.13"]
        ha-version: ["stable", "beta"]

    steps:
      - uses: actions/checkout@v6
        with:
          fetch-depth: 0

      - name: Set up Python ${{{{ matrix.python-version }}}}
        uses: actions/setup-python@v6
        with:
          python-version: ${{{{ matrix.python-version }}}}
          cache: "pip"

      - name: Install dependencies
        run: |
          python -m pip install --upgrade pip
          pip install pytest-homeassistant-custom-component

          python -c "import json; print('\\n'.join(json.load(open('custom_components/{domain}/manifest.json'))['requirements']))" > requirements_manifest.txt
          pip install -r requirements_manifest.txt

          if [[ "${{{{ matrix.ha-version }}}}" == "stable" ]]; then
            pip install homeassistant
          else
            pip install --pre homeassistant
          fi

      - name: Run Pytest
        run: |
          pytest --cov=custom_components --cov-report=xml

      - name: Upload coverage to Codecov
        if: matrix.ha-version == 'stable'
        uses: codecov/codecov-action@v5
        with:
          token: ${{{{ secrets.CODECOV_TOKEN }}}}
          files: ./coverage.xml

      - name: Update coverage badge
        if: github.event_name == 'push' && matrix.ha-version == 'stable'
        run: |
          pip install genbadge[coverage]
          mkdir -p badges
          genbadge coverage -i coverage.xml -o badges/coverage.svg
          if [ -n "$(git status --porcelain badges/coverage.svg)" ]; then
            git config user.name "github-actions[bot]"
            git config user.email "github-actions[bot]@users.noreply.github.com"
            git add badges/coverage.svg
            git commit -m "chore: update coverage badge"
            git push
          fi
""")

    # Stats workflow (HA analytics)
    write(root / ".github" / "workflows" / "stats.yml", f"""\
name: Update Stats
on:
  schedule:
    - cron: '0 0 * * *'
  workflow_dispatch:

jobs:
  update-badge:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout repository
        uses: actions/checkout@v6

      - name: Fetch and Calculate
        run: |
          DATA=$(curl -s https://analytics.home-assistant.io/custom_integrations.json)
          REAL_COUNT=$(echo $DATA | jq '.{domain}.total')
          ESTIMATED_COUNT=$((REAL_COUNT * 4))
          echo "{{\\\"estimated\\\": $ESTIMATED_COUNT}}" > ./badges/stats.json

      - name: Commit and Push
        run: |
          git config --local user.email "action@github.com"
          git config --local user.name "GitHub Action"
          git add ./badges/stats.json
          git commit -m "Update estimated stats" || exit 0
          git push
""")

    # Translation check workflow
    write(root / ".github" / "workflows" / "check_translation.yml", """\
name: "Check Entities Translation"
on:
  push:
  workflow_dispatch:
jobs:
  build:
    runs-on: "ubuntu-latest"
    steps:
      - uses: "actions/checkout@v6"
      - name: "Run test script"
        run: |
          python scripts/check_translation.py
""")

    # Stale issues
    write(root / ".github" / "workflows" / "close_stale.yml", """\
name: Close Stale Issues

on:
  schedule:
    - cron: '0 0 * * *'

jobs:
  stale:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/stale@v10
        with:
          any-of-labels: 'bug'
          stale-issue-message: 'This issue is stale because it has not been updated in a while.'
          close-issue-message: 'Closing this issue due to inactivity.'
          days-before-stale: 30
          days-before-close: 7
""")

    # Pre-commit autoupdate PR
    write(root / ".github" / "workflows" / "pre-commit-autoupdate.yml", """\
name: pre-commit autoupdate

on:
  workflow_dispatch:
  schedule:
    - cron: "0 6 * * 1"  # Every Monday

permissions:
  contents: write
  pull-requests: write

jobs:
  autoupdate:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout
        uses: actions/checkout@v6

      - name: Set up Python
        uses: actions/setup-python@v6
        with:
          python-version: "3.12"

      - name: Install pre-commit
        run: |
          python -m pip install --upgrade pip
          python -m pip install pre-commit

      - name: Autoupdate hooks
        run: |
          pre-commit autoupdate

      - name: Create PR
        uses: peter-evans/create-pull-request@v8
        with:
          branch: ci/pre-commit-autoupdate
          delete-branch: true
          title: "chore(pre-commit): autoupdate hooks"
          commit-message: "chore(pre-commit): autoupdate hooks"
          body: |
            Automated `pre-commit autoupdate`.
""")

    # Release workflow
    write(root / ".github" / "workflows" / "release.yml", f"""\
name: Release
on:
  workflow_dispatch:
    inputs:
      tag:
        description: 'Tag Version'
        required: true
        default: 'v'

permissions:
  contents: write

jobs:
  release:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout code
        uses: actions/checkout@v6

      - name: "Set version number from trigger's tag"
        id: update_manifest
        run: |
          yq -i -o json '.version="${{{{ github.event.inputs.tag}}}}"' \\
            "${{{{ github.workspace }}}}/custom_components/{domain}/manifest.json"
          git config --global user.email "{cfg["email"]}"
          git config --global user.name "{cfg["github"]}"
          git commit -a -m "Update version"
          git push origin HEAD:main
          SHA=`git rev-parse HEAD`
          echo "tag_sha=${{SHA}}" >> $GITHUB_OUTPUT

      - name: Create tag
        if: steps.update_manifest.outcome == 'success'
        uses: actions/github-script@v8
        id: create_tag
        with:
          script: |
            github.rest.git.createRef({{
              owner: context.repo.owner,
              repo: context.repo.repo,
              ref: 'refs/tags/${{{{ github.event.inputs.tag}}}}',
              sha: '${{{{steps.update_manifest.outputs.tag_sha}}}}'
            }})

      - uses: ncipollo/release-action@v1
        with:
          prerelease: "true"
          tag: ${{{{ github.event.inputs.tag}}}}
""")


# ============================================================================
# Card-specific files
# ============================================================================

def create_card(root: Path, cfg: dict) -> None:
    """Scaffold a full HA custom card project (TypeScript / Lit / Vite)."""

    js_name = kebab(cfg["slug"])          # e.g. "my-card"
    class_name = camel(cfg["slug"])       # e.g. "MyCard"
    repo_url = f"https://github.com/{cfg['github']}/{cfg['repo_name']}"

    # -- .gitignore -----------------------------------------------------------
    write(root / ".gitignore", f"""\
# Python bytecode
__pycache__/
*.py[codz]
*$py.class
*.so
*~
\\#*
.\\#*

# Node
node_modules/
dist/{js_name}.js.map

# Reports
reports/
coverage.xml
translation_report.txt
check_entities_report.json

# Packaging
build/
.parcel-cache/
*.egg-info/

# Environments
.env
.venv
env/
venv/

# Type checkers
.mypy_cache/
.ruff_cache/
""")

    # -- package.json ---------------------------------------------------------
    pkg = {
        "name": js_name,
        "version": "v0.1.0",
        "type": "module",
        "description": f"Home Assistant {cfg['display_name']} custom card",
        "scripts": {
            "dev": "vite",
            "build": "tsc --noEmit && vite build",
            "preview": "vite preview",
            "type-check": "tsc --noEmit",
            "watch": "vite build --watch",
            "lint": f"eslint src",
            "lint:fix": f"eslint src --fix",
            "format": "prettier --write src",
            "test": "vitest run",
            "test:watch": "vitest",
            "test:coverage": "vitest run --coverage --no-cache"
        },
        "devDependencies": {
            "@typescript-eslint/eslint-plugin": "^8.56.0",
            "@typescript-eslint/parser": "^8.57.0",
            "@vitest/coverage-istanbul": "^4.1.0",
            "@vitest/coverage-v8": "^4.1.0",
            "eslint": "^10.0.3",
            "eslint-config-prettier": "^10.1.8",
            "eslint-plugin-prettier": "^5.2.0",
            "jsdom": "^26.0.0",
            "prettier": "^3.3.0",
            "rollup-plugin-delete": "^3.0.2",
            "typescript": "~5.9.3",
            "vite": "^7.3.1",
            "vitest": "^4.1.0"
        },
        "dependencies": {
            "@mdi/js": "^7.4.47",
            "lit": "^3.3.1"
        },
        "keywords": ["home-assistant", "custom-card", "typescript"],
        "author": cfg["author"],
        "license": "MIT"
    }
    write(root / "package.json", json.dumps(pkg, indent=2) + "\n")

    # -- tsconfig.json --------------------------------------------------------
    write(root / "tsconfig.json", """\
{
  "compilerOptions": {
    "target": "ES2022",
    "lib": ["ES2015", "ES2024", "DOM", "DOM.Iterable"],
    "experimentalDecorators": true,
    "useDefineForClassFields": false,
    "module": "ESNext",
    "moduleResolution": "bundler",
    "resolveJsonModule": true,
    "sourceMap": true,
    "declaration": true,
    "declarationMap": true,
    "allowSyntheticDefaultImports": true,
    "esModuleInterop": true,
    "forceConsistentCasingInFileNames": true,
    "isolatedModules": true,
    "strict": true,
    "noImplicitAny": false,
    "strictNullChecks": false,
    "strictFunctionTypes": true,
    "strictBindCallApply": true,
    "strictPropertyInitialization": false,
    "noImplicitThis": true,
    "useUnknownInCatchVariables": true,
    "alwaysStrict": true,
    "noFallthroughCasesInSwitch": true,
    "skipLibCheck": true
  },
  "include": ["src/**/*"],
  "exclude": ["node_modules", "dist"]
}
""")

    # -- eslint.config.js -----------------------------------------------------
    write(root / "eslint.config.js", """\
import tseslint from "@typescript-eslint/eslint-plugin";
import tsparser from "@typescript-eslint/parser";
import prettier from "eslint-plugin-prettier";
import prettierConfig from "eslint-config-prettier";

export default [
  {
    ignores: ["dist/**", "node_modules/**", "*.min.js", "tests/**", "vite.config.ts", "vitest.config.ts"],
  },
  {
    files: ["src/**/*.ts", "src/**/*.js"],
    languageOptions: {
      parser: tsparser,
      parserOptions: { ecmaVersion: 2022, sourceType: "module" },
    },
    plugins: { "@typescript-eslint": tseslint, prettier },
    rules: {
      ...tseslint.configs.recommended.rules,
      "@typescript-eslint/no-explicit-any": "off",
      "@typescript-eslint/no-unused-vars": ["warn", { argsIgnorePattern: "^_", varsIgnorePattern: "^_" }],
      "@typescript-eslint/no-non-null-assertion": "warn",
      "no-console": ["warn", { allow: ["warn", "error", "debug"] }],
      "eqeqeq": ["error", "always"],
      "no-var": "error",
      "prefer-const": "warn",
      ...prettierConfig.rules,
      "prettier/prettier": "error",
    },
  },
];
""")

    # -- prettierrc -----------------------------------------------------------
    write(root / "prettierrc", json.dumps({
        "semi": True,
        "singleQuote": False,
        "quoteProps": "as-needed",
        "trailingComma": "es5",
        "tabWidth": 2,
        "useTabs": False,
        "printWidth": 100,
        "bracketSpacing": True,
        "arrowParens": "always",
        "endOfLine": "lf"
    }, indent=2) + "\n")

    # -- vite.config.ts -------------------------------------------------------
    write(root / "vite.config.ts", f"""\
import {{ defineConfig }} from "vite";
import {{ resolve }} from "path";
import del from "rollup-plugin-delete";

export default defineConfig({{ mode }}) => ({{
  publicDir: "public",
  build: {{
    sourcemap: mode === "production",
    minify: "esbuild",
    rollupOptions: {{
      output: {{
        entryFileNames: "{js_name}.js",
        assetFileNames: "[name].[ext]",
        banner: "/* {js_name} - Home Assistant custom card */",
        compact: true,
      }},
    }},
    lib: {{
      entry: resolve(__dirname, "src/index.ts"),
      name: "{class_name}",
      fileName: () => "{js_name}.js",
      formats: ["es"],
    }},
    outDir: "dist",
    emptyOutDir: false,
    chunkSizeWarningLimit: 1000,
  }},
  esbuild: {{ charset: "utf8", legalComments: "none" }},
  plugins: [del({{ targets: "dist/*", runOnce: true }})],
}}));
""")

    # -- vitest.config.ts -----------------------------------------------------
    write(root / "vitest.config.ts", """\
import { defineConfig } from "vitest/config";
import { resolve } from "path";

export default defineConfig({
  test: {
    environment: "jsdom",
    globals: true,
    deps: {
      optimizer: {
        web: { include: ["lit", "lit/decorators.js", "@lit/reactive-element"] },
      },
    },
    setupFiles: ["./tests/setup.ts"],
    include: ["tests/*.test.ts"],
    coverage: {
      provider: "istanbul",
      reporter: ["text", "html", "cobertura", "json-summary", "lcov"],
      reportsDirectory: "./reports",
      include: ["src/**/*.ts"],
      exclude: ["src/**/*.styles.ts", "src/img/**", "src/index.ts"],
      ignoreEmptyLines: true,
    },
  },
});
""")

    # -- .pre-commit-config.yaml ----------------------------------------------
    write(root / ".pre-commit-config.yaml", """\
repos:
  - repo: https://github.com/pre-commit/mirrors-prettier
    rev: v3.1.0
    hooks:
      - id: prettier
        name: Prettier
        types_or: [ts, javascript, json, css, markdown, yaml]
        exclude: ^dist/
        additional_dependencies:
          - prettier@3.8.1

  - repo: local
    hooks:
      - id: eslint
        name: ESLint
        language: system
        entry: npx eslint
        args: [--fix, --no-warn-ignored]
        files: \\.(ts|js)$
        exclude: ^(dist/|tests/|vite\\.config|vitest\\.config)
        types: [file]

      - id: check_translation
        name: Check Entities translations
        entry: python scripts/check_translations.py
        language: python
        pass_filenames: false
""")

    # -- hacs.json ------------------------------------------------------------
    write(root / "hacs.json", json.dumps({
        "name": js_name,
        "filename": f"{js_name}.js",
        "render_readme": True,
        "content_in_root": False
    }, indent=2) + "\n")

    # -- src/ skeleton --------------------------------------------------------
    write(root / "src" / "index.ts", f"""\
// Entry point – register the custom card
import "./{js_name}";
""")

    write(root / "src" / f"{js_name}.ts", f"""\
import {{ LitElement, html, css }} from "lit";
import {{ customElement, property }} from "lit/decorators.js";

@customElement("{js_name}")
export class {class_name} extends LitElement {{
  @property() hass: unknown;
  @property() config: unknown;

  static styles = css`
    :host {{
      display: block;
    }}
  `;

  setConfig(config: unknown) {{
    this.config = config;
  }}

  render() {{
    return html`<ha-card header="{cfg['display_name']}">
      <div class="card-content">TODO</div>
    </ha-card>`;
  }}
}}
""")

    # Translations skeleton
    (root / "src" / "translations" / "locales").mkdir(parents=True, exist_ok=True)
    base_i18n = {"hello": "Hello"}
    for lang in ("en", "fr", "de", "es", "it", "pl", "pt"):
        write(root / "src" / "translations" / "locales" / f"{lang}.json",
              json.dumps(base_i18n, indent=2) + "\n")

    # -- tests/ ---------------------------------------------------------------
    write(root / "tests" / "setup.ts", """\
// Global test setup
import { vi } from "vitest";

// Stub window.customElements if not available in jsdom
if (!window.customElements) {
  (window as unknown as Record<string, unknown>).customElements = {
    define: vi.fn(),
    get: vi.fn(),
  };
}
""")

    write(root / "tests" / "card.test.ts", f"""\
import {{ describe, it, expect }} from "vitest";

describe("{js_name}", () => {{
  it("should be defined", () => {{
    expect(true).toBe(true); // TODO: add real tests
  }});
}});
""")

    write(root / "tests" / "README.md", "# Tests\n\nUnit tests using Vitest + jsdom.\n")

    # -- scripts/ -------------------------------------------------------------
    write(root / "scripts" / "check_translations.py", """\
#!/usr/bin/env python3
\"\"\"Verify that all i18n keys used in the source code exist in all translation files.\"\"\"
import os
import re
import json
from pathlib import Path

SRC_DIR = Path(__file__).parent.parent / "src"
LOCALES_DIR = SRC_DIR / "translations" / "locales"

# TODO: implement key extraction and verification
print("Translation check passed (stub)")
""")

    # -- GitHub Workflows -----------------------------------------------------
    _write_card_workflows(root, cfg, js_name)


def _write_card_workflows(root: Path, cfg: dict, js_name: str) -> None:
    # Coverage / tests
    write(root / ".github" / "workflows" / "coverage.yml", f"""\
name: Run tests and upload coverage

on:
  push:
  workflow_dispatch:

jobs:
  test:
    name: Run tests and collect coverage
    runs-on: ubuntu-latest
    steps:
      - name: Checkout
        uses: actions/checkout@v6
        with:
          fetch-depth: 2

      - name: Set up Node
        uses: actions/setup-node@v6

      - name: Install dependencies
        run: npm install

      - name: Run tests
        run: npm run test:coverage

      - name: Upload results to Codecov
        uses: codecov/codecov-action@v5
        with:
          token: ${{{{ secrets.CODECOV_TOKEN }}}}
          slug: {cfg['github']}/{cfg['repo_name']}
          files: ./reports/lcov.info
""")

    # HACS validation
    write(root / ".github" / "workflows" / "validate.yml", """\
name: Validate

on:
  push:
  pull_request:
  schedule:
    - cron: "0 0 * * *"
  workflow_dispatch:

permissions: {}

jobs:
  validate-hacs:
    runs-on: "ubuntu-latest"
    steps:
      - name: Checkout code
        uses: actions/checkout@v6
      - name: HACS validation
        uses: "hacs/action@main"
        with:
          category: "plugin"
""")

    # Release workflow
    write(root / ".github" / "workflows" / "release.yml", f"""\
name: Release
on:
  workflow_dispatch:
    inputs:
      tag:
        description: "Tag Version"
        required: true
        default: "v"

permissions:
  contents: write

jobs:
  release:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout code
        uses: actions/checkout@v6

      - name: "Set version number from trigger's tag"
        id: update_manifest
        run: |
          yq -i -o json '.version="${{{{ github.event.inputs.tag}}}}"' \\
            "${{{{ github.workspace }}}}/package.json"
          git config --global user.email "{cfg["email"]}"
          git config --global user.name "{cfg["github"]}"
          git commit -a -m "Update version"
          git push origin HEAD:main
          SHA=`git rev-parse HEAD`
          echo "tag_sha=${{SHA}}" >> $GITHUB_OUTPUT

      - name: Create tag
        if: steps.update_manifest.outcome == 'success'
        uses: actions/github-script@v8
        id: create_tag
        with:
          script: |
            github.rest.git.createRef({{
              owner: context.repo.owner,
              repo: context.repo.repo,
              ref: 'refs/tags/${{{{ github.event.inputs.tag}}}}',
              sha: '${{{{steps.update_manifest.outputs.tag_sha}}}}'
            }})

      - uses: ncipollo/release-action@v1
        with:
          prerelease: "true"
          tag: ${{{{ github.event.inputs.tag}}}}
""")


# ============================================================================
# Git initialisation
# ============================================================================

def init_git(root: Path) -> None:
    """Run git init and create the first commit."""
    try:
        subprocess.run(["git", "init", "-b", "main"], cwd=root, check=True, capture_output=True)
        subprocess.run(["git", "add", "."], cwd=root, check=True, capture_output=True)
        subprocess.run(
            ["git", "commit", "-m", "chore: initial scaffold"],
            cwd=root, check=True, capture_output=True
        )
        print("  ✅ Git repository initialised with initial commit.")
    except subprocess.CalledProcessError as exc:
        print(f"  ⚠️  Git init failed: {exc.stderr.decode().strip()}")
    except FileNotFoundError:
        print("  ⚠️  git not found in PATH – skipping repository initialisation.")


# ============================================================================
# Entry point
# ============================================================================

def main() -> None:
    from datetime import datetime

    parser = argparse.ArgumentParser(
        description="Scaffold a Home Assistant integration or custom card project.",
        formatter_class=argparse.RawTextHelpFormatter,
    )
    parser.add_argument(
        "--type", "-t",
        required=True,
        choices=["integration", "card"],
        help="Project type: 'integration' or 'card'",
    )
    parser.add_argument(
        "--name", "-n",
        required=True,
        help="Project name (used as domain / card identifier, e.g. 'my_integration')",
    )
    parser.add_argument(
        "--author",
        default="Your Name",
        help="Author display name (default: 'Your Name')",
    )
    parser.add_argument(
        "--email",
        default="author@example.com",
        help="Author email (default: 'author@example.com')",
    )
    parser.add_argument(
        "--github",
        default="github_username",
        help="GitHub username (default: 'github_username')",
    )
    parser.add_argument(
        "--output", "-o",
        default=".",
        help="Output directory (default: current directory)",
    )
    parser.add_argument(
        "--no-git",
        action="store_true",
        help="Skip git initialisation",
    )

    args = parser.parse_args()

    slug = slugify(args.name)
    project_type = args.type

    # Build repository name convention:
    #   integration → ha-<slug>-component
    #   card        → ha-<kebab>-card
    kslug = kebab(slug)
    if project_type == "integration":
        repo_name = f"ha-{kslug}-component"
        display_name = slug.replace("_", " ").title()
        pkg_ecosystem = "pip"
    else:
        repo_name = f"ha-{kslug}-card"
        display_name = slug.replace("_", " ").title() + " Card"
        pkg_ecosystem = "npm"

    root = Path(args.output) / repo_name
    if root.exists():
        print(f"❌  Directory already exists: {root}")
        sys.exit(1)

    cfg = {
        "type": project_type,
        "slug": slug,
        "display_name": display_name,
        "repo_name": repo_name,
        "author": args.author,
        "email": args.email,
        "github": args.github,
        "year": datetime.now().year,
        "pkg_ecosystem": pkg_ecosystem,
    }

    print(f"\n🚀  Creating {project_type} project: {repo_name}")
    print(f"    slug        : {slug}")
    print(f"    display name: {display_name}")
    print(f"    output dir  : {root.resolve()}\n")

    root.mkdir(parents=True)

    # 1. Common files
    print("  📄 Writing common files...")
    create_common_files(root, cfg)

    # 2. Type-specific files
    if project_type == "integration":
        print("  🐍 Writing integration-specific files...")
        create_integration(root, cfg)
    else:
        print("  🟦 Writing card-specific files...")
        create_card(root, cfg)

    # 3. Git init
    if not args.no_git:
        print("  🗃️  Initialising git repository...")
        init_git(root)

    print(f"\n✅  Done!  Project created at: {root.resolve()}")
    print("\nNext steps:")
    if project_type == "integration":
        print(f"  cd {root.resolve()}")
        print("  pip install -r requirements.test.txt")
        print("  pre-commit install")
        print("  # Start coding in custom_components/" + slug + "/")
    else:
        print(f"  cd {root.resolve()}")
        print("  npm install")
        print("  npm run build")
        print("  # Start coding in src/")
    print()


if __name__ == "__main__":
    main()
