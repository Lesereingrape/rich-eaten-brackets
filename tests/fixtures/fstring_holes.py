"""Fixture: f-string interpolation, where a hole can be mistaken for a tag."""

from rich import print


def paired_style_names(risk_color, target):
    # The opener and the closer are both interpolated, and they interpolate the *same*
    # value, so in the real program they form one styled run. A scanner that masks a hole
    # with something that cannot be a style name sees "[/?]" and reports a MarkupError
    # crash this code can never raise.
    print(f"[{risk_color}]Allow {target}?[/{risk_color}]  [o] once   [n] no")


def straddling(name):
    print(f"[{name}] is what the user types")       # nothing static to judge here


def dynamic_message(payload):
    print(payload)                                  # not a literal at all


def literal_only():
    print(f"choice [y] or [n] then {1 + 1}")         # f-string, but the tags are literal
