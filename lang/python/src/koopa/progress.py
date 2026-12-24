"""Build progress tracking with historical timing."""

import contextlib
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
from typing import IO, Self

_HISTORY_FILENAME = "build-times.json"

_active_progress: BuildProgress | None = None
_PROGRESS_STATUS_ENV = "KOOPA_PROGRESS_STATUS_FILE"
_last_failure_tail: str | None = None
_last_push_message: str | None = None

_SPINNER_FRAMES = ("|", "/", "-", "\\")
_LOG_TAIL_LINES = 100
_LOG_LINE_MAX_CHARS = 500

_ANSI_RE = re.compile(r"\033\[[0-9;]*[A-Za-z]")


def _visible_len(s: str) -> int:
    """Return the printable length of *s*, ignoring ANSI escapes and carriage returns.

    Parameters
    ----------
    s : str
        String to measure, possibly containing ANSI escape codes.

    Returns
    -------
    int
        Number of printable columns *s* occupies once ANSI escapes and
        carriage returns are stripped.
    """
    return len(_ANSI_RE.sub("", s).replace("\r", ""))


def _cap_line_width(line: str, width: int) -> str:
    """Truncate *line* to *width* printable columns, marking a cut with an ellipsis.

    A ``pip`` "from versions:" error line can run to thousands of characters
    on one line; printing it in full makes the surrounding failure unreadable.

    Parameters
    ----------
    line : str
        Log line to truncate, possibly ending in a newline.
    width : int
        Maximum number of printable columns to keep.

    Returns
    -------
    str
        *line* truncated to *width* printable columns, with an ellipsis
        appended if any characters were cut, preserving a trailing newline
        if *line* had one.
    """
    stripped = line.rstrip("\n")
    truncated = BuildProgress._truncate_to_width(stripped, width)
    if _visible_len(truncated) < _visible_len(stripped):
        truncated += "…"
    return truncated + "\n" if line.endswith("\n") else truncated


def _format_log_tail_text(lines: list[str]) -> str:
    """Return error lines and the last N lines of a build log as a string.

    Error lines already covered by the printed tail are not repeated in a
    second block below it.

    Parameters
    ----------
    lines : list[str]
        Full contents of a build log file, one entry per line.

    Returns
    -------
    str
        Formatted failure report containing the last ``_LOG_TAIL_LINES``
        lines of the log, followed by any error lines not already covered
        by that tail.
    """
    if not lines:
        return "  Build failed.\n"
    sep = "─" * 40
    error_lines = [line for line in lines if "error" in line.lower()]
    tail = lines[-_LOG_TAIL_LINES:]
    parts = [f"  Build failed.\n  Last {_LOG_TAIL_LINES} lines:\n  {sep}\n"]
    for line in tail:
        capped = _cap_line_width(line, _LOG_LINE_MAX_CHARS)
        parts.append(f"  {capped}" if capped.endswith("\n") else f"  {capped}\n")
    parts.append(f"  {sep}\n")
    uncovered_error_lines = [line for line in error_lines if line not in tail]
    if uncovered_error_lines:
        parts.append(f"  Error lines ({len(uncovered_error_lines)}):\n")
        parts.append(f"  {sep}\n")
        for line in uncovered_error_lines:
            capped = _cap_line_width(line, _LOG_LINE_MAX_CHARS)
            parts.append(f"  {capped}" if capped.endswith("\n") else f"  {capped}\n")
        parts.append(f"  {sep}\n")
    log_text = "\n".join(lines).lower()
    if "http error 401" in log_text or "client error (401" in log_text:
        parts.append(
            "  The package index rejected the download without authorization. "
            "If this index requires credentials, configure them in ~/.netrc; "
            "a version listed by an index may not yet be downloadable.\n"
        )
    return "".join(parts)


