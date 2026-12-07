#!/bin/sh
# shellcheck disable=all

_koopa_activate_aliases() {
    _koopa_is_interactive || return 0
    _koopa_activate_coreutils_aliases
    __kvar_bin_prefix="${KOOPA_PREFIX:?}/bin"
    __kvar_xdg_data_home="${XDG_DATA_HOME:?}"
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
    if [ -x "${__kvar_bin_prefix}/asdf" ]
    then
        alias asdf='_koopa_activate_asdf; asdf'
    fi
    if [ -x "${__kvar_bin_prefix}/black" ]
    then
        alias black='black --line-length=79'
    fi
    if [ -x "${__kvar_bin_prefix}/broot" ]
    then
        alias br='_koopa_activate_broot; br'
        alias br-size='br --sort-by-size'
    fi
    if [ -x "${__kvar_bin_prefix}/chezmoi" ]
    then
        alias cm='chezmoi'
    fi
    if [ -x "${__kvar_bin_prefix}/colorls" ]
    then
        alias cls='_koopa_alias_colorls'
    fi
    if [ -x "${__kvar_bin_prefix}/conda" ]
    then
        alias conda='_koopa_activate_conda; conda'
    fi
    if [ -x "${__kvar_bin_prefix}/fd" ]
    then
        alias fd='fd --absolute-path --ignore-case --no-ignore'
    fi
    if [ -x "${__kvar_bin_prefix}/glances" ]
    then
        alias glances='_koopa_alias_glances'
    fi
    if [ -x "${__kvar_bin_prefix}/nvim" ]
    then
        alias nvim-vanilla='_koopa_alias_nvim_vanilla'
        if [ -x "${__kvar_bin_prefix}/fzf" ]
        then
            alias nvim-fzf='_koopa_alias_nvim_fzf'
        fi
    fi
    if [ -x "${__kvar_bin_prefix}/pyenv" ]
    then
        alias pyenv='_koopa_activate_pyenv; pyenv'
    fi
    if [ -x "${__kvar_bin_prefix}/python3" ]
    then
        alias python3-dev='PYTHONPATH="$(pwd)" python3'
    fi
    if [ -x '/usr/local/bin/R' ] || [ -x '/usr/bin/R' ]
    then
        alias R='R --no-restore --no-save --quiet'
    fi
    if [ -x "${__kvar_bin_prefix}/pyenv" ]
    then
        alias radian='radian --no-restore --no-save --quiet'
    fi
    if [ -x "${__kvar_bin_prefix}/rbenv" ]
    then
        alias rbenv='_koopa_activate_rbenv; rbenv'
    fi
    if [ -x '/usr/bin/shasum' ]
    then
        alias sha256='shasum -a 256'
    fi
    if [ -x "${__kvar_bin_prefix}/tmux" ]
    then
        alias tmux-vanilla='_koopa_alias_tmux_vanilla'
    fi
    if [ -x "${__kvar_bin_prefix}/vim" ]
    then
        alias vim-vanilla='_koopa_alias_vim_vanilla'
        if [ -x "${__kvar_bin_prefix}/fzf" ]
        then
            alias vim-fzf='_koopa_alias_vim_fzf'
        fi
    fi
    if [ -x "${__kvar_bin_prefix}/walk" ]
    then
        alias lk='_koopa_walk'
    fi
    if [ -x "${__kvar_bin_prefix}/zoxide" ]
    then
        alias z='_koopa_activate_zoxide; __zoxide_z'
        alias zi='_koopa_activate_zoxide; __zoxide_zi'
        alias j='z'
    fi
    if [ -f "${HOME:?}/.aliases" ]
    then
        . "${HOME:?}/.aliases"
    fi
    if [ -f "${HOME:?}/.aliases-private" ]
    then
        . "${HOME:?}/.aliases-private"
    fi
    if [ -f "${HOME:?}/.aliases-work" ]
    then
        . "${HOME:?}/.aliases-work"
    fi
    unset -v __kvar_bin_prefix __kvar_xdg_data_home
    return 0
}

_koopa_activate_antigravity_cli() {
    export AGY_CLI_DISABLE_AUTO_UPDATE=true
    return 0
}

_koopa_activate_asdf() {
    __kvar_prefix="${1:-}"
    if [ -z "$__kvar_prefix" ]
    then
        __kvar_prefix="$(_koopa_asdf_prefix)"
    fi
    if [ ! -d "$__kvar_prefix" ]
    then
        unset -v __kvar_prefix
        return 0
    fi
    __kvar_script="${__kvar_prefix}/libexec/asdf.sh"
    if [ ! -r "$__kvar_script" ]
    then
        unset -v __kvar_prefix __kvar_script
        return 0
    fi
    __kvar_nounset=0
    case "$-" in *u*) __kvar_nounset=1 ;; esac
    [ "$__kvar_nounset" -eq 1 ] && set +u
    . "$__kvar_script"
    [ "$__kvar_nounset" -eq 1 ] && set -u
    unset -v __kvar_nounset __kvar_prefix __kvar_script
    return 0
}

_koopa_activate_bat() {
    [ -x "${KOOPA_PREFIX:?}/bin/bat" ] || return 0
    __kvar_prefix="${XDG_CONFIG_HOME:?}/bat"
    if [ ! -d "$__kvar_prefix" ]
    then
        unset -v __kvar_prefix
        return 0
    fi
    __kvar_conf_file="${__kvar_prefix}/config"
    if [ ! -f "$__kvar_conf_file" ]
    then
        unset -v \
            __kvar_conf_file \
            __kvar_prefix
        return 0
    fi
    export BAT_CONFIG_PATH="$__kvar_conf_file"
    unset -v \
        __kvar_conf_file \
        __kvar_prefix
    return 0
}

_koopa_activate_bootstrap() {
    __kvar_bootstrap_prefix="$(_koopa_bootstrap_prefix)"
    if [ ! -d "$__kvar_bootstrap_prefix" ]
    then
        unset -v __kvar_bootstrap_prefix
        return 0
    fi
    __kvar_opt_prefix="$(_koopa_opt_prefix)"
    if [ -d "${__kvar_opt_prefix}/python3.14" ]
    then
        unset -v __kvar_bootstrap_prefix __kvar_opt_prefix
        return 0
    fi
    _koopa_add_to_path_start "${__kvar_bootstrap_prefix}/bin"
    unset -v __kvar_bootstrap_prefix __kvar_opt_prefix
    return 0
}

_koopa_activate_broot() {
    [ -x "$(_koopa_bin_prefix)/broot" ] || return 0
    __kvar_config_dir="$(_koopa_xdg_config_home)/broot"
    if [ ! -d "$__kvar_config_dir" ]
    then
        unset -v __kvar_config_dir
        return 0
    fi
    __kvar_shell="$(_koopa_shell_name)"
    case "$__kvar_shell" in
        'bash' | \
        'zsh')
            ;;
        *)
            unset -v \
                __kvar_config_dir \
                __kvar_shell
            return 0
            ;;
    esac
    __kvar_script="${__kvar_config_dir}/launcher/bash/br"
    if [ ! -f "$__kvar_script" ]
    then
        unset -v \
            __kvar_config_dir \
            __kvar_script \
            __kvar_shell \
        return 0
    fi
    __kvar_nounset=0
    case "$-" in *u*) __kvar_nounset=1 ;; esac
    [ "$__kvar_nounset" -eq 1 ] && set +u
    . "$__kvar_script"
    [ "$__kvar_nounset" -eq 1 ] && set -u
    unset -v \
        __kvar_config_dir \
        __kvar_nounset \
        __kvar_script \
        __kvar_shell
    return 0
}

