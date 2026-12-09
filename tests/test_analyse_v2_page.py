"""ui-v2-time-spine 2.1: markup and CSS of the rebuilt Analyse page (read from disk, no browser)."""
import re
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web" / "analyse"
HTML = (WEB / "index.html").read_text()
CSS = "".join(p.read_text() for p in WEB.glob("*.css"))


def pos(i):
    return HTML.index(f'id="{i}"')


def test_strip_markup_sits_in_the_pinned_header_and_strip_script_loads_before_outputs():
    assert 'id="strip"' in HTML and 'id="stripLegend"' in HTML
    assert pos("recHeader") < pos("player") < pos("strip") < pos("stripLegend") < pos("carryCard")
    assert HTML.index("/analyse/strip.js") < HTML.index("/analyse/outputs.js")
    assert HTML.index("/analyse/api.js") < HTML.index("/analyse/strip.js")
    assert "/analyse/strip.css" in HTML


def test_reading_first_tools_last():
    order = ["aiResults", "askCard", "transcriptCard", "newRun", "aiSlot", "runsCard", "compareView", "spkCard"]
    assert [pos(i) for i in order] == sorted(pos(i) for i in order)
    assert 'id="reading"' in HTML and pos("reading") < pos("aiResults")
    assert re.search(r"#reading\s*\{[^}]*grid-template-columns", CSS)
    assert re.search(r"@media\s*\(max-width:\s*900px\)", CSS)


def test_header_is_sticky_and_static_on_small_screens():
    assert re.search(r"#recHeader\s*\{[^}]*position:\s*sticky", CSS)
    m = re.search(r"@media\s*\(max-width:\s*700px\)\s*\{(.*?)\n\}", (WEB / "analyse.css").read_text(), re.S)
    assert m and "#recHeader" in m.group(1) and "position:static" in m.group(1).replace(" ", "")


def test_actions_are_three_groups_with_one_filled_button():
    block = HTML[pos("aiResults"):pos("askCard")]
    assert block.count('class="act-group"') == 3
    assert re.search(r'class="btn sm" id="aiCopy"', block)
    assert len(re.findall(r'class="btn[^"]*"', block[block.index("act-group"):])) >= 7
    filled = [m for m in re.findall(r'<button class="(btn[^"]*)"', block[block.index("act-group"):]) if "ghost" not in m and "quiet" not in m]
    assert filled == ["btn sm"], filled
    for i in ("aiEmail", "aiDownload", "aiCopyAll", "aiDownloadAll", "aiSupport", "aiInspect", "aiLog"):
        assert f'id="{i}"' in block


def test_underline_tabs_and_pin_styles():
    assert re.search(r"#aiTabs\s+\.tab\.active\s*\{[^}]*border-bottom", CSS)
    assert ".pin.lit" in CSS and ".playhead" in CSS and ".spk-chip::before" in CSS
    assert "var(--signal)" in re.search(r"\.playhead\s*\{[^}]*\}", CSS).group(0)


def test_ask_is_one_row_with_one_filled_button():
    form = HTML[HTML.index('id="askForm"'):HTML.index("</form>", HTML.index('id="askForm"'))]
    assert form.index('id="askText"') < form.index('id="askModel"') < form.index('id="askGo"')
    assert len(re.findall(r'class="btn', form)) == 1


def test_chip_hooks_kept_and_no_literals():
    spk = (WEB / "speakers.css").read_text()
    assert ".spk-chip" in spk
    for n in range(7):
        assert f".spk-c{n}" in spk


def test_header_can_be_folded_and_is_not_pinned_on_short_screens():
    assert 'id="stripFold"' in HTML and 'aria-controls="strip stripLegend"' in HTML
    squashed = CSS.replace(" ", "")
    assert "#recHeader.folded#strip" in squashed and "display:none" in squashed
    assert re.search(r"@media\s*\(max-height:\s*7\d\dpx\)\s*\{[^}]*#recHeader\s*\{[^}]*position:\s*static", CSS)
