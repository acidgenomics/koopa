#!/bin/sh
# shellcheck disable=all

_koopa_activate_aliases() {
    _koopa_is_interactive || return 0
    _koopa_activate_coreutils_aliases
    local bin_prefix
    bin_prefix="${KOOPA_PREFIX:?}/bin"
    local xdg_data_home
    xdg_data_home="${XDG_DATA_HOME:?}"
    alias ......='cd ../../../../../'
    alias .....='cd ../../../../'
    alias ....='cd ../../../'
    alias ...='cd ../../'
    alias ..='cd ..'
    alias :q='exit'
    alias c='clear'
    alias d='clear; cd -; l'
    alias e='exit'
    alias g='git'
    alias h='history'
    alias k='_koopa_alias_k'
    alias kb='_koopa_alias_kb'
    alias kbs='_koopa_alias_kbs'
    alias kdev='_koopa_alias_kdev'
    alias l='_koopa_alias_l'
    alias l.='l -d .*'
    alias l1='ls -1'
    alias la='l -a'
    alias lh='l | head'
    alias ll='l -l'
    alias lt='l | tail'
    alias q='exit'
    alias realcd='_koopa_alias_realcd'
    alias today='_koopa_alias_today'
    alias u='clear; cd ../; pwd; l'
    alias variable-bodies='typeset -p'
    alias variable-names='compgen -A variable | sort'
    alias venv='_koopa_alias_venv'
    alias week='_koopa_alias_week'
    if [[ -x "${bin_prefix}/asdf" ]]
    then
        alias asdf='_koopa_activate_asdf; asdf'
    fi
    if [[ -x "${bin_prefix}/black" ]]
    then
        alias black='black --line-length=79'
    fi
    if [[ -x "${bin_prefix}/broot" ]]
    then
        alias br='_koopa_activate_broot; br'
        alias br-size='br --sort-by-size'
    fi
    if [[ -x "${bin_prefix}/chezmoi" ]]
    then
        alias cm='chezmoi'
    fi
    if [[ -x "${bin_prefix}/colorls" ]]
    then
        alias cls='_koopa_alias_colorls'
    fi
    if [[ -x "${bin_prefix}/conda" ]]
    then
        alias conda='_koopa_activate_conda; conda'
    fi
    if [[ -x "${bin_prefix}/fd" ]]
    then
        alias fd='fd --absolute-path --ignore-case --no-ignore'
    fi
    if [[ -x "${bin_prefix}/glances" ]]
    then
        alias glances='_koopa_alias_glances'
    fi
    if [[ -x "${bin_prefix}/nvim" ]]
    then
        alias nvim-vanilla='_koopa_alias_nvim_vanilla'
        if [[ -x "${bin_prefix}/fzf" ]]
        then
            alias nvim-fzf='_koopa_alias_nvim_fzf'
        fi
    fi
    if [[ -x "${bin_prefix}/pyenv" ]]
    then
        alias pyenv='_koopa_activate_pyenv; pyenv'
    fi
    if [[ -x "${bin_prefix}/python3" ]]
    then
        alias python3-dev='PYTHONPATH="$(pwd)" python3'
    fi
    if [[ -x '/usr/local/bin/R' ]] || [[ -x '/usr/bin/R' ]]
    then
        alias R='R --no-restore --no-save --quiet'
    fi
    if [[ -x "${bin_prefix}/pyenv" ]]
    then
        alias radian='radian --no-restore --no-save --quiet'
    fi
    if [[ -x "${bin_prefix}/rbenv" ]]
    then
        alias rbenv='_koopa_activate_rbenv; rbenv'
    fi
    if [[ -x '/usr/bin/shasum' ]]
    then
        alias sha256='shasum -a 256'
    fi
    if [[ -x "${bin_prefix}/tmux" ]]
    then
        alias tmux-vanilla='_koopa_alias_tmux_vanilla'
    fi
    if [[ -x "${bin_prefix}/vim" ]]
    then
        alias vim-vanilla='_koopa_alias_vim_vanilla'
        if [[ -x "${bin_prefix}/fzf" ]]
        then
            alias vim-fzf='_koopa_alias_vim_fzf'
        fi
    fi
    if [[ -x "${bin_prefix}/walk" ]]
    then
        alias lk='_koopa_walk'
    fi
    if [[ -x "${bin_prefix}/zoxide" ]]
    then
        alias z='_koopa_activate_zoxide; __zoxide_z'
        alias zi='_koopa_activate_zoxide; __zoxide_zi'
        alias j='z'
    fi
    if [[ -f "${HOME:?}/.aliases" ]]
    then
        source "${HOME:?}/.aliases"
    fi
    if [[ -f "${HOME:?}/.aliases-private" ]]
    then
        source "${HOME:?}/.aliases-private"
    fi
    if [[ -f "${HOME:?}/.aliases-work" ]]
    then
        source "${HOME:?}/.aliases-work"
    fi
    return 0
}

_koopa_activate_antigravity_cli() {
    export AGY_CLI_DISABLE_AUTO_UPDATE=true
    return 0
}

_koopa_activate_asdf() {
    local prefix
    prefix="${1:-}"
    if [[ -z "$prefix" ]]
    then
        prefix="${KOOPA_PREFIX:?}/opt/asdf"
    fi
    if [[ ! -d "$prefix" ]]
    then
        return 0
    fi
    local script
    script="${prefix}/libexec/asdf.sh"
    if [[ ! -r "$script" ]]
    then
        return 0
    fi
    local nounset=0
    [[ -o nounset ]] && nounset=1
    [[ "$nounset" -eq 1 ]] && set +o nounset
    source "$script"
    unalias asdf 2>/dev/null || true
    [[ "$nounset" -eq 1 ]] && set -o nounset
    return 0
}

_koopa_activate_atuin() {
    _koopa_is_root && return 0
    local atuin
    atuin="${KOOPA_PREFIX:?}/bin/atuin"
    if [[ ! -x "$atuin" ]]
    then
        return 0
    fi
    local shell
    shell="${KOOPA_SHELL##*/}"
    case "$shell" in
        'bash' | \
        'zsh')
            ;;
        *)
            return 0
            ;;
    esac
    local cache_file="${XDG_CACHE_HOME:?}/koopa/shell-init/atuin-${shell}.sh"
    if [[ ! -f "$cache_file" ]] || [[ "$atuin" -nt "$cache_file" ]]
    then
        mkdir -p "${cache_file%/*}"
        "$atuin" init "$shell" --disable-up-arrow > "$cache_file"
    fi
    local nounset=0
    [[ -o nounset ]] && nounset=1
    [[ "$nounset" -eq 1 ]] && set +o nounset
    source "$cache_file"
    [[ "$nounset" -eq 1 ]] && set -o nounset
    return 0
}

_koopa_activate_bat() {
    [[ -x "${KOOPA_PREFIX:?}/bin/bat" ]] || return 0
    local prefix
    prefix="${XDG_CONFIG_HOME:?}/bat"
    if [[ ! -d "$prefix" ]]
    then
        return 0
    fi
    local conf_file
    conf_file="${prefix}/config"
    if [[ ! -f "$conf_file" ]]
    then
        return 0
    fi
    export BAT_CONFIG_PATH="$conf_file"
    return 0
}

_koopa_activate_bootstrap() {
    local bootstrap_prefix
    bootstrap_prefix="${XDG_DATA_HOME:-${HOME:?}/.local/share}/koopa-bootstrap"
    if [[ ! -d "$bootstrap_prefix" ]]
    then
        return 0
    fi
    local opt_prefix
    opt_prefix="${KOOPA_PREFIX:?}/opt"
    if [[ -d "${opt_prefix}/bash" ]] \
        && [[ -d "${opt_prefix}/coreutils" ]] \
        && [[ -d "${opt_prefix}/openssl3" ]] \
        && [[ -d "${opt_prefix}/python3.12" ]] \
        && [[ -d "${opt_prefix}/zlib" ]]
    then
        return 0
    fi
    _koopa_add_to_path_start "${bootstrap_prefix}/bin"
    return 0
}

