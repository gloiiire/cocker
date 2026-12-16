#!/usr/bin/env python3
"""Render every cocker diagram twice — dark and light — with one shared style.

    docs/diagrams/render.py                  every *.d2 here → here
    docs/diagrams/render.py path/a.d2 out/   one diagram, anywhere

Why two files: a GitHub README shows images, not themes. The README picks one
through <picture> and prefers-color-scheme. The author reads in dark mode with
a severe keratoconus, so the dark render is the one that matters; the light
one exists for everyone else.

Why a shared style: diagrams declare a class (title, client, core, component,
vm, data, detail, group, arrow, arrow-strong); this script supplies what each
class looks like. The style is ONTBible/.github's diagrams/render.py — same
22px text, 3px strokes and N7 override — with a neutral palette instead of
the ONT one.

Every text colour sits at 7:1 or more against the fill behind it (WCAG AAA).
Classes are told apart by stroke weight and dash first, colour second, so the
diagram still reads at low acuity.
"""

import pathlib
import subprocess
import sys

THEMES = {
    "dark": dict(page="#0E0E10", card="#1C1C1F", text="#F4F4F5", strong="#F4F4F5",
                 line="#D4D4D8", group="#26262B", muted="#A1A1AA", accent="#FFC94D"),
    "light": dict(page="#FFFFFF", card="#FFFFFF", text="#111113", strong="#111113",
                  line="#27272A", group="#F1F1F3", muted="#52525B", accent="#7A4A00"),
}


def style_header(c: dict) -> str:
    box = (f'font-size: 22; font-color: "{c["text"]}"; stroke-width: 3; '
           f'border-radius: 10; fill: "{c["card"]}"')
    group = (f'fill: "{c["group"]}"; stroke: "{c["muted"]}"; stroke-width: 2; '
             f'border-radius: 14; font-size: 22; font-color: "{c["text"]}"; bold: true')
    # A group's title sits in a corner, never top-centre: arrows entering the
    # group from above used to run straight through it. Use group-below when
    # arrows come in from the top, so the title sits where none pass.
    # N7 is the background D2 paints behind edge labels; left at its light
    # default, dark labels became light text on white.
    return f"""
vars: {{ d2-config: {{ pad: 40; theme-overrides: {{ N7: "{c['page']}"; N1: "{c['text']}" }} }} }}
style: {{ fill: "{c['page']}" }}
classes: {{
  title: {{ style: {{ {box}; font-size: 26; bold: true; stroke: "{c['strong']}" }} }}
  core: {{ style: {{ {box}; bold: true; stroke: "{c['accent']}"; stroke-width: 4 }} }}
  client: {{ style: {{ {box}; stroke: "{c['strong']}" }} }}
  component: {{ style: {{ {box}; stroke: "{c['line']}" }} }}
  vm: {{ style: {{ {box}; bold: true; stroke: "{c['strong']}"; double-border: true }} }}
  data: {{ style: {{ {box}; stroke: "{c['muted']}" }} }}
  detail: {{ style: {{ {box}; font-size: 20; stroke: "{c['muted']}"; stroke-dash: 4 }} }}
  group: {{ label.near: top-left; style: {{ {group} }} }}
  group-below: {{ label.near: bottom-left; style: {{ {group} }} }}
  arrow: {{ style: {{ stroke: "{c['line']}"; stroke-width: 3; font-size: 19; font-color: "{c['text']}" }} }}
  arrow-strong: {{ style: {{ stroke: "{c['accent']}"; stroke-width: 4; font-size: 19; font-color: "{c['text']}"; bold: true }} }}
}}
"""


def render(source: pathlib.Path, out_dir: pathlib.Path) -> None:
    body = source.read_text(encoding="utf-8")
    out_dir.mkdir(parents=True, exist_ok=True)
    for theme, colors in THEMES.items():
        staged = out_dir / f".{source.stem}-{theme}.d2"
        staged.write_text(style_header(colors) + body, encoding="utf-8")
        target = out_dir / f"{source.stem}-{theme}.svg"
        try:
            subprocess.run(["d2", "--layout=elk", str(staged), str(target)], check=True,
                           capture_output=True, text=True)
        finally:
            staged.unlink()
        print(f"  {target}")


def main() -> int:
    here = pathlib.Path(__file__).resolve().parent
    if len(sys.argv) == 3:
        render(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]))
        return 0
    for source in sorted(here.glob("*.d2")):
        render(source, here)
    return 0


if __name__ == "__main__":
    sys.exit(main())