_koopa_activate_ca_certificates() {
    __kvar_prefix="${XDG_DATA_HOME:?}/ca-certificates"
    __kvar_file="${__kvar_prefix}/cacert.pem"
    if [ ! -f "$__kvar_file" ] && _koopa_is_linux
    then
        __kvar_prefix='/etc/ssl/certs'
        __kvar_file="${__kvar_prefix}/ca-certificates.crt"
    fi
    if [ ! -f "$__kvar_file" ]
    then
        __kvar_prefix="$(_koopa_opt_prefix)/ca-certificates/share/\
ca-certificates"
        __kvar_file="${__kvar_prefix}/cacert.pem"
    fi
    if [ ! -f "$__kvar_file" ]
    then
        unset -v __kvar_file __kvar_prefix
        return 0
    fi
    export AWS_CA_BUNDLE="$__kvar_file"
    export CURL_CA_BUNDLE="$__kvar_file"
    export DEFAULT_CA_BUNDLE_PATH="$__kvar_prefix"
    export NODE_EXTRA_CA_CERTS="$__kvar_file"
    export REQUESTS_CA_BUNDLE="$__kvar_file"
    export GIT_SSL_CAINFO="$__kvar_file"
    export SSL_CERT_FILE="$__kvar_file"
    if _koopa_is_linux && [ -d '/etc/ssl/certs' ]
    then
        export SSL_CERT_DIR='/etc/ssl/certs'
    fi
    unset -v __kvar_file __kvar_prefix
    return 0
}

_koopa_activate_color_mode() {
    if _koopa_is_macos
    then
        if _koopa_is_light_mode
        then
            KOOPA_COLOR_MODE='light'
        else
            KOOPA_COLOR_MODE='dark'
        fi
    elif [ -n "${TMUX:-}" ]
    then
        if _koopa_is_light_mode
        then
            KOOPA_COLOR_MODE='light'
        else
            KOOPA_COLOR_MODE='dark'
        fi
    elif [ -z "${KOOPA_COLOR_MODE:-}" ]
    then
        KOOPA_COLOR_MODE="$(_koopa_color_mode)"
    fi
    if [ -n "${KOOPA_COLOR_MODE:-}" ]
    then
        export KOOPA_COLOR_MODE
        if _koopa_is_interactive
        then
            __kvar_cache_file="${HOME:?}/.cache/koopa/color-mode"
            __kvar_cached=''
            [ -f "$__kvar_cache_file" ] && \
                read -r __kvar_cached < "$__kvar_cache_file" 2>/dev/null || true
            if [ ! -f "$__kvar_cache_file" ] || \
                [ "$__kvar_cached" != "$KOOPA_COLOR_MODE" ]
            then
                mkdir -p "${__kvar_cache_file%/*}"
                printf '%s\n' "$KOOPA_COLOR_MODE" > "$__kvar_cache_file"
            fi
            unset -v __kvar_cache_file __kvar_cached
            __kvar_applied="${HOME:?}/.cache/koopa/color-mode-applied"
            __kvar_applied_cached=''
            [ -f "$__kvar_applied" ] && \
                read -r __kvar_applied_cached < "$__kvar_applied" 2>/dev/null || true
            if [ ! -f "$__kvar_applied" ] || \
                [ "$__kvar_applied_cached" != "$KOOPA_COLOR_MODE" ]
            then
                if [ -z "${KOOPA_COLOR_MODE_SYNCING:-}" ]
                then
                    __kvar_log_file="${XDG_CACHE_HOME:?}/koopa/logs/color-mode.log"
                    mkdir -p "${__kvar_log_file%/*}"
                    "${KOOPA_PREFIX:?}/bin/koopa" configure user color-mode \
                        >>"$__kvar_log_file" 2>&1 &
                    unset -v __kvar_log_file
                fi
            fi
            unset -v __kvar_applied __kvar_applied_cached
        fi
    else
        unset -v KOOPA_COLOR_MODE
    fi
    return 0
}

_koopa_activate_conda() {
    __kvar_prefix="$(_koopa_conda_prefix)"
    if [ ! -d "$__kvar_prefix" ]
    then
        unset -v __kvar_prefix
        return 0
    fi
    __kvar_conda="${__kvar_prefix}/bin/conda"
    if [ ! -x "$__kvar_conda" ]
    then
        unset -v __kvar_conda __kvar_prefix
        return 0
    fi
    __kvar_shell="${KOOPA_SHELL##*/}"
    case "$__kvar_shell" in
        'bash' | \
        'zsh')
            ;;
        *)
            __kvar_shell='posix'
            ;;
    esac
    unalias conda 2>/dev/null || true
    __kvar_conda_setup="$("$__kvar_conda" "shell.${__kvar_shell}" 'hook')"
    eval "$__kvar_conda_setup"
    unset -v \
        __kvar_conda \
        __kvar_conda_setup \
        __kvar_prefix
    return 0
}

_koopa_activate_copilot_cli() {
    [ -x "${KOOPA_PREFIX:?}/bin/copilot" ] || return 0
    export COPILOT_AUTO_UPDATE=false
    _koopa_is_interactive || return 0
    copilot() {
        if [ -n "${KOOPA_BUCKET:-}" ] && [ -d "${KOOPA_BUCKET}/.obsidian" ]
        then
            command copilot --add-dir "$KOOPA_BUCKET" "$@"
        else
            command copilot "$@"
        fi
    }
    return 0
}

_koopa_activate_coreutils_aliases() {
    __kvar_bin_prefix="${KOOPA_PREFIX:?}/bin"
    if [ -x "${__kvar_bin_prefix}/gcp" ]
    then
        alias gcp='gcp --interactive --recursive --verbose'
    fi
    if [ -x "${__kvar_bin_prefix}/gln" ]
    then
        alias gln='gln --interactive --no-dereference --symbolic --verbose'
    fi
    if [ -x "${__kvar_bin_prefix}/gmkdir" ]
    then
        alias gmkdir='gmkdir --parents --verbose'
    fi
    if [ -x "${__kvar_bin_prefix}/gmv" ]
    then
        alias gmv='gmv --interactive --verbose'
    fi
    if [ -x "${__kvar_bin_prefix}/grm" ]
    then
        alias grm='grm --interactive=once --verbose'
    fi
    unset -v __kvar_bin_prefix
    return 0
}

_koopa_activate_databricks_cli() {
    export DATABRICKS_AITOOLS_AUTO_INSTALL=false
    return 0
}

_koopa_activate_difftastic() {
    [ -x "${KOOPA_PREFIX:?}/bin/difft" ] || return 0
    DFT_BACKGROUND="$(_koopa_color_mode)"
    DFT_DISPLAY='side-by-side'
    export DFT_BACKGROUND DFT_DISPLAY
    return 0
}

_koopa_activate_dircolors() {
    [ -n "${SHELL:-}" ] || return 0
    __kvar_dircolors="${KOOPA_PREFIX:?}/bin/gdircolors"
    if [ ! -x "$__kvar_dircolors" ]
    then
        unset -v __kvar_dircolors
        return 0
    fi
    __kvar_prefix="${XDG_CONFIG_HOME:?}/dircolors"
    if [ ! -d "$__kvar_prefix" ]
    then
        unset -v \
            __kvar_dircolors \
            __kvar_prefix
        return 0
    fi
    __kvar_conf_file="${__kvar_prefix}/dircolors-$(_koopa_color_mode)"
    if [ ! -f "$__kvar_conf_file" ]
    then
        unset -v \
            __kvar_conf_file \
            __kvar_dircolors \
            __kvar_prefix
        return 0
    fi
    eval "$("$__kvar_dircolors" "$__kvar_conf_file")"
    alias gdir='gdir --color=auto'
    alias gegrep='gegrep --color=auto'
    alias gfgrep='gfgrep --color=auto'
    alias ggrep='ggrep --color=auto'
    alias gls='gls --color=auto'
    alias gvdir='gvdir --color=auto'
    unset -v \
        __kvar_conf_file \
        __kvar_dircolors \
        __kvar_prefix
    return 0
}

