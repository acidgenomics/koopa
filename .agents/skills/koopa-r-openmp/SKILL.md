---
name: koopa-r-openmp
description: >-
  Check and troubleshoot OpenMP support for CRAN's macOS R binary, including
  koopa-managed headers, Makevars.site, the bundled libomp runtime, an R-session
  compile-and-load test, and legacy /usr/local files. Use when verifying R
  OpenMP configuration or investigating OpenMP compilation and runtime issues.
---

# OpenMP for CRAN R on macOS

## Configuration

The `r-xcode-openmp` koopa app installs the R project's OpenMP archive under
koopa's versioned app prefix, with headers exposed at
`<koopa-prefix>/opt/r-xcode-openmp/include`. Do not extract the archive into
`/`: its `usr/local` paths would create files reported by `brew doctor`.

For an existing CRAN R framework installation, install the app and configure R:

```sh
koopa install r-xcode-openmp
koopa configure system r
```

Koopa's `Makevars.site` enables Apple Clang's OpenMP flags when the managed
headers and R's bundled `libomp.dylib` are present. It links to the R
framework's runtime, not the copy in the koopa app. The archive headers,
compiler, and R runtime must be compatible; consult
<https://mac.r-project.org/openmp/> when Xcode or R changes. Avoid loading
multiple OpenMP runtimes into the same process.

Existing files from an older `/usr/local` installation are not automatically
removed. They may continue to trigger `brew doctor` warnings and may be used by
previously compiled software. Check their ownership and dependents before
proposing removal; do not silently delete them.

## Verify in an R session

Inspect the configured build flags, then compile and load a small C library:

```r
readLines(file.path(R.home("etc"), "Makevars.site"))

src <- tempfile(fileext = ".c")
writeLines(c(
    "#include <omp.h>",
    "#ifndef _OPENMP",
    "#error OpenMP is not enabled",
    "#endif",
    "void omp_check(int *v, int *limit, int *used) {",
    "  *v = _OPENMP;",
    "  *limit = omp_get_max_threads();",
    "  #pragma omp parallel",
    "  {",
    "    #pragma omp single",
    "    *used = omp_get_num_threads();",
    "  }",
    "}"
), src)
status <- system2(
    file.path(R.home("bin"), "R"),
    c("CMD", "SHLIB", shQuote(src))
)
stopifnot(status == 0L)
lib <- sub("\\.c$", .Platform$dynlib.ext, src)
dll <- dyn.load(lib)
result <- .C(
    "omp_check",
    version = integer(1),
    max_threads = integer(1),
    threads_used = integer(1),
    PACKAGE = dll[["name"]]
)
print(result)
system2("otool", c("-L", shQuote(lib)))
dyn.unload(lib)
```

`version` is the compiler's `_OPENMP` specification date, not the runtime's
version. For example, `202011` denotes OpenMP 5.1. `max_threads` is a limit;
`threads_used` reports the test region's actual team size and can be one due
to runtime settings or available resources. Inspect `otool -L` for the intended
R framework `libomp.dylib`; it shows link dependencies, not every runtime
already loaded in the process. A successful test does not prove that every
package or OpenMP feature is compatible.

If compilation says OpenMP is disabled or `omp.h` is missing, check both
conditions in `Makevars.site`, the active R framework, and the managed header
path. If the library fails to load, inspect the linked runtime and R/Xcode
compatibility before changing flags or installing another runtime.