_koopa_activate_broot() {
    [[ -x "${KOOPA_PREFIX:?}/bin/broot" ]] || return 0
    local config_dir
    config_dir="${XDG_CONFIG_HOME:?}/broot"
    if [[ ! -d "$config_dir" ]]
    then
        return 0
    fi
    local shell
    shell="${KOOPA_SHELL##*/}"
    case "$shell" in
        'bash' | \
        'zsh')
            ;;
        *)
            return 0
            ;;
    esac
    local script
    script="${config_dir}/launcher/bash/br"
    if [[ ! -f "$script" ]]
    then
        return 0
    fi
    local nounset=0
    [[ -o nounset ]] && nounset=1
    [[ "$nounset" -eq 1 ]] && set +o nounset
    source "$script"
    unalias br 2>/dev/null || true
    [[ "$nounset" -eq 1 ]] && set -o nounset
    return 0
}

_koopa_activate_ca_certificates() {
    local prefix
    prefix="${XDG_DATA_HOME:?}/ca-certificates"
    local file
    file="${prefix}/cacert.pem"
    if [[ ! -f "$file" ]] && _koopa_is_linux
    then
        prefix='/etc/ssl/certs'
        file="${prefix}/ca-certificates.crt"
    fi
    if [[ ! -f "$file" ]]
    then
        prefix="$(_koopa_opt_prefix)/ca-certificates/share/\
ca-certificates"
        file="${prefix}/cacert.pem"
    fi
    if [[ ! -f "$file" ]]
    then
        return 0
    fi
    export AWS_CA_BUNDLE="$file"
    export CURL_CA_BUNDLE="$file"
    export DEFAULT_CA_BUNDLE_PATH="$prefix"
    export NODE_EXTRA_CA_CERTS="$file"
    export REQUESTS_CA_BUNDLE="$file"
    export GIT_SSL_CAINFO="$file"
    export SSL_CERT_FILE="$file"
    if _koopa_is_linux && [[ -d '/etc/ssl/certs' ]]
    then
        export SSL_CERT_DIR='/etc/ssl/certs'
    fi
    return 0
}

_koopa_activate_color_mode_sync() {
    _koopa_is_interactive || return 0
    _koopa_zsh_color_mode_sync() {
        local new_mode
        if _koopa_is_light_mode
        then
            new_mode='light'
        else
            new_mode='dark'
        fi
        [[ "${KOOPA_COLOR_MODE:-}" != "$new_mode" ]] || return 0
        export KOOPA_COLOR_MODE="$new_mode"
        __koopa_warn "Terminal appearance changed to ${new_mode} mode. Updating shell colors."
        unset -v FZF_DEFAULT_OPTS
        _koopa_activate_fzf
        _koopa_activate_dircolors
        _koopa_activate_difftastic
        local _palette
        if [[ "$new_mode" == 'light' ]]
        then
            _palette="${XDG_CONFIG_HOME:-${HOME}/.config}/zsh/dracula-pro-alucard-colors.zsh"
        else
            _palette="${XDG_CONFIG_HOME:-${HOME}/.config}/zsh/dracula-pro-colors.zsh"
        fi
        [[ -f "$_palette" ]] && source "$_palette"
        if [[ -z "${KOOPA_COLOR_MODE_SYNCING:-}" ]]
        then
            local applied_file="${HOME:?}/.cache/koopa/color-mode-applied"
            if [[ ! -f "$applied_file" ]] || \
                [[ "$(<"$applied_file")" != "$new_mode" ]]
            then
                local log_file="${XDG_CACHE_HOME:?}/koopa/logs/color-mode.log"
                mkdir -p "${log_file%/*}"
                "${KOOPA_PREFIX:?}/bin/koopa" configure user color-mode \
                    >>"$log_file" 2>&1 &!
            fi
        fi
        return 0
    }
    autoload -Uz add-zsh-hook
    add-zsh-hook precmd _koopa_zsh_color_mode_sync
    return 0
}

_koopa_activate_color_mode() {
    if [[ "$OSTYPE" == darwin* ]]
    then
        if _koopa_is_light_mode
        then
            KOOPA_COLOR_MODE='light'
        else
            KOOPA_COLOR_MODE='dark'
        fi
    elif [[ -n "${TMUX:-}" ]]
    then
        if _koopa_is_light_mode
        then
            KOOPA_COLOR_MODE='light'
        else
            KOOPA_COLOR_MODE='dark'
        fi
    elif [[ -z "${KOOPA_COLOR_MODE:-}" ]]
    then
        KOOPA_COLOR_MODE="$(_koopa_color_mode)"
    fi
    if [[ -n "${KOOPA_COLOR_MODE:-}" ]]
    then
        export KOOPA_COLOR_MODE
        if _koopa_is_interactive
        then
            local cache_file="${HOME:?}/.cache/koopa/color-mode"
            if [[ ! -f "$cache_file" ]] || \
                [[ "$(<"$cache_file")" != "$KOOPA_COLOR_MODE" ]]
            then
                mkdir -p "${cache_file%/*}"
                printf '%s\n' "$KOOPA_COLOR_MODE" > "$cache_file"
            fi
            local applied_file="${HOME:?}/.cache/koopa/color-mode-applied"
            if [[ ! -f "$applied_file" ]] || \
                [[ "$(<"$applied_file")" != "$KOOPA_COLOR_MODE" ]]
            then
                if [[ -z "${KOOPA_COLOR_MODE_SYNCING:-}" ]]
                then
                    local log_file="${XDG_CACHE_HOME:?}/koopa/logs/color-mode.log"
                    mkdir -p "${log_file%/*}"
                    "${KOOPA_PREFIX:?}/bin/koopa" configure user color-mode \
                        >>"$log_file" 2>&1 &!
                fi
            fi
        fi
    else
        unset -v KOOPA_COLOR_MODE
    fi
    return 0
}

_koopa_activate_conda() {
    local prefix
    prefix="${KOOPA_PREFIX:?}/opt/conda"
    if [[ ! -d "$prefix" ]]
    then
        return 0
    fi
    local conda
    conda="${prefix}/bin/conda"
    if [[ ! -x "$conda" ]]
    then
        return 0
    fi
    local shell
    shell="${KOOPA_SHELL##*/}"
    case "$shell" in
        'bash' | \
        'zsh')
            ;;
        *)
            shell='posix'
            ;;
    esac
    (( ${+aliases[conda]} )) && unalias conda
    local cache_file="${XDG_CACHE_HOME:?}/koopa/shell-init/conda-${shell}.sh"
    if [[ ! -f "$cache_file" ]] || [[ "$conda" -nt "$cache_file" ]]
    then
        mkdir -p "${cache_file%/*}"
        "$conda" "shell.${shell}" 'hook' > "$cache_file"
    fi
    source "$cache_file"
    return 0
}

_koopa_activate_copilot_cli() {
    [[ -x "${KOOPA_PREFIX:?}/bin/copilot" ]] || return 0
    export COPILOT_AUTO_UPDATE=false
    _koopa_is_interactive || return 0
    copilot() {
        if [[ -n "${KOOPA_BUCKET:-}" ]] && [[ -d "${KOOPA_BUCKET}/.obsidian" ]]
        then
            command copilot --add-dir "$KOOPA_BUCKET" "$@"
        else
            command copilot "$@"
        fi
    }
    return 0
}

_koopa_activate_coreutils_aliases() {
    local bin_prefix
    bin_prefix="${KOOPA_PREFIX:?}/bin"
    if [[ -x "${bin_prefix}/gcp" ]]
    then
        alias gcp='gcp --interactive --recursive --verbose'
    fi
    if [[ -x "${bin_prefix}/gln" ]]
    then
        alias gln='gln --interactive --no-dereference --symbolic --verbose'
    fi
    if [[ -x "${bin_prefix}/gmkdir" ]]
    then
        alias gmkdir='gmkdir --parents --verbose'
    fi
    if [[ -x "${bin_prefix}/gmv" ]]
    then
        alias gmv='gmv --interactive --verbose'
    fi
    if [[ -x "${bin_prefix}/grm" ]]
    then
        alias grm='grm --interactive=once --verbose'
    fi
    return 0
}

_koopa_activate_databricks_cli() {
    export DATABRICKS_AITOOLS_AUTO_INSTALL=false
    return 0
}

_koopa_activate_difftastic() {
    [[ -x "${KOOPA_PREFIX:?}/bin/difft" ]] || return 0
    DFT_BACKGROUND="${KOOPA_COLOR_MODE:?}"
    DFT_DISPLAY='side-by-side'
    export DFT_BACKGROUND DFT_DISPLAY
    return 0
}