_koopa_activate_direnv() {
    __kvar_direnv="${KOOPA_PREFIX:?}/bin/direnv"
    if [ ! -x "$__kvar_direnv" ]
    then
        unset -v __kvar_direnv
        return 0
    fi
    __kvar_shell="${KOOPA_SHELL##*/}"
    __kvar_nounset=0
    case "$-" in *u*) __kvar_nounset=1 ;; esac
    [ "$__kvar_nounset" -eq 1 ] && set +u
    unset -v \
        DIRENV_DIFF \
        DIRENV_DIR \
        DIRENV_FILE \
        DIRENV_WATCHES
    __kvar_timeout="${KOOPA_DIRENV_TIMEOUT:-5}"
    __kvar_gtimeout="${KOOPA_PREFIX:?}/bin/gtimeout"
    case "$__kvar_shell" in
        'bash')
            eval "$("$__kvar_direnv" hook bash)"
            _direnv_hook() {
                __kvar_hook_status=$?
                trap -- '' SIGINT
                __kvar_hook_timeout="${KOOPA_DIRENV_TIMEOUT:-5}"
                __kvar_hook_gtimeout="${KOOPA_PREFIX:?}/bin/gtimeout"
                if [ "$__kvar_hook_timeout" -gt 0 ] && [ -x "$__kvar_hook_gtimeout" ]
                then
                    eval "$("$__kvar_hook_gtimeout" "$__kvar_hook_timeout" "${KOOPA_PREFIX:?}/bin/direnv" export bash)"
                else
                    eval "$("${KOOPA_PREFIX:?}/bin/direnv" export bash)"
                fi
                trap - SIGINT
                unset -v __kvar_hook_gtimeout __kvar_hook_timeout
                return "$__kvar_hook_status"
            }
            ;;
        'zsh')
            eval "$("$__kvar_direnv" hook zsh)"
            _direnv_hook() {
                trap -- '' SIGINT
                __kvar_hook_timeout="${KOOPA_DIRENV_TIMEOUT:-5}"
                __kvar_hook_gtimeout="${KOOPA_PREFIX:?}/bin/gtimeout"
                if [ "$__kvar_hook_timeout" -gt 0 ] && [ -x "$__kvar_hook_gtimeout" ]
                then
                    eval "$("$__kvar_hook_gtimeout" "$__kvar_hook_timeout" "${KOOPA_PREFIX:?}/bin/direnv" export zsh)"
                else
                    eval "$("${KOOPA_PREFIX:?}/bin/direnv" export zsh)"
                fi
                trap - SIGINT
                unset -v __kvar_hook_gtimeout __kvar_hook_timeout
            }
            ;;
    esac
    case "$__kvar_shell" in
        'bash' | \
        'zsh')
            if [ "$__kvar_timeout" -gt 0 ] && [ -x "$__kvar_gtimeout" ]
            then
                eval "$("$__kvar_gtimeout" "$__kvar_timeout" "$__kvar_direnv" export "$__kvar_shell")"
            else
                eval "$("$__kvar_direnv" export "$__kvar_shell")"
            fi
            ;;
    esac
    [ "$__kvar_nounset" -eq 1 ] && set -u
    unset -v \
        __kvar_direnv \
        __kvar_gtimeout \
        __kvar_nounset \
        __kvar_shell \
        __kvar_timeout
    return 0
}

_koopa_activate_docker() {
    _koopa_add_to_path_start "${HOME:?}/.docker/bin"
    return 0
}

_koopa_activate_fzf() {
    [ -x "${KOOPA_PREFIX:?}/bin/fzf" ] || return 0
    if [ -z "${FZF_DEFAULT_OPTS:-}" ]
    then
        _fzf_color="$(_koopa_color_mode)"
        export FZF_DEFAULT_OPTS="--border --color ${_fzf_color} --multi"
        unset -v _fzf_color
    fi
    return 0
}

_koopa_activate_gcc_colors() {
    [ -n "${GCC_COLORS:-}" ] && return 0
    export GCC_COLORS="caret=01;32:error=01;31:locus=01:note=01;36:\
quote=01:warning=01;35"
    return 0
}

_koopa_activate_julia() {
    [ -x "${KOOPA_PREFIX:?}/bin/julia" ] || return 0
    JULIA_DEPOT_PATH="$(_koopa_julia_packages_prefix)"
    JULIA_NUM_THREADS="$(_koopa_cpu_count)"
    export JULIA_DEPOT_PATH JULIA_NUM_THREADS
    return 0
}

_koopa_activate_lesspipe() {
    __kvar_lesspipe="${KOOPA_PREFIX:?}/bin/lesspipe.sh"
    if [ ! -x "$__kvar_lesspipe" ]
    then
        unset -v __kvar_lesspipe
        return 0
    fi
    export LESS='-R'
    export LESSANSIMIDCHARS="0123456789;[?!\"'#%()*+ SetMark"
    export LESSCHARSET='utf-8'
    export LESSCOLOR='yes'
    export LESSOPEN="|${__kvar_lesspipe} %s"
    export LESSQUIET=1
    export LESS_ADVANCED_PREPROCESSOR=1
    unset -v __kvar_lesspipe
    return 0
}

_koopa_activate_micromamba() {
    if [ -z "${MAMBA_ROOT_PREFIX:-}" ]
    then
        export MAMBA_ROOT_PREFIX="${HOME:?}/.mamba"
    fi
    return 0
}

_koopa_activate_op() {
    __kvar_plugins_file="${OP_CONFIG_DIR:-${XDG_CONFIG_HOME:?}/op}/plugins.sh"
    if [ ! -f "$__kvar_plugins_file" ]
    then
        unset -v __kvar_plugins_file
        return 0
    fi
    __kvar_nounset=0
    case "$-" in *u*) __kvar_nounset=1 ;; esac
    [ "$__kvar_nounset" -eq 1 ] && set +u
    . "$__kvar_plugins_file"
    [ "$__kvar_nounset" -eq 1 ] && set -u
    unset -v __kvar_plugins_file __kvar_nounset
    return 0
}

_koopa_activate_path_helper() {
    __kvar_path_helper='/usr/libexec/path_helper'
    if [ ! -x "$__kvar_path_helper" ]
    then
        unset -v __kvar_path_helper
        return 0
    fi
    __kvar_nounset=0
    case "$-" in *u*) __kvar_nounset=1 ;; esac
    [ "$__kvar_nounset" -eq 1 ] && set +u
    eval "$("$__kvar_path_helper" -s)"
    [ "$__kvar_nounset" -eq 1 ] && set -u
    unset -v \
        __kvar_nounset \
        __kvar_path_helper
    return 0
}

_koopa_activate_pipx() {
    [ -x "${KOOPA_PREFIX:?}/bin/pipx" ] || return 0
    __kvar_prefix="$(_koopa_pipx_prefix)"
    if [ ! -d "$__kvar_prefix" ]
    then
        mkdir -p "$__kvar_prefix" >/dev/null
    fi
    _koopa_add_to_path_start "${__kvar_prefix}/bin"
    PIPX_HOME="$__kvar_prefix"
    PIPX_BIN_DIR="${__kvar_prefix}/bin"
    export PIPX_HOME PIPX_BIN_DIR
    unset -v __kvar_prefix
    return 0
}

_koopa_activate_profile_files() {
    if [ -r "${HOME:?}/.profile-personal" ]
    then
        . "${HOME:?}/.profile-personal"
    fi
    if [ -r "${HOME:?}/.profile-work" ]
    then
        . "${HOME:?}/.profile-work"
    fi
    if [ -r "${HOME:?}/.profile-private" ]
    then
        . "${HOME:?}/.profile-private"
    fi
    if [ -r "${HOME:?}/.secrets" ]
    then
        . "${HOME:?}/.secrets"
    fi
    if [ -r "${HOME:?}/.secrets-personal" ]
    then
        . "${HOME:?}/.secrets-personal"
    fi
    if [ -r "${HOME:?}/.secrets-work" ]
    then
        . "${HOME:?}/.secrets-work"
    fi
    return 0
}

_koopa_activate_pyenv() {
    [ -n "${PYENV_ROOT:-}" ] && return 0
    __kvar_prefix="$(_koopa_pyenv_prefix)"
    if [ ! -d "$__kvar_prefix" ]
    then
        unset -v __kvar_prefix
        return 0
    fi
    __kvar_pyenv="${__kvar_prefix}/bin/pyenv"
    if [ ! -r "$__kvar_pyenv" ]
    then
        unset -v \
            __kvar_prefix \
            __kvar_pyenv
        return 0
    fi
    export PYENV_ROOT="$__kvar_prefix"
    export PYENV_LOCAL_SHIM="${HOME:?}/.pyenv_local_shim"
    if [ ! -d "$PYENV_LOCAL_SHIM" ]
    then
        mkdir -p "$PYENV_LOCAL_SHIM"
    fi
    _koopa_add_to_path_start "$PYENV_LOCAL_SHIM"
    __kvar_nounset=0
    case "$-" in *u*) __kvar_nounset=1 ;; esac
    [ "$__kvar_nounset" -eq 1 ] && set +u
    eval "$("$__kvar_pyenv" virtualenv-init -)"
    [ "$__kvar_nounset" -eq 1 ] && set -u
    unset -v \
        __kvar_nounset \
        __kvar_prefix \
        __kvar_pyenv
    return 0
}

