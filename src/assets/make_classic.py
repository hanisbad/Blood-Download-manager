"""Generate the compact desktop toolbar from original paths. No external asset download.

uv run --no-project --with resvg-py==0.2.6 src/assets/make_classic.py
"""
import base64
from pathlib import Path

import resvg_py

# Viewboxes use the physical dimensions of the toolbar at 120 dpi.
themes = {
    "mint": ("#a6dfbc", "#90bac7"), "lilac": ("#ae76ba", "#7865ca"),
    "slate": ("#aec2da", "#81aeba"), "hand": ("#dddddd", "#aaaaaa"),
    "pink": ("#df78a6", "#8375b9"), "gear": ("#6b85c4", "#aa83cb"),
    "rose": ("#b882c2", "#b29d89"), "blue": ("#89a8ef", "#99cdbd"),
    "panel": ("#88afea", "#aa92d6"), "gray": ("#989898", "#888888"),
}
tools = [
    ("mint", '<path d="M14 2h8v12h12v8H22v12h-8V22H2v-8h12Z"/>'),
    ("lilac", '<g transform="rotate(45 18 18)"><path d="M5 33V16a13 13 0 0 1 26 0v17h-9V16a4 4 0 0 0-8 0v17Z"/><path d="M5 24h9m8 0h9"/></g>'),
    ("slate", '<circle cx="18" cy="18" r="16.5"/><path d="M18 9v18m-7-8 7 8 7-8"/>'),
    ("pink", '<circle cx="18" cy="18" r="16.5"/><rect x="12" y="12" width="12" height="12" rx="2.5"/>'),
    ("hand", '<path d="M9 23V8a3.4 3.4 0 0 1 6.8 0v9V5a3.3 3.3 0 0 1 6.6 0v11-9a3.2 3.2 0 0 1 6.4 0v10-6a3 3 0 0 1 6 0v11q0 12-11 12h-7q-4 0-7-3l-7-7c-3-4 1-7 4-4Z"/>'),
    ("rose", '<path d="M3 8h30M12 8V4q0-2 2-2h8q2 0 2 2v4M7 8v23q0 3 3 3h16q3 0 3-3V8M15 16v10m6-10v10"/>'),
    ("pink", '<path d="M3 8h30M12 8V4q0-2 2-2h8q2 0 2 2v4M7 8v23q0 3 3 3h16q3 0 3-3V8M13 21l4 4 7-8"/>'),
    ("pink", '<path stroke-dasharray="4 4" d="M17 34H7q-3 0-3-3V5q0-3 3-3h13"/><path d="M20 2h2l9 9v6m-10-15v7q0 3 3 3h7M21 22l9 9m-9 0 9-9"/>'),
    ("gear", '<path d="M15 4q0-2 3-2t3 2l1 3 4 2 3-1q2-1 4 2t0 4l-2 2v4l2 2q2 1 0 4t-4 2l-3-1-4 2-1 3q0 2-3 2t-3-2l-1-3-4-2-3 1q-2 1-4-2t0-4l2-2v-4l-2-2q-2-1 0-4t4-2l3 1 4-2Z"/><circle cx="18" cy="18" r="5.5"/>'),
    ("rose", '<circle cx="18" cy="20" r="12.5"/><path d="M2 8l6-5m20 0 6 5M8 30l-3 3m23-3 3 3M13 20l4 4 6-7"/>'),
    ("blue", '<path d="M5 25H4q-3 0-3-3V5q0-3 3-3h17q3 0 3 3"/><rect x="11" y="12" width="23" height="22" rx="2.5"/><path d="M22.5 17v12m-5-5 5 5 5-5"/>'),
    ("pink", '<path d="M5 25H4q-3 0-3-3V5q0-3 3-3h17q3 0 3 3"/><rect x="11" y="12" width="23" height="22" rx="2.5"/><rect x="17" y="18" width="11" height="10" rx="2"/>'),
    ("panel", '<rect x="3" y="3" width="30" height="30" rx="2.5"/><path d="M23 3v30m4-21h2m-2 5h2"/>'),
]
files = {}
def svg(n, side, inner, defs="", stroke="none", width=0):
    markup = f'<svg xmlns="http://www.w3.org/2000/svg" width="{side}" height="{side}" viewBox="0 0 {side} {side}"><defs>{defs}</defs><g stroke="{stroke}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round" fill="none">{inner}</g></svg>'
    png = resvg_py.svg_to_bytes(svg_string=markup)
    files[n] = base64.b64encode(png).decode()