_koopa_activate_dircolors() {
    [[ -n "${SHELL:-}" ]] || return 0
    local dircolors
    dircolors="${KOOPA_PREFIX:?}/bin/gdircolors"
    if [[ ! -x "$dircolors" ]]
    then
        return 0
    fi
    local prefix
    prefix="${XDG_CONFIG_HOME:?}/dircolors"
    if [[ ! -d "$prefix" ]]
    then
        return 0
    fi
    local conf_file
    conf_file="${prefix}/dircolors-${KOOPA_COLOR_MODE:?}"
    if [[ ! -f "$conf_file" ]]
    then
        return 0
    fi
    eval "$("$dircolors" "$conf_file")"
    alias gdir='gdir --color=auto'
    alias gegrep='gegrep --color=auto'
    alias gfgrep='gfgrep --color=auto'
    alias ggrep='ggrep --color=auto'
    alias gls='gls --color=auto'
    alias gvdir='gvdir --color=auto'
    return 0
}

_koopa_activate_direnv() {
    local direnv
    direnv="${KOOPA_PREFIX:?}/bin/direnv"
    if [[ ! -x "$direnv" ]]
    then
        return 0
    fi
    local shell
    shell="${KOOPA_SHELL##*/}"
    local nounset=0
    [[ -o nounset ]] && nounset=1
    [[ "$nounset" -eq 1 ]] && set +o nounset
    unset -v \
        DIRENV_DIFF \
        DIRENV_DIR \
        DIRENV_FILE \
        DIRENV_WATCHES
    case "$shell" in
        'bash' | \
        'zsh')
            local cache_file="${XDG_CACHE_HOME:?}/koopa/shell-init/direnv-hook-${shell}.sh"
            if [[ ! -f "$cache_file" ]] || [[ "$direnv" -nt "$cache_file" ]]
            then
                mkdir -p "${cache_file%/*}"
                "$direnv" hook "$shell" > "$cache_file"
            fi
            source "$cache_file"
            if [[ "$shell" == 'bash' ]]
            then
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
            else
                _direnv_hook() {
                    trap -- '' SIGINT
                    local hook_timeout="${KOOPA_DIRENV_TIMEOUT:-5}"
                    local hook_gtimeout="${KOOPA_PREFIX:?}/bin/gtimeout"
                    if [[ "$hook_timeout" -gt 0 ]] && [[ -x "$hook_gtimeout" ]]
                    then
                        eval "$("$hook_gtimeout" "$hook_timeout" "${KOOPA_PREFIX:?}/bin/direnv" export zsh)"
                    else
                        eval "$("${KOOPA_PREFIX:?}/bin/direnv" export zsh)"
                    fi
                    trap - SIGINT
                }
            fi
            local timeout="${KOOPA_DIRENV_TIMEOUT:-5}"
            local gtimeout="${KOOPA_PREFIX:?}/bin/gtimeout"
            local -a direnv_cmd
            direnv_cmd=("$direnv" export "$shell")
            if [[ "$timeout" -gt 0 ]] && [[ -x "$gtimeout" ]]
            then
                direnv_cmd=("$gtimeout" "$timeout" "${direnv_cmd[@]}"))
            fi
            if [[ -n "${VSCODE_INJECTION:-}${VSCODE_SHELL_INTEGRATION:-}" ]]
            then
                eval "$(DIRENV_LOG_FORMAT='' "${direnv_cmd[@]}")"
            else
                eval "$("${direnv_cmd[@]}")"
            fi
            ;;
    esac
    [[ "$nounset" -eq 1 ]] && set -o nounset
    return 0
}

_koopa_activate_docker() {
    _koopa_add_to_path_start "${HOME:?}/.docker/bin"
    return 0
}

_koopa_activate_fzf() {
    [[ -x "${KOOPA_PREFIX:?}/bin/fzf" ]] || return 0
    if [[ -z "${FZF_DEFAULT_OPTS:-}" ]]
    then
        export FZF_DEFAULT_OPTS="--border --color ${KOOPA_COLOR_MODE:?} --multi"
    fi
    return 0
}

_koopa_activate_gcc_colors() {
    [[ -n "${GCC_COLORS:-}" ]] && return 0
    export GCC_COLORS="caret=01;32:error=01;31:locus=01:note=01;36:\
quote=01:warning=01;35"
    return 0
}

_koopa_activate_julia() {
    [[ -x "${KOOPA_PREFIX:?}/bin/julia" ]] || return 0
    JULIA_DEPOT_PATH="${HOME:?}/.julia"
    JULIA_NUM_THREADS="${KOOPA_CPU_COUNT:?}"
    export JULIA_DEPOT_PATH JULIA_NUM_THREADS
    return 0
}

_koopa_activate_lesspipe() {
    local lesspipe
    lesspipe="${KOOPA_PREFIX:?}/bin/lesspipe.sh"
    if [[ ! -x "$lesspipe" ]]
    then
        return 0
    fi
    export LESS='-R'
    export LESSANSIMIDCHARS="0123456789;[?!\"'#%()*+ SetMark"
    export LESSCHARSET='utf-8'
    export LESSCOLOR='yes'
    export LESSOPEN="|${lesspipe} %s"
    export LESSQUIET=1
    export LESS_ADVANCED_PREPROCESSOR=1
    return 0
}

_koopa_activate_lig_part() {
    local part="$1"
    local lig="${KOOPA_PREFIX:?}/bin/lig"
    [[ -x "$lig" ]] || return 0
    [[ -o interactive ]] || return 0
    [[ -z "${LIG_DISABLE:-}" ]] || return 0
    if [[ -n "${KOOPA_AGENT:-}" ]]
    then
        [[ "$KOOPA_AGENT" == '0' ]] || return 0
    elif [[ -n "${AI_AGENT:-}${PI_CODING_AGENT:-}${CLAUDE_CODE_CHILD_SESSION:-}${COPILOT_CLI:-}${GEMINI_CLI:-}" ]]
    then
        return 0
    fi
    if [[ "${TERM_PROGRAM:-}" == 'vscode' || -n "${VSCODE_INJECTION:-}" || -n "${VSCODE_SHELL_INTEGRATION:-}" ]]
    then
        return 0
    fi
    local cache_file="${XDG_CACHE_HOME:?}/koopa/shell-init/lig-zsh-${part}.sh"
    if [[ ! -s "$cache_file" ]] || [[ "$lig" -nt "$cache_file" ]]
    then
        mkdir -p "${cache_file%/*}" || return 1
        local tmp_file="${cache_file}.$$"
        if ! "$lig" init zsh "$part" > "$tmp_file"
        then
            rm -f "$tmp_file"
            return 1
        fi
        if [[ ! -s "$tmp_file" ]] || ! mv -f "$tmp_file" "$cache_file"
        then
            rm -f "$tmp_file"
            return 1
        fi
    fi
    local nounset=0
    [[ -o nounset ]] && nounset=1
    [[ "$nounset" -eq 1 ]] && set +o nounset
    source "$cache_file"
    local lig_status=$?
    if [[ "$nounset" -eq 1 ]]
    then
        set -o nounset
    fi
    return "$lig_status"
}

_koopa_activate_lig_pre() {
    _koopa_activate_lig_part 'pre'
}

_koopa_activate_lig_post() {
    _koopa_activate_lig_part 'post'
}

_koopa_activate_micromamba() {
    if [[ -z "${MAMBA_ROOT_PREFIX:-}" ]]
    then
        export MAMBA_ROOT_PREFIX="${HOME:?}/.mamba"
    fi
    return 0
}

_koopa_activate_op() {
    local plugins_file
    plugins_file="${OP_CONFIG_DIR:-${XDG_CONFIG_HOME:?}/op}/plugins.sh"
    [[ -f "$plugins_file" ]] || return 0
    local nounset=0
    [[ -o nounset ]] && nounset=1
    [[ "$nounset" -eq 1 ]] && set +o nounset
    source "$plugins_file"
    [[ "$nounset" -eq 1 ]] && set -o nounset
    return 0
}

_koopa_activate_path_helper() {
    local path_helper
    path_helper='/usr/libexec/path_helper'
    if [[ ! -x "$path_helper" ]]
    then
        return 0
    fi
    local nounset=0
    [[ -o nounset ]] && nounset=1
    [[ "$nounset" -eq 1 ]] && set +o nounset
    eval "$("$path_helper" -s)"
    [[ "$nounset" -eq 1 ]] && set -o nounset
    return 0
}