_koopa_activate_pyright() {
    [ -x "${KOOPA_PREFIX:?}/bin/pyright" ] || return 0
    export PYRIGHT_PYTHON_IGNORE_WARNINGS='1'
    return 0
}

_koopa_activate_python() {
    if [ -z "${PIP_REQUIRE_VIRTUALENV:-}" ]
    then
        export PIP_REQUIRE_VIRTUALENV='true'
    fi
    if [ -z "${PYTHONPYCACHEPREFIX:-}" ]
    then
        export PYTHONPYCACHEPREFIX="${XDG_CACHE_HOME:-${HOME:?}/.cache}/python"
    fi
    if [ -z "${PYTHONSTARTUP:-}" ]
    then
        __kvar_startup_file="${HOME:?}/.pyrc"
        if [ -f "$__kvar_startup_file" ]
        then
            export PYTHONSTARTUP="$__kvar_startup_file"
        fi
        unset -v __kvar_startup_file
    fi
    if [ -z "${PYTHONWARNINGS:-}" ]
    then
        export PYTHONWARNINGS='ignore::SyntaxWarning'
    fi
    if [ -z "${VIRTUAL_ENV_DISABLE_PROMPT:-}" ]
    then
        export VIRTUAL_ENV_DISABLE_PROMPT=1
    fi
    return 0
}

_koopa_activate_rbenv() {
    [ -n "${RBENV_ROOT:-}" ] && return 0
    __kvar_prefix="$(_koopa_rbenv_prefix)"
    if [ ! -d "$__kvar_prefix" ]
    then
        unset -v __kvar_prefix
        return 0
    fi
    __kvar_rbenv="${__kvar_prefix}/bin/rbenv"
    if [ ! -r "$__kvar_rbenv" ]
    then
        unset -v \
            __kvar_prefix \
            __kvar_rbenv
        return 0
    fi
    export RBENV_ROOT="$__kvar_prefix"
    __kvar_nounset=0
    case "$-" in *u*) __kvar_nounset=1 ;; esac
    [ "$__kvar_nounset" -eq 1 ] && set +u
    eval "$("$__kvar_rbenv" init -)"
    [ "$__kvar_nounset" -eq 1 ] && set -u
    unset -v \
        __kvar_nounset \
        __kvar_prefix \
        __kvar_rbenv
    return 0
}

_koopa_activate_ripgrep() {
    [ -x "${KOOPA_PREFIX:?}/bin/rg" ] || return 0
    __kvar_config_file="${XDG_CONFIG_HOME:?}/ripgrep/config"
    if [ -f "$__kvar_config_file" ]
    then
        RIPGREP_CONFIG_PATH="$__kvar_config_file"
        export RIPGREP_CONFIG_PATH
    fi
    unset -v __kvar_config_file
    return 0
}

_koopa_activate_ruby() {
    __kvar_prefix="${HOME:?}/.gem"
    export GEM_HOME="$__kvar_prefix"
    _koopa_add_to_path_start "${__kvar_prefix}/bin"
    unset -v __kvar_prefix
    return 0
}

_koopa_activate_tealdeer() {
    [ -x "${KOOPA_PREFIX:?}/bin/tldr" ] || return 0
    if [ -z "${TEALDEER_CONFIG_DIR:-}" ]
    then
        TEALDEER_CONFIG_DIR="${XDG_CONFIG_HOME:?}/tealdeer"
    fi
    export TEALDEER_CONFIG_DIR
    return 0
}

_koopa_activate_today_bucket() {
    _koopa_is_interactive || return 0
    __kvar_bucket_dir="${KOOPA_BUCKET:-}"
    if [ -n "$__kvar_bucket_dir" ]
    then
        [ -d "$KOOPA_BUCKET" ] || return 0
    elif [ -d "${HOME:?}/bucket" ]
    then
        __kvar_bucket_dir="${HOME:?}/bucket"
    elif [ -d "${HOME:?}/Documents/bucket" ]
    then
        __kvar_bucket_dir="${HOME:?}/Documents/bucket"
    else
        unset -v __kvar_bucket_dir
        return 0
    fi
    __kvar_bucket_dir="$(_koopa_realpath "$__kvar_bucket_dir")"
    export KOOPA_BUCKET="$__kvar_bucket_dir"
    __kvar_today_subdirs="$(date '+%Y/%m/%d')"
    mkdir -p \
        "${__kvar_bucket_dir}/${__kvar_today_subdirs}" \
        >/dev/null
    for __kvar_today_link in \
        "${HOME:?}/today" \
        "${HOME:?}/Documents/today"
    do
        if [ -d "$__kvar_today_link" ] && \
            _koopa_str_detect_posix \
                "$(_koopa_realpath "$__kvar_today_link")" \
                "$__kvar_today_subdirs"
        then
            continue
        fi
        ln -fns \
            "${__kvar_bucket_dir}/${__kvar_today_subdirs}" \
            "$__kvar_today_link" \
            >/dev/null
    done
    unset -v \
        __kvar_bucket_dir \
        __kvar_today_link \
        __kvar_today_subdirs
    return 0
}

_koopa_activate_xdg() {
    [ -z "${XDG_CACHE_HOME:-}" ] && XDG_CACHE_HOME="${HOME:?}/.cache"
    [ -z "${XDG_CONFIG_DIRS:-}" ] && XDG_CONFIG_DIRS='/etc/xdg'
    [ -z "${XDG_CONFIG_HOME:-}" ] && XDG_CONFIG_HOME="${HOME:?}/.config"
    [ -z "${XDG_DATA_DIRS:-}" ] && XDG_DATA_DIRS='/usr/local/share:/usr/share'
    [ -z "${XDG_DATA_HOME:-}" ] && XDG_DATA_HOME="${HOME:?}/.local/share"
    [ -z "${XDG_STATE_HOME:-}" ] && XDG_STATE_HOME="${HOME:?}/.local/state"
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
    __kvar_zoxide="$(_koopa_bin_prefix)/zoxide"
    if [ ! -x "$__kvar_zoxide" ]
    then
        unset -v __kvar_zoxide
        return 0
    fi
    __kvar_shell="${KOOPA_SHELL##*/}"
    __kvar_nounset=0
    case "$-" in *u*) __kvar_nounset=1 ;; esac
    [ "$__kvar_nounset" -eq 1 ] && set +u
    case "$__kvar_shell" in
        'bash' | \
        'zsh')
            eval "$("$__kvar_zoxide" init "$__kvar_shell")"
            ;;
        *)
            eval "$("$__kvar_zoxide" init 'posix' --hook 'prompt')"
            ;;
    esac
    [ "$__kvar_nounset" -eq 1 ] && set -u
    unset -v \
        __kvar_nounset \
        __kvar_shell \
        __kvar_zoxide
    return 0
}

_koopa_deactivate_inherited_direnv() {
    if [ -z "${DIRENV_DIFF:-}" ]
    then
        return 0
    fi
    __kvar_direnv="${KOOPA_PREFIX:?}/bin/direnv"
    if [ ! -x "$__kvar_direnv" ]
    then
        unset -v __kvar_direnv
        return 0
    fi
    __kvar_shell="${KOOPA_SHELL##*/}"
    case "$__kvar_shell" in
        'bash' | 'zsh')
            eval "$(cd / && "$__kvar_direnv" export "$__kvar_shell" 2>/dev/null)"
            ;;
    esac
    unset -v __kvar_direnv __kvar_shell
    return 0
}

_koopa_alias_colorls() {
    case "$(_koopa_color_mode)" in
        'dark')
            __kvar_color_flag='--dark'
            ;;
        'light')
            __kvar_color_flag='--light'
            ;;
    esac
    colorls \
        "$__kvar_color_flag" \
        --group-directories-first \
        "$@"
    unset -v __kvar_color_flag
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
    __kvar_bash_prefix="$(_koopa_koopa_prefix)/lang/bash"
    [ -d "$__kvar_bash_prefix" ] || return 1
    cd "$__kvar_bash_prefix" || return 1
    return 0
}

