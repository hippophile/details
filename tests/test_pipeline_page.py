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
    assert "<th>Brief</th>" in html
    _, js = get(mk_settings, "/library/library.js")
    for needle in ("Transcribe + Brief", "/pipeline", "/api/pipeline", "r.brief", "/analyse?rec="):
        assert needle in js, needle
    assert "innerHTML" not in js


def test_analyse_page_has_one_click_button(mk_settings):
    _, html = get(mk_settings, "/analyse")
    assert 'id="oneClick"' in html and "Transcribe + Brief" in html
    _, js = get(mk_settings, "/analyse/analyse.js")
    for needle in ("oneClick", "/api/pipeline", "/pipeline"):
        assert needle in js, needle