for index, (name, paths) in enumerate(tools):
    for k, shades in enumerate((themes[name], themes["gray"])):
        grad = f'<linearGradient id="g" x2=".75" y2="1"><stop stop-color="{shades[0]}"/><stop offset="1" stop-color="{shades[1]}"/></linearGradient>'
        svg(index + k*16, 36, paths, grad, "url(#g)", 2.45)

    # Only the stop and removal family gets the red accent. Keep queue start,
    # options, scheduler, torrent, resume and preview visually distinct.
    if index in (3, 4, 5, 6, 7, 11):
        for base, pair in ((64, ("#ff9797", "#ed3549")), (80, ("#d52e3f", "#87071b"))):
            grad = f'<linearGradient id="g" x2=".75" y2="1"><stop stop-color="{pair[0]}"/><stop offset="1" stop-color="{pair[1]}"/></linearGradient>'
            svg(index + base, 36, paths, grad, "url(#g)", 2.45)

# Transparent square at the foot of the categories pane. A single still
# frame is used until the transfer state changes, including on battery.
cornerdefs = """
<linearGradient id="pool" x2="0" y2="1"><stop stop-color="#de122e"/><stop offset=".4" stop-color="#980b22"/><stop offset="1" stop-color="#4c0615"/></linearGradient>
<radialGradient id="head" cx=".29" cy=".32" r=".76"><stop stop-color="#ff5364"/><stop offset=".45" stop-color="#d71b32"/><stop offset=".89" stop-color="#82091e"/><stop offset="1" stop-color="#a80f27"/></radialGradient>"""
for awake in (0,1):
    eyes = ("""<g fill="#fff1db"><ellipse cx="32" cy="81" rx="7.2" ry="7.8"/><ellipse cx="51" cy="79" rx="8" ry="8.4"/></g>
      <g fill="#240813"><circle cx="34" cy="81" r="3.7"/><circle cx="53" cy="78.5" r="4.1"/></g>""" if awake else
      """<path d="M25 80q6 5 13 0m6-1q7 5 15-1" stroke="#400613" stroke-width="2.5"/>
      <path d="M59 55h6l-5 6h6m2-16h8l-7 8h8" stroke="#e05a67" stroke-width="1.75"/>""")
    body = f"""
      <path d="M40 35c-2 11-28 30-28 48 0 16 13 27 28 27s28-11 28-27c0-18-24-37-28-48Z"
          fill="url(#head)" stroke="#ae142a" stroke-width=".9"/>
      <path d="M18.8 74Q20 68 32 56" stroke="#ffb7bb" opacity=".57" stroke-width="3"/>
      <circle cx="17.6" cy="78.5" r="1.45" fill="#ff8292"/>
      {eyes}
      <path d="M25 91q14 12 31-2" stroke="#32040e" stroke-width="2.2"/>
      <path d="m31 91-1 6m7-3-.3 6m6-6 .7 6m5-9 1.6 6" stroke="#ffe3cd" stroke-width="1.6"/>
      <ellipse cx="40" cy="110" rx="34" ry="2.2" fill="#9b0d24" opacity=".68"/>
    """
    svg(96+awake,88,'<g transform="translate(4 -26)">'+body+'</g>',cornerdefs)

