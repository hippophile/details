"""one-click-brief: [pipeline] settings, defaults, env override, startup validation against models.toml."""
import pytest

from conftest import make_settings
from details.app import create_app
from details.settings import SettingsError


def test_shipped_defaults(tmp_path):
    p = make_settings(tmp_path).pipeline
    assert (p.stt_model, p.also, p.llm_model, p.kinds) == ("whisper-large", "en,de", "gemma-12b", "brief")
    assert p.on_new is False


def test_env_override(tmp_path):
    p = make_settings(tmp_path, DETAILS_PIPELINE_ON_NEW="true", DETAILS_PIPELINE_KINDS="brief,tags").pipeline
    assert p.on_new is True and p.kinds == "brief,tags"


@pytest.mark.parametrize("key,val", [("STT_MODEL", " "), ("LLM_MODEL", " "), ("KINDS", " , ")])
def test_empty_values_name_the_key(tmp_path, key, val):
    with pytest.raises(SettingsError, match=f"pipeline.{key.lower()}"):
        make_settings(tmp_path, **{f"DETAILS_PIPELINE_{key}": val}).pipeline


@pytest.mark.parametrize("key,val,msg", [("STT_MODEL", "nope", "pipeline.stt_model"),
                                         ("STT_MODEL", "gemma-12b", "pipeline.stt_model"),
                                         ("LLM_MODEL", "nope", "pipeline.llm_model"),
                                         ("LLM_MODEL", "whisper-large", "pipeline.llm_model"),
                                         ("KINDS", "brief,poem", "pipeline.kinds")])
def test_bad_model_kind_or_language_fails_startup_naming_the_key(tmp_path, key, val, msg):
    with pytest.raises(SettingsError, match=msg):
        create_app(make_settings(tmp_path, **{f"DETAILS_PIPELINE_{key}": val}))
