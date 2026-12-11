#!/usr/bin/env zsh

_koopa_activate_zoxide() {
    local zoxide
    zoxide="${KOOPA_PREFIX:?}/bin/zoxide"
    if [[ ! -x "$zoxide" ]]
    then
        return 0
    fi
    local nounset=0
    [[ -o nounset ]] && nounset=1
    [[ "$nounset" -eq 1 ]] && set +o nounset
    local cache_file="${XDG_CACHE_HOME:?}/koopa/shell-init/zoxide-zsh.sh"
    if [[ ! -f "$cache_file" ]] || [[ "$zoxide" -nt "$cache_file" ]]
    then
        mkdir -p "${cache_file%/*}"
        "$zoxide" init 'zsh' > "$cache_file"
    fi
    source "$cache_file"
    # Unlike the bash and posix init scripts, zsh's does not drop the
    # lazy aliases.
    unalias z zi 2>/dev/null || true
    [[ "$nounset" -eq 1 ]] && set -o nounset
    return 0
}
