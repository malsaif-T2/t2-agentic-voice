"""Agent Lab's page files as text (apps/agent-lab/web/): no inline script or style and nothing
loaded from another origin, so the page headers' policy (`style-src 'self'`) holds; every URL the
scripts use relative, so the page serves under a sub-path behind a proxy, the client among them;
no script setting a style, writing markup or keeping anything in storage; the page in English,
every free text written with dir=auto; the look on a reset of its own, with no @import and no
web font, at a phone's width with a 16px gutter and long words wrapped, its three layouts at
980 and 1280 px, by logical properties alone, the readiness dots in their colours, the saved
agents' select a row, and a list the look hides while empty written with nothing in it; the
Documents area's look (documents.css) on the same rules, and the area after the three columns,
outside the grid whose columns stick; a save carrying the revision it edited; the talk
page (talk.html, talk.css) on the same rules, dark, its orb's level in eleven steps of a data
attribute; every file served, and each at or under 300 lines."""

from __future__ import annotations

import re

from agent_lab.server import FILES, WEB

from tests.browser import page_elements

PAGE = (WEB / "index.html").read_text(encoding="utf-8")
STYLE = (WEB / "app.css").read_text(encoding="utf-8")
DOCUMENTS_STYLE = (WEB / "documents.css").read_text(encoding="utf-8")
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
    """The SVG namespace (lights.js' icons) is a name, never fetched: the one absolute form."""
    for name, script in SCRIPTS.items():
        code = _code(script).replace('const SVG = "http://www.w3.org/2000/svg";', "")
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
    at 1440 px and the list sent to a second column, 307 px wide in a 336 px box, scrolled
    sideways."""
    rules = re.sub(r"/\*.*?\*/", "", STYLE, flags=re.DOTALL)
    wide_from = rules.index("@media (min-width: 1280px)")
    narrow = rules[rules.index("@media (min-width: 980px)") : wide_from]
    wide = rules[rules.index("@media (min-width: 1280px)") :]
    assert ".agents > :is(h2, .menu, .ask, .note, .muted) { flex-basis: 100%; }" in narrow
    assert ".agents > :is(h2, .menu, .ask, .note, .muted) { flex-basis: auto; }" in wide
    held = wide[wide.index(".agents {") : wide.index("}", wide.index(".agents {"))]
    assert "flex-direction: column;" in held and "flex-wrap: nowrap;" in held


def test_the_readiness_dots_take_their_colour() -> None:
    """Each lit dot's colour comes from a rule more specific than the dot's base rule: the readers'
    audit after the owner's second try (2026-11-24) measured every dot grey, since the base rule
    `.lights li::before` (0,1,2) outranked the colour rules `[data-light="ready"]::before` (0,1,1);
    the list's marks took their colour, `.mark::before` tying and the later rule winning."""
    rules = re.sub(r"/\*.*?\*/", "", STYLE, flags=re.DOTALL)
    base = re.search(r"\.lights li::before, \.mark::before \{[^}]*\}", rules)
    assert base is not None and "background: var(--dot, var(--off));" in base.group(0)
    for light, colour in (("ready", "ready"), ("wait", "wait"), ("fault", "fault")):
        lit = f':is(.lights li, .mark)[data-light="{light}"]::before {{ --dot: var(--{colour}); }}'
        assert lit in rules, light
    assert re.search(r"(?m)^\[data-light=", rules) is None


def test_the_saved_agents_select_is_a_row_where_it_is_shown() -> None:
    """Under 1280 px the select and its label "Agent" sit in a row, by a rule that outranks
    `.field`'s column, which comes later: the readers' audit after the owner's second try found
    the label above the select and centred, the 980 px agents' row 237 px tall."""
    rules = re.sub(r"/\*.*?\*/", "", STYLE, flags=re.DOTALL)
    narrow = rules[: rules.index("@media (min-width: 980px)")]
    assert ".agents > .agent-picker { flex-direction: row;" in narrow
    assert re.search(r"(?m)^\.agent-picker \{[^}]*flex-direction", rules) is None


def test_the_call_stands_beside_the_agents_and_the_builder_from_980_px() -> None:
    """From 980 to 1279 px the call column stands beside both the agents' row and the builder, so
    Call, at the column's foot, is on the first screen: the lead's smoke of 2026-11-24 found the
    dock below the fold at 1024 x 768 (page y 875 to 968), the call column under the agents' row."""
    rules = re.sub(r"/\*.*?\*/", "", STYLE, flags=re.DOTALL)
    wide_from = rules.index("@media (min-width: 1280px)")
    narrow = rules[rules.index("@media (min-width: 980px)") : wide_from]
    assert 'grid-template-areas: "agents call" "builder call";' in narrow


