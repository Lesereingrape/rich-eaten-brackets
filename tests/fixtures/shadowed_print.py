"""Fixture: the four Rich spellings, and the prints that must stay out of the report."""

import logging
import sys

from rich import print
from rich.console import Console as RichConsole
import rich

log = logging.getLogger(__name__)


def hints():
    # deleted: [ui] and [crewai] are markup-shaped and nothing closes them
    print('pip install "praisonai[ui]"')
    print("run `praisonai init [name]` first")
    # kept: the tag name starts with a character Rich's grammar excludes
    print("see section [4] and the flag [-x]")
    print("error: [Errno 2] no such file")
    # escaped already: prints literally, so it is not a finding
    print('pip install "praisonai\\[ui]"')
    # intentional styling: the run is closed by its own closer, so the tag *should* vanish
    console = RichConsole()
    console.print("[bold]Saved[/bold] to /tmp/[app]/db")


def module_attribute():
    rich.print("install praisonai[langfuse] for tracing")


def console_methods():
    err = Console2()
    err.print("this sink is not a Rich console: [ui]")


class Console2:
    def print(self, *a, **kw):
        log.info("decoy")


def stderr_and_wrap(target):
    print("warning: metrics disabled for [metrics-json]", file=sys.stderr)
    print("context: " + target + " failed with [Errno 13] permission denied for a very long "
          "message that a redirected console has no reason to fold but a piped one does",
          file=sys.stderr)


def folded_when_redirected():
    # A pure literal long enough that rich.print (no soft_wrap) re-folds it at 80 columns,
    # which is what breaks a `assert needle in capsys.readouterr().err`-style test.
    print("usage: praisonai run --config workflow.yaml starts a workflow from a file and "
          "prints every step as it finishes, so a redirected copy needs one line per step")


def orphan_closer():
    print("see the closing tag [/ui] with nothing to close")   # raises before printing
