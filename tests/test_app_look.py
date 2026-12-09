"""ui-v2-time-spine phase 1: one palette in one place, flat surfaces, readable colours, wordmark + top bar.

Reads web/shared/shared.css only (no browser). The contrast table below is the contract: every text token
must be >= 4.5:1 on every surface it sits on, in the dark theme and in the light theme.
"""
import re
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
SHARED = (WEB / "shared" / "shared.css").read_text()


# ---------- parsing ----------
def _block(css, start):
    i = css.index("{", start) + 1
    depth, j = 1, i
    while depth:
        depth += {"{": 1, "}": -1}.get(css[j], 0)
        j += 1
    return css[i:j - 1]


def _decls(block):
    return {k: v.strip() for k, v in re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", block)}


def _themes():
    dark_start = SHARED.index(":root")
    dark = _decls(_block(SHARED, dark_start))
    m = re.search(r"@media\s*\(prefers-color-scheme:\s*light\)\s*\{\s*:root", SHARED)
    assert m, "light theme block missing"
    light_open = SHARED.index(":root", m.start())
    light = {**dark, **_decls(_block(SHARED, light_open))}
    return {"dark": dark, "light": light}


def _rgb(v, surface=(0, 0, 0)):
    v = v.strip()
    if re.fullmatch(r"#[0-9a-fA-F]{3}", v):
        v = "#" + "".join(c * 2 for c in v[1:])
    if re.fullmatch(r"#[0-9a-fA-F]{6}", v):
        return tuple(int(v[i:i + 2], 16) for i in (1, 3, 5))
    m = re.fullmatch(r"rgba\((\d+),\s*(\d+),\s*(\d+),\s*([\d.]+)\)", v)
    if m:  # composite over the surface it sits on
        r, g, b, a = int(m[1]), int(m[2]), int(m[3]), float(m[4])
        return tuple(round(a * c + (1 - a) * s) for c, s in zip((r, g, b), surface))
    raise AssertionError(f"colour token is not a #rrggbb or rgba(): {v!r}")


def _lum(rgb):
    def f(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = map(f, rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(fg, bg):
    a, b = sorted((_lum(fg), _lum(bg)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def _check(table, minimum):
    bad = []
    for name, theme in _themes().items():
        for fg, bgs in table:
            for bg in bgs:
                assert fg in theme, f"{name}: token {fg} not defined"
                assert bg in theme, f"{name}: token {bg} not defined"
                surface = _rgb(theme["--bg"])
                bg_rgb = _rgb(theme[bg], surface)
                r = ratio(_rgb(theme[fg], bg_rgb), bg_rgb)
                if r < minimum:
                    bad.append(f"{name}: {fg} on {bg} = {r:.2f} (< {minimum})")
    assert not bad, "\n".join(bad)


# ---------- (a) contrast ----------
SURFACES = ["--bg", "--bg-2", "--card", "--card-solid", "--field"]
SPK = range(0, 7)  # --spk-0 neutral, 1..4 the four colours, 5/6 lightness-shifted repeats of 1/2

TEXT_TABLE = [
    ("--fg", SURFACES + ["--raise", "--accent-field"]),
    ("--muted", SURFACES),
    ("--accent", SURFACES + ["--accent-field"]),
    ("--accent-ink", ["--accent", "--accent-hover", "--accent-press"]),
    ("--signal", ["--bg", "--bg-2", "--card", "--card-solid"]),
    ("--good", SURFACES), ("--warn", SURFACES), ("--bad", SURFACES),
    ("--bad-ink", ["--bad"]),
    ("--fg", ["--good-field", "--warn-field", "--bad-field"]),
] + [(f"--spk-{n}-ink", [f"--spk-{n}-field", "--bg", "--card", "--card-solid"]) for n in SPK]

NON_TEXT_TABLE = [  # 3:1 (WCAG 1.4.11): marks that carry meaning
    ("--accent", ["--bg", "--card"]),
    ("--signal", ["--bg", "--card"]),
    ("--good", ["--bg"]), ("--warn", ["--bg"]), ("--bad", ["--bg"]),
] + [(f"--spk-{n}", ["--bg", "--card"]) for n in SPK]


def test_text_tokens_are_4_5_to_1_on_every_surface_dark_and_light():
    _check(TEXT_TABLE, 4.5)


def test_meaningful_marks_are_3_to_1_dark_and_light():
    _check(NON_TEXT_TABLE, 3.0)


def test_no_glass_surfaces_in_the_surface_tokens():
    for name, theme in _themes().items():
        for t in SURFACES + ["--raise"]:
            assert theme[t].startswith("#"), f"{name}: {t} must be a flat #hex surface, got {theme[t]}"


def test_scales_exist():
    d = _themes()["dark"]
    assert d["--radius"] == "8px"
    for n, px in zip(range(1, 8), (4, 8, 12, 16, 24, 32, 48)):
        assert d[f"--sp-{n}"] == f"{px}px"
    for px in (12, 14, 16, 20, 28):
        assert d[f"--fs-{px}"] == f"{px}px"
    assert "--fs-timer" in d
    assert 4 <= int(d["--radius-chip"].rstrip("px")) <= 6


# ---------- (b) flat: no gradient / blur / glow ----------
# Justified exceptions (path -> reason). None left: the Record canvas reads flat token colours (phase 4).
GRADIENT_EXCEPTIONS = {}
BANNED = ("gradient(", "backdrop-filter", "--grad", "--glow", "accent-2", "box-shadow")


def _sources():
    for p in sorted(WEB.rglob("*")):
        if p.suffix in (".css", ".html", ".js") and p.is_file():
            yield p, p.read_text()


def test_no_gradient_blur_glow_or_shadow_anywhere():
    bad = []
    for p, text in _sources():
        rel = p.relative_to(WEB).as_posix()
        if rel in GRADIENT_EXCEPTIONS:
            continue
        low = text.lower()
        bad += [f"{rel}: {b}" for b in BANNED if b in low]
    assert not bad, "\n".join(bad)


def test_colour_literals_live_only_in_shared_css_and_canvas_js():
    lit = re.compile(r"#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(")
    bad = []
    for p, text in _sources():
        rel = p.relative_to(WEB).as_posix()
        if rel == "shared/shared.css" or rel in GRADIENT_EXCEPTIONS:
            continue
        # strip url(#fragment) and element-id selectors in html (none expected); css/html/js only
        for m in lit.finditer(text):
            line = text[:m.start()].count("\n") + 1
            bad.append(f"{rel}:{line}: {m.group(0)}")
    assert not bad, "\n".join(bad)


# ---------- (c) wordmark and top bar ----------
NAV = (WEB / "shared" / "nav.js").read_text()


def test_wordmark_det_ai_ls_spans():
    assert '<span>det<span class="ai">AI</span>ls</span>' in NAV
    assert "on-device" not in NAV and 'class="badge"' not in NAV and 'class="mark"' in NAV


def test_ai_is_signal_colour_flat_and_det_is_text_colour():
    rule = re.search(r"\.brand \.ai\s*\{([^}]*)\}", SHARED)
    assert rule, ".brand .ai rule missing"
    body = rule.group(1)
    assert "var(--signal)" in body
    assert "gradient" not in body and "background" not in body and "transparent" not in body
    brand = re.search(r"\n\.brand\s*\{([^}]*)\}", SHARED).group(1)
    assert "color:var(--fg)" in brand.replace(" ", "")


def test_signal_colour_is_the_decided_orange_in_dark():
    assert _themes()["dark"]["--signal"].lower() == "#ff7a3d"


def test_current_page_gets_a_2px_accent_underline_not_a_pill():
    assert "pill" not in NAV
    assert "pill" not in SHARED
    assert 'setAttribute("aria-current", "page")' in NAV and 'a.className = "current"' in NAV
    css = SHARED.replace(" ", "")
    m = re.search(r"nav#nava\.current(?:::after)?\{([^}]*)\}", css)
    assert m, "current-link rule missing"
    assert "2px" in m.group(1) and "var(--accent)" in m.group(1)


def test_topbar_is_flat():
    m = re.search(r"\.topbar\s*\{([^}]*)\}", SHARED)
    assert m and "gradient" not in m.group(1) and "blur" not in m.group(1)
    assert "background:var(--bg)" in m.group(1).replace(" ", "")


# ---------- speaker classes keep their names ----------
def test_speaker_classes_map_to_tokens():
    css = (WEB / "analyse" / "speakers.css").read_text()
    for n in range(0, 7):
        m = re.search(rf"\.spk-c{n}\s*\{{([^}}]*)\}}", css)
        assert m, f".spk-c{n} missing"
        assert f"var(--spk-{n})" in m.group(1)


def test_scrollbars_are_thin_and_use_tokens_everywhere():
    """One rule on :root (scrollbar-color is inherited, so the page and every scroll box get it), tokens only."""
    m = re.search(r"scrollbar-color\s*:\s*([^;]+);", SHARED)
    assert m and "var(--" in m.group(1) and not re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(", m.group(1)), m
    assert re.search(r"scrollbar-width\s*:\s*thin", SHARED)
    # browsers without the standard properties get the same look through the WebKit pseudo-elements
    assert "::-webkit-scrollbar-thumb" in SHARED
    fallback = SHARED[SHARED.index("::-webkit-scrollbar-thumb"):][:300]
    assert "var(--" in fallback and not re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(", fallback)


def test_selected_toggle_keeps_its_fill_when_hovered_or_pressed():
    """The ghost hover background used to sit under the selected toggle's dark text (dark on dark)."""
    for css, cls in (("analyse/analyse.css", ".view-toggle"), ("analyse/compare.css", ".cmp-toggle")):
        text = (WEB / css).read_text()
        for state in (":hover:not(:disabled)", ":active:not(:disabled)"):
            assert f"{cls} [aria-pressed=true]{state}" in text, (css, state)


def test_every_page_links_the_svg_favicon_with_the_logo_bars():
    svg = (WEB / "shared" / "favicon.svg").read_text()
    assert svg.count("<line") == 4 and "stroke-linecap" in svg      # the four bars of the top-bar mark
    for page in ("analyse", "library", "record", "prompts"):
        html = (WEB / page / "index.html").read_text()
        assert '<link rel="icon" type="image/svg+xml" href="/shared/favicon.svg">' in html, page


def test_grey_text_is_7_to_1_on_every_surface_dark_and_light():
    """Owner could not read the small grey text: the muted colour gets the stricter AAA ratio."""
    _check([("--muted", SURFACES)], 7.0)


def test_timeline_strip_text_is_not_set_at_12px():
    css = (WEB / "analyse" / "strip.css").read_text()
    assert "--fs-12" not in css, "lane labels, legend and not-found notes use at least the 14px step"
