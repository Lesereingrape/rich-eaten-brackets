"""Which ``print`` is actually being called, and what it was asked to print.

A missing bracket only matters if the sink runs Rich's markup parser, so this resolves the
binding instead of grepping for ``print(``. Six spellings are followed:

``from rich import print`` / ``as alias``      the name is Rich's print
``import rich`` + ``rich.print(...)``          attribute call on the module
``import rich.console`` + ``rich.console.print(...)``   the same function, one level deeper
``x = Console(...)`` + ``x.print(...)``        any name bound to a Console instance
``Console(...).print(...)``                    a freshly built Console
``from rich import Console as C`` + ``C().print(...)``  an alias of the class itself

Deliberately not followed across function or module boundaries (see the README).
"""

import ast

RICH_CONSOLE_CONSTRUCTORS = {"Console", "TerminalConsole"}

# Used in place of an f-string hole inside markup text; see message_of().
HOLE_FILLER = "holez"


def _import_sinks(node, sinks, consoles, modules, factories):
    """Record names this scope binds to Rich sinks. Returns True if `print` itself.

    ``factories`` holds names bound to the Console *class* (``from rich import Console as C``),
    ``consoles`` holds names bound to a Console *instance* (``c = C()``). Both are needed
    because a CLI can print through either one.
    """
    if isinstance(node, ast.ImportFrom) and (node.module == "rich" or node.module == "rich.console"):
        for alias in node.names:
            if alias.name == "print":
                sinks.add(alias.asname or "print")
            elif alias.name in RICH_CONSOLE_CONSTRUCTORS or alias.name == "get_console":
                factories.add(alias.asname or alias.name)
        if node.module == "rich" and any(a.name == "print" and a.asname is None for a in node.names):
            return True
    elif isinstance(node, ast.Import):
        for alias in node.names:
            if alias.name in ("rich", "rich.console"):
                modules.add(alias.asname or "rich")
    return False


def _is_console_value(value, factories=()):
    """`Console(...)`, `get_console(...)`, `rich.console.Console(...)` and aliases."""
    if isinstance(value, ast.Call):
        func = value.func
        if isinstance(func, ast.Name):
            return func.id in RICH_CONSOLE_CONSTRUCTORS | {"get_console"} | set(factories)
        if isinstance(func, ast.Attribute):
            return func.attr in RICH_CONSOLE_CONSTRUCTORS | {"get_console"}
    return False


class Scope:
    def __init__(self, sinks, consoles, modules, rich_print, factories=None):
        self.sinks = sinks
        self.consoles = consoles
        self.modules = modules
        self.rich_print = rich_print
        self.factories = factories or set()


def module_scope(tree):
    sinks, consoles, modules, factories = set(), set(), set(), set()
    rich_print = False
    for node in tree.body:
        rich_print = _import_sinks(node, sinks, consoles, modules, factories) or rich_print
        if isinstance(node, ast.Assign):
            if _is_console_value(node.value, factories):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        consoles.add(target.id)
            # `print = something else` at module level is an explicit un-shadowing.
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in sinks | ({"print"} if rich_print else set()):
                    sinks.discard(target.id)
                    if target.id == "print":
                        rich_print = False
    return Scope(sinks, consoles, modules, rich_print, factories)


def message_of(call):
    """(kind, text, hole_mask) for the first positional argument.

    ``kind`` is ``literal`` for a plain string, ``joined`` for an f-string whose holes are
    masked out, and ``dynamic`` when there is nothing static to judge. ``hole_mask`` marks
    characters that came from an interpolation, so a token touching one is not reported.
    """
    if not call.args:
        return "none", "", []
    arg = call.args[0]
    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
        return "literal", arg.value, [False] * len(arg.value)
    if isinstance(arg, ast.JoinedStr):
        text, mask = "", ""
        for part in arg.values:
            if isinstance(part, ast.Constant) and isinstance(part.value, str):
                text += part.value
                mask += "0" * len(part.value)
            else:
                # A hole stands for unknown text, masked with a *name-shaped* filler so an
                # interpolated style name still pairs with its own closer:
                # f"[{c}]...[/{c}]" -> "[holez]...[/holez]", which Rich consumes as one styled run
                # just as it would with the real colour. A filler that cannot be a name ("?")
                # turns the closer into "[/?]" and invents a MarkupError the shipped code
                # cannot raise -- a crash verdict is the one state that applies to the whole
                # message, so it has to be judged on a balanced string. Tokens whose own span
                # touches a hole are dropped by scan.py either way.
                text += HOLE_FILLER
                mask += "1" * len(HOLE_FILLER)
        return "joined", text, [c == "1" for c in mask]
    return "dynamic", "", []