_koopa_alias_kbs() {
    _koopa_add_to_path_start "$(_koopa_bootstrap_prefix)/bin"
    return 0
}

_koopa_alias_l() {
    if [ -x "$(_koopa_bin_prefix)/eza" ]
    then
        "$(_koopa_bin_prefix)/eza" \
            --classify \
            --group \
            --group-directories-first \
            --numeric \
            --sort='Name' \
            "$@"
    elif [ -x "$(_koopa_bin_prefix)/gls" ]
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
    __kvar_dir="${1:-}"
    [ -z "$__kvar_dir" ] && __kvar_dir="$(pwd)"
    __kvar_dir="$(_koopa_realpath "$__kvar_dir")"
    cd "$__kvar_dir" || return 1
    unset -v __kvar_dir
    return 0
}

_koopa_alias_tmux_vanilla() {
    tmux -f '/dev/null'
}

_koopa_alias_today() {
    date '+%Y-%m-%d'
}

_koopa_alias_venv() {
    if [ -f '.venv/bin/activate' ]
    then
        . '.venv/bin/activate'
    elif [ -f "venv/bin/activate" ]
    then
        . "venv/bin/activate"
    elif [ -f "${HOME}/.venv/bin/activate" ]
    then
        . "${HOME}/.venv/bin/activate"
    elif [ -f "${HOME}/venv/bin/activate" ]
    then
        . "${HOME}/venv/bin/activate"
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

_koopa_add_to_manpath_end() {
    MANPATH="${MANPATH:-}"
    for __kvar_dir in "$@"
    do
        [ -d "$__kvar_dir" ] || continue
        case ":${MANPATH}:" in
            *":${__kvar_dir}:"*)
                __kvar_new=''
                __kvar_ifs="$IFS"
                IFS=':'
                set -- ${MANPATH}
                IFS="$__kvar_ifs"
                for __kvar_d in "$@"
                do
                    [ "$__kvar_d" = "$__kvar_dir" ] && continue
                    __kvar_new="${__kvar_new:+${__kvar_new}:}${__kvar_d}"
                done
                MANPATH="${__kvar_new}:${__kvar_dir}"
                unset -v __kvar_d __kvar_ifs __kvar_new
                ;;
            *)
                MANPATH="${MANPATH}:${__kvar_dir}"
                ;;
        esac
    done
    export MANPATH
    unset -v __kvar_dir
    return 0
}

_koopa_add_to_manpath_start() {
    MANPATH="${MANPATH:-}"
    for __kvar_dir in "$@"
    do
        [ -d "$__kvar_dir" ] || continue
        case ":${MANPATH}:" in
            *":${__kvar_dir}:"*)
                __kvar_new=''
                __kvar_ifs="$IFS"
                IFS=':'
                set -- ${MANPATH}
                IFS="$__kvar_ifs"
                for __kvar_d in "$@"
                do
                    [ "$__kvar_d" = "$__kvar_dir" ] && continue
                    __kvar_new="${__kvar_new:+${__kvar_new}:}${__kvar_d}"
                done
                MANPATH="${__kvar_dir}:${__kvar_new}"
                unset -v __kvar_d __kvar_ifs __kvar_new
                ;;
            *)
                MANPATH="${__kvar_dir}:${MANPATH}"
                ;;
        esac
    done
    export MANPATH
    unset -v __kvar_dir
    return 0
}

_koopa_add_to_path_end() {
    PATH="${PATH:-}"
    for __kvar_dir in "$@"
    do
        [ -d "$__kvar_dir" ] || continue
        case ":${PATH}:" in
            *":${__kvar_dir}:"*)
                __kvar_new=''
                __kvar_ifs="$IFS"
                IFS=':'
                set -- ${PATH}
                IFS="$__kvar_ifs"
                for __kvar_d in "$@"
                do
                    [ "$__kvar_d" = "$__kvar_dir" ] && continue
                    __kvar_new="${__kvar_new:+${__kvar_new}:}${__kvar_d}"
                done
                PATH="${__kvar_new}:${__kvar_dir}"
                unset -v __kvar_d __kvar_ifs __kvar_new
                ;;
            *)
                PATH="${PATH}:${__kvar_dir}"
                ;;
        esac
    done
    export PATH
    unset -v __kvar_dir
    return 0
}

_koopa_add_to_path_start() {
    PATH="${PATH:-}"
    for __kvar_dir in "$@"
    do
        [ -d "$__kvar_dir" ] || continue
        case ":${PATH}:" in
            *":${__kvar_dir}:"*)
                __kvar_new=''
                __kvar_ifs="$IFS"
                IFS=':'
                set -- ${PATH}
                IFS="$__kvar_ifs"
                for __kvar_d in "$@"
                do
                    [ "$__kvar_d" = "$__kvar_dir" ] && continue
                    __kvar_new="${__kvar_new:+${__kvar_new}:}${__kvar_d}"
                done
                PATH="${__kvar_dir}:${__kvar_new}"
                unset -v __kvar_d __kvar_ifs __kvar_new
                ;;
            *)
                PATH="${__kvar_dir}:${PATH}"
                ;;
        esac
    done
    export PATH
    unset -v __kvar_dir
    return 0
}

_koopa_add_to_path_string_end() {
    __kvar_string="${1:-}"
    __kvar_dir="${2:?}"
    if _koopa_str_detect_posix "$__kvar_string" ":${__kvar_dir}"
    then
        __kvar_string="$(\
            _koopa_remove_from_path_string \
                "$__kvar_string" ":${__kvar_dir}" \
        )"
    fi
    if [ -z "$__kvar_string" ]
    then
        __kvar_string="$__kvar_dir"
    else
        __kvar_string="${__kvar_string}:${__kvar_dir}"
    fi
    _koopa_print "$__kvar_string"
    unset -v \
        __kvar_dir \
        __kvar_string
    return 0
}

_koopa_add_to_path_string_start() {
    __kvar_string="${1:-}"
    __kvar_dir="${2:?}"
    if _koopa_str_detect_posix "$__kvar_string" "${__kvar_dir}:"
    then
        __kvar_string="$( \
            _koopa_remove_from_path_string \
                "$__kvar_string" "${__kvar_dir}" \
        )"
    fi
    if [ -z "$__kvar_string" ]
    then
        __kvar_string="$__kvar_dir"
    else
        __kvar_string="${__kvar_dir}:${__kvar_string}"
    fi
    _koopa_print "$__kvar_string"
    unset -v \
        __kvar_dir \
        __kvar_string
    return 0
}

_koopa_arch() {
    __kvar_string="$(uname -m)"
    [ -n "$__kvar_string" ] || return 1
    _koopa_print "$__kvar_string"
    return 0
}

_koopa_check_multiple_users() {
    _koopa_is_interactive || return 0
    _koopa_is_aws_ec2 || return 0
    __kvar_n="$(_koopa_logged_in_user_count)"
    if [ "$__kvar_n" -gt 1 ]
    then
        __kvar_users="$( \
            _koopa_logged_in_users \
            | tr '\n' ' ' \
        )"
        _koopa_print "Multiple users: ${__kvar_users}"
        unset -v __kvar_users
    fi
    unset -v __kvar_n
    return 0
}

_koopa_color_mode() {
    __kvar_string="${KOOPA_COLOR_MODE:-}"
    if [ -z "$__kvar_string" ]
    then
        if _koopa_is_interactive && _koopa_is_light_mode
        then
            __kvar_string='light'
        else
            __kvar_string='dark'
        fi
    fi
    [ -n "$__kvar_string" ] || return 1
    _koopa_print "$__kvar_string"
    unset -v __kvar_string
    return 0
}

