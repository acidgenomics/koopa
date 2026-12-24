function _koopa_activate_lig {
    $lig = Join-Path $env:KOOPA_PREFIX 'bin/lig'
    if (-not (Test-Path -LiteralPath $lig -PathType Leaf)) { return }
    if ($env:LIG_DISABLE) { return }
    # Skip in coding-agent sessions (mirrors koopa.agent_mode.AGENT_MARKERS) and
    # VS Code integrated terminals so lig does not disrupt automation or drop
    # OSC 633 shell integration.
    if ($env:KOOPA_AGENT) {
        if ($env:KOOPA_AGENT -ne '0') { return }
    } elseif ($env:AI_AGENT -or $env:PI_CODING_AGENT -or $env:CLAUDE_CODE_CHILD_SESSION or
        $env:COPILOT_CLI -or $env:GEMINI_CLI) {
            return
    }
    if ($env:TERM_PROGRAM -eq 'vscode' -or $env:VSCODE_INJECTION -or $env:VSCODE_SHELL_INTEGRATION) {
        return
    }
    if ($Host.Name -ne 'ConsoleHost' -or
        [Console]::IsInputRedirected -or [Console]::IsOutputRedirected) { return }

    $cacheFile = Join-Path $env:XDG_CACHE_HOME 'koopa/shell-init/lig-powershell-pre.ps1'
    if (
        (-not (Test-Path -LiteralPath $cacheFile)) -or
        ((Get-Item -LiteralPath $lig).LastWriteTime -gt
            (Get-Item -LiteralPath $cacheFile).LastWriteTime)
    ) {
        $cacheDir = Split-Path -Parent $cacheFile
        New-Item -ItemType Directory -Path $cacheDir -Force | Out-Null
        $tmpFile = "$cacheFile.$PID"
        $init = & $lig init powershell pre
        if ($LASTEXITCODE -ne 0) {
            Remove-Item -LiteralPath $tmpFile -ErrorAction SilentlyContinue
            throw "lig init powershell pre failed with exit code $LASTEXITCODE"
        }
        Set-Content -LiteralPath $tmpFile -Value $init -Encoding utf8NoBOM
        if (-not (Test-Path -LiteralPath $tmpFile) -or
            (Get-Item -LiteralPath $tmpFile).Length -eq 0) {
            Remove-Item -LiteralPath $tmpFile -ErrorAction SilentlyContinue
            throw 'lig init powershell pre returned no shell initialization code'
        }
        Move-Item -LiteralPath $tmpFile -Destination $cacheFile -Force
    }

    . $cacheFile
}
