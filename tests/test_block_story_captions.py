import json
import subprocess
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
CAPTIONS_JS = ROOT_DIR / "styles" / "block-story" / "example" / "src" / "core" / "captions.js"
TIMING_JS = ROOT_DIR / "styles" / "block-story" / "example" / "src" / "core" / "timing.js"


def _run_build_captions(duration: float, lines: list[dict], words: list[dict], script_lines: list[dict]) -> list[dict]:
    """Run block-story captions.js buildCaptions in Node against synthetic timing data."""
    payload = json.dumps({
        "duration": duration,
        "lines": lines,
        "words": words,
        "scriptLines": script_lines,
    })
    node_code = (
        f"import {{ T }} from {json.dumps(TIMING_JS.as_uri())};"
        f"import {{ buildCaptions }} from {json.dumps(CAPTIONS_JS.as_uri())};"
        f"const data = {payload};"
        "T.dur = data.duration;"
        "T.lines = data.lines;"
        "T.words = data.words;"
        "const caps = buildCaptions({ lines: data.scriptLines });"
        "process.stdout.write(JSON.stringify(caps));"
    )
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", node_code],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout)


def test_build_captions_excess_chunks_and_single_word_lines():
    """Tightened or oversized spoken caps chunks must never index past ws.length or produce inverted timings."""
    lines = [
        {"i": 0, "text": "Wait stop right now please", "start": 0.0, "end": 1.2},
        {"i": 1, "text": "Zero left", "start": 1.5, "end": 2.4},
        {"i": 2, "text": "No spoken tokens", "start": 2.4, "end": 2.6},
    ]
    words = [
        {"w": "Wait", "line": 0, "s": 0.05, "e": 0.30},
        {"w": "stop", "line": 0, "s": 0.35, "e": 0.70},
        {"w": "now", "line": 0, "s": 0.75, "e": 1.15},
        {"w": "Zero", "line": 1, "s": 1.55, "e": 2.30},
    ]
    script_lines = [
        {"text": "Wait stop right now please", "caps": "WAIT|STOP|RIGHT|NOW|PLEASE"},
        {"text": "Zero left", "caps": "*ZERO|LEFT"},
        {"text": "No spoken tokens", "caps": "SKIPPED|SAFELY"},
    ]
    caps = _run_build_captions(3.0, lines, words, script_lines)

    assert len(caps) == 7
    assert all(c["line"] in (0, 1) for c in caps)
    for idx, cap in enumerate(caps):
        assert cap["e"] > cap["s"], f"Caption {idx} has non-positive duration: {cap}"
        if idx > 0:
            assert cap["s"] > caps[idx - 1]["s"], f"Caption {idx} not monotonic: {caps[idx - 1]} -> {cap}"


def test_build_captions_rejects_stage_direction_tags():
    """Internal stage tags like BUS_INTERIOR or SHOCKED are sanitized back to spoken words."""
    lines = [{"i": 0, "text": "The bus stops here.", "start": 0.0, "end": 1.4}]
    words = [
        {"w": "The", "line": 0, "s": 0.05, "e": 0.25},
        {"w": "bus", "line": 0, "s": 0.26, "e": 0.60},
        {"w": "stops", "line": 0, "s": 0.61, "e": 1.00},
        {"w": "here.", "line": 0, "s": 1.01, "e": 1.35},
    ]
    caps = _run_build_captions(
        1.6,
        lines,
        words,
        [{"text": "The bus stops here.", "caps": "LEO | SHOCKED | BUS_INTERIOR"}],
    )
    rendered = " ".join(w["txt"] for c in caps for w in c["words"])
    assert "BUS_INTERIOR" not in rendered
    assert "SHOCKED" not in rendered
    assert "bus" in rendered.lower()


def test_build_captions_repeated_tail_word_does_not_strand_chunks():
    """A repeated word near the end of a line must leave tail chunks valid and distinct."""
    lines = [{"i": 0, "text": "We had zero food zero", "start": 0.0, "end": 2.0}]
    words = [
        {"w": "We", "line": 0, "s": 0.10, "e": 0.25},
        {"w": "had", "line": 0, "s": 0.26, "e": 0.45},
        {"w": "zero", "line": 0, "s": 0.46, "e": 0.85},
        {"w": "food", "line": 0, "s": 0.86, "e": 1.25},
        {"w": "zero", "line": 0, "s": 1.30, "e": 1.85},
    ]
    script_lines = [{"text": "We had zero food zero", "caps": "WE HAD|*ZERO FOOD|ZERO LEFT|AT ALL|ZERO"}]
    caps = _run_build_captions(2.2, lines, words, script_lines)

    assert len(caps) == 5
    for idx, cap in enumerate(caps):
        assert cap["e"] > cap["s"]
        if idx > 0:
            assert cap["s"] > caps[idx - 1]["s"]
    assert caps[1]["words"][0]["hi"] is True
    assert caps[1]["words"][0]["txt"] == "ZERO"
