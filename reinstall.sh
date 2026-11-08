#!/bin/bash

apk add emacs-nox npm prettier github-cli
pip install jsonpath_ng ruff pyright
cp /config/git/.emacs ~/
emacs --batch --eval "(progn (require 'package) (add-to-list 'package-archives '(\"melpa\" . \"https://melpa.org/packages/\") t) (package-initialize) (package-refresh-contents) (package-install 'typescript-mode))"
git config --global url."https://Elwinmage:REMOVED@github.com".insteadOf "https://github.com"
git config --global user.email "moranderic31@gmail.com"
git config --global user.name "Elwinmage"
git config --global push.default current
cd /usr/src
git clone --depth 1 --filter=blob:none --sparse \
    https://github.com/home-assistant/core.git ha-hassfest

cd ha-hassfest
git sparse-checkout set script
git sparse-checkout add homeassistant
git sparse-checkout add packages/hassfest
grep -c LORAWAN_SCHEMA homeassistant/loader.py   # must be ≥ 1
ls packages/hassfest/hassfest/runner.py          # must exist
npm config set allow-git root -g
set -e
TOKEN_FILE=/config/git/.secrets/gh_token   # chmod 600

# Login: token read from stdin, HTTPS protocol, plain-text storage (no keyring in container)
gh auth login --hostname github.com --git-protocol https --with-token --insecure-storage < "$TOKEN_FILE"
# Equivalent of "Authenticate Git with your GitHub credentials? Yes"
gh auth setup-git --hostname github.com
gh auth status