_koopa_activate_pipx() {
    [[ -x "${KOOPA_PREFIX:?}/bin/pipx" ]] || return 0
    local prefix
    prefix="${XDG_DATA_HOME:?}/pipx"
    if [[ ! -d "$prefix" ]]
    then
        mkdir -p "$prefix" >/dev/null
    fi
    _koopa_add_to_path_start "${prefix}/bin"
    PIPX_HOME="$prefix"
    PIPX_BIN_DIR="${prefix}/bin"
    export PIPX_HOME PIPX_BIN_DIR
    return 0
}

_koopa_activate_profile_files() {
    if [[ -r "${HOME:?}/.profile-personal" ]]
    then
        source "${HOME:?}/.profile-personal"
    fi
    if [[ -r "${HOME:?}/.profile-work" ]]
    then
        source "${HOME:?}/.profile-work"
    fi
    if [[ -r "${HOME:?}/.profile-private" ]]
    then
        source "${HOME:?}/.profile-private"
    fi
    if [[ -r "${HOME:?}/.secrets" ]]
    then
        source "${HOME:?}/.secrets"
    fi
    if [[ -r "${HOME:?}/.secrets-personal" ]]
    then
        source "${HOME:?}/.secrets-personal"
    fi
    if [[ -r "${HOME:?}/.secrets-work" ]]
    then
        source "${HOME:?}/.secrets-work"
    fi
    return 0
}

_koopa_activate_pyenv() {
    [[ -n "${PYENV_ROOT:-}" ]] && return 0
    local prefix
    prefix="${KOOPA_PREFIX:?}/opt/pyenv"
    if [[ ! -d "$prefix" ]]
    then
        return 0
    fi
    local pyenv
    pyenv="${prefix}/bin/pyenv"
    if [[ ! -r "$pyenv" ]]
    then
        return 0
    fi
    export PYENV_ROOT="$prefix"
    export PYENV_LOCAL_SHIM="${HOME:?}/.pyenv_local_shim"
    if [[ ! -d "$PYENV_LOCAL_SHIM" ]]
    then
        mkdir -p "$PYENV_LOCAL_SHIM"
    fi
    _koopa_add_to_path_start "$PYENV_LOCAL_SHIM"
    local nounset=0
    [[ -o nounset ]] && nounset=1
    [[ "$nounset" -eq 1 ]] && set +o nounset
    local cache_file="${XDG_CACHE_HOME:?}/koopa/shell-init/pyenv-${KOOPA_SHELL##*/}.sh"
    if [[ ! -f "$cache_file" ]] || [[ "$pyenv" -nt "$cache_file" ]]
    then
        mkdir -p "${cache_file%/*}"
        "$pyenv" virtualenv-init - > "$cache_file"
    fi
    source "$cache_file"
    unalias pyenv 2>/dev/null || true
    [[ "$nounset" -eq 1 ]] && set -o nounset
    return 0
}

_koopa_activate_pyright() {
    [[ -x "${KOOPA_PREFIX:?}/bin/pyright" ]] || return 0
    export PYRIGHT_PYTHON_IGNORE_WARNINGS='1'
    return 0
}

_koopa_activate_python() {
    if [[ -z "${PIP_REQUIRE_VIRTUALENV:-}" ]]
    then
        export PIP_REQUIRE_VIRTUALENV='true'
    fi
    if [[ -z "${PYTHONPYCACHEPREFIX:-}" ]]
    then
        export PYTHONPYCACHEPREFIX="${XDG_CACHE_HOME:-${HOME:?}/.cache}/python"
    fi
    if [[ -z "${PYTHONSTARTUP:-}" ]]
    then
        local startup_file
        startup_file="${HOME:?}/.pyrc"
        if [[ -f "$startup_file" ]]
        then
            export PYTHONSTARTUP="$startup_file"
        fi
    fi
    if [[ -z "${PYTHONWARNINGS:-}" ]]
    then
        export PYTHONWARNINGS='ignore::SyntaxWarning'
    fi
    if [[ -z "${VIRTUAL_ENV_DISABLE_PROMPT:-}" ]]
    then
        export VIRTUAL_ENV_DISABLE_PROMPT=1
    fi
    return 0
}

_koopa_activate_rbenv() {
    [[ -n "${RBENV_ROOT:-}" ]] && return 0
    local prefix
    prefix="${KOOPA_PREFIX:?}/opt/rbenv"
    if [[ ! -d "$prefix" ]]
    then
        return 0
    fi
    local rbenv
    rbenv="${prefix}/bin/rbenv"
    if [[ ! -r "$rbenv" ]]
    then
        return 0
    fi
    export RBENV_ROOT="$prefix"
    local nounset=0
    [[ -o nounset ]] && nounset=1
    [[ "$nounset" -eq 1 ]] && set +o nounset
    local cache_file="${XDG_CACHE_HOME:?}/koopa/shell-init/rbenv-${KOOPA_SHELL##*/}.sh"
    if [[ ! -f "$cache_file" ]] || [[ "$rbenv" -nt "$cache_file" ]]
    then
        mkdir -p "${cache_file%/*}"
        "$rbenv" init - > "$cache_file"
    fi
    source "$cache_file"
    unalias rbenv 2>/dev/null || true
    [[ "$nounset" -eq 1 ]] && set -o nounset
    return 0
}

_koopa_activate_ripgrep() {
    [[ -x "${KOOPA_PREFIX:?}/bin/rg" ]] || return 0
    local config_file
    config_file="${XDG_CONFIG_HOME:?}/ripgrep/config"
    if [[ -f "$config_file" ]]
    then
        RIPGREP_CONFIG_PATH="$config_file"
        export RIPGREP_CONFIG_PATH
    fi
    return 0
}

_koopa_activate_roborev() {
    export ROBOREV_TELEMETRY_ENABLED=0
    return 0
}

_koopa_activate_ruby() {
    local prefix
    prefix="${HOME:?}/.gem"
    export GEM_HOME="$prefix"
    _koopa_add_to_path_start "${prefix}/bin"
    return 0
}

_koopa_activate_sem() {
    export SEM_NO_TELEMETRY=1
    return 0
}

_koopa_activate_starship() {
    local starship
    starship="${KOOPA_PREFIX:?}/bin/starship"
    if [[ ! -x "$starship" ]]
    then
        return 0
    fi
    local shell
    shell="${KOOPA_SHELL##*/}"
    case "$shell" in
        'bash' | \
        'zsh')
            ;;
        *)
            return 0
            ;;
    esac
    if [[ -n "${STARSHIP_SHELL:-}" ]] && [[ "$STARSHIP_SHELL" != "$shell" ]]
    then
        unset -v STARSHIP_SHELL
    fi
    export STARSHIP_LOG='error'
    local nounset=0
    [[ -o nounset ]] && nounset=1
    [[ "$nounset" -eq 1 ]] && set +o nounset
    local cache_file="${XDG_CACHE_HOME:?}/koopa/shell-init/starship-${shell}.sh"
    if [[ ! -f "$cache_file" ]] || [[ "$starship" -nt "$cache_file" ]]
    then
        mkdir -p "${cache_file%/*}"
        "$starship" init "$shell" > "$cache_file"
    fi
    source "$cache_file"
    [[ "$nounset" -eq 1 ]] && set -o nounset
    return 0
}

_koopa_activate_tealdeer() {
    [[ -x "${KOOPA_PREFIX:?}/bin/tldr" ]] || return 0
    if [[ -z "${TEALDEER_CONFIG_DIR:-}" ]]
    then
        TEALDEER_CONFIG_DIR="${XDG_CONFIG_HOME:?}/tealdeer"
    fi
    export TEALDEER_CONFIG_DIR
    return 0
}

