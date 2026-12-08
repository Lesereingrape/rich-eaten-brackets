"""Fixture: bracket-heavy text that no Rich sink ever sees. Must stay silent."""

import rich


def plain():
    print('pip install "pkg[extra]" and type [y] to continue')     # builtin print
    rich.get_console().__class__                                    # never printed


def rebound():
    from rich import print as pretty
    pretty = str                                                    # the name is no longer Rich's
    pretty("[ui] after rebinding")


def only_logging():
    import logging
    logging.getLogger("x").info("[ui] in a log record")


class Printer:
    def print(self, text):
        return text


def not_a_console():
    Printer().print("[crewai] is not markup here")
