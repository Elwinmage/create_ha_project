#!/bin/bash
export GH_TOKEN="REMOVED"
apk add emacs-nox npm ruff prettier github-cli
pip install jsonpath_ng
cp /config/git/.emacs ~/
emacs --batch --eval "(progn (require 'package) (add-to-list 'package-archives '(\"melpa\" . \"https://melpa.org/packages/\") t) (package-initialize) (package-refresh-contents) (package-install 'typescript-mode))"
git config --global url."https://Elwinmage:REMOVED@github.com".insteadOf "https://github.com"
git config --global user.email "moranderic31@gmail.com"
git config --global user.name "Elwinmage"
git config --global push.default simple

cd /usr/src
git clone --depth 1 --filter=blob:none --sparse \
    https://github.com/home-assistant/core.git ha-hassfest
cd ha-hassfest
git sparse-checkout set script
npm config set allow-git root -g

echo "$GH_TOKEN" | gh auth login --hostname github.com --git-protocol https --with-token