_koopa_cpu_count() {
    __kvar_num=''
    for __kvar_candidate in \
        "${SLURM_CPUS_PER_TASK:-}" \
        "${SLURM_CPUS_ON_NODE:-}" \
        "${KOOPA_CPU_COUNT:-}"
    do
        case "$__kvar_candidate" in
            '' | *[!0-9]*) continue ;;
        esac
        __kvar_num="$__kvar_candidate"
        break
    done
    unset -v __kvar_candidate
    __kvar_bin_prefix="$(_koopa_bin_prefix)"
    __kvar_getconf='/usr/bin/getconf'
    if [ -d "$__kvar_bin_prefix" ] && [ -x "${__kvar_bin_prefix}/gnproc" ]
    then
        __kvar_nproc="${__kvar_bin_prefix}/gnproc"
    else
        __kvar_nproc=''
    fi
    if [ -d "$__kvar_bin_prefix" ] && [ -x "${__kvar_bin_prefix}/python3" ]
    then
        __kvar_python="${__kvar_bin_prefix}/python3"
    elif [ -x '/usr/bin/python3' ]
    then
        __kvar_python='/usr/bin/python3'
    else
        __kvar_python=''
    fi
    __kvar_sysctl='/usr/sbin/sysctl'
    __kvar_avail=''
    if [ -x "$__kvar_nproc" ]
    then
        __kvar_avail="$("$__kvar_nproc")"
        case "$__kvar_avail" in
            '' | *[!0-9]*) __kvar_avail='' ;;
        esac
    fi
    if [ -n "$__kvar_num" ] && [ -n "$__kvar_avail" ] \
        && [ "$__kvar_num" -gt "$__kvar_avail" ]
    then
        __kvar_num="$__kvar_avail"
    fi
    if [ -z "$__kvar_num" ]
    then
        if [ -n "$__kvar_avail" ]
        then
            __kvar_num="$__kvar_avail"
        elif [ -x "$__kvar_getconf" ]
        then
            __kvar_num="$("$__kvar_getconf" '_NPROCESSORS_ONLN')"
        elif [ -x "$__kvar_sysctl" ] && _koopa_is_macos
        then
            __kvar_num="$( \
                "$__kvar_sysctl" -n 'hw.ncpu' \
                | cut -d ' ' -f 2 \
            )"
        elif [ -x "$__kvar_python" ]
        then
            __kvar_num="$( \
                "$__kvar_python" -c \
                    "import multiprocessing; print(multiprocessing.cpu_count())" \
                2>/dev/null \
                || true \
            )"
        fi
    fi
    [ -z "$__kvar_num" ] && __kvar_num=1
    _koopa_print "$__kvar_num"
    unset -v \
        __kvar_avail \
        __kvar_bin_prefix \
        __kvar_getconf \
        __kvar_nproc \
        __kvar_num \
        __kvar_python \
        __kvar_sysctl
    return 0
}

_koopa_duration_start() {
    __kvar_date="${KOOPA_PREFIX:?}/bin/gdate"
    if [ ! -x "$__kvar_date" ]
    then
        unset -v __kvar_date
        return 0
    fi
    KOOPA_DURATION_START="$("$__kvar_date" -u '+%s%3N')"
    export KOOPA_DURATION_START
    unset -v __kvar_date
    return 0
}

_koopa_duration_stop() {
    __kvar_bc="${KOOPA_PREFIX:?}/bin/gbc"
    __kvar_date="${KOOPA_PREFIX:?}/bin/gdate"
    if [ ! -x "$__kvar_bc" ] || [ ! -x "$__kvar_date" ]
    then
        unset -v __kvar_bc __kvar_date
        return 0
    fi
    __kvar_key="${1:-}"
    if [ -z "$__kvar_key" ]
    then
        __kvar_key='duration'
    else
        __kvar_key="[${__kvar_key}] duration"
    fi
    __kvar_start="${KOOPA_DURATION_START:?}"
    __kvar_stop="$("$__kvar_date" -u '+%s%3N')"
    __kvar_duration="$( \
        _koopa_print "${__kvar_stop}-${__kvar_start}" \
        | "$__kvar_bc" \
    )"
    [ -n "$__kvar_duration" ] || return 1
    _koopa_print "${__kvar_key}: ${__kvar_duration} ms"
    unset -v \
        KOOPA_DURATION_START \
        __kvar_bc \
        __kvar_date \
        __kvar_duration \
        __kvar_start \
        __kvar_stop
    return 0
}

_koopa_is_light_mode() {
    if _koopa_is_macos
    then
        __kvar_cache_file="${HOME:?}/.cache/koopa/color-mode"
        if [ -f "$__kvar_cache_file" ]
        then
            __kvar_mode=''
            read -r __kvar_mode < "$__kvar_cache_file" 2>/dev/null
            [ "$__kvar_mode" = 'light' ]
            __kvar_result=$?
            unset -v __kvar_cache_file __kvar_mode
            return "$__kvar_result"
        fi
        unset -v __kvar_cache_file
        [ "$(/usr/bin/defaults read -g 'AppleInterfaceStyle' 2>/dev/null)" != 'Dark' ]
    else
        __kvar_in_multiplexer=0
        case "${TERM:-}" in screen*|tmux*) __kvar_in_multiplexer=1 ;; esac
        [ -n "${TMUX:-}" ] && __kvar_in_multiplexer=1
        if [ "$__kvar_in_multiplexer" -eq 1 ]
        then
            unset -v __kvar_in_multiplexer
            __kvar_tmux_mode=''
            if [ -n "${TMUX:-}" ]
            then
                __kvar_tmux_mode="$(tmux show-environment -g KOOPA_COLOR_MODE 2>/dev/null)" \
                    || __kvar_tmux_mode=''
                case "$__kvar_tmux_mode" in
                    KOOPA_COLOR_MODE=*)
                        __kvar_tmux_mode="${__kvar_tmux_mode#KOOPA_COLOR_MODE=}"
                        ;;
                    *)
                        __kvar_tmux_mode=''
                        ;;
                esac
            fi
            case "$__kvar_tmux_mode" in
                light|dark)
                    [ "$__kvar_tmux_mode" = 'light' ]
                    __kvar_result=$?
                    unset -v __kvar_tmux_mode
                    return "$__kvar_result"
                    ;;
            esac
            unset -v __kvar_tmux_mode
            __kvar_cache_file="${HOME:?}/.cache/koopa/color-mode"
            if [ -f "$__kvar_cache_file" ]
            then
                __kvar_mode=''
                read -r __kvar_mode < "$__kvar_cache_file" 2>/dev/null
                [ "$__kvar_mode" = 'light' ]
                __kvar_result=$?
                unset -v __kvar_cache_file __kvar_mode
                return "$__kvar_result"
            fi
            unset -v __kvar_cache_file
            return 1
        fi
        unset -v __kvar_in_multiplexer
        if [ "${TERM_PROGRAM:-}" = 'vscode' ]
        then
            __kvar_cache_file="${HOME:?}/.cache/koopa/color-mode"
            if [ -f "$__kvar_cache_file" ]
            then
                __kvar_mode=''
                read -r __kvar_mode < "$__kvar_cache_file" 2>/dev/null
                [ "$__kvar_mode" = 'light' ]
                __kvar_result=$?
                unset -v __kvar_cache_file __kvar_mode
                return "$__kvar_result"
            fi
            unset -v __kvar_cache_file
            return 1
        fi
        if [ -n "${SSH_CONNECTION:-}" ] || [ -n "${SSH_TTY:-}" ]
        then
            __kvar_cache_file="${HOME:?}/.cache/koopa/color-mode"
            if [ -f "$__kvar_cache_file" ]
            then
                __kvar_mode=''
                read -r __kvar_mode < "$__kvar_cache_file" 2>/dev/null
                [ "$__kvar_mode" = 'light' ]
                __kvar_result=$?
                unset -v __kvar_cache_file __kvar_mode
                return "$__kvar_result"
            fi
            unset -v __kvar_cache_file
            return 1
        fi
        _koopa_terminal_is_light_background
    fi
}

_koopa_locate_shell() {
    __kvar_shell="${KOOPA_SHELL:-}"
    if [ -n "$__kvar_shell" ]
    then
        _koopa_print "$__kvar_shell"
        unset -v __kvar_shell
        return 0
    fi
    __kvar_pid="${$}"
    if _koopa_is_installed 'ps'
    then
        __kvar_shell="$( \
            ps -p "$__kvar_pid" -o 'comm=' \
            | sed 's/^-//' \
        )"
    elif _koopa_is_linux
    then
        __kvar_proc_file="/proc/${__kvar_pid}/exe"
        [ -f "$__kvar_proc_file" ] || return 1
        __kvar_shell="$(_koopa_realpath "$__kvar_proc_file")"
        __kvar_shell="$(basename "$__kvar_shell")"
        unset -v __kvar_proc_file
    else
        if [ -n "${BASH_VERSION:-}" ]
        then
            __kvar_shell='bash'
        elif [ -n "${KSH_VERSION:-}" ]
        then
            __kvar_shell='ksh'
        elif [ -n "${ZSH_VERSION:-}" ]
        then
            __kvar_shell='zsh'
        else
            __kvar_shell='sh'
        fi
    fi
    [ -n "$__kvar_shell" ] || return 1
    case "$__kvar_shell" in
        '/bin/sh' | 'sh')
            __kvar_shell="$(_koopa_realpath '/bin/sh')"
            ;;
    esac
    _koopa_print "$__kvar_shell"
    unset -v __kvar_pid __kvar_shell
    return 0
}

