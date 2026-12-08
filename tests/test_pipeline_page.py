"""one-click-brief: GET /api/pipeline and the buttons on the Library and Analyse pages (served files)."""
import asyncio

from conftest import client_for
from details.app import create_app


def get(mk_settings, path, **env):
    async def go():
        async with client_for(create_app(mk_settings(**env))) as c:
            r = await c.get(path)
            return r.status, await (r.json() if path.startswith("/api/") else r.text())
    return asyncio.run(go())


def test_pipeline_info_names_the_models(mk_settings):
    st, j = get(mk_settings, "/api/pipeline")
    assert st == 200 and j["on_new"] is False
    assert (j["stt_model"], j["llm_model"], j["kinds"], j["also"]) == ("whisper-large", "gemma-12b", ["brief"], ["en", "de"])
    assert "Whisper large-v3" in j["title"] and "Gemma 4 12B" in j["title"]


def test_library_page_has_brief_column_and_one_click_button(mk_settings):
    _, html = get(mk_settings, "/library")
    assert "/library/status.js" in html                         # the status sits on each row's second line
    _, js = get(mk_settings, "/library/library.js")
    for needle in ("/pipeline", "/api/pipeline"):
        assert needle in js, needle
    assert "innerHTML" not in js
    _, rw = get(mk_settings, "/library/rows.js")                  # the row (and its button) is built here
    assert "Transcribe + Brief" in rw and "innerHTML" not in rw
    _, st = get(mk_settings, "/library/status.js")                # row status (brief, activity) lives here
    assert "r.brief" in st and "/analyse?rec=" in st and "innerHTML" not in st


def test_analyse_page_has_one_click_button(mk_settings):
    _, html = get(mk_settings, "/analyse")
    assert 'id="oneClick"' in html and "Transcribe + Brief" in html
    _, js = get(mk_settings, "/analyse/analyse.js")
    for needle in ("oneClick", "/api/pipeline", "/pipeline"):
        assert needle in js, needle


def test_analyse_page_has_the_people_box_next_to_one_click(mk_settings):
    _, html = get(mk_settings, "/analyse")
    assert 'id="people"' in html and "People (optional)" in html and "Leave blank to skip speaker labels." in html
    assert 'min="1"' in html.split('id="people"')[1].split(">")[0] and 'max="10"' in html.split('id="people"')[1].split(">")[0]
    assert html.index('id="people"') < html.index('id="oneClick"') < html.index('id="reason"')
    _, js = get(mk_settings, "/analyse/analyse.js")
    assert "pipelineBody" in js and '$("people")' in js
    _, lib = get(mk_settings, "/library/library.js")
    assert "people" not in lib                       # the Library button is unchanged
