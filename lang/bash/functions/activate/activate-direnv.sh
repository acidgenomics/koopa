#!/usr/bin/env bash

_koopa_activate_direnv() {
    # """
    # 'direnv export' evaluates the '.envrc' in the current directory, which
    # is arbitrary code (e.g. 'sleep 60') that can hang activation, and
    # re-runs on every 'cd' via the 'PROMPT_COMMAND' hook that 'direnv hook'
    # installs, not just at shell startup. Both call sites are bound with
    # 'gtimeout' so a pathological '.envrc' can't wedge the shell on startup
    # OR on a later 'cd'. '_direnv_hook' is redefined (after sourcing the
    # cached hook) to reference 'KOOPA_PREFIX' / 'KOOPA_DIRENV_TIMEOUT'
    # directly rather than this function's locals, since it fires from
    # 'PROMPT_COMMAND' long after this function has returned and its locals
    # have gone out of scope.
    #
    # 'gtimeout' (without '-v') writes nothing of its own to stdout or
    # stderr; direnv's own "direnv: loading ..." notice on stderr still
    # passes through either way, since it's outside the '$(...)' capture.
    # On timeout, the captured stdout is empty, so the 'eval' is a no-op and
    # the shell continues without direnv's exports for that directory. Set
    # 'KOOPA_DIRENV_TIMEOUT=0' to disable the bound entirely (matches legacy
    # behavior).
    #
    # 'direnv hook bash' only knows how to prepend itself to the raw
    # 'PROMPT_COMMAND' string; it has no notion of bash-preexec's
    # 'precmd_functions' array. bash-preexec's own install is lazy (deferred
    # to the first real prompt via a queued 'PROMPT_COMMAND' entry), and once
    # it fires it always wraps a fresh 'precmd_functions' dispatcher around
    # whatever is *already* in 'PROMPT_COMMAND', prepending that dispatcher
    # ahead of it. Since direnv activates before 'starship' registers into
    # 'precmd_functions' (see 'activate-bash-extras.sh'), this leaves
    # '_direnv_hook' trapped behind the dispatcher on every prompt, so
    # starship renders the previous directory's exports one cycle stale, e.g.
    # a stale virtualenv name right after leaving a project directory.
    #
    # Register '_direnv_hook' directly into 'precmd_functions' here too, so
    # it is one of the functions the dispatcher itself invokes, in array
    # order, ahead of 'starship_precmd'. This array is untouched by
    # bash-preexec's lazy wrap (which only rewrites 'PROMPT_COMMAND'), so
    # registering here, before starship, guarantees direnv's exports land
    # before starship reads the environment on every prompt.
    # """
    local direnv
    direnv="${KOOPA_PREFIX:?}/bin/direnv"
    if [[ ! -x "$direnv" ]]
    then
        return 0
    fi
    local nounset=0
    [[ -o nounset ]] && nounset=1
    [[ "$nounset" -eq 1 ]] && set +o nounset
    unset -v \
        DIRENV_DIFF \
        DIRENV_DIR \
        DIRENV_FILE \
        DIRENV_WATCHES
    local cache_file="${XDG_CACHE_HOME:?}/koopa/shell-init/direnv-hook-bash.sh"
    if [[ ! -f "$cache_file" ]] || [[ "$direnv" -nt "$cache_file" ]]
    then
        mkdir -p "${cache_file%/*}"
        "$direnv" hook bash > "$cache_file"
    fi
    # shellcheck source=/dev/null
    source "$cache_file"
    # shellcheck disable=SC2329  # Invoked indirectly via precmd_functions.
    _direnv_hook() {
        local previous_exit_status=$?
        trap -- '' SIGINT
        local hook_timeout="${KOOPA_DIRENV_TIMEOUT:-5}"
        local hook_gtimeout="${KOOPA_PREFIX:?}/bin/gtimeout"
        if [[ "$hook_timeout" -gt 0 ]] && [[ -x "$hook_gtimeout" ]]
        then
            eval "$("$hook_gtimeout" "$hook_timeout" "${KOOPA_PREFIX:?}/bin/direnv" export bash)"
        else
            eval "$("${KOOPA_PREFIX:?}/bin/direnv" export bash)"
        fi
        trap - SIGINT
        return "$previous_exit_status"
    }
    if [[ ";${precmd_functions[*]:-};" != *';_direnv_hook;'* ]]
    then
        precmd_functions+=(_direnv_hook)
    fi
    local timeout="${KOOPA_DIRENV_TIMEOUT:-5}"
    local gtimeout="${KOOPA_PREFIX:?}/bin/gtimeout"
    local -a direnv_cmd=("$direnv" export bash)
    if [[ "$timeout" -gt 0 ]] && [[ -x "$gtimeout" ]]
    then
        direnv_cmd=("$gtimeout" "$timeout" "${direnv_cmd[@]}")
    fi
    # Suppress direnv's startup stderr banner during VS Code shell-integration
    # injection so pre-prompt output cannot arrive before the first OSC 633
    # sequence and force command-detection fallback.
    if [[ -n "${VSCODE_INJECTION:-}${VSCODE_SHELL_INTEGRATION:-}" ]]
    then
        eval "$(DIRENV_LOG_FORMAT='' "${direnv_cmd[@]}")"
    else
        eval "$("${direnv_cmd[@]}")"
    fi
    [[ "$nounset" -eq 1 ]] && set -o nounset
    return 0
}