_koopa_logged_in_user_count() {
    __kvar_string="$(_koopa_logged_in_users | wc -l)"
    [ -n "$__kvar_string" ] || return 1
    _koopa_print "$__kvar_string"
    unset -v __kvar_string
    return 0
}

_koopa_logged_in_users() {
    __kvar_string="$( \
        who -q \
        | awk 'NR > 1 { print prev } { prev = $0 }' \
        | tr ' ' '\n' \
        | sort \
        | uniq \
    )"
    [ -n "$__kvar_string" ] || return 1
    _koopa_print "$__kvar_string"
    unset -v __kvar_string
    return 0
}

_koopa_print() {
    if [ "$#" -eq 0 ]
    then
        printf '\n'
        return 0
    fi
    for __kvar_string in "$@"
    do
        printf '%b\n' "$__kvar_string"
    done
    unset __kvar_string
    return 0
}

_koopa_realpath() {
    for _kvar_rp_arg in "$@"
    do
        _kvar_rp_string="$( \
            readlink -f "$_kvar_rp_arg" \
            2>/dev/null \
            || true \
        )"
        if [ -z "$_kvar_rp_string" ]
        then
            _kvar_rp_string="$( \
                perl -MCwd -le \
                    'print Cwd::abs_path shift' \
                    "$_kvar_rp_arg" \
                2>/dev/null \
                || true \
            )"
        fi
        if [ -z "$_kvar_rp_string" ]
        then
            _kvar_rp_string="$( \
                python3 -c \
                    "import os,sys; print(os.path.realpath(sys.argv[1]))" \
                    "$_kvar_rp_arg" \
                2>/dev/null \
                || true \
            )"
        fi
        if [ -z "$_kvar_rp_string" ]
        then
            unset -v _kvar_rp_arg _kvar_rp_string
            return 1
        fi
        _koopa_print "$_kvar_rp_string"
    done
    unset -v _kvar_rp_arg _kvar_rp_string
    return 0
}

_koopa_remove_from_path_string() {
    __kvar_str1="${1:?}"
    __kvar_dir="${2:?}"
    __kvar_str2="$( \
        _koopa_print "$__kvar_str1" \
            | awk -v d="$__kvar_dir" \
                'BEGIN { FS=":"; OFS=":" }
                {
                    n=0
                    for (i=1; i<=NF; i++) {
                        if ($i != d) {
                            if (n++) printf "%s", OFS
                            printf "%s", $i
                        }
                    }
                    printf "\n"
                }' \
        )"
    [ -n "$__kvar_str2" ] || return 1
    _koopa_print "$__kvar_str2"
    unset -v \
        __kvar_dir \
        __kvar_str1 \
        __kvar_str2
    return 0
}

_koopa_shell_name() {
    __kvar_shell="$(_koopa_locate_shell)"
    __kvar_shell="$(basename "$__kvar_shell")"
    [ -n "$__kvar_shell" ] || return 1
    _koopa_print "$__kvar_shell"
    unset -v __kvar_shell
    return 0
}

_koopa_str_detect_posix() {
    unset test
    test "${1#*"$2"}" != "$1"
}

_koopa_terminal_is_light_background() {
    [ -t 0 ] || return 1
    case "${TERM:-}" in screen*|tmux*) return 1 ;; esac
    [ -n "${TMUX:-}" ] && return 1
    [ "${TERM_PROGRAM:-}" = 'vscode' ] && return 1
    local __kvar_old_settings __kvar_response __kvar_rgb __kvar_r __kvar_g __kvar_b __kvar_luma __kvar_result
    __kvar_old_settings="$(stty -g 2>/dev/null)" || return 1
    trap 'stty "$__kvar_old_settings" 2>/dev/null; trap - INT TERM' INT TERM
    stty raw -echo min 0 time 2 2>/dev/null
    printf '\033]11;?\033\\' > /dev/tty
    __kvar_response="$(dd bs=64 count=1 2>/dev/null < /dev/tty)"
    stty "$__kvar_old_settings" 2>/dev/null
    trap - INT TERM
    case "$__kvar_response" in
        *'rgb:'*) ;;
        *) unset -v __kvar_old_settings __kvar_response; return 1 ;;
    esac
    __kvar_rgb="${__kvar_response#*rgb:}"
    __kvar_rgb="${__kvar_rgb%%\\*}"
    __kvar_rgb="${__kvar_rgb%%$(printf '\033')*}"
    __kvar_r="$(printf '%d' "0x${__kvar_rgb%%/*}" 2>/dev/null)" || return 1
    __kvar_rgb="${__kvar_rgb#*/}"
    __kvar_g="$(printf '%d' "0x${__kvar_rgb%%/*}" 2>/dev/null)" || return 1
    __kvar_b="$(printf '%d' "0x${__kvar_rgb#*/}" 2>/dev/null)" || return 1
    [ "$__kvar_r" -gt 255 ] && __kvar_r=$((__kvar_r / 256))
    [ "$__kvar_g" -gt 255 ] && __kvar_g=$((__kvar_g / 256))
    [ "$__kvar_b" -gt 255 ] && __kvar_b=$((__kvar_b / 256))
    __kvar_luma=$(( (__kvar_r * 299 + __kvar_g * 587 + __kvar_b * 114) / 1000 ))
    unset -v __kvar_old_settings __kvar_response __kvar_rgb __kvar_r __kvar_g __kvar_b
    [ "$__kvar_luma" -gt 128 ]
    __kvar_result=$?
    unset -v __kvar_luma
    return $__kvar_result
}

_koopa_walk() {
    __kvar_walk="$(_koopa_bin_prefix)/walk"
    [ -x "$__kvar_walk" ] || return 1
    cd "$("$__kvar_walk" "$@")" || return 1
    unset -v __kvar_walk
    return 0
}

_koopa_export_editor() {
    if [ -z "${EDITOR:-}" ]
    then
        __kvar_editor="${KOOPA_PREFIX:?}/bin/nvim"
        [ -x "$__kvar_editor" ] || __kvar_editor='vim'
        EDITOR="$__kvar_editor"
        unset -v __kvar_editor
    fi
    VISUAL="$EDITOR"
    export EDITOR VISUAL
    return 0
}

_koopa_export_gnupg() {
    [ -z "${GPG_TTY:-}" ] || return 0
    _koopa_is_tty || return 0
    GPG_TTY="$(tty || true)"
    [ -n "$GPG_TTY" ] || return 0
    export GPG_TTY
    return 0
}

_koopa_export_history() {
    if [ -z "${HISTFILE:-}" ]
    then
        HISTFILE="${HOME:?}/.${KOOPA_SHELL##*/}_history"
    fi
    export HISTFILE
    if [ ! -f "$HISTFILE" ] \
        && [ -e "${HOME:-}" ] \
        && _koopa_is_installed 'touch'
    then
        touch "$HISTFILE"
    fi
    if [ -z "${HISTCONTROL:-}" ]
    then
        HISTCONTROL='ignoredups'
    fi
    export HISTCONTROL
    if [ -z "${HISTIGNORE:-}" ]
    then
        HISTIGNORE='&:ls:[bf]g:exit'
    fi
    export HISTIGNORE
    if [ -z "${HISTSIZE:-}" ] || [ "${HISTSIZE:-}" -eq 0 ]
    then
        HISTSIZE=1000
    fi
    export HISTSIZE
    if [ -z "${HISTTIMEFORMAT:-}" ]
    then
        HISTTIMEFORMAT='%Y%m%d %T  '
    fi
    export HISTTIMEFORMAT
    if [ "${HISTSIZE:-}" != "${SAVEHIST:-}" ]
    then
        SAVEHIST="$HISTSIZE"
    fi
    export SAVEHIST
    return 0
}