_koopa_activate_today_bucket() {
    _koopa_is_interactive || return 0
    local bucket_dir
    bucket_dir="${KOOPA_BUCKET:-}"
    if [[ -n "$bucket_dir" ]]
    then
        [[ -d "$KOOPA_BUCKET" ]] || return 0
    elif [[ -d "${HOME:?}/bucket" ]]
    then
        bucket_dir="${HOME:?}/bucket"
    elif [[ -d "${HOME:?}/Documents/bucket" ]]
    then
        bucket_dir="${HOME:?}/Documents/bucket"
    else
        return 0
    fi
    bucket_dir="$(_koopa_realpath "$bucket_dir")"
    export KOOPA_BUCKET="$bucket_dir"
    local today_subdirs
    today_subdirs="$(date '+%Y/%m/%d')"
    mkdir -p \
        "${bucket_dir}/${today_subdirs}" \
        >/dev/null
    local today_link
    for today_link in \
        "${HOME:?}/today" \
        "${HOME:?}/Documents/today"
    do
        if [[ -d "$today_link" ]] && \
            _koopa_str_detect_posix \
                "$(_koopa_realpath "$today_link")" \
                "$today_subdirs"
        then
            continue
        fi
        ln -fns \
            "${bucket_dir}/${today_subdirs}" \
            "$today_link" \
            >/dev/null
    done
    return 0
}

_koopa_activate_xdg() {
    [[ -z "${XDG_CACHE_HOME:-}" ]] && XDG_CACHE_HOME="${HOME:?}/.cache"
    [[ -z "${XDG_CONFIG_DIRS:-}" ]] && XDG_CONFIG_DIRS='/etc/xdg'
    [[ -z "${XDG_CONFIG_HOME:-}" ]] && XDG_CONFIG_HOME="${HOME:?}/.config"
    [[ -z "${XDG_DATA_DIRS:-}" ]] && XDG_DATA_DIRS='/usr/local/share:/usr/share'
    [[ -z "${XDG_DATA_HOME:-}" ]] && XDG_DATA_HOME="${HOME:?}/.local/share"
    [[ -z "${XDG_STATE_HOME:-}" ]] && XDG_STATE_HOME="${HOME:?}/.local/state"
    export \
        XDG_CACHE_HOME \
        XDG_CONFIG_DIRS \
        XDG_CONFIG_HOME \
        XDG_DATA_DIRS \
        XDG_DATA_HOME \
        XDG_STATE_HOME
    return 0
}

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
    unalias z zi 2>/dev/null || true
    [[ "$nounset" -eq 1 ]] && set -o nounset
    return 0
}

_koopa_activate_zsh_aliases() {
    local user_aliases
    user_aliases="${HOME}/.zsh_aliases"
    if [[ -f "$user_aliases" ]]
    then
        source "$user_aliases"
    fi
    return 0
}

_koopa_activate_zsh_bashcompinit() {
    autoload -Uz bashcompinit && bashcompinit 2>/dev/null
    return 0
}

_koopa_activate_zsh_colors() {
    autoload -Uz colors && colors 2>/dev/null
    return 0
}

_koopa_activate_zsh_compinit() {
    autoload -Uz compinit
    local _zcompdump="${ZDOTDIR:-${HOME:?}}/.zcompdump"
    local _newest
    _newest=("${KOOPA_PREFIX:?}/share/zsh/site-functions"/*(Nom[1]N))
    if [[ -n ${_zcompdump}(#qN.mh-24) ]] \
        && { [[ -z "$_newest" ]] || [[ ! "$_newest" -nt "$_zcompdump" ]]; }
    then
        compinit -C 2>/dev/null
    else
        compinit 2>/dev/null
    fi
    return 0
}

_koopa_activate_zsh_completion() {
    local opt_prefix
    opt_prefix="${KOOPA_PREFIX:?}/opt"
    local aws_zsh
    aws_zsh="${opt_prefix}/aws-cli/share/zsh/site-functions/aws_zsh_completer.sh"
    [[ -f "$aws_zsh" ]] && source "$aws_zsh"
    local gcloud_zsh
    gcloud_zsh="${opt_prefix}/google-cloud-sdk/libexec/gcloud/completion.zsh.inc"
    [[ -f "$gcloud_zsh" ]] && source "$gcloud_zsh"
    return 0
}

_koopa_activate_zsh_editor() {
    case "${EDITOR:-}" in
        'emacs')
            bindkey -e
            ;;
        'vi' | \
        'vim')
            bindkey -v
            ;;
    esac
    return 0
}

_koopa_activate_zsh_extras() {
    _koopa_is_interactive || return 0
    _koopa_activate_zsh_fpath
    _koopa_activate_zsh_compinit
    _koopa_activate_zsh_bashcompinit
    _koopa_activate_zsh_colors
    _koopa_activate_zsh_editor
    _koopa_activate_zsh_plugins
    _koopa_activate_zsh_aliases
    _koopa_activate_zsh_prompt
    _koopa_activate_zsh_reverse_search
    _koopa_activate_zsh_completion
    _koopa_activate_op
    _koopa_activate_color_mode_sync
    return 0
}

_koopa_activate_zsh_fpath() {
    _koopa_add_to_fpath_start \
        "${KOOPA_PREFIX:?}/lang/zsh/functions" \
        "${KOOPA_PREFIX:?}/share/zsh/site-functions"
    return 0
}

_koopa_activate_zsh_plugins() {
    local zsh_plugins_dir
    zsh_plugins_dir="${XDG_DATA_HOME:?}/zsh/plugins"
    [[ -d "$zsh_plugins_dir" ]] || return 0
    local plugin plugin_file
    for plugin in "${zsh_plugins_dir}"/*(/N:t)
    do
        plugin_file="${zsh_plugins_dir}/${plugin}/${plugin}.zsh"
        [[ -f "$plugin_file" ]] || continue
        source "$plugin_file"
    done
    return 0
}

_koopa_activate_zsh_prompt() {
    local nounset=0
    [[ -o nounset ]] && nounset=1
    [[ "$nounset" -eq 1 ]] && set +o nounset
    setopt promptsubst
    autoload -U promptinit
    promptinit
    prompt koopa
    [[ "$nounset" -eq 1 ]] && set -o nounset
    return 0
}

_koopa_activate_zsh_reverse_search() {
    _koopa_activate_atuin
}

_koopa_deactivate_inherited_direnv() {
    local direnv
    [[ -n "${DIRENV_DIFF:-}" ]] || return 0
    direnv="${KOOPA_PREFIX:?}/bin/direnv"
    [[ -x "$direnv" ]] || return 0
    local shell
    shell="${KOOPA_SHELL##*/}"
    case "$shell" in
        'bash' | \
        'zsh')
            eval "$(cd / && "$direnv" export "$shell" 2>/dev/null)"
            ;;
    esac
    return 0
}

_koopa_alias_colorls() {
    local color_flag
    case "$(_koopa_color_mode)" in
        'dark')
            color_flag='--dark'
            ;;
        'light')
            color_flag='--light'
            ;;
    esac
    colorls \
        "$color_flag" \
        --group-directories-first \
        "$@"
    return 0
}

_koopa_alias_glances() {
    case "$(_koopa_color_mode)" in
        'light')
            set -- '--theme-white' "$@"
            ;;
    esac
    glances \
        --config "${HOME}/.config/glances/glances.conf" \
        "$@"
    return 0
}

_koopa_alias_k() {
    cd "$(_koopa_koopa_prefix)" || return 1
}

_koopa_alias_kb() {
    local bash_prefix
    bash_prefix="$(_koopa_koopa_prefix)/lang/bash"
    [[ -d "$bash_prefix" ]] || return 1
    cd "$bash_prefix" || return 1
    return 0
}

_koopa_alias_kbs() {
    _koopa_add_to_path_start "$(_koopa_xdg_data_home)/koopa-bootstrap/bin"
    return 0
}

