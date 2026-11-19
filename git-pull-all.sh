#!/usr/bin/env bash
#
# git-pull-all.sh - run "git pull" in every git repository found directly
# under a folder.
#
# Usage:
#   git-pull-all.sh [-d DIR] [GIT PULL OPTIONS]
#
#   -d DIR  folder holding the repositories (default: the current folder)
#   -h      show this help
#   The other arguments are given to "git pull" as they are, for instance
#   --ff-only or --rebase.
#
# A sub-folder is a repository when it holds a ".git"; the others are left
# alone, and so are the repositories without a remote. A repository whose pull
# fails (local changes in the way, branch without upstream, network) is
# reported, and the next ones are still pulled.
#
# A repository that belongs to another user is pulled through sudo, as that
# user: git refuses the repository of someone else, and could not write in
# it. The SSH agent of the caller, when there is one, is handed over, so that
# an SSH remote still finds its keys.

set -euo pipefail

dir="."
pull_options=()

usage() {
    # The help is the header of this file, down to the first blank line
    sed -n '3,/^$/p' "$0" | sed -e 's/^#$//' -e 's/^# //'
}

die() {
    echo "error: $*" >&2
    exit 1
}

while [ $# -gt 0 ]; do
    case "$1" in
        -h | --help)
            usage
            exit 0
            ;;
        -d)
            [ $# -ge 2 ] || die "-d needs a folder"
            dir="$2"
            shift 2
            ;;
        --)
            shift
            break
            ;;
        *) break ;;
    esac
done
pull_options=("$@")

[ -d "$dir" ] || die "no folder at $dir"
command -v git > /dev/null || die "git is not installed"

# Runs git in a repository, as the owner of that repository.
git_in() {
    local repo="$1" owner
    shift
    owner="$(stat -c '%U' "$repo")"
    if [ "$owner" = "UNKNOWN" ]; then
        owner="#$(stat -c '%u' "$repo")"
    fi
    if [ "$owner" = "$(id -un)" ]; then
        git -C "$repo" "$@"
    elif [ -n "${SSH_AUTH_SOCK:-}" ]; then
        sudo -u "$owner" env SSH_AUTH_SOCK="$SSH_AUTH_SOCK" git -C "$repo" "$@"
    else
        sudo -u "$owner" git -C "$repo" "$@"
    fi
}

updated=()
unchanged=()
skipped=()
failed=()

for path in "$dir"/*/; do
    repo="${path%/}"
    if [ ! -e "$repo/.git" ]; then
        continue
    fi
    name="$(basename "$repo")"
    echo "== $name"
    if [ -z "$(git_in "$repo" remote)" ]; then
        echo "no remote, skipped"
        skipped+=("$name")
        continue
    fi
    before="$(git_in "$repo" rev-parse --verify --quiet HEAD || true)"
    if git_in "$repo" pull "${pull_options[@]}"; then
        if [ "$before" = "$(git_in "$repo" rev-parse --verify --quiet HEAD || true)" ]; then
            unchanged+=("$name")
        else
            updated+=("$name")
        fi
    else
        failed+=("$name")
    fi
done

total=$((${#updated[@]} + ${#unchanged[@]} + ${#skipped[@]} + ${#failed[@]}))
if [ "$total" -eq 0 ]; then
    echo "No git repository under $dir."
    exit 0
fi

echo
echo "Updated (${#updated[@]}): ${updated[*]:--}"
echo "Already up to date (${#unchanged[@]}): ${unchanged[*]:--}"
if [ "${#skipped[@]}" -gt 0 ]; then
    echo "Without remote, skipped (${#skipped[@]}): ${skipped[*]}"
fi
if [ "${#failed[@]}" -gt 0 ]; then
    echo "FAILED (${#failed[@]}): ${failed[*]}" >&2
    exit 1
fi
