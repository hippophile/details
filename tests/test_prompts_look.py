"""ui-v2 /prompts: two panes, plain time list with a marked current version, monospace text, one filled button per area."""
import re

from details.settings import REPO_ROOT

WEB = REPO_ROOT / "web" / "prompts"


def read(n):
    return (WEB / n).read_text()


def test_two_panes_markup():
    html = read("index.html")
    assert 'class="pgrid"' in html
    assert re.search(r'<aside[^>]*class="[^"]*pane-list', html) or 'class="pane-list' in html
    assert html.index('id="kindList"') < html.index('id="pBody"')
    # editor opens inside the text pane, below the text
    assert html.index('id="pBody"') < html.index('id="editor"')
    assert 'id="editBtn"' in html and re.search(r'id="editBtn"[^>]*', html)
    # Save is filled, Cancel is not
    assert re.search(r'class="btn [^"]*ghost[^"]*" id="cancelBtn"|id="cancelBtn"[^>]*class="[^"]*ghost', html)
    assert not re.search(r'id="saveBtn"[^>]*ghost|ghost[^>]*id="saveBtn"', html)


def test_css_layout_and_selected_state():
    css = read("prompts.css")
    assert re.search(r"\.pgrid\s*\{[^}]*grid-template-columns", css)
    assert re.search(r"@media\s*\(max-width:\s*900px\)", css)
    m = re.search(r'\.versions button\[aria-pressed="true"\]\s*\{([^}]*)\}', css)
    assert m and "border-left" in m.group(1) and "var(--accent-field)" in m.group(1)
    assert re.search(r"#pBody\s*\{[^}]*ui-monospace", css)
    assert not re.search(r"#[0-9a-fA-F]{3,6}\b|rgba?\(|gradient|box-shadow", css)


def test_current_is_also_text():
    js = read("prompts.js")
    assert '"cur"' in js and '"current"' in js
    assert re.search(r'\.cur\b', read("prompts.css"))
