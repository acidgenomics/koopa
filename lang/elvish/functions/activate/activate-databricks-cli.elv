# Turn off the global auto-install of Databricks AI tools, and from
# CLI 1.29.0 its agent hint.
fn activate-databricks-cli {
    set-env DATABRICKS_AITOOLS_AUTO_INSTALL 'false'
}
