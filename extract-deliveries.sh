#!/usr/bin/env bash
#
# extract-deliveries.sh - extract the delivered archives into their
# repositories.
#
# Usage:
#   extract-deliveries.sh [-n] [-f] [-b BASE] [SOURCE]
#
#   SOURCE   folder holding the archives (*.tgz, *.tar.gz)
#            (default: $DELIVERY_DIR, or ~/livraisons)
#   -b BASE  folder holding the repositories
#            (default: $DELIVERY_BASE, or /src/app/homeassistant/git)
#   -n       show what would be done, extract nothing
#   -f       accept an archive that replaces no file, or that adds an entry at
#            the root of a repository
#   -h       show this help
#
# Where an archive goes is read from the beginning of its name:
#   - the longest name of a repository of BASE it starts with:
#     "ha-house-view-component-v0.15.tgz" goes to BASE/ha-house-view-component;
#   - a name cut short before a version ("ha-house-view-v0.14.tgz") is taken
#     when a single repository starts with it;
#   - an archive whose files sit under folders named like the repositories is
#     extracted in BASE itself.
#
# Nothing is written before the archive agrees with its repository:
#   - its paths stay inside the repository: no absolute path, no "..", no link,
#     no special file, and no way out through a symbolic link of the repository;
#   - its label, when it has one ("repo=<name>", written by tar --label), names
#     the repository its name points to;
#   - every custom_components/<domain> it holds exists in the repository, with
#     a manifest.json of that domain;
#   - it replaces at least one file and adds nothing at the root of the
#     repository (-f lifts these two).
#
# The archives are handled from the oldest to the newest (date of the file),
# so that the latest delivery of a repository is the last one written. The
# extraction runs through sudo, as the owner of the repository. An extracted
# archive moves to SOURCE/done; an archive already there with the same
# content is not extracted again.

set -euo pipefail

BASE="/srv/appdata/homeassistant/git"
SOURCE="${DELIVERY_DIR:-$HOME/livraisons}"
dry_run=0
force=0

usage() {
    # The help is the header of this file, down to the first blank line
    sed -n '3,/^$/p' "$0" | sed -e 's/^#$//' -e 's/^# //'
}

die() {
    echo "error: $*" >&2
    exit 1
}

while getopts ":nfb:h" option; do
    case "$option" in
        n) dry_run=1 ;;
        f) force=1 ;;
        b) BASE="$OPTARG" ;;
        h)
            usage
            exit 0
            ;;
        *)
            usage >&2
            exit 2
            ;;
    esac
