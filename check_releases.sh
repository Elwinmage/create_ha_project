#!/usr/bin/env bash
# check_releases.sh - list the git repositories that have changes since their last release.
#
# For every git repository found under BASE_DIR (default: /srv/appdata/homeassistant/git,
# or /config/git when the former does not exist, as inside the Docker container):
#   - finds the latest version tag (vX.Y.Z, X.Y.Z, or catalog section tags such as
#     objects-2026.12.2; moving tags ending in -latest are ignored);
#   - counts the commits between that tag and the reference branch (origin/<default> after
#     a fetch, otherwise the local HEAD);
#   - sorts the changed files into "significant" (code, data...) and "noise" (docs, badges,
#     CI, pre-commit...), so doc-only updates do not ask for a release;
#   - for catalog repos, checks each section tag against changes in its own directory;
#   - reports lines added to CHANGELOG.md since the tag and version mismatches between
#     manifest.json, package.json files and the last tag.
#
# Usage: check_releases.sh [-f] [-a] [-v] [-n] [BASE_DIR | REPO_DIR ...]
#   -f  fetch origin (with tags) before checking; compare against origin/<default branch>
#   -a  show all repositories, including up-to-date ones and repos without tags
#   -v  verbose: also list the doc/CI-only commits (those counting for a release
#       are always listed under the repository)
#   -n  no colours
#   -h  help

set -u

# Host path first, then the path seen from inside the Docker container.
BASE_DIR_CANDIDATES=("/srv/appdata/homeassistant/git" "/config/git")
FETCH=0
SHOW_ALL=0
VERBOSE=0
COLOR=1

# Files that never justify a release on their own (extended regex, matched on the path).
NOISE_RE='(^|/)(README[^/]*|CONTRIBUTING[^/]*|LICEN[CS]E[^/]*|CODE_OF_CONDUCT[^/]*)$|^docs?/|^\.github/|^badges/|^reports/|^\.pre-commit-config\.yaml$|^\.gitignore$|^\.gitattributes$|\.md$|\.html$|(^|/)images?/'
# Commit subjects hinting at a new feature (suggest a minor bump instead of a patch).
FEATURE_RE='^(feat|add|new)|^[a-z]+(\([^)]*\))?!?: *(add|new)|^feat(\(|:|!)'
# Commit subjects hinting at a breaking change.
BREAKING_RE='^[a-z]+(\([^)]*\))?!:|BREAKING CHANGE'

usage() { sed -n '2,/^$/p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }

while getopts "favnh" opt; do
  case "$opt" in
    f) FETCH=1 ;;
    a) SHOW_ALL=1 ;;
    v) VERBOSE=1 ;;
    n) COLOR=0 ;;
    h) usage 0 ;;
    *) usage 1 ;;
  esac
done
shift $((OPTIND - 1))
[ -t 1 ] || COLOR=0

if [ "$COLOR" = 1 ]; then
  RED=$'\e[31m'; GREEN=$'\e[32m'; YELLOW=$'\e[33m'; BLUE=$'\e[34m'; DIM=$'\e[2m'; BOLD=$'\e[1m'; RST=$'\e[0m'
else
  RED=; GREEN=; YELLOW=; BLUE=; DIM=; BOLD=; RST=
fi

# Collect the repositories to check: arguments that are repos are taken as-is,
# other directories are scanned one level deep (plus the directory itself).
REPOS=()
add_dir() {
  local d="$1"
  if git -C "$d" rev-parse --is-inside-work-tree >/dev/null 2>&1 && [ -e "$d/.git" ]; then
    REPOS+=("$d")
  fi
}
if [ "$#" -eq 0 ]; then
  for d in "${BASE_DIR_CANDIDATES[@]}"; do
    [ -d "$d" ] && { set -- "$d"; break; }
  done
  [ "$#" -eq 0 ] && { echo "${RED}No base directory found (${BASE_DIR_CANDIDATES[*]}).${RST}" >&2; exit 1; }
