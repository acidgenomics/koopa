#!/bin/sh

# The outer invocation bounds interpreter probes and hook execution together.
if [ "${1:-}" = "--run" ]
then
    shift
    prefix=$1
    version=$2
    shift 2
    bootstrap="${KOOPA_BOOTSTRAP_PREFIX:-${prefix}-bootstrap}/bin/python3"
    app="${prefix}/bin/python${version}"
    for python in "$bootstrap" "$app"
    do
        if [ -x "$python" ] && "$python" -I -B -c \
            'import sys; sys.exit("{}.{}".format(*sys.version_info[:2]) != sys.argv[1])' \
            "$version"
        then
            "$python" -B "$@"
            exit $?
        fi
    done
    printf 'koopa hooks require Python %s in bootstrap or the versioned app.\n' "$version" >&2
    exit 2
fi

mode=${1:-}
shift
deny() {
    printf '%s\n' "$1" >&2
    if [ "$mode" = "--antigravity-pre" ]
    then
        printf '%s\n' '{"decision":"deny","reason":"koopa hook could not run; see stderr."}'
        exit 0
    fi
    exit 2
}

case "$mode" in
    --pre|--event|--antigravity-pre|--antigravity-event) ;;
    *) deny "Invalid koopa hook launcher mode." ;;
esac
script_dir=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd -P) || \
    deny "Cannot locate the koopa hook launcher."
version=$(cat "${script_dir}/python-version") || deny "Cannot read the koopa hook Python pin."
case "$version" in
    3.*)
        minor=${version#3.}
        case "$minor" in
            ""|*[!0-9]*) deny "Invalid koopa hook Python pin." ;;
        esac
        ;;
    *) deny "Invalid koopa hook Python pin." ;;
esac
if [ -n "${KOOPA_PREFIX:-}" ]
then
    prefix=$KOOPA_PREFIX
elif [ -f "${script_dir}/../../../.python-version" ]
then
    prefix=$(CDPATH='' cd -- "${script_dir}/../../.." && pwd -P) || \
        deny "Cannot locate the koopa installation."
elif [ -n "${XDG_DATA_HOME:-}" ]
then
    prefix="${XDG_DATA_HOME}/koopa"
elif [ -n "${HOME:-}" ]
then
    prefix="${HOME}/.local/share/koopa"
else
    deny "Cannot determine the koopa installation without KOOPA_PREFIX or HOME."
fi
prefix=$(CDPATH='' cd -- "$prefix" && pwd -P) || \
    deny "Cannot resolve the koopa installation prefix."
timeout="${prefix}/bin/gtimeout"
[ -x "$timeout" ] || deny "koopa hooks require ${timeout} to enforce their timeout."
scratch=$(mktemp -d) || deny "Cannot create a temporary koopa hook directory."
cleanup() {
    rm -f "${scratch}/stdout" "${scratch}/stderr"
    rmdir "$scratch"
}
trap cleanup EXIT
seconds=3
if [ "$mode" = "--antigravity-pre" ] || [ "$mode" = "--antigravity-event" ]
then
    seconds=25
fi
if "$timeout" --kill-after=0.5 "$seconds" sh "$0" --run "$prefix" "$version" "$@" \
    > "${scratch}/stdout" 2> "${scratch}/stderr"
then
    status=0
else
    status=$?
fi
case "$status" in
    0)
        cat "${scratch}/stdout"
        cat "${scratch}/stderr" >&2
        ;;
    2)
        if [ "$mode" = "--antigravity-pre" ]
        then
            cat "${scratch}/stderr" >&2
            deny "The koopa Antigravity dispatcher failed."
        fi
        cat "${scratch}/stdout"
        cat "${scratch}/stderr" >&2
        exit 2
        ;;
    *)
        cat "${scratch}/stderr" >&2
        deny "The koopa hook failed or timed out (status ${status})."
        ;;
esac
