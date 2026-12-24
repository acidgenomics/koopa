#!/usr/bin/env bash

_koopa_export_koopa_shell() {
    KOOPA_SHELL="${BASH}"
    if [[ -z "${SHELL:-}" ]]
    then
        SHELL="$KOOPA_SHELL"
    elif _koopa_is_interactive && [[ "${BASH##*/}" == 'bash'* ]] \
        && [[ -x "$BASH" ]] && [[ ! "$SHELL" -ef "$BASH" ]]
    then
        # macOS login(1) and launchd set SHELL from the account login shell.
        # Prefer the stable koopa link so child shells survive Bash upgrades.
        if [[ "${KOOPA_PREFIX:-}/bin/bash" -ef "$BASH" ]]
        then
            SHELL="${KOOPA_PREFIX}/bin/bash"
        else
            SHELL="$BASH"
        fi
    fi
    export KOOPA_SHELL SHELL
    return 0
}