done
shift $((OPTIND - 1))
if [ $# -gt 1 ]; then
    usage >&2
    exit 2
fi
if [ $# -eq 1 ]; then
    SOURCE="$1"
fi

[ -d "$BASE" ] || die "no folder of repositories at $BASE (give it with -b or DELIVERY_BASE)"
[ -d "$SOURCE" ] || die "no folder of archives at $SOURCE"
BASE="$(realpath "$BASE")"
SOURCE="$(realpath "$SOURCE")"

# The repositories: the folders of BASE
repos=()
for folder in "$BASE"/*/; do
    [ -d "$folder" ] && repos+=("$(basename "$folder")")
done

# State of the archive being handled, filled by the functions below
files=()   # its regular files, without a leading "./"
dotted=0   # 1 when its names start with "./"
label=""   # its volume label, when it has one
summary="" # what it brings to a repository
why=""     # why it is refused

is_repo() {
    local repo
    for repo in "${repos[@]}"; do
        if [ "$repo" = "$1" ]; then
            return 0
        fi
    done
    return 1
}

# Prints the repository the name of an archive (without extension) starts
# with, or nothing.
repo_of_name() {
    local name="$1" repo stem best=""
    local matches=()
    for repo in "${repos[@]}"; do
        if [[ "$name" == "$repo" || "$name" == "$repo"[-_.]* ]] && [ "${#repo}" -gt "${#best}" ]; then
            best="$repo"
        fi
    done
    # "ha-house-view-v0.14": the name of the repository cut short before a version
    if [ -z "$best" ] && [[ "$name" =~ ^(.+)[-_]v?[0-9][0-9A-Za-z.]*$ ]]; then
        stem="${BASH_REMATCH[1]}"
        for repo in "${repos[@]}"; do
            if [[ "$repo" == "$stem"-* ]]; then
                matches+=("$repo")
            fi
        done
        if [ "${#matches[@]}" -eq 1 ]; then
            best="${matches[0]}"
        fi
    fi
    echo "$best"
}

# Reads the content of an archive into `files` and `label`. Fails, with the
# reason in `why`, on anything that must not be extracted as another user.
read_archive() {
    local archive="$1" index mode name
    local modes=() names=()
    local plain=0
    files=()
    dotted=0
    label=""
    why=""
    if ! tar -tzf "$archive" > /dev/null 2>&1; then
        why="it is not a readable tar archive"
        return 1
    fi
    mapfile -t modes < <(tar -tvzf "$archive" 2> /dev/null | cut -c1-10)
    mapfile -t names < <(tar -tzf "$archive" 2> /dev/null)
    if [ "${#names[@]}" -ne "${#modes[@]}" ]; then
        why="its listing cannot be read"
        return 1
    fi
    for index in "${!names[@]}"; do
        mode="${modes[index]}"
        name="${names[index]}"
        if [[ "$mode" == V* ]]; then
            label="$name"
            continue
        fi
        if [[ "$name" == ./* ]]; then
            dotted=1
            name="${name#./}"
        elif [ -n "$name" ]; then
            plain=1
        fi
        if [[ "$mode" != -* && "$mode" != d* ]]; then
            why="it holds a link or a special file: $name"
            return 1
        fi
        if [[ "$name" == /* || "/$name/" == */../* || "$name" == *\\* ]]; then
            why="it holds an unsafe path: $name"
            return 1
        fi
        if [[ "$mode" == *[sStT]* ]]; then
            why="it holds a setuid, setgid or sticky entry: $name"
            return 1
        fi
        if [[ "$mode" == -* ]]; then
            files+=("$name")
        fi
    done
    if [ "${#files[@]}" -eq 0 ]; then
        why="it holds no file"
        return 1
    fi
    if [ "$dotted" -eq 1 ] && [ "$plain" -eq 1 ]; then
        why="its paths are written in two ways (with and without ./)"
        return 1
    fi
}

# Prints the domain a manifest.json declares, or nothing.
manifest_domain() {
    sed -n 's/.*"domain"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$1" | head -n 1
}

# Checks the files an archive brings to one repository (`prefix`: what comes
# before them in the archive, "<repo>/" or nothing). Sets `summary`; fails,
# with the reason in `why`, when they do not belong there.
check_repo() {
    local repo="$1" prefix="$2"
    local repo_dir="$BASE/$repo" real_repo file path top key domain declared
    local total=0 replaced=0 liftable=""
    if [ ! -d "$repo_dir" ]; then # a repository the archive brings whole
        for file in "${files[@]}"; do
            if [[ "$file" == "$prefix"* ]]; then
                total=$((total + 1))
            fi
        done
        summary="$repo: $total files, a new repository"
        return 0
    fi
    real_repo="$(realpath "$repo_dir")"
    for file in "${files[@]}"; do
        if [[ "$file" != "$prefix"* ]]; then
            continue
        fi
        path="${file#"$prefix"}"
        total=$((total + 1))
        if [[ "$(realpath -m -- "$repo_dir/$path")" != "$real_repo"/* ]]; then
            why="$path would be written outside $repo_dir, through a symbolic link"
            return 1
        fi
        if [ -e "$repo_dir/$path" ]; then
            replaced=$((replaced + 1))
        fi
        top="${path%%/*}"
        if [ ! -e "$repo_dir/$top" ] && [ -z "$liftable" ]; then
            liftable="$top is not at the root of $repo_dir (-f to add it)"
        fi
        if [[ "$path" =~ ^((.*/)?custom_components/([^/]+))/ ]]; then
            key="${BASH_REMATCH[1]}"
            domain="${BASH_REMATCH[3]}"
            if [ ! -d "$repo_dir/$key" ]; then
                why="$repo_dir has no $key: the archive is for another repository"
                return 1
            fi
            if [ -f "$repo_dir/$key/manifest.json" ]; then
                declared="$(manifest_domain "$repo_dir/$key/manifest.json")"
                if [ "$declared" != "$domain" ]; then
                    why="$repo_dir/$key/manifest.json declares the domain '$declared', not '$domain'"
                    return 1
                fi
            fi
        fi
    done
    if [ "$replaced" -eq 0 ]; then
        liftable="none of its $total files exists in $repo_dir (-f to extract it anyway)"
    fi
    if [ -n "$liftable" ] && [ "$force" -eq 0 ]; then
        why="$liftable"
        return 1
    fi
    summary="$repo: $total files, $replaced replaced, $((total - replaced)) new"
}

# Extracts an archive into a folder, through sudo when the folder belongs to
# someone else. `owned`: the folder whose owner writes; then the members to
# take (all of them by default).
extract_into() {
    local archive="$1" dest="$2" owned="$3" owner
    shift 3
    owner="$(stat -c '%U' "$owned")"
    if [ "$owner" = "UNKNOWN" ]; then
        owner="#$(stat -c '%u' "$owned")"
    fi
    local command=(tar -xzf - -C "$dest" --no-same-owner --no-same-permissions --no-overwrite-dir --keep-directory-symlink "$@")
    if [ "$owner" != "$(id -un)" ]; then
        command=(sudo -u "$owner" "${command[@]}")
    fi
    # read here, by the caller: the owner of the folder may not reach the archive
    "${command[@]}" < "$archive"
}