def _terminal_width(tty: int) -> int | None:
    """Return the terminal column width for *tty*, or None if undeterminable.

    Parameters
    ----------
    tty : int
        File descriptor of the terminal to query.

    Returns
    -------
    int | None
        Terminal width in columns, or None if it could not be determined.
    """
    try:
        return os.get_terminal_size(tty).columns
    except OSError:
        pass
    try:
        return shutil.get_terminal_size().columns
    except OSError:
        return None


def _use_color() -> bool:
    from koopa.alert import _supports_color

    return _supports_color()


def _styled_time(elapsed: str, *, seconds: float | None = None) -> str:
    if _use_color():
        if seconds is not None and seconds >= 1200:
            return f"\033[31m[{elapsed}]\033[0m"
        if seconds is not None and seconds >= 60:
            return f"\033[33m[{elapsed}]\033[0m"
        return f"\033[32m[{elapsed}]\033[0m"
    return f"[{elapsed}]"


def get_active_progress() -> BuildProgress | None:
    """Return the currently active build progress context, if any.

    Returns
    -------
    BuildProgress | None
        The currently active build progress context, or None if no build is
        in progress.
    """
    return _active_progress


def set_status(text: str) -> None:
    """Set the transient status suffix on the active build spinner, if any.

    No-ops when no ``BuildProgress`` context is active, so callers need no
    conditional boilerplate.

    Parameters
    ----------
    text : str
        Status suffix to display after the spinner's elapsed time.
    """
    progress = get_active_progress()
    if progress is not None:
        progress.set_status(text)


def note(text: str) -> None:
    """Print a persistent line above the active build spinner.

    Falls back to stderr when no build progress context is active.

    Parameters
    ----------
    text : str
        Line of text to print.
    """
    progress = get_active_progress()
    if progress is not None:
        progress.note(text)
    else:
        print(text, file=sys.stderr)


def get_last_failure_tail() -> str | None:
    """Return the failure log tail stashed by the most recent noninteractive build, if any.

    Returns
    -------
    str | None
        Formatted failure log tail, or None if no noninteractive build has
        failed.
    """
    return _last_failure_tail


def get_last_push_message() -> str | None:
    """Return the S3 push confirmation stashed by the most recent noninteractive install, if any.

    Returns
    -------
    str | None
        The stashed S3 push confirmation message, or None if none is
        stashed.
    """
    return _last_push_message


def set_last_push_message(message: str | None) -> None:
    """Stash *message* for the parent process to print after the spinner clears.

    A noninteractive install worker cannot safely print its own push
    confirmation: the parent process owns the live terminal spinner, and a
    direct write from the worker races with it, corrupting the display. The
    worker calls this instead, then returns the message so the parent can
    print it after redrawing.

    Parameters
    ----------
    message : str | None
        S3 push confirmation text to stash, or None to clear it.
    """
    global _last_push_message  # noqa: PLW0603
    _last_push_message = message


def format_completion_line(name: str, version: str, *, failed: bool, elapsed_secs: float) -> str:
    """Return a terse completion line: '   name [version] OK|x [elapsed]'.

    Mirrors the line BuildProgress._stop_capture writes on the tty, so both
    single-app interactive builds and the parallel-scheduler parent produce
    identical output.

    Parameters
    ----------
    name : str
        Application name.
    version : str
        Application version. A 40-character hex string is shown truncated
        to 7 characters.
    failed : bool
        True if the build failed, shown as an ``x`` marker instead of ``OK``.
    elapsed_secs : float
        Build duration in seconds.

    Returns
    -------
    str
        Formatted completion line, including a leading carriage return and
        line-clear escape and a trailing newline.
    """
    version_display = version
    if len(version_display) == 40 and all(c in "0123456789abcdef" for c in version_display):
        version_display = version_display[:7]
    if _use_color():
        label = f"\033[1m{name}\033[0m"
        if version_display:
            label += f" \033[34m{version_display}\033[0m"
    else:
        label = name
        if version_display:
            label += f" {version_display}"
    marker = "x" if failed else "OK"
    elapsed = _fmt_duration(elapsed_secs)
    time_str = _styled_time(elapsed, seconds=elapsed_secs)
    return f"\r\033[K   {label} {marker} {time_str}\n"


