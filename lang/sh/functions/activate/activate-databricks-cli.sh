#!/usr/bin/env bash

_koopa_activate_databricks_cli() {
    # Turn off the automatic install of Databricks AI tools. On the first run
    # of a new version, the databricks CLI can install its skills and plugins
    # for every detected coding agent in the global scope, and it tells coding
    # agents to run 'databricks aitools install', which defaults to the global
    # scope when an agent runs it. From CLI 1.29.0, the opt-out also stops
    # that hint. Export unconditionally, so that a databricks binary from
    # outside koopa (an IDE extension, for example) is covered too. The CLI
    # treats any value but 'true', '1', 'yes', or 'on' as off.
    export DATABRICKS_AITOOLS_AUTO_INSTALL=false
    return 0
}
