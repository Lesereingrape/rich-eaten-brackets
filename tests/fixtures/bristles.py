"""A file that bristles with known Rich-markup defects.

This is the scanner's answer key. Every statement carries its own verdict in a trailing comment so
the test checks the scanner against the file instead of against a table someone has to keep in
sync -- add a defect here and the suite demands it be found:

    #! lost[name]     the scanner reports a lost token ``[name]`` on this line
    #! crash          the scanner reports one crash on this line
    #! wrapped        the scanner reports an 80-column re-fold on this line
    #! none           the scanner reports nothing on this line

A tag the author meant as markup is silent too, and there are three ways the file says so: the
literal closes the run (its own closer, or the `[/]` shorthand), the same file pairs that name
elsewhere, or the tag opens the message with its text glued to it under a name Rich parses as a
style. Nothing there is reported because nothing there loses a word. A tag set off from its text
by a space is not that third shape -- that is the key the reader is being told to press.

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
print("[bold]styled and left unclosed")                         #! none  (opens the message: markup)
print("[ui]", file=sys.stderr)                                  #! lost[ui]

# ------------------------------------------------------- the same defect through a Console
log.print("wrote the file [name] now")                          #! lost[name]
Console().print("short|all: [short|all]")                       #! lost[short|all]

# ------------------------------------------------------------------- what must stay silent
print("[X] [4] [*] [--flag] [Errno 2] ['a', 'b']")              #! none
print("[Y]/[N]? [1m]")                                          #! none
print("[green]ok[/green] and [dim]x[/]")                        #! none
print("[brand]closed run[/brand] reads normally")               #! none
print("[brand]unclosed run, same name")                         #! none  (the pair above is the evidence)
print("visit the [brenda] page now")                            #! lost[brenda]
print("[b]The app returned nothing")                            #! none  (glued: a style run)
print("  [c] Continue anyway")                                  #! lost[c]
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


# --------------------------------------------------- a tag that opens the block on the next line
print("[blue]\nthe rule under it is blue, nothing is lost")    #! none  (block: markup, not a key)

# --------------------------- litestar 05cb007069b6: a style spec is a colour, never a key
# Both shapes below were reported by 0.2.1 and both print what their author meant to print.
print("  [bold red] Invalid argument passed --app 'x:app'")     #! none  (a full style spec heads the line)
print("Using svc app from [bright_blue]svc:app")                #! none  (glued mid-message: a colour on a value)
# The same short name mid-sentence with spaces around it *is* the word the reader came for.
print("see [bold] for bold text")                               #! lost[bold]