_koopa_alias_kdev() {
    local bin_prefix
    bin_prefix="$(_koopa_bin_prefix)"
    local koopa_prefix
    koopa_prefix="$(_koopa_koopa_prefix)"
    local bash
    bash="${bin_prefix}/bash"
    local env
    env="${bin_prefix}/genv"
    if [[ ! -x "$bash" ]]
    then
        if _koopa_is_linux
        then
            bash='/bin/bash'
        elif _koopa_is_macos
        then
            bash="$(_koopa_bootstrap_prefix)/bin/bash"
        fi
    fi
    if [[ ! -x "$bash" ]]
    then
        _koopa_print 'Failed to locate bash.'
        return 1
    fi
    if [[ ! -x "$env" ]]
    then
        env='/usr/bin/env'
    fi
    if [[ ! -x "$env" ]]
    then
        _koopa_print 'Failed to locate env.'
        return 1
    fi
    local rcfile
    rcfile="${koopa_prefix}/lang/bash/include/header.sh"
    [[ -f "$rcfile" ]] || return 1
    "$env" -i \
        AWS_CLOUDFRONT_DISTRIBUTION_ID="${AWS_CLOUDFRONT_DISTRIBUTION_ID:-}" \
        HOME="${HOME:?}" \
        HTTP_PROXY="${HTTP_PROXY:-}" \
        HTTPS_PROXY="${HTTPS_PROXY:-}" \
        KOOPA_ACTIVATE=0 \
        KOOPA_BUILDER="${KOOPA_BUILDER:-0}" \
        KOOPA_CAN_INSTALL_BINARY="${KOOPA_CAN_INSTALL_BINARY:-}" \
        LANG='C' \
        LC_ALL='C' \
        PATH="${PATH:?}" \
        SUDO_PS1="${SUDO_PS1:-}" \
        SUDO_USER="${SUDO_USER:-}" \
        TMPDIR="${TMPDIR:-/tmp}" \
        http_proxy="${http_proxy:-}" \
        https_proxy="${https_proxy:-}" \
        "$bash" \
            --noprofile \
            --rcfile "$rcfile" \
            -o errexit \
            -o errtrace \
            -o nounset \
            -o pipefail
    return 0
}

_koopa_alias_l() {
    if [[ -x "$(_koopa_bin_prefix)/eza" ]]
    then
        "$(_koopa_bin_prefix)/eza" \
            --classify \
            --group \
            --group-directories-first \
            --numeric \
            --sort='Name' \
            "$@"
    elif [[ -x "$(_koopa_bin_prefix)/gls" ]]
    then
        "$(_koopa_bin_prefix)/gls" -BFhn "$@"
    else
        ls -BFhn "$@"
    fi
}

_koopa_alias_nvim_fzf() {
    nvim "$(fzf)"
}

_koopa_alias_nvim_vanilla() {
    nvim -u 'NONE' "$@"
}

_koopa_alias_realcd() {
    local dir
    dir="${1:-}"
    [[ -z "$dir" ]] && dir="$(pwd)"
    dir="$(_koopa_realpath "$dir")"
    cd "$dir" || return 1
    return 0
}

_koopa_alias_tmux_vanilla() {
    tmux -f '/dev/null'
}

_koopa_alias_today() {
    date '+%Y-%m-%d'
}

_koopa_alias_venv() {
    if [[ -f '.venv/bin/activate' ]]
    then
        source '.venv/bin/activate'
    elif [[ -f "venv/bin/activate" ]]
    then
        source "venv/bin/activate"
    elif [[ -f "${HOME}/.venv/bin/activate" ]]
    then
        source "${HOME}/.venv/bin/activate"
    elif [[ -f "${HOME}/venv/bin/activate" ]]
    then
        source "${HOME}/venv/bin/activate"
    else
        _koopa_print 'Failed to locate Python virtual environment.'
        return 1
    fi
    return 0
}

_koopa_alias_vim_fzf() {
    vim "$(fzf)"
}

_koopa_alias_vim_vanilla() {
    vim -i 'NONE' -u 'NONE' -U 'NONE' "$@"
}

_koopa_alias_week() {
    date '+%V'
}

_koopa_add_to_fpath_start() {
    FPATH="${FPATH:-}"
    local dir
    for dir in "$@"
    do
        [[ -d "$dir" ]] || continue
        local -a _parts
        _parts=("${(@s/:/)FPATH}")
        _parts=("${(@)_parts:#${dir}}")
        FPATH="${(j/:/)_parts}"
        if [[ -z "$FPATH" ]]
        then
            FPATH="$dir"
        else
            FPATH="${dir}:${FPATH}"
        fi
    done
    export FPATH
    return 0
}

_koopa_add_to_manpath_end() {
    MANPATH="${MANPATH:-}"
    local dir
    for dir in "$@"
    do
        [[ -d "$dir" ]] || continue
        local -a _parts
        _parts=("${(@s/:/)MANPATH}")
        _parts=("${(@)_parts:#${dir}}")
        MANPATH="${(j/:/)_parts}"
        if [[ -z "$MANPATH" ]]
        then
            MANPATH="$dir"
        else
            MANPATH="${MANPATH}:${dir}"
        fi
    done
    export MANPATH
    return 0
}

_koopa_add_to_manpath_start() {
    MANPATH="${MANPATH:-}"
    local dir
    for dir in "$@"
    do
        [[ -d "$dir" ]] || continue
        local -a _parts
        _parts=("${(@s/:/)MANPATH}")
        _parts=("${(@)_parts:#${dir}}")
        MANPATH="${(j/:/)_parts}"
        if [[ -z "$MANPATH" ]]
        then
            MANPATH="$dir"
        else
            MANPATH="${dir}:${MANPATH}"
        fi
    done
    export MANPATH
    return 0
}

_koopa_add_to_path_end() {
    PATH="${PATH:-}"
    local dir
    for dir in "$@"
    do
        [[ -d "$dir" ]] || continue
        local -a _parts
        _parts=("${(@s/:/)PATH}")
        _parts=("${(@)_parts:#${dir}}")
        PATH="${(j/:/)_parts}"
        if [[ -z "$PATH" ]]
        then
            PATH="$dir"
        else
            PATH="${PATH}:${dir}"
        fi
    done
    export PATH
    return 0
}

_koopa_add_to_path_start() {
    PATH="${PATH:-}"
    local dir
    for dir in "$@"
    do
        [[ -d "$dir" ]] || continue
        local -a _parts
        _parts=("${(@s/:/)PATH}")
        _parts=("${(@)_parts:#${dir}}")
        PATH="${(j/:/)_parts}"
        if [[ -z "$PATH" ]]
        then
            PATH="$dir"
        else
            PATH="${dir}:${PATH}"
        fi
    done
    export PATH
    return 0
}

_koopa_arch() {
    local string
    string="$(uname -m)"
    [[ -n "$string" ]] || return 1
    _koopa_print "$string"
    return 0
}

_koopa_check_multiple_users() {
    _koopa_is_interactive || return 0
    _koopa_is_aws_ec2 || return 0
    local n
    n="$(_koopa_logged_in_user_count)"
    if [[ "$n" -gt 1 ]]
    then
        local users
        users="$( \
            _koopa_logged_in_users \
            | tr '\n' ' ' \
        )"
        _koopa_print "Multiple users: ${users}"
    fi
    return 0
}

_koopa_color_mode() {
    local string
    string="${KOOPA_COLOR_MODE:-}"
    if [[ -z "$string" ]]
    then
        if _koopa_is_interactive && _koopa_is_light_mode
        then
            string='light'
        else
            string='dark'
        fi
    fi
    [[ -n "$string" ]] || return 1
    _koopa_print "$string"
    return 0
}

_koopa_cpu_count() {
    local num
    num=''
    local candidate
    for candidate in \
        "${SLURM_CPUS_PER_TASK:-}" \
        "${SLURM_CPUS_ON_NODE:-}" \
        "${KOOPA_CPU_COUNT:-}"
    do
        [[ "$candidate" =~ ^[0-9]+$ ]] || continue
        num="$candidate"
        break
    done
    local bin_prefix
    bin_prefix="$(_koopa_bin_prefix)"
    local getconf
    getconf='/usr/bin/getconf'
    local nproc
    if [[ -d "$bin_prefix" ]] && [[ -x "${bin_prefix}/gnproc" ]]
    then
        nproc="${bin_prefix}/gnproc"
    else
        nproc=''
    fi
    local python
    if [[ -d "$bin_prefix" ]] && [[ -x "${bin_prefix}/python3" ]]
    then
        python="${bin_prefix}/python3"
    elif [[ -x '/usr/bin/python3' ]]
    then
        python='/usr/bin/python3'
    else
        python=''
    fi
    local sysctl
    sysctl='/usr/sbin/sysctl'
    local avail
    avail=''
    if [[ -x "$nproc" ]]
    then
        avail="$("$nproc")"
        [[ "$avail" =~ ^[0-9]+$ ]] || avail=''
    fi
    if [[ -n "$num" ]] && [[ -n "$avail" ]] && [[ "$num" -gt "$avail" ]]
    then
        num="$avail"
    fi
    if [[ -z "$num" ]]
    then
        if [[ -n "$avail" ]]
        then
            num="$avail"
        elif [[ -x "$getconf" ]]
        then
            num="$("$getconf" '_NPROCESSORS_ONLN')"
        elif [[ -x "$sysctl" ]] && _koopa_is_macos
        then
            num="$( \
                "$sysctl" -n 'hw.ncpu' \
                | cut -d ' ' -f 2 \
            )"
        elif [[ -x "$python" ]]
        then
            num="$( \
                "$python" -c \
                    "import multiprocessing; print(multiprocessing.cpu_count())" \
                2>/dev/null \
                || true \
            )"
        fi
    fi
    [[ -z "$num" ]] && num=1
    _koopa_print "$num"
    return 0
}

