"""Agent Lab's page files as text (apps/agent-lab/web/): no inline script or style and nothing
loaded from another origin, so the page headers' policy (`style-src 'self'`) holds; every URL the
scripts use relative, so the page serves under a sub-path behind a proxy, the client among them;
no script setting a style, writing markup or keeping anything in storage; the page in English,
every free text written with dir=auto; the look on a reset of its own, with no @import and no
web font, at a phone's width with a 16px gutter and long words wrapped, its three layouts at
980 and 1280 px, by logical properties alone; a save carrying the revision it edited; the talk
page (talk.html, talk.css) on the same rules, dark, its orb's level in eleven steps of a data
attribute; every file served, and each at or under 300 lines."""

from __future__ import annotations

import re

from agent_lab.server import FILES, WEB

PAGE = (WEB / "index.html").read_text(encoding="utf-8")
STYLE = (WEB / "app.css").read_text(encoding="utf-8")
SCRIPTS = {path.name: path.read_text(encoding="utf-8") for path in WEB.glob("*.js")}
TALK_PAGE = (WEB / "talk.html").read_text(encoding="utf-8")
TALK_STYLE = (WEB / "talk.css").read_text(encoding="utf-8")


def _code(script: str) -> str:
    """`script` without its comments."""
    return re.sub(r"^\s*//.*$", "", script, flags=re.MULTILINE)


def test_the_page_holds_no_inline_script_or_style_and_nothing_from_elsewhere() -> None:
    assert re.findall(r"<script(?![^>]*\bsrc=)", PAGE) == []
    assert " style=" not in PAGE and "<style" not in PAGE
    assert re.findall(r"\bon[a-z]+=", PAGE) == []
    assert "http://" not in PAGE and "https://" not in PAGE
    assert '<html lang="en" dir="ltr">' in PAGE


def test_every_url_the_scripts_use_is_relative() -> None:
    for name, script in SCRIPTS.items():
        code = _code(script)
        assert re.findall(r"https?://", code) == [], name
        for found in re.findall(r"""(?:fetch|request)\(\s*[`"']([^`"']*)""", code):
            assert not found.startswith("/"), (name, found)
        for found in re.findall(r"""^import .* from "([^"]+)";$""", code, flags=re.MULTILINE):
            assert found.startswith("./"), (name, found)
    assert 'const CLIENT = "./voice/client/1/t2v-client.js";' in SCRIPTS["call.js"]
    assert 'base: "voice",' in SCRIPTS["call.js"]
    assert 'href="voice/dev/console"' in PAGE
    for found in re.findall(r'(?:href|src)="([^"]+)"', PAGE):
        assert not found.startswith("/") and "//" not in found, found


def test_no_script_styles_writes_markup_or_keeps_anything() -> None:
    banned = (".style", "innerHTML", "outerHTML", "insertAdjacentHTML", "document.write")
    kept = ("localStorage", "sessionStorage", "document.cookie", "indexedDB")
    for name, script in SCRIPTS.items():
        code = _code(script)
        for word in (*banned, *kept):
            assert word not in code, (name, word)


def test_every_free_text_is_written_with_dir_auto() -> None:
    markup = re.sub(r"<!--.*?-->", "", PAGE, flags=re.DOTALL)
    for tag in re.findall(r'<(?:textarea|input type="text")[^>]*>', markup):
        assert 'dir="auto"' in tag, tag
    for name, script in SCRIPTS.items():
        for made in re.findall(r'el\("(?:textarea|input)", \{.*$', script, flags=re.MULTILINE):
            if 'type: "checkbox"' in made or 'type: "number"' in made:
                continue
            assert 'dir: "auto"' in made, (name, made)


def test_the_look_has_its_own_reset_and_fits_a_phone() -> None:
    rules = re.sub(r"/\*.*?\*/", "", STYLE, flags=re.DOTALL)
    assert "@import" not in rules and "@font-face" not in rules and "url(" not in rules
    assert "*, *::before, *::after { box-sizing: border-box; }" in rules
    assert "[hidden] { display: none !important; }" in rules
    assert "button, input, select, textarea { font: inherit; color: inherit; }" in rules
    assert "padding: 16px;" in rules and "padding-inline: 16px;" in rules
    assert "overflow-wrap: anywhere;" in rules and "overflow-x: hidden;" in rules
    assert "@media (min-width: 980px)" in rules and "@media (min-width: 1280px)" in rules
    assert re.findall(r"\b(left|right)\b", rules) == []
    assert 'name="viewport" content="width=device-width, initial-scale=1"' in PAGE


