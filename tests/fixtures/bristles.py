"""A file that bristles with known Rich-markup defects.

This is the scanner's answer key. Every statement carries its own verdict in a trailing comment so
the test checks the scanner against the file instead of against a table someone has to keep in
sync -- add a defect here and the suite demands it be found:

    #! lost[name]     the scanner reports a lost token ``[name]`` on this line
    #! crash          the scanner reports one crash on this line
    #! wrapped        the scanner reports an 80-column re-fold on this line
    #! none           the scanner reports nothing on this line

Rich is not installed to read this file: it is scanned as source text.
"""

import sys

from rich import print
from rich.console import Console

log = Console()

# ------------------------------------------------------------------ the defect itself
print("install the [crewai] package first")                     #! lost[crewai]
print("continue? [y]/[n]")                                      #! lost[y],lost[n]
print("usage: tool [args...] then [name]")                      #! lost[args...],lost[name]
print("metrics at [metrics-json] are gone")                      #! lost[metrics-json]
print("run pip install pkg[extra] here")                        #! lost[extra]
print(f"step {i} of [total] done")                              #! lost[total]
print("[bold]saved without a closer")                           #! lost[bold]
print("[ui]", file=sys.stderr)                                  #! lost[ui]

# ------------------------------------------------------- the same defect through a Console
log.print("wrote the file [name] now")                          #! lost[name]
Console().print("short|all: [short|all]")                       #! lost[short|all]

# ------------------------------------------------------------------- what must stay silent
print("[X] [4] [*] [--flag] [Errno 2] ['a', 'b']")              #! none
print("[Y]/[N]? [1m]")                                          #! none
print("[green]ok[/green] and [dim]x[/]")                        #! none
print("\\[ui] prints literally")                                #! none
print(message)                                                  #! none
print(f"[{colour}]chosen[/{colour}] back")                      #! none
log.print(f"picked {value} from [{choice}]")                    #! none
sys.stderr.write("not a sink: [crewai]")                        #! none


def emit(line):
    print(line)                                                 #! none


# ------------------------------------------------------------------------ the two hard fails
print("done [/ui]")                                             #! crash
log.print("[/bold] nothing reached the screen")                 #! crash

# ------------------------------------------------------------------- the folding difference
print("this message is longer than eighty characters so a redirected copy of it is re-folded")  #! wrapped