# Tiny file and category artwork stays legible at the native 18px grid size.
folder = '<path d="M1 4h6l1.5 2H17v10H1Z" fill="#e9b948" stroke="#a47522"/><path d="M2 7h14v6H2Z" fill="#fffff8"/><path d="M1 9h16l-1 7H2Z" fill="url(#paper)" stroke="#cb9c31"/><path d="M3 10h12" stroke="#fff4bf"/>'
gold = '<linearGradient id="paper" x2="0" y2="1"><stop stop-color="#fff4bf"/><stop offset="1" stop-color="#e5ac35"/></linearGradient>'
svg(32,18,folder,gold)
svg(33,18,folder+'<path d="M9 11h5V9l4 4-4 4v-2H9Z" stroke="#588745" fill="#94c05a"/>',gold)
svg(34,18,folder+'<path d="m9 13 3 3 5-6" stroke="#4c922e" stroke-width="2"/>',gold)
svg(35,18,folder+'<path d="M10 10h7v7h-7z" fill="white" stroke="#b4b4b4"/><path d="M12 12h3m-3 2h3" stroke="#929292"/>',gold)
page = '<path d="M3 1h8l4 4v12H3Z" fill="#f7f7f7" stroke="#bdbdbd"/><path d="M11 1v5h4" fill="#cacaca" stroke="#bdbdbd"/>'
zipper = '<path d="M9 1v10" stroke="#8f8f8f" stroke-width="2" stroke-dasharray="1 1"/><path d="M8 10h2v4H8z" stroke="#777"/>'
svg(36,18,page)
svg(37,18,page+zipper)
music = '<path d="M7 13V3l10 2v9M7 5l10 2" stroke="#727d91" stroke-width="1.6"/><ellipse cx="4" cy="14" rx="3.8" ry="2" fill="#96a1b4" transform="rotate(-28 4 14)"/><ellipse cx="14" cy="15" rx="3.8" ry="2" fill="#96a1b4" transform="rotate(-28 14 15)"/>'
svg(38,18,music)
svg(39,18,'<rect x="1" y="2" width="16" height="14" fill="#e7e8ed" stroke="#a2a3ac"/><path d="M1 4h16" stroke="#6286b6" stroke-width="3"/><path d="M3 8h12v6H3Z" fill="white"/>')
svg(40,18,'<rect x="5" y="1" width="8" height="16" fill="#232c39"/><path d="M6 2h6v5H6z" fill="#81acda"/><path d="M6 8h6v4H6z" fill="#9eac3c"/><path d="M6 13h6v3H6z" fill="#7c9986"/><path d="M4 2v14m10-14v14" stroke="#b2b2b2" stroke-dasharray="1 2"/>')
svg(41,18,folder+'<path d="M3 14a3 3 0 1 1 6 0v2H3ZM10 14a3 3 0 1 1 6 0v2h-6Z" fill="#333" stroke="#aaa"/>',gold)
svg(42,18,page+'<path fill="#bd2424" d="M0 7h17v9H0Z"/><path d="M2 14V9h3v3H2m5-3v5h2l1-1v-3l-1-1Zm6 5V9h3m-3 2h2" stroke="#fff" stroke-width=".9"/>')
svg(43,18,page+'<path d="M4 7h7v7H4z" fill="#456490"/><path d="m6 8 4 2.5L6 13Z" fill="#fff"/><path d="M4 5h7M4 16h7" stroke="#7796b2" stroke-dasharray="1 2"/>')
svg(44,18,page+'<path d="M8 13V5l3 3v2" stroke="#3185b7" stroke-width="1.5"/><ellipse cx="6" cy="13" rx="2.5" ry="2" fill="#3185b7"/>')
svg(45,18,folder+zipper,gold)
svg(46,18,page+'<circle cx="9" cy="11" r="4.5" fill="#b7bec4" stroke="#7d868e"/><circle cx="9" cy="11" r="1.5" fill="white"/>')
svg(47,18,'<rect x="0" y="2" width="17" height="12" fill="#68a2c8" stroke="#47778c"/><circle cx="5" cy="13" r="4.5" fill="#dde7ed" stroke="#96a6ad"/><circle cx="5" cy="13" r="1" fill="#666"/>')
for i, (col, path) in enumerate([("#81c852","M5 9l3 3 5-6"),("#63c7f5","M9 4v10m-4-4 4 4 4-4"),("#e6b75d","M7 6v6m4-6v6"),("#ef826a","M6 6l6 6m0-6-6 6"),("#bbb","M9 5v4l3 2")]):
    svg(48+i,18,f'<circle cx="9" cy="9" r="8"/><path d="{path}"/>',"",col,1.65)
out = ["namespace blooddm", "", "// Generated by assets/make_classic.py.", "priv fn desk_png(id: u64) -> str {", "    match id {"]
out.extend(f'        {k} => "{files[k]}"' for k in sorted(files))
out.extend(['        _ => ""', "    }", "}", ""])
(Path(__file__).resolve().parents[1] / "classic_data.blood").write_text("\n".join(out), encoding="utf-8")
