#!/usr/bin/env bash
#
# git-pull-all.sh - run "git pull" in every git repository found directly
# under a folder.
#
# Usage:
#   git-pull-all.sh [-d DIR] [-v] [--no-colour] [GIT PULL OPTIONS]
#
#   -d DIR       folder holding the repositories (default: the current folder)
#   -v           show the output of each pull, not only the failures
#   --no-colour  plain output, as when writing to a pipe or a file
#   -h           show this help
#   The other arguments are given to "git pull" as they are, for instance
#   --ff-only or --rebase.
#
# One line per repository, and the output of "git pull" only when it fails:
# a run where everything is already up to date says so in a few words. Use
# -v to see every pull in full.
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
verbose=0
colour=auto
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
        -v | --verbose)
            verbose=1
            shift
            ;;
        --no-colour | --no-color)
            colour=never
            shift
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

# Colour only when a terminal is reading, so logs and pipes stay plain.
if [ "$colour" = never ] || [ ! -t 1 ] || [ -n "${NO_COLOR:-}" ]; then
    BOLD='' DIM='' GREEN='' RED='' BLUE='' ORANGE='' NC=''
else
    BOLD=$'\033[1m' DIM=$'\033[2m' GREEN=$'\033[0;32m' RED=$'\033[0;31m'
    BLUE=$'\033[0;36m' ORANGE=$'\033[0;33m' NC=$'\033[0m'
fi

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
    elif ! command -v sudo > /dev/null; then
        # Without sudo there is no way in, and a silent empty answer here
        # reads downstream as "no remote", which sends you looking in the
        # wrong place entirely.
        echo "owned by $owner, and sudo is not installed" >&2
        return 1
    elif [ -n "${SSH_AUTH_SOCK:-}" ]; then
        sudo -u "$owner" env SSH_AUTH_SOCK="$SSH_AUTH_SOCK" git -C "$repo" "$@"
    else
        sudo -u "$owner" git -C "$repo" "$@"
    fi
}

# Prints one aligned, coloured line for a repository.
report() {
    local colour="$1" mark="$2" name="$3" detail="${4:-}"
    printf '%s%s%s %-*s%s %s%s%s\n' \
        "$colour" "$mark" "$NC" "$width" "$name" "" "$DIM" "$detail" "$NC"
}

# Reports the captured output of a failed pull, indented under its line.
show_output() {
    [ -n "$1" ] || return 0
    printf '%s\n' "$1" | sed "s/^/     ${DIM}|${NC} /"
}

repos=()
for path in "$dir"/*/; do
    repo="${path%/}"
    [ -e "$repo/.git" ] && repos+=("$repo")
done

width=0
for repo in ${repos[@]+"${repos[@]}"}; do
    name="$(basename "$repo")"
    [ ${#name} -gt "$width" ] && width=${#name}
done

updated=()
unchanged=()
skipped=()
failed=()

for repo in ${repos[@]+"${repos[@]}"}; do
    name="$(basename "$repo")"

    remotes=""
    if ! remotes="$(git_in "$repo" remote 2>&1)"; then
        # Not "no remote": git itself refused, and the reason is worth seeing.
        report "$RED" '✗' "$name" "git refused this repository"
        show_output "$remotes"
        failed+=("$name")
        continue
    fi
    if [ -z "$remotes" ]; then
        report "$ORANGE" '⊘' "$name" "no remote"
        skipped+=("$name")
        continue
    fi

    before="$(git_in "$repo" rev-parse --verify --quiet HEAD || true)"
    if output="$(git_in "$repo" pull "${pull_options[@]}" 2>&1)"; then
        after="$(git_in "$repo" rev-parse --verify --quiet HEAD || true)"
        if [ "$before" = "$after" ]; then
            unchanged+=("$name")
            [ "$verbose" -eq 1 ] && { report "$GREEN" '✓' "$name" "up to date"; show_output "$output"; }
        else
            if [ -n "$before" ]; then
                count="$(git_in "$repo" rev-list --count "$before..$after" 2>/dev/null || echo '?')"
            else
                count="$(git_in "$repo" rev-list --count "$after" 2>/dev/null || echo '?')"
            fi
            updated+=("$name")
            report "$BLUE" '↓' "$name" "$count new commit(s)"
            [ "$verbose" -eq 1 ] && show_output "$output"
        fi
    else
        failed+=("$name")
        report "$RED" '✗' "$name" "pull failed"
        show_output "$output"
    fi
done

total=$((${#updated[@]} + ${#unchanged[@]} + ${#skipped[@]} + ${#failed[@]}))
if [ "$total" -eq 0 ]; then
    echo "No git repository under $dir."
    exit 0
fi

parts=()
[ "${#unchanged[@]}" -gt 0 ] && parts+=("${GREEN}${#unchanged[@]} up to date${NC}")
[ "${#updated[@]}" -gt 0 ] && parts+=("${BLUE}${#updated[@]} updated${NC}")
[ "${#skipped[@]}" -gt 0 ] && parts+=("${ORANGE}${#skipped[@]} without remote${NC}")
[ "${#failed[@]}" -gt 0 ] && parts+=("${RED}${#failed[@]} failed${NC}")

summary=""
for part in ${parts[@]+"${parts[@]}"}; do
    summary="${summary:+$summary · }$part"
done
printf '\n%s%d repositories%s  %s\n' "$BOLD" "$total" "$NC" "$summary"

[ "${#skipped[@]}" -gt 0 ] && printf '%s  without remote: %s%s\n' "$DIM" "${skipped[*]}" "$NC"
if [ "${#failed[@]}" -gt 0 ]; then
    printf '%s  failed: %s%s\n' "$RED" "${failed[*]}" "$NC" >&2
    exit 1
fi
exit 0