fi
for arg in "$@"; do
  arg="${arg%/}"
  if [ -e "$arg/.git" ]; then
    add_dir "$arg"
  elif [ -d "$arg" ]; then
    for d in "$arg"/*/; do add_dir "${d%/}"; done
  else
    echo "${RED}Not a directory: $arg${RST}" >&2
  fi
done
[ "${#REPOS[@]}" -eq 0 ] && { echo "No git repository found." >&2; exit 1; }

# Reference revision: origin/<default branch> when it exists after a fetch, else HEAD.
ref_of() {
  local repo="$1" def
  if [ "$FETCH" = 1 ]; then
    def=$(git -C "$repo" symbolic-ref -q --short refs/remotes/origin/HEAD 2>/dev/null)
    [ -z "$def" ] && for b in origin/main origin/master; do
      git -C "$repo" rev-parse -q --verify "$b" >/dev/null && { def="$b"; break; }
    done
    [ -n "$def" ] && { echo "$def"; return; }
  fi
  echo HEAD
}

# Tag series: "<prefix>" -> latest tag of that series, reachable from REF.
# Prefix is empty for plain version tags (v1.2.3, 2026.12.0).
tag_series() {
  local repo="$1" ref="$2"
  git -C "$repo" tag --merged "$ref" --sort=-creatordate 2>/dev/null \
    | grep -Ev -- '-latest$' \
    | grep -E '^([A-Za-z0-9_.-]*[-_])?v?[0-9]+(\.[0-9]+)+([-+][0-9A-Za-z.]+)?$' \
    | awk '{
        p = $0
        sub(/v?[0-9]+(\.[0-9]+)+([-+][0-9A-Za-z.]+)?$/, "", p)
        sub(/[-_]$/, "", p)
        if (!(p in seen)) { seen[p] = 1; print p "|" $0 }
      }'
}

# Prints "significant_files noise_files" for the range, optionally restricted to a path.
count_files() {
  local repo="$1" range="$2" path="${3:-}" files sig noise
  if [ -n "$path" ]; then
    files=$(git -C "$repo" diff --name-only "$range" -- "$path/")
  else
    files=$(git -C "$repo" diff --name-only "$range")
  fi
  [ -z "$files" ] && { echo "0 0"; return; }
  noise=$(printf '%s\n' "$files" | grep -Ec "$NOISE_RE")
  sig=$(( $(printf '%s\n' "$files" | wc -l) - noise ))
  [ -n "$path" ] && { sig=$((sig + noise)); noise=0; }   # data of a section always counts
  echo "$sig $noise"
}

# List the commits of the range: "+" for those touching significant files (they count
# for the release), dimmed "." for doc/CI-only ones (shown with -v only).
list_commits() {
  local repo="$1" range="$2" path="${3:-}" h date subj files
  git -C "$repo" log --no-merges --format='%h%x09%cs%x09%s' "$range" ${path:+-- "$path/"} \
    | while IFS=$'\t' read -r h date subj; do
        if [ -n "$path" ]; then
          files=1    # restricted to the section directory: always data
        else
          files=$(git -C "$repo" diff-tree --no-commit-id --name-only -r "$h" | grep -Evc "$NOISE_RE")
        fi
        if [ "$files" -gt 0 ]; then
          printf '%36s+ %s %s %s\n' "" "$date" "$h" "$subj"
        elif [ "$VERBOSE" = 1 ]; then
          printf '%s%36s. %s %s %s%s\n' "$DIM" "" "$date" "$h" "$subj" "$RST"
        fi
      done
}

# Suggest the next semantic version from the commit subjects in the range.
suggest_version() {
  local repo="$1" range="$2" tag="$3" v pfx maj min pat subjects
  [[ "$tag" =~ ^(v?)([0-9]+)\.([0-9]+)\.([0-9]+)$ ]] || return
  pfx="${BASH_REMATCH[1]}"; maj="${BASH_REMATCH[2]}"; min="${BASH_REMATCH[3]}"; pat="${BASH_REMATCH[4]}"
  subjects=$(git -C "$repo" log --no-merges --format='%s%n%b' "$range")
  if printf '%s\n' "$subjects" | grep -Eq "$BREAKING_RE"; then
    v="$((maj + 1)).0.0"
  elif printf '%s\n' "$subjects" | grep -Eiq "$FEATURE_RE"; then
    v="$maj.$((min + 1)).0"
  else
    v="$maj.$min.$((pat + 1))"
  fi
  echo "${pfx}${v}"
}

# Lines added to CHANGELOG.md (any case) since the tag: entries waiting for a release.
changelog_added() {
  local repo="$1" range="$2" f
  f=$(git -C "$repo" ls-tree --name-only "${range#*..}" | grep -im1 '^changelog\.md$')
  [ -z "$f" ] && { echo 0; return; }
  git -C "$repo" diff --numstat "$range" -- "$f" | awk '{ n += $1 } END { print n + 0 }'
}

# Version consistency between manifest.json, package.json files and the tag.
version_mismatches() {
  local repo="$1" ref="$2" tag="$3" f v want
  want="${tag#v}"
  git -C "$repo" ls-tree -r --name-only "$ref" 2>/dev/null \
    | grep -E '(^|/)(manifest|package)\.json$' \
    | grep -Ev '(^|/)(node_modules|tests?|dist|www)/' \
    | while read -r f; do
        v=$(git -C "$repo" show "$ref:$f" 2>/dev/null \
              | grep -m1 -E '^\s*"version"\s*:' | sed -E 's/.*"version"\s*:\s*"([^"]*)".*/\1/')
        [ -z "$v" ] && continue
        [ "${v#v}" != "$want" ] && echo "$f=$v"
      done
}