_koopa_duration_start() {
    local date
    date="${KOOPA_PREFIX:?}/bin/gdate"
    if [[ ! -x "$date" ]]
    then
        return 0
    fi
    KOOPA_DURATION_START="$("$date" -u '+%s%3N')"
    export KOOPA_DURATION_START
    return 0
}

_koopa_duration_stop() {
    local bc
    bc="${KOOPA_PREFIX:?}/bin/gbc"
    local date
    date="${KOOPA_PREFIX:?}/bin/gdate"
    if [[ ! -x "$bc" ]] || [[ ! -x "$date" ]]
    then
        return 0
    fi
    local key
    key="${1:-}"
    if [[ -z "$key" ]]
    then
        key='duration'
    else
        key="[${key}] duration"
    fi
    local start
    start="${KOOPA_DURATION_START:?}"
    local stop
    stop="$("$date" -u '+%s%3N')"
    local duration
    duration="$( \
        _koopa_print "${stop}-${start}" \
        | "$bc" \
    )"
    [[ -n "$duration" ]] || return 1
    _koopa_print "${key}: ${duration} ms"
    unset -v KOOPA_DURATION_START
    return 0
}

_koopa_is_light_mode() {
    if [[ "$OSTYPE" == darwin* ]]
    then
        [[ "$(/usr/bin/defaults read -g 'AppleInterfaceStyle' 2>/dev/null)" != 'Dark' ]]
    elif [[ -n "${TMUX:-}" || "${TERM:-}" == screen* || "${TERM:-}" == tmux* ]]
    then
        local tmux_mode=''
        if [[ -n "${TMUX:-}" ]]
        then
            tmux_mode="$(tmux show-environment -g KOOPA_COLOR_MODE 2>/dev/null)"
            tmux_mode="${tmux_mode#KOOPA_COLOR_MODE=}"
        fi
        if [[ "$tmux_mode" == 'light' || "$tmux_mode" == 'dark' ]]
        then
            [[ "$tmux_mode" == 'light' ]]
        else
            local cache_file="${HOME:?}/.cache/koopa/color-mode"
            [[ -f "$cache_file" ]] && [[ "$(<"$cache_file")" == 'light' ]]
        fi
    elif [[ "${TERM_PROGRAM:-}" == 'vscode' ]]
    then
        local cache_file="${HOME:?}/.cache/koopa/color-mode"
        [[ -f "$cache_file" ]] && [[ "$(<"$cache_file")" == 'light' ]]
    elif [[ -n "${SSH_CONNECTION:-}" || -n "${SSH_TTY:-}" ]]
    then
        local cache_file="${HOME:?}/.cache/koopa/color-mode"
        [[ -f "$cache_file" ]] && [[ "$(<"$cache_file")" == 'light' ]]
    else
        _koopa_terminal_is_light_background
    fi
}

_koopa_logged_in_user_count() {
    local string
    string="$(_koopa_logged_in_users | wc -l)"
    [[ -n "$string" ]] || return 1
    _koopa_print "$string"
    return 0
}

_koopa_logged_in_users() {
    local string
    string="$( \
        who -q \
        | awk 'NR > 1 { print prev } { prev = $0 }' \
        | tr ' ' '\n' \
        | sort \
        | uniq \
    )"
    [[ -n "$string" ]] || return 1
    _koopa_print "$string"
    return 0
}

_koopa_print() {
    if [[ "$#" -eq 0 ]]
    then
        printf '\n'
        return 0
    fi
    local string
    for string in "$@"
    do
        printf '%b\n' "$string"
    done
    return 0
}

_koopa_realpath() {
    local arg string
    for arg in "$@"
    do
        string="$( \
            readlink -f "$arg" \
            2>/dev/null \
            || true \
        )"
        if [[ -z "$string" ]]
        then
            string="$( \
                perl -MCwd -le \
                    'print Cwd::abs_path shift' \
                    "$arg" \
                2>/dev/null \
                || true \
            )"
        fi
        if [[ -z "$string" ]]
        then
            string="$( \
                python3 -c \
                    "import os,sys; print(os.path.realpath(sys.argv[1]))" \
                    "$arg" \
                2>/dev/null \
                || true \
            )"
        fi
        if [[ -z "$string" ]]
        then
            return 1
        fi
        _koopa_print "$string"
    done
    return 0
}

_koopa_remove_from_path_string() {
    local str="${1:?}"
    local dir="${2:?}"
    local -a parts
    parts=("${(@s/:/)str}")
    parts=("${(@)parts:#${dir}}")
    local result="${(j/:/)parts}"
    [[ -n "$result" ]] || return 1
    _koopa_print "$result"
    return 0
}

_koopa_str_detect_posix() {
    [[ "${1#*"$2"}" != "$1" ]]
}

_koopa_terminal_is_light_background() {
    [[ -t 0 ]] || return 1
    [[ -n "${TMUX:-}" || "${TERM:-}" == screen* || "${TERM:-}" == tmux* ]] && return 1
    [[ "${TERM_PROGRAM:-}" == 'vscode' ]] && return 1
    local __kvar_old_settings __kvar_response __kvar_rgb __kvar_r __kvar_g __kvar_b __kvar_luma
    __kvar_old_settings="$(stty -g 2>/dev/null)" || return 1
    trap 'stty "$__kvar_old_settings" 2>/dev/null; trap - EXIT INT TERM' \
        EXIT INT TERM
    stty raw -echo min 0 time 2 2>/dev/null
    printf '\033]11;?\033\\' > /dev/tty
    __kvar_response="$(dd bs=64 count=1 2>/dev/null < /dev/tty)"
    stty "$__kvar_old_settings" 2>/dev/null
    case "$__kvar_response" in
        *'rgb:'*) ;;
        *) unset -v __kvar_old_settings __kvar_response; return 1 ;;
    esac
    __kvar_rgb="${__kvar_response#*rgb:}"
    __kvar_rgb="${__kvar_rgb%%\\*}"
    __kvar_rgb="${__kvar_rgb%%$'\033'*}"
    __kvar_r="$(printf '%d' "0x${__kvar_rgb%%/*}" 2>/dev/null)" || return 1
    __kvar_rgb="${__kvar_rgb#*/}"
    __kvar_g="$(printf '%d' "0x${__kvar_rgb%%/*}" 2>/dev/null)" || return 1
    __kvar_b="$(printf '%d' "0x${__kvar_rgb#*/}" 2>/dev/null)" || return 1
    [[ "$__kvar_r" -gt 255 ]] && __kvar_r=$((__kvar_r / 256))
    [[ "$__kvar_g" -gt 255 ]] && __kvar_g=$((__kvar_g / 256))
    [[ "$__kvar_b" -gt 255 ]] && __kvar_b=$((__kvar_b / 256))
    __kvar_luma=$(( (__kvar_r * 299 + __kvar_g * 587 + __kvar_b * 114) / 1000 ))
    unset -v __kvar_old_settings __kvar_response __kvar_rgb __kvar_r __kvar_g __kvar_b
    [[ "$__kvar_luma" -gt 128 ]]
    local __kvar_result=$?
    unset -v __kvar_luma
    return $__kvar_result
}

_koopa_user_id() {
    local string
    string="$(id -u)"
    [[ -n "$string" ]] || return 1
    _koopa_print "$string"
    return 0
}

_koopa_walk() {
    local walk
    walk="$(_koopa_bin_prefix)/walk"
    [[ -x "$walk" ]] || return 1
    cd "$("$walk" "$@")" || return 1
    return 0
}

_koopa_export_editor() {
    if [[ -z "${EDITOR:-}" ]]
    then
        local editor
        editor="${KOOPA_PREFIX:?}/bin/nvim"
        [[ -x "$editor" ]] || editor='vim'
        EDITOR="$editor"
    fi
    VISUAL="$EDITOR"
    export EDITOR VISUAL
    return 0
}