def walk_own(node):
    """Every node under ``node`` that is not inside a nested function definition."""
    stack = [node]
    while stack:
        cur = stack.pop()
        yield cur
        for child in ast.iter_child_nodes(cur):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and child is not node:
                continue
            stack.append(child)


def sinks(tree):
    """Yield ``(lineno, call, sink_name, scope)`` for every Rich-markup print call."""
    base = module_scope(tree)
    seen = set()

    def in_scope(node):
        scope = Scope(set(base.sinks), set(base.consoles), set(base.modules), base.rich_print,
                      set(base.factories))
        # Collected in two passes because walk_own has no source order: an un-shadowing can
        # only be judged once every import in the function is known.
        own = list(walk_own(node))
        for sub in own:
            _import_sinks(sub, scope.sinks, scope.consoles, scope.modules, scope.factories)
            if isinstance(sub, ast.Assign) and _is_console_value(sub.value, scope.factories):
                for target in sub.targets:
                    if isinstance(target, ast.Name):
                        scope.consoles.add(target.id)
            # a `from rich import print` anywhere in the function shadows it for the whole
            # function -- position within the body is not tracked, which is the conservative
            # direction: it can report a call above the import, never miss one below it.
            if isinstance(sub, ast.ImportFrom) and sub.module == "rich" and any(
                    a.name == "print" and a.asname is None for a in sub.names):
                scope.rich_print = True
        # ... and a name that gets assigned stops being a sink for the whole function. Same
        # trade in the other direction: `pretty = str` after `from rich import print as
        # pretty` would otherwise report a builtin print.
        for sub in own:
            if isinstance(sub, ast.Assign):
                for target in sub.targets:
                    if isinstance(target, ast.Name) and (
                            target.id in scope.sinks or target.id == "print" and scope.rich_print):
                        scope.sinks.discard(target.id)
                        if target.id == "print":
                            scope.rich_print = False
        return scope

    def emit(scope, body):
        for stmt in body:
            for call in walk_own(stmt):
                if not isinstance(call, ast.Call):
                    continue
                name = sink_name(call, scope)
                if not name:
                    continue
                key = (call.lineno, call.col_offset)
                if key in seen:
                    continue
                seen.add(key)
                yield call.lineno, call, name, scope

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield from emit(in_scope(node), node.body)
    yield from emit(base, [s for s in tree.body
                           if not isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef))])


def sink_name(call, scope):
    """The sink this call goes through, or None when it is the builtin."""
    func = call.func
    if isinstance(func, ast.Name):
        if func.id == "print" and scope.rich_print:
            return "print"
        if func.id in scope.sinks:
            return func.id
    elif isinstance(func, ast.Attribute):
        if func.attr != "print":
            return None
        value = func.value
        if isinstance(value, ast.Name) and value.id in scope.modules:
            return f"{value.id}.print"
        if isinstance(value, ast.Name) and value.id in scope.consoles:
            return f"{value.id}.print"
        if isinstance(value, ast.Attribute) and value.attr == "console"                 and isinstance(value.value, ast.Name) and value.value.id in scope.modules:
            return f"{value.value.id}.console.print"      # rich.console.print is Rich's print
        if _is_console_value(value, scope.factories):
            return "Console().print"
    return None


def keyword(call, name):
    for kw in call.keywords or []:
        if kw.arg == name:
            return kw.value
    return None


def is_stderr(call):
    """`file=sys.stderr` / `file=err` -- the site that breaks a pipe, not a terminal."""
    value = keyword(call, "file")
    if isinstance(value, ast.Attribute) and value.attr in {"stderr"}:
        return True
    if isinstance(value, ast.Name) and "err" in value.id.lower():
        return True
    return False