# Handles one archive: where it goes, whether it belongs there, extraction.
process() {
    local archive="$1" file name repo entry top dest target prefix owned
    local in_base=0 nested=1
    local targets=() tops=() members=()
    file="$(basename "$archive")"
    name="${file%.tar.gz}"
    name="${name%.tgz}"

    if [ -f "$SOURCE/done/$file" ] && cmp -s "$archive" "$SOURCE/done/$file"; then
        echo "$file: already extracted (the same archive is in done/), skipped"
        if [ "$dry_run" -eq 0 ]; then
            rm -f "$archive"
        fi
        return 0
    fi
    if ! read_archive "$archive"; then
        echo "$file: REFUSED, $why"
        return 1
    fi
    mapfile -t tops < <(printf '%s\n' "${files[@]}" | cut -d/ -f1 | sort -u)
    for entry in "${files[@]}"; do
        if [[ "$entry" != */* ]]; then
            nested=0 # a file at the root of the archive
        fi
    done

    repo="$(repo_of_name "$name")"
    if [ -n "$repo" ]; then
        targets=("$repo")
        # its files sit under a folder named like the repository: it is made for BASE
        if [ "$nested" -eq 1 ] && [ "${#tops[@]}" -eq 1 ] && [ "${tops[0]}" = "$repo" ] && [ ! -e "$BASE/$repo/$repo" ]; then
            in_base=1
        fi
    elif [ "$nested" -eq 1 ]; then
        # no repository in its name: its folders must name them
        in_base=1
        targets=("${tops[@]}")
        for top in "${tops[@]}"; do
            if ! is_repo "$top" && { [ "${#tops[@]}" -ne 1 ] || [[ "$name" != "$top" && "$name" != "$top"[-_.]* ]]; }; then
                echo "$file: REFUSED, its name starts with no repository of $BASE, and neither does its folder $top"
                return 1
            fi
        done
    else
        echo "$file: REFUSED, its name starts with no repository of $BASE (expected: <repository>-<label>.tgz)"
        return 1
    fi
    if [[ "$label" == repo=* ]] && { [ "${#targets[@]}" -ne 1 ] || [ "${label#repo=}" != "${targets[0]}" ]; }; then
        echo "$file: REFUSED, its label says ${label#repo=}, its name ${targets[*]}"
        return 1
    fi

    dest="$BASE"
    if [ "$in_base" -eq 0 ]; then
        dest="$BASE/$repo"
    fi
    echo "$file -> $dest"
    for target in "${targets[@]}"; do
        prefix=""
        if [ "$in_base" -eq 1 ]; then
            prefix="$target/"
        fi
        if ! check_repo "$target" "$prefix"; then
            echo "  REFUSED, $why"
            return 1
        fi
        echo "  $summary"
    done
    if [ "$dry_run" -eq 1 ]; then
        echo "  would be extracted"
        return 0
    fi

    # each repository is written by its owner, so that its files keep one owner
    for target in "${targets[@]}"; do
        owned="$BASE/$target"
        if [ ! -d "$owned" ]; then
            owned="$BASE" # a new repository: created by the owner of BASE
        fi
        members=()
        if [ "$in_base" -eq 1 ] && [ "$dotted" -eq 1 ]; then
            members=("./$target")
        elif [ "$in_base" -eq 1 ]; then
            members=("$target")
        fi
        if ! extract_into "$archive" "$dest" "$owned" "${members[@]}"; then
            echo "  FAILED while extracting: $BASE/$target may be half updated"
            return 1
        fi
    done
    mkdir -p "$SOURCE/done"
    mv -f "$archive" "$SOURCE/done/"
    echo "  extracted (archive moved to done/)"
}

# oldest first (then by version): the latest delivery of a repository must be the last one written
mapfile -t archives < <(
    find "$SOURCE" -maxdepth 1 -type f \( -name '*.tgz' -o -name '*.tar.gz' \) -printf '%T@\t%f\n' \
        | sort -t "$(printf '\t')" -k1,1n -k2,2V | cut -f2-
)
if [ "${#archives[@]}" -eq 0 ]; then
    echo "Nothing to extract in $SOURCE."
    exit 0
fi

failed=0
for file in "${archives[@]}"; do
    process "$SOURCE/$file" || failed=1
done
if [ "$failed" -ne 0 ]; then
    echo "Some archives were not extracted." >&2
fi
exit "$failed"