_koopa_export_gnupg() {
    [[ -z "${GPG_TTY:-}" ]] || return 0
    _koopa_is_tty || return 0
    GPG_TTY="$(tty || true)"
    [[ -n "$GPG_TTY" ]] || return 0
    export GPG_TTY
    return 0
}

_koopa_export_history() {
    if [[ -z "${HISTFILE:-}" ]]
    then
        HISTFILE="${HOME:?}/.${KOOPA_SHELL##*/}_history"
    fi
    export HISTFILE
    if [[ ! -f "$HISTFILE" ]] \
        && [[ -e "${HOME:-}" ]] \
        && _koopa_is_installed 'touch'
    then
        touch "$HISTFILE"
    fi
    if [[ -z "${HISTCONTROL:-}" ]]
    then
        HISTCONTROL='ignoredups'
    fi
    export HISTCONTROL
    if [[ -z "${HISTIGNORE:-}" ]]
    then
        HISTIGNORE='&:ls:[bf]g:exit'
    fi
    export HISTIGNORE
    if [[ -z "${HISTSIZE:-}" ]] || [[ "${HISTSIZE:-}" -eq 0 ]]
    then
        HISTSIZE=1000
    fi
    export HISTSIZE
    if [[ -z "${HISTTIMEFORMAT:-}" ]]
    then
        HISTTIMEFORMAT='%Y%m%d %T  '
    fi
    export HISTTIMEFORMAT
    if [[ "${HISTSIZE:-}" != "${SAVEHIST:-}" ]]
    then
        SAVEHIST="$HISTSIZE"
    fi
    export SAVEHIST
    return 0
}

_koopa_export_home() {
    [[ -z "${HOME:-}" ]] && HOME="$(pwd)"
    export HOME
    return 0
}

_koopa_export_koopa_cpu_count() {
    KOOPA_CPU_COUNT="$(_koopa_cpu_count)"
    export KOOPA_CPU_COUNT
    return 0
}

_koopa_export_koopa_shell() {
    KOOPA_SHELL="${ZSH_ARGZERO}"
    [[ -z "${SHELL:-}" ]] && SHELL="$KOOPA_SHELL"
    export KOOPA_SHELL SHELL
    return 0
}

_koopa_export_manpager() {
    [[ -n "${MANPAGER:-}" ]] && return 0
    local nvim
    nvim="${KOOPA_PREFIX:?}/bin/nvim"
    if [[ -x "$nvim" ]]
    then
        export MANPAGER="${nvim} +Man!"
    fi
    return 0
}

_koopa_export_pager() {
    [[ -n "${PAGER:-}" ]] && return 0
    local less
    less="${KOOPA_PREFIX:?}/bin/less"
    if [[ -x "$less" ]]
    then
        export PAGER="${less} -R"
    fi
    return 0
}

_koopa_is_alacritty() {
    [[ -n "${ALACRITTY_SOCKET:-}" ]]
}

_koopa_is_aws_ec2() {
    [[ "$OSTYPE" == darwin* ]] && return 1
    [[ -x '/usr/bin/ec2metadata' ]] && return 0
    return 1
}

_koopa_is_function() {
    local cmd string
    for cmd in "$@"
    do
        string="$(command -v "$cmd")"
        [[ "$string" == "$cmd" ]] && continue
        return 1
    done
    return 0
}

_koopa_is_installed() {
    local cmd string
    for cmd in "$@"
    do
        string="$(command -v "$cmd")"
        [[ -x "$string" ]] && continue
        return 1
    done
    return 0
}

_koopa_is_interactive() {
    if [[ "${KOOPA_INTERACTIVE:-0}" -eq 1 ]]
    then
        return 0
    fi
    if [[ "${KOOPA_FORCE:-0}" -eq 1 ]]
    then
        return 0
    fi
    if _koopa_str_detect_posix "$-" 'i'
    then
        return 0
    fi
    if _koopa_is_tty
    then
        return 0
    fi
    return 1
}

_koopa_is_kitty() {
    [[ -n "${KITTY_PID:-}" ]]
}

_koopa_is_linux() {
    [[ "$OSTYPE" == linux* ]]
}

_koopa_is_macos() {
    [[ "$OSTYPE" == darwin* ]]
}

_koopa_is_root() {
    [[ "$(_koopa_user_id)" -eq 0 ]]
}

_koopa_is_subshell() {
    [[ "${KOOPA_SUBSHELL:-0}" -gt 0 ]]
}

_koopa_is_tty() {
    _koopa_is_installed 'tty' || return 1
    tty >/dev/null 2>&1 || false
}

_koopa_macos_activate_cli_colors() {
    [[ -z "${CLICOLOR:-}" ]] && export CLICOLOR=1
    return 0
}

_koopa_macos_activate_egnyte() {
    _koopa_add_to_path_end "${HOME}/Library/Group Containers/FELUD555VC.group.com.egnyte.DesktopApp/CLI"
    return 0
}

_koopa_macos_activate_homebrew() {
    local prefix
    prefix="$(_koopa_homebrew_prefix)"
    if [[ ! -x "${prefix}/bin/brew" ]]
    then
        return 0
    fi
    export HOMEBREW_PREFIX="$prefix"
    local brewfile
    brewfile="${XDG_CONFIG_HOME:?}/homebrew/Brewfile"
    _koopa_add_to_path_start "${prefix}/bin"
    if [[ -z "${HOMEBREW_BUNDLE_FILE_GLOBAL:-}" ]] && [[ -f "$brewfile" ]]
    then
        export HOMEBREW_BUNDLE_FILE_GLOBAL="$brewfile"
    fi
    if [[ -z "${HOMEBREW_CLEANUP_MAX_AGE_DAYS:-}" ]]
    then
        export HOMEBREW_CLEANUP_MAX_AGE_DAYS=30
    fi
    if [[ -z "${HOMEBREW_INSTALL_CLEANUP:-}" ]]
    then
        export HOMEBREW_INSTALL_CLEANUP=1
    fi
    if [[ -z "${HOMEBREW_NO_ENV_HINTS:-}" ]]
    then
        export HOMEBREW_NO_ENV_HINTS=1
    fi
    if [[ -z "${HOMEBREW_NO_UPDATE_REPORT_NEW:-}" ]]
    then
        export HOMEBREW_NO_UPDATE_REPORT_NEW=1
    fi
    return 0
}

_koopa_macos_activate_vscode() {
    _koopa_add_to_path_end \
        '/Applications/Visual Studio Code.app/Contents/Resources/app/bin'
    return 0
}

_koopa_bin_prefix() {
    _koopa_print "${KOOPA_PREFIX:?}/bin"
    return 0
}

_koopa_bootstrap_prefix() {
    _koopa_print "$(_koopa_xdg_data_home)/koopa-bootstrap"
    return 0
}

_koopa_config_prefix() {
    _koopa_print "$(_koopa_xdg_config_home)/koopa"
    return 0
}

_koopa_homebrew_prefix() {
    local string
    string="${HOMEBREW_PREFIX:-}"
    if [[ -z "$string" ]]
    then
        if _koopa_is_installed 'brew'
        then
            string="$(brew --prefix)"
        elif _koopa_is_macos
        then
            case "$(_koopa_arch)" in
                'arm'*)
                    string='/opt/homebrew'
                    ;;
                'x86'*)
                    string='/usr/local'
                    ;;
            esac
        elif _koopa_is_linux
        then
            string='/home/linuxbrew/.linuxbrew'
        fi
    fi
    [[ -n "$string" ]] || return 1
    _koopa_print "$string"
    return 0
}

_koopa_koopa_prefix() {
    _koopa_print "${KOOPA_PREFIX:?}"
    return 0
}

_koopa_opt_prefix() {
    _koopa_print "${KOOPA_PREFIX:?}/opt"
    return 0
}

_koopa_xdg_config_home() {
    local string
    string="${XDG_CONFIG_HOME:-}"
    if [[ -z "$string" ]]
    then
        string="${HOME:?}/.config"
    fi
    _koopa_print "$string"
    return 0
}

_koopa_xdg_data_home() {
    local string
    string="${XDG_DATA_HOME:-}"
    if [[ -z "$string" ]]
    then
        string="${HOME:?}/.local/share"
    fi
    _koopa_print "$string"
    return 0
}

_koopa_xdg_local_home() {
    _koopa_print "${HOME:?}/.local"
    return 0
}