_koopa_export_home() {
    [ -z "${HOME:-}" ] && HOME="$(pwd)"
    export HOME
    return 0
}

_koopa_export_koopa_cpu_count() {
    KOOPA_CPU_COUNT="$(_koopa_cpu_count)"
    export KOOPA_CPU_COUNT
    return 0
}

_koopa_export_koopa_shell() {
    unset -v KOOPA_SHELL
    KOOPA_SHELL="$(_koopa_locate_shell)"
    [ -z "${SHELL:-}" ] && SHELL="$KOOPA_SHELL"
    export KOOPA_SHELL SHELL
    return 0
}

_koopa_export_manpager() {
    [ -n "${MANPAGER:-}" ] && return 0
    __kvar_nvim="${KOOPA_PREFIX:?}/bin/nvim"
    if [ -x "$__kvar_nvim" ]
    then
        export MANPAGER="${__kvar_nvim} +Man!"
    fi
    unset -v __kvar_nvim
    return 0
}

_koopa_export_pager() {
    [ -n "${PAGER:-}" ] && return 0
    __kvar_less="${KOOPA_PREFIX:?}/bin/less"
    if [ -x "$__kvar_less" ]
    then
        export PAGER="${__kvar_less} -R"
    fi
    unset -v __kvar_less
    return 0
}

_koopa_is_alacritty() {
    [ -n "${ALACRITTY_SOCKET:-}" ]
}

_koopa_is_amd64() {
    [ "$(uname -m)" = 'x86_64' ]
}

_koopa_is_arm64() {
    case "$(uname -m)" in
        'aarch64' | 'arm64') return 0 ;;
        *) return 1 ;;
    esac
}

_koopa_is_aws_ec2() {
    _koopa_is_macos && return 1
    [ -x '/usr/bin/ec2metadata' ] && return 0
    return 1
}

_koopa_is_function() {
    for __kvar_cmd in "$@"
    do
        __kvar_string="$(command -v "$__kvar_cmd")"
        [ "$__kvar_string" = "$__kvar_cmd" ] && continue
        unset -v __kvar_cmd __kvar_string
        return 1
    done
    unset -v __kvar_cmd __kvar_string
    return 0
}

_koopa_is_installed() {
    for __kvar_cmd in "$@"
    do
        __kvar_string="$(command -v "$__kvar_cmd")"
        [ -x "$__kvar_string" ] && continue
        unset -v __kvar_cmd __kvar_string
        return 1
    done
    unset -v __kvar_cmd __kvar_string
    return 0
}

_koopa_is_interactive() {
    if [ "${KOOPA_INTERACTIVE:-0}" -eq 1 ]
    then
        return 0
    fi
    if [ "${KOOPA_FORCE:-0}" -eq 1 ]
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
    [ -n "${KITTY_PID:-}" ]
}

_koopa_is_linux() {
    [ "$(uname -s)" = 'Linux' ]
}

_koopa_is_macos() {
    [ "$(uname -s)" = 'Darwin' ]
}

_koopa_is_subshell() {
    [ "${KOOPA_SUBSHELL:-0}" -gt 0 ]
}

_koopa_is_tty() {
    _koopa_is_installed 'tty' || return 1
    tty >/dev/null 2>&1 || false
}

_koopa_macos_activate_cli_colors() {
    [ -z "${CLICOLOR:-}" ] && export CLICOLOR=1
    return 0
}

_koopa_macos_activate_egnyte() {
    _koopa_add_to_path_end "${HOME}/Library/Group Containers/\
FELUD555VC.group.com.egnyte.DesktopApp/CLI"
    return 0
}

_koopa_macos_activate_homebrew() {
    __kvar_prefix="$(_koopa_homebrew_prefix)"
    if [ ! -x "${__kvar_prefix}/bin/brew" ]
    then
        unset -v __kvar_prefix
        return 0
    fi
    export HOMEBREW_PREFIX="$__kvar_prefix"
    __kvar_brewfile="${XDG_CONFIG_HOME:?}/homebrew/Brewfile"
    _koopa_add_to_path_start "${__kvar_prefix}/bin"
    if [ -z "${HOMEBREW_BUNDLE_FILE_GLOBAL:-}" ] && [ -f "$__kvar_brewfile" ]
    then
        export HOMEBREW_BUNDLE_FILE_GLOBAL="$__kvar_brewfile"
    fi
    if [ -z "${HOMEBREW_CLEANUP_MAX_AGE_DAYS:-}" ]
    then
        export HOMEBREW_CLEANUP_MAX_AGE_DAYS=30
    fi
    if [ -z "${HOMEBREW_INSTALL_CLEANUP:-}" ]
    then
        export HOMEBREW_INSTALL_CLEANUP=1
    fi
    if [ -z "${HOMEBREW_NO_ENV_HINTS:-}" ]
    then
        export HOMEBREW_NO_ENV_HINTS=1
    fi
    if [ -z "${HOMEBREW_NO_UPDATE_REPORT_NEW:-}" ]
    then
        export HOMEBREW_NO_UPDATE_REPORT_NEW=1
    fi
    unset -v __kvar_brewfile __kvar_prefix
    return 0
}

_koopa_macos_activate_vscode() {
    _koopa_add_to_path_end \
        '/Applications/Visual Studio Code.app/Contents/Resources/app/bin'
    return 0
}

_koopa_asdf_prefix() {
    _koopa_print "$(_koopa_opt_prefix)/asdf"
    return 0
}

_koopa_bin_prefix() {
    _koopa_print "$(_koopa_koopa_prefix)/bin"
    return 0
}

_koopa_bootstrap_prefix() {
    _koopa_print "$(_koopa_koopa_prefix)-bootstrap"
    return 0
}

_koopa_conda_prefix() {
    _koopa_print "$(_koopa_opt_prefix)/conda"
    return 0
}

_koopa_config_prefix() {
    _koopa_print "$(_koopa_xdg_config_home)/koopa"
    return 0
}

_koopa_homebrew_prefix() {
    __kvar_string="${HOMEBREW_PREFIX:-}"
    if [ -z "$__kvar_string" ]
    then
        if _koopa_is_installed 'brew'
        then
            __kvar_string="$(brew --prefix)"
        elif _koopa_is_macos
        then
            case "$(_koopa_arch)" in
                'arm'*)
                    __kvar_string='/opt/homebrew'
                    ;;
                'x86'*)
                    __kvar_string='/usr/local'
                    ;;
            esac
        elif _koopa_is_linux
        then
            __kvar_string='/home/linuxbrew/.linuxbrew'
        fi
    fi
    [ -n "$__kvar_string" ] || return 1
    _koopa_print "$__kvar_string"
    unset -v __kvar_string
    return 0
}

_koopa_julia_packages_prefix() {
    _koopa_print "${HOME:?}/.julia"
}

_koopa_koopa_prefix() {
    _koopa_print "${KOOPA_PREFIX:?}"
    return 0
}

_koopa_opt_prefix() {
    _koopa_print "$(_koopa_koopa_prefix)/opt"
    return 0
}

_koopa_pipx_prefix() {
    _koopa_print "$(_koopa_xdg_data_home)/pipx"
    return 0
}

_koopa_pyenv_prefix() {
    _koopa_print "$(_koopa_opt_prefix)/pyenv"
    return 0
}

_koopa_rbenv_prefix() {
    _koopa_print "$(_koopa_opt_prefix)/rbenv"
    return 0
}

_koopa_scripts_private_prefix() {
    _koopa_print "$(_koopa_config_prefix)/scripts-private"
    return 0
}

_koopa_xdg_config_home() {
    __kvar_string="${XDG_CONFIG_HOME:-}"
    if [ -z "$__kvar_string" ]
    then
        __kvar_string="${HOME:?}/.config"
    fi
    _koopa_print "$__kvar_string"
    unset -v __kvar_string
    return 0
}

_koopa_xdg_data_home() {
    __kvar_string="${XDG_DATA_HOME:-}"
    if [ -z "$__kvar_string" ]
    then
        __kvar_string="${HOME:?}/.local/share"
    fi
    _koopa_print "$__kvar_string"
    unset -v __kvar_string
    return 0
}

_koopa_xdg_local_home() {
    _koopa_print "${HOME:?}/.local"
    return 0
}
