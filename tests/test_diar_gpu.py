"""speakers-diarization 12.1: the real model through the real worker process, on CPU. Run: pytest -m gpu this_file.
Speech comes from the macOS `say` command, so no private recording is needed."""
import importlib.util, json, os, pathlib, shutil, subprocess, sys

import pytest

from details.engines import pyannote_diar as pd
from details.settings import REPO_ROOT

pytestmark = pytest.mark.gpu
REPO = "pyannote/speaker-diarization-community-1"
HUB = pathlib.Path(os.environ.get("HF_HOME", "~/.cache/huggingface")).expanduser() / "hub"


def test_two_voices_through_the_real_worker_offline(tmp_path):
    if not shutil.which("say") or not shutil.which("ffmpeg"):
        pytest.skip("needs macOS `say` and ffmpeg")
    if importlib.util.find_spec("pyannote.audio") is None:
        pytest.skip("pyannote.audio is not installed (make setup-diar)")
    if not (HUB / f"models--{REPO.replace('/', '--')}" / "snapshots").is_dir():
        pytest.skip("the speaker model is not downloaded (make diar-model)")
    parts = []
    for i, (voice, text) in enumerate((("Samantha", "Good morning. I will go through the plan for next week."),
                                       ("Daniel", "Thank you. I have two questions about the delivery date."),
                                       ("Samantha", "Of course. The date is Friday, and the demo is on Monday."),
                                       ("Daniel", "That works for me. I will send the notes this evening."))):
        parts.append(tmp_path / f"{i}.aiff")
        subprocess.run(["say", "-v", voice, "-o", str(parts[-1]), text], check=True)
    clip = tmp_path / "clip.wav"
    inputs = [a for p in parts for a in ("-i", str(p))]
    subprocess.run(["ffmpeg", "-v", "error", *inputs, "-filter_complex", f"concat=n={len(parts)}:v=0:a=1",
                    "-ar", str(pd.SR), "-ac", "1", str(clip)], check=True)
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps({"engine": "pyannote", "model": {"repo": REPO}, "audio_path": str(clip), "device": "cpu",
                                "min_speakers": 2, "max_speakers": 2, "out_dir": str(tmp_path), "hf_hub": str(HUB),
                                "keepalive_s": 5, "stall_s": 600, "progress_min_interval_s": 1}))
    env = {**os.environ, "HF_TOKEN": "hf_SENTINELnotarealtoken", "PYTHONPATH": str(REPO_ROOT / "src")}
    child = subprocess.Popen([sys.executable, "-m", "details.engines.diar_worker", str(spec)], env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    out, err = child.communicate(timeout=900)

    assert child.returncode == 0, err[-1500:]        # communicate() returned: the worker process is gone
    turns = json.loads((tmp_path / "turns.json").read_text())["turns"]
    assert turns and all(t["end_ms"] > t["start_ms"] for t in turns)
    assert len({t["speaker"] for t in turns}) == 2
    assert "hf_SENTINEL" not in out + err