def _history_path() -> str:
    """Return path to the build-times JSON file under user cache.

    Returns
    -------
    str
        Absolute path to the build-times history JSON file.
    """
    from koopa.xdg import xdg_cache_home

    return os.path.join(xdg_cache_home(), "koopa", _HISTORY_FILENAME)


def build_log_path(name: str) -> str:
    """Return the deterministic build-log path for *name*.

    Each app writes to a fixed location so a stuck build can always be found
    and tailed without knowing a temp-file name:
      ``${XDG_CACHE_HOME}/koopa/logs/<name>.log``
    The file is overwritten on each install run and is kept even on failure so
    a failed or hung build's output is inspectable afterward.

    Parameters
    ----------
    name : str
        Application name.

    Returns
    -------
    str
        Absolute path to the build log file for *name*.
    """
    from koopa.xdg import xdg_cache_home

    return os.path.join(xdg_cache_home(), "koopa", "logs", f"{name}.log")


def _load_history() -> dict[str, float]:
    """Load build timing history from disk.

    Returns
    -------
    dict[str, float]
        Mapping of application name to the last recorded build duration in
        seconds. Empty if no history file exists or it cannot be read.
    """
    path = _history_path()
    if not os.path.isfile(path):
        return {}
    try:
        with open(path) as f:
            return json.load(f)
    except json.JSONDecodeError, OSError:
        return {}


def _save_history(history: dict[str, float]) -> None:
    """Save build timing history to disk.

    Parameters
    ----------
    history : dict[str, float]
        Mapping of application name to build duration in seconds.
    """
    path = _history_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        with open(path, "w") as f:
            json.dump(history, f, indent=2, sort_keys=True)
    except OSError:
        pass


def _fmt_duration(seconds: float) -> str:
    """Format seconds as a human-readable duration string.

    Parameters
    ----------
    seconds : float
        Duration in seconds.

    Returns
    -------
    str
        Duration formatted as seconds, minutes and seconds, or hours and
        minutes, depending on magnitude.
    """
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}s"
    minutes, secs = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes}m{secs:02d}s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h{minutes:02d}m"