printf '%s%-34s %-26s %6s  %s%s\n' "$BOLD" "REPOSITORY" "LAST TAG" "COMMITS" "STATUS" "$RST"

TO_RELEASE=0
for repo in "${REPOS[@]}"; do
  name=$(basename "$repo")
  if [ "$FETCH" = 1 ]; then
    git -C "$repo" fetch -q --tags --prune --force origin 2>/dev/null \
      || echo "${YELLOW}$name: fetch failed, using local refs${RST}" >&2
  fi
  ref=$(ref_of "$repo")
  series=$(tag_series "$repo" "$ref")

  if [ -z "$series" ]; then
    [ "$SHOW_ALL" = 1 ] && printf '%-34s %-26s %6s  %s\n' "$name" "-" \
      "$(git -C "$repo" rev-list --count "$ref" 2>/dev/null)" "${DIM}no version tag${RST}"
    continue
  fi

  while IFS="|" read -r prefix tag; do
    # A prefixed series whose directory exists is a catalog section: only its data counts.
    section=""
    if [ -n "$prefix" ] && git -C "$repo" cat-file -e "$ref:$prefix" 2>/dev/null; then
      section="$prefix"
    fi
    range="$tag..$ref"
    if [ -n "$section" ]; then
      n=$(git -C "$repo" rev-list --count "$range" -- "$section/")
    else
      n=$(git -C "$repo" rev-list --count --no-merges "$range")
    fi
    read -r sig noise <<<"$(count_files "$repo" "$range" "$section")"

    label="$name"; [ -n "$prefix" ] && label="$name [$prefix]"
    notes=()
    if [ "$sig" -gt 0 ]; then
      status="${RED}RELEASE NEEDED${RST} ($sig file(s) changed"
      [ "$noise" -gt 0 ] && status+=", +$noise doc/CI"
      status+=")"
      next=$(suggest_version "$repo" "$range" "$tag")
      [ -n "$next" ] && status+=" -> ${BOLD}$next${RST}"
      TO_RELEASE=$((TO_RELEASE + 1))
    elif [ "$n" -gt 0 ]; then
      status="${YELLOW}doc/CI only${RST} ($noise file(s))"
    else
      status="${GREEN}up to date${RST}"
    fi

    # Repo-wide checks only on the main (unprefixed) series.
    if [ -z "$prefix" ]; then
      u=$(changelog_added "$repo" "$range")
      [ "${u:-0}" -gt 0 ] && notes+=("CHANGELOG: +$u line(s) since $tag")
      mism=$(version_mismatches "$repo" "$ref" "$tag" | tr '\n' ' ')
      [ -n "$mism" ] && notes+=("version differs from $tag: $mism")
    fi

    if [ "$sig" -gt 0 ] || [ "${#notes[@]}" -gt 0 ] || [ "$SHOW_ALL" = 1 ] \
       || { [ "$n" -gt 0 ] && [ "$VERBOSE" = 1 ]; }; then
      printf '%-34s %-26s %6s  %s\n' "$label" "$tag" "$n" "$status"
      for note in "${notes[@]}"; do printf '%34s %s\n' "" "${BLUE}! $note${RST}"; done
      # Commits that count for the release are always listed; doc/CI-only ones with -v.
      if [ "$n" -gt 0 ] && { [ "$sig" -gt 0 ] || [ "$VERBOSE" = 1 ]; }; then
        list_commits "$repo" "$range" "$section"
      fi
    fi
  done <<<"$series"
done

echo
if [ "$TO_RELEASE" -gt 0 ]; then
  echo "${BOLD}$TO_RELEASE release(s) to consider.${RST}"
else
  echo "${GREEN}Nothing to release.${RST}"
fi
[ "$FETCH" = 0 ] && echo "${DIM}(local refs only; use -f to compare with GitHub)${RST}"
exit 0