def test_the_documents_area_follows_the_bench_outside_the_grid_whose_columns_stick() -> None:
    """The Documents area (plan 013) comes after the bench of three columns, in the page's main
    but outside the bench's grid: a column held to the window (the call's from 980 px, the
    agents' from 1280 px) sticks within its containing block, the grid, so as a last row of it
    the area was covered at its sides while the page scrolled through it (plan 013's review, in
    headless Chrome: at 1440 px both columns over it, its Upload buttons under the agents'; at
    1024 px the call's over its half). Its look is a file of its own, linked after app.css, on
    the same rules: no @import, no url, logical properties alone."""
    elements = page_elements(WEB / "index.html")
    (area,) = [e for e in elements if e["attrs"].get("id") == "documents"]
    (bench,) = [e for e in elements if "lab" in (e["attrs"].get("class") or "").split()]
    assert elements[area["parent"]]["tag"] == "main" and bench["parent"] == area["parent"]
    assert elements.index(bench) < elements.index(area)
    rules = re.sub(r"/\*.*?\*/", "", STYLE, flags=re.DOTALL)
    assert all("documents" not in each for each in re.findall(r"grid-template-areas:[^;]*;", rules))
    own = re.sub(r"/\*.*?\*/", "", DOCUMENTS_STYLE, flags=re.DOTALL)
    assert "@import" not in own and "@font-face" not in own and "url(" not in own
    assert re.findall(r"\b(left|right)\b", own) == []
    links = re.findall(r'<link rel="stylesheet" href="([^"]+)">', PAGE)
    assert links == ["app.css", "documents.css"]


def test_the_documents_look_moves_only_while_busy_and_its_icons_are_hidden_from_readers() -> None:
    """The Documents area's redesign after the owner's try of plan 013 (cards, chips, icons): a
    busy status's ring turns, and nothing else moves, and it stands still where motion is
    reduced; the words kept for screen readers alone are clipped, never `display: none`; every
    icon is an element made in the SVG namespace, hidden from screen readers, its words beside
    it or its button's aria-label; and the (i) is a disclosure in the markup, named."""
    own = re.sub(r"/\*.*?\*/", "", DOCUMENTS_STYLE, flags=re.DOTALL)
    assert own.count("animation:") == 2 and "@media (prefers-reduced-motion: reduce)" in own
    still = own[own.index("@media (prefers-reduced-motion: reduce)") :]
    assert "animation: none;" in still
    assert ".sr { position: absolute;" in own and "clip-path: inset(50%);" in own
    lights = SCRIPTS["lights.js"]
    assert 'document.createElementNS(SVG, "svg")' in lights and '"aria-hidden": "true"' in lights
    assert '<details id="documents-about" class="about">' in PAGE
    assert '<summary aria-label="About documents" title="About documents"></summary>' in PAGE


def test_a_list_hidden_while_empty_is_written_with_nothing_in_it() -> None:
    """The look hides an empty hint or tool list (`:empty`, which a space or a line break inside
    defeats), so the markup's own are written with nothing between their tags."""
    rules = re.sub(r"/\*.*?\*/", "", STYLE, flags=re.DOTALL)
    assert ":is(.hints, .tool-list):empty { display: none; }" in rules
    lists = re.findall(r'<(ul|ol) [^>]*class="(?:hints|tool-list)"[^>]*>(.*?)</(?:ul|ol)>', PAGE)
    assert len(lists) == 3 and all(inside == "" for _, inside in lists)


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


def test_only_files_dropped_beside_a_card_are_let_go_of_text_drops_in_its_field() -> None:
    # The review of 2026-12-01: a page-wide preventDefault cancelled text dragged into a field.
    assert "document.addEventListener(name, letGoOfFiles)" in SCRIPTS["documents.js"]
    assert 'includes("Files")) e.preventDefault();' in SCRIPTS["rows.js"]
    cancelled = "document.addEventListener(name, (e) => e.preventDefault())"
    assert cancelled not in SCRIPTS["documents.js"]


def test_a_save_carries_the_revision_it_edited() -> None:
    assert "?revision=${editing.revision}`" in SCRIPTS["app.js"]


def test_every_file_is_served_and_none_passes_300_lines() -> None:
    served = {name for name, _ in FILES.values()}
    assert served == {path.name for path in WEB.iterdir() if path.is_file()}
    for name in served:
        assert len((WEB / name).read_text(encoding="utf-8").splitlines()) <= 300, name