def test_the_saved_agents_select_is_hidden_where_the_list_stands_for_it() -> None:
    """From 1280 px the list replaces the select, by a rule that outranks `.field`'s flex, which
    comes later: the lead's smoke (G17, 2026-11-24) found the select still shown at 1440 px, sized
    to a 60-character Arabic title, 479 px in the 336 px column, over the builder's fields."""
    rules = re.sub(r"/\*.*?\*/", "", STYLE, flags=re.DOTALL)
    wide = rules[rules.index("@media (min-width: 1280px)") :]
    assert ".agents > .agent-picker { display: none; }" in wide
    assert re.search(r"(?<![>\w-] )\.agent-picker \{ display: none; \}", wide) is None


def test_the_agents_column_undoes_the_rows_wrap_where_it_is_held_to_the_windows_height() -> None:
    """From 1280 px the agents' box is a column of fixed height, so the 980 px row's wrap and its
    full-width basis (100% of a column's height) are undone by rules as specific as theirs: the
    lead's smoke after try 1's page changes (2026-11-24) found the title taking the whole column
    at 1440 px and the list sent to a second column, 307 px wide in a 336 px box, scrolled sideways."""
    rules = re.sub(r"/\*.*?\*/", "", STYLE, flags=re.DOTALL)
    narrow = rules[rules.index("@media (min-width: 980px)") : rules.index("@media (min-width: 1280px)")]
    wide = rules[rules.index("@media (min-width: 1280px)") :]
    assert ".agents > :is(h2, .menu, .ask, .note, .muted) { flex-basis: 100%; }" in narrow
    assert ".agents > :is(h2, .menu, .ask, .note, .muted) { flex-basis: auto; }" in wide
    held = wide[wide.index(".agents {") : wide.index("}", wide.index(".agents {"))]
    assert "flex-direction: column;" in held and "flex-wrap: nowrap;" in held


def test_the_talk_page_holds_no_inline_script_or_style_and_nothing_from_elsewhere() -> None:
    assert re.findall(r"<script(?![^>]*\bsrc=)", TALK_PAGE) == []
    assert " style=" not in TALK_PAGE and "<style" not in TALK_PAGE
    assert re.findall(r"\bon[a-z]+=", TALK_PAGE) == []
    assert "http://" not in TALK_PAGE and "https://" not in TALK_PAGE
    for found in re.findall(r'(?:href|src)="([^"]+)"', TALK_PAGE):
        assert not found.startswith("/") and "//" not in found, found
    assert '<html lang="en" dir="ltr">' in TALK_PAGE
    assert 'name="viewport" content="width=device-width, initial-scale=1"' in TALK_PAGE
    assert '<meta name="color-scheme" content="dark">' in TALK_PAGE
    assert 'const CLIENT = "./voice/client/1/t2v-client.js";' in SCRIPTS["talk.js"]
    assert 'base: "voice",' in SCRIPTS["talk.js"]


def test_the_talk_pages_look_fits_a_phone_by_its_own_rules() -> None:
    rules = re.sub(r"/\*.*?\*/", "", TALK_STYLE, flags=re.DOTALL)
    assert "@import" not in rules and "@font-face" not in rules and "url(" not in rules
    assert "*, *::before, *::after { box-sizing: border-box; }" in rules
    assert "[hidden] { display: none !important; }" in rules
    assert "padding: 16px;" in rules and "padding-inline: 16px;" in rules
    assert "overflow-wrap: anywhere;" in rules and "overflow-x: hidden;" in rules
    assert re.findall(r"\b(left|right)\b", rules) == []
    assert "@media (prefers-reduced-motion: reduce)" in rules
    # The orb's level, set by orb.js as a data attribute (no script sets a style), in 11 steps.
    steps = re.findall(r'\.orb\[data-level="(\d+)"\] \{ --level: ([\d.]+); \}', rules)
    assert [(int(step), float(level)) for step, level in steps] == [(n, n / 10) for n in range(11)]
    assert "this.#node.dataset.level = String(shown);" in SCRIPTS["orb.js"]


def test_a_save_carries_the_revision_it_edited() -> None:
    assert "?revision=${editing.revision}`" in SCRIPTS["app.js"]


def test_every_file_is_served_and_none_passes_300_lines() -> None:
    served = {name for name, _ in FILES.values()}
    assert served == {path.name for path in WEB.iterdir() if path.is_file()}
    for name in served:
        assert len((WEB / name).read_text(encoding="utf-8").splitlines()) <= 300, name