class BuildProgress:
    """Track build elapsed time and optional step progress.

    When ``verbose`` is False (the default), stdout and stderr are redirected
    to a temporary log file and a spinner is shown on the terminal. On failure,
    any lines containing "error" (case-insensitive) are surfaced first, followed
    by the last 100 lines of the log.  When ``verbose`` is True, output streams
    through to the terminal as before.

    Parameters
    ----------
    name : str
        Application name.
    version : str, optional
        Application version.
    noninteractive : bool, optional
        True to suppress the spinner and tty output, capturing to the log
        file only.
    quiet : bool, optional
        True to skip output capture and the spinner entirely.
    verbose : bool, optional
        True to stream output straight through to the terminal instead of
        capturing it to a log file.
    """

    def __init__(
        self,
        name: str,
        *,
        version: str = "",
        noninteractive: bool = False,
        quiet: bool = False,
        verbose: bool = False,
    ) -> None:
        self._name = name
        self._version = version
        self._noninteractive = noninteractive
        self._quiet = quiet
        self._verbose = verbose
        self._start: float = 0.0
        self._elapsed: float = 0.0
        self._total_steps: int = 0
        self._current_step: int = 0
        self._log_file: tempfile._TemporaryFileWrapper | IO[str] | None = None
        self._saved_log_path: str | None = None
        self._status_file_path: str | None = None
        self._previous_status_file: str | None = None
        self._had_previous_status_file = False
        self._saved_stdout_fd: int = -1
        self._saved_stderr_fd: int = -1
        self._spinner_stop = threading.Event()
        self._spinner_thread: threading.Thread | None = None
        self._tty_fd: int = -1
        self._steps_finished: bool = False
        self._status: str = ""
        self._tty_lock = threading.Lock()

    @property
    def saved_log_path(self) -> str | None:
        """Path to the preserved build log after a successful build.

        Returns
        -------
        str | None
            Absolute path to the preserved log file, or None if no build has
            completed yet.
        """
        return self._saved_log_path

    @property
    def capturing(self) -> bool:
        """True when output is being captured to a log file.

        Returns
        -------
        bool
            True if output is currently being captured to a log file.
        """
        return self._log_file is not None

    @property
    def log_path(self) -> str | None:
        """Return path to the build log file, if capturing.

        Returns
        -------
        str | None
            Absolute path to the active build log file, or None if output is
            not being captured.
        """
        if self._log_file is not None:
            return self._log_file.name
        return None

    def __enter__(self) -> Self:
        """Enter the build progress context.

        Returns
        -------
        Self
            This build progress instance.
        """
        global _active_progress  # noqa: PLW0603
        _active_progress = self
        self._start = time.monotonic()
        if not self._verbose and not self._quiet:
            self._start_capture()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:  # noqa: ANN001
        """Exit the build progress context.

        Parameters
        ----------
        exc_type : type[BaseException] | None
            Exception class raised in the context, if any.
        exc_val : BaseException | None
            Exception instance raised in the context, if any.
        exc_tb : TracebackType | None
            Traceback of the exception raised in the context, if any.
        """
        global _active_progress  # noqa: PLW0603
        _active_progress = None
        self._elapsed = time.monotonic() - self._start
        if self.capturing:
            self._stop_capture(failed=exc_type is not None)
        if exc_type is None:
            self._record_duration()

    @property
    def elapsed(self) -> float:
        """Return elapsed seconds since the build started.

        Returns
        -------
        float
            Elapsed seconds since the build started, or 0.0 if it has not
            started yet.
        """
        if self._start == 0.0:
            return 0.0
        return time.monotonic() - self._start

    @property
    def elapsed_formatted(self) -> str:
        """Return elapsed time as a human-readable string.

        Returns
        -------
        str
            Elapsed build time formatted as a human-readable duration
            string.
        """
        return _fmt_duration(self._elapsed if self._elapsed else self.elapsed)

    def _styled_label(self) -> str:
        version = self._version
        if len(version) == 40 and all(c in "0123456789abcdef" for c in version):
            version = version[:7]
        if _use_color():
            label = f"\033[1m{self._name}\033[0m"
            if version:
                label += f" \033[34m{version}\033[0m"
        else:
            label = self._name
            if version:
                label += f" {version}"
        return label

    def switch_to_step_mode(self, total: int) -> bool:
        """Switch from elapsed-time mode to step-counting mode.

        When capturing, this pauses the spinner so update_steps can
        take over the tty line.

        Parameters
        ----------
        total : int
            Total number of steps expected.

        Returns
        -------
        bool
            True if step mode was activated, False if *total* was not
            positive.
        """
        if total <= 0:
            return False
        self._total_steps = total
        self._current_step = 0
        if self.capturing:
            self._spinner_stop.set()
        return True

    def update_steps(self, current: int, total: int) -> None:
        """Update step progress with a live counter.

        In verbose mode writes to stderr. In capture mode writes to the
        saved tty fd so the progress line replaces the spinner.

        Parameters
        ----------
        current : int
            Number of steps completed so far.
        total : int
            Total number of steps expected.
        """
        self._current_step = current
        self._total_steps = total
        if self._quiet or self._noninteractive:
            return
        if self._steps_finished:
            return
        elapsed_secs = self.elapsed
        elapsed = _fmt_duration(elapsed_secs)
        if current > 0 and total > 0 and current < total:
            remaining_secs = (elapsed_secs / current) * (total - current)
            eta = f" ~{_fmt_duration(remaining_secs)} remaining"
        else:
            eta = ""
        label = self._styled_label()
        time_str = _styled_time(elapsed, seconds=elapsed_secs)
        line = f"\r\033[K   {label} [{current}/{total}] {time_str}{eta}"
        if self.capturing and self._tty_fd >= 0:
            try:
                os.write(self._tty_fd, line.encode())
                if current >= total:
                    os.write(self._tty_fd, b"\n")
                    self._steps_finished = True
            except OSError:
                pass
        elif self._verbose:
            sys.stderr.write(line)
            sys.stderr.flush()
            if current >= total:
                sys.stderr.write("\n")
                self._steps_finished = True

    def set_status(self, text: str) -> None:
        """Set the transient status suffix shown after the spinner's elapsed time.

        Picked up by the spinner thread on its next 0.2s tick; this method
        performs no write of its own, so callers cannot race ahead of the
        spinner.

        Parameters
        ----------
        text : str
            Status suffix to display after the spinner's elapsed time.
        """
        self._status = text

    def _current_status(self) -> str:
        """Return the latest status published by the active installer process.

        Returns
        -------
        str
            Current transient status suffix.
        """
        if self._status_file_path is None:
            return self._status
        try:
            with open(self._status_file_path) as f:
                status = f.read().strip()
        except OSError:
            return self._status
        return status or self._status

    def note(self, text: str) -> None:
        """Print a persistent line above the spinner without disturbing it.

        When capturing to a tty, clears the current spinner line, writes
        *text*, and lets the spinner redraw beneath it on its next tick. When
        not capturing (verbose/quiet) or noninteractive, falls through to
        stderr, which already targets the right destination (the terminal or
        the redirected log file).

        Parameters
        ----------
        text : str
            Line of text to print.
        """
        if self.capturing and self._tty_fd >= 0:
            line = f"\r\033[K   {text}\n"
            with self._tty_lock, contextlib.suppress(OSError):
                os.write(self._tty_fd, line.encode())
        else:
            print(text, file=sys.stderr)

    # -- Output capture and spinner -------------------------------------------

    def _start_capture(self) -> None:
        """Redirect stdout/stderr to a named build-log file and start spinner.

        Each app logs to a fixed, predictable path under the XDG cache dir:
          ``${XDG_CACHE_HOME}/koopa/logs/<name>.log``
        This file is overwritten on each run and kept even on failure so a
        stuck or failed build's output can be inspected after the fact.

        In noninteractive mode, output is still captured to the log but no
        tty fd is duped and no spinner thread is started.
        """
        log_path = build_log_path(self._name)
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        self._log_file = open(log_path, "w")  # noqa: SIM115
        with tempfile.NamedTemporaryFile(
            mode="w",
            prefix=f"{self._name}-status-",
            dir=os.path.dirname(log_path),
            delete=False,
        ) as status_file:
            self._status_file_path = status_file.name
        self._had_previous_status_file = _PROGRESS_STATUS_ENV in os.environ
        self._previous_status_file = os.environ.get(_PROGRESS_STATUS_ENV)
        os.environ[_PROGRESS_STATUS_ENV] = self._status_file_path
        self._saved_stdout_fd = os.dup(1)
        self._saved_stderr_fd = os.dup(2)
        os.dup2(self._log_file.fileno(), 1)
        os.dup2(self._log_file.fileno(), 2)
        if self._noninteractive:
            return
        self._tty_fd = os.dup(self._saved_stderr_fd)
        self._spinner_stop.clear()
        self._spinner_thread = threading.Thread(
            target=self._spin,
            daemon=True,
        )
        self._spinner_thread.start()

    def _stop_capture(self, *, failed: bool) -> None:
        """Restore fds, stop spinner, optionally dump log tail.

        Parameters
        ----------
        failed : bool
            True if the build failed, controlling whether a completion line
            and log tail are written.
        """
        global _last_failure_tail  # noqa: PLW0603
        self._spinner_stop.set()
        if self._spinner_thread is not None:
            self._spinner_thread.join(timeout=2)
        os.dup2(self._saved_stdout_fd, 1)
        os.dup2(self._saved_stderr_fd, 2)
        os.close(self._saved_stdout_fd)
        os.close(self._saved_stderr_fd)
        self._saved_stdout_fd = -1
        self._saved_stderr_fd = -1
        tty = self._tty_fd
        if not self._noninteractive:
            if failed or not self._steps_finished:
                elapsed_secs = self.elapsed
                line = format_completion_line(
                    self._name, self._version, failed=failed, elapsed_secs=elapsed_secs
                )
                os.write(tty, line.encode())
            if failed and self._log_file is not None:
                self._log_file.flush()
                self._dump_log_tail(tty)
        elif failed and self._log_file is not None:
            self._log_file.flush()
            _last_failure_tail = self._format_log_tail()
        if tty >= 0:
            os.close(tty)
            self._tty_fd = -1
        if self._log_file is not None:
            log_path = self._log_file.name
            self._log_file.close()
            # Keep the log file whether the build succeeded or failed so a
            # failed or stuck build's output is always inspectable.  It will
            # be overwritten on the next install run for this app.
            self._saved_log_path = log_path
            self._log_file = None
        if self._status_file_path is not None:
            if self._had_previous_status_file:
                os.environ[_PROGRESS_STATUS_ENV] = self._previous_status_file or ""
            else:
                os.environ.pop(_PROGRESS_STATUS_ENV, None)
            with contextlib.suppress(FileNotFoundError):
                os.unlink(self._status_file_path)
            self._status_file_path = None

    def _spin(self) -> None:
        """Spinner loop running on a background thread."""
        idx = 0
        tty = self._tty_fd
        if tty < 0:
            return
        while not self._spinner_stop.wait(0.2):
            frame = _SPINNER_FRAMES[idx % len(_SPINNER_FRAMES)]
            elapsed_secs = self.elapsed
            elapsed = _fmt_duration(elapsed_secs)
            label = self._styled_label()
            time_str = _styled_time(elapsed, seconds=elapsed_secs)
            line = f"\r\033[K   {label} {frame} {time_str}"
            status = self._current_status()
            if status:
                line += f" {status}"
            width = _terminal_width(tty)
            if width is not None and _visible_len(line) > width:
                line = self._truncate_to_width(line, width)
            with self._tty_lock:
                try:
                    os.write(tty, line.encode())
                except OSError:
                    break
            idx += 1

    @staticmethod
    def _truncate_to_width(line: str, width: int) -> str:
        """Truncate *line* to *width* printable columns, preserving ANSI escapes.

        Walks the string, copying escape sequences through untouched while
        counting only printable characters against *width*.

        Parameters
        ----------
        line : str
            Line to truncate, possibly containing ANSI escape sequences.
        width : int
            Maximum number of printable columns to keep.

        Returns
        -------
        str
            *line* truncated to *width* printable columns, with ANSI escape
            sequences preserved in full.
        """
        out: list[str] = []
        visible = 0
        i = 0
        while i < len(line) and visible < width:
            m = _ANSI_RE.match(line, i)
            if m:
                out.append(m.group())
                i = m.end()
                continue
            if line[i] == "\r":
                out.append(line[i])
                i += 1
                continue
            out.append(line[i])
            visible += 1
            i += 1
        return "".join(out)

    def _format_log_tail(self) -> str:
        """Return error lines and the last N lines of the build log as a string.

        Returns
        -------
        str
            Formatted failure report, or a generic failure message if the
            log file is unavailable or unreadable.
        """
        if self._log_file is None:
            return "  Build failed.\n"
        try:
            with open(self._log_file.name) as f:
                lines = f.readlines()
        except OSError:
            return "  Build failed.\n"
        return _format_log_tail_text(lines)

    def _dump_log_tail(self, tty: int) -> None:
        """Print error lines and the last N lines of the build log to the tty.

        Parameters
        ----------
        tty : int
            File descriptor of the terminal to write to.
        """
        os.write(tty, self._format_log_tail().encode())

    def _record_duration(self) -> None:
        history = _load_history()
        history[self._name] = round(self._elapsed, 1)
        _save_history(history)
