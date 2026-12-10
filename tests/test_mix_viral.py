"""Offline tests for the viral SFX mix path in scripts/mix.py + fetch_sfx.sh.

No real ffmpeg / yt-dlp: subprocess is mocked and yt-dlp is a stub on PATH.
"""
import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parent.parent
MIX_PATH = ROOT / 'scripts' / 'mix.py'
FETCH_SCRIPT = ROOT / 'scripts' / 'fetch_sfx.sh'


def load_mix():
    spec = importlib.util.spec_from_file_location('mix_viral', MIX_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules['mix_viral'] = module
    spec.loader.exec_module(module)
    return module


mix = load_mix()


def _write(path: Path, data: bytes = b'audio') -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def build(cuts=(2.5, 5.0), twist=5.0, duration=10.0, bam='bam.mp3', huss='huss.mp3'):
    argv = mix.build_viral_mix_command(
        narration='narration.wav', bgm='bgm.mp3', bam=bam, huss=huss,
        output='out/mix.wav', duration=duration, major_cuts=cuts, twist=twist,
    )
    graph = argv[argv.index('-filter_complex') + 1]
    return argv, graph


# ---------- constants + builder ----------

def test_volume_constants():
    assert mix.BGM_VOLUME == 0.22
    assert mix.BAM_VOLUME == 0.85
    assert mix.HUSS_VOLUME == 1.0
    assert mix.SFX_FILES == ('bgm.mp3', 'bam.mp3', 'huss.mp3')


def test_bgm_looped_at_022():
    argv, graph = build()
    assert argv[0] == 'ffmpeg'
    loop_idx = argv.index('-stream_loop')
    assert argv[loop_idx + 1] == '-1'
    assert argv[loop_idx + 3] == 'bgm.mp3'  # -stream_loop -1 -i bgm.mp3
    assert 'volume=0.22' in graph
    assert 'atrim=0:10.000' in graph


def test_bam_085_with_adelay_per_major_cut():
    _, graph = build()
    assert graph.count('volume=0.85') == 2
    assert 'adelay=2500|2500' in graph
    assert 'adelay=5000|5000' in graph
    assert 'asplit=2' in graph


def test_huss_100_at_twist():
    _, graph = build(twist=5.0)
    assert 'volume=1.0' in graph
    assert '[huss]' in graph
    assert 'adelay=5000|5000' in graph


def test_mix_graph_amix_normalize0_and_limiter():
    argv, graph = build()
    assert 'amix=inputs=5:duration=first:dropout_transition=0:normalize=0' in graph
    assert 'alimiter=limit=0.89' in graph
    assert argv[-1] == 'out/mix.wav'
    assert argv[argv.index('-map') + 1] == '[out]'


def test_builder_omits_stingers_without_placements():
    argv, graph = build(cuts=(), twist=None)
    assert 'asplit' not in graph
    assert 'adelay' not in graph
    assert 'amix=inputs=2' in graph
    assert 'bam.mp3' not in argv and 'huss.mp3' not in argv


def test_builder_drops_cuts_at_or_after_duration():
    _, graph = build(cuts=(2.5, 10.0, 99.0), twist=99.0)
    assert graph.count('volume=0.85') == 1
    assert 'adelay=2500|2500' in graph
    assert 'volume=1.0' not in graph  # twist beyond duration -> no huss


def test_builder_rejects_non_positive_duration():
    with pytest.raises(ValueError):
        build(duration=0)


# ---------- cut/twist extraction ----------

def test_extract_explicit_major_cuts_twist_is_last():
    cuts, twist = mix.extract_major_cuts(
        {'duration': 10, 'major_cuts': [5.0, 2.5, 5.0],
         'cues': [{'type': 'whoosh', 't': 1.0}]})
    assert cuts == [2.5, 5.0]
    assert twist == 5.0


def test_extract_flagged_and_boom_cues():
    cuts, twist = mix.extract_major_cuts({'cues': [
        {'type': 'whoosh', 't': 1.0},
        {'type': 'scene_cut', 't': 3.0},
        {'type': 'vineboom', 't': 7.0},
        {'type': 'pop', 't': 8.0, 'major': True},
    ]})
    assert cuts == [3.0, 7.0, 8.0]
    assert twist == 8.0


def test_extract_boom_fallback_and_explicit_twist():
    cuts, twist = mix.extract_major_cuts(
        {'twist_at': 9.0, 'cues': [{'type': 'boom', 't': 4.0}, {'type': 'whoosh', 't': 1.0}]})
    assert cuts == [4.0]
    assert twist == 9.0


def test_extract_lines_fallback_boundaries():
    cuts, twist = mix.extract_major_cuts(
        {'cues': [{'type': 'whoosh', 't': 1.0}]},
        {'lines': [{'start': 0.0}, {'start': 3.2}, {'start': 6.5}]})
    assert cuts == [3.2, 6.5]  # t=0 opening excluded
    assert twist == 6.5


def test_extract_no_cuts_no_twist():
    assert mix.extract_major_cuts({'cues': []}) == ([], None)


# ---------- asset resolution ----------

def test_resolution_order_and_empty_file_skipped(tmp_path):
    repo_sfx = tmp_path / 'repo' / 'assets' / 'sfx'
    proj_sfx = tmp_path / 'proj' / 'assets' / 'sfx'
    env_sfx = tmp_path / 'envsfx'
    _write(repo_sfx / 'bgm.mp3')
    _write(proj_sfx / 'bgm.mp3')
    _write(proj_sfx / 'bam.mp3')
    _write(env_sfx / 'huss.mp3')
    _write(env_sfx / 'bgm.mp3', b'')  # empty -> not a hit, repo wins for bgm

    dirs = mix.sfx_search_dirs(project_dir=tmp_path / 'proj', repo_dir=tmp_path / 'repo',
                               env={'SFX_DIR': str(env_sfx)})
    assert dirs[0] == env_sfx
    assert dirs[1] == repo_sfx
    assert dirs[2] == proj_sfx
    assert dirs[3] == Path('assets') / 'sfx'

    present, missing = mix.find_sfx_assets(
        project_dir=tmp_path / 'proj', repo_dir=tmp_path / 'repo',
        env={'SFX_DIR': str(env_sfx)})
    assert missing == []
    assert present['bgm.mp3'] == repo_sfx / 'bgm.mp3'
    assert present['bam.mp3'] == proj_sfx / 'bam.mp3'
    assert present['huss.mp3'] == env_sfx / 'huss.mp3'


def test_missing_assets_reported(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    present, missing = mix.find_sfx_assets(
        project_dir=tmp_path / 'proj', repo_dir=tmp_path / 'repo', env={})
    assert present == {}
    assert missing == ['bgm.mp3', 'bam.mp3', 'huss.mp3']


# ---------- main(): viral path mocked, missing-assets fallback ----------

def _project(tmp_path: Path, with_assets: bool) -> Path:
    proj = tmp_path / 'proj'
    _write(proj / 'data' / 'narration.wav', b'wav-bytes')
    (proj / 'data' / 'cues.json').parent.mkdir(parents=True, exist_ok=True)
    (proj / 'data' / 'cues.json').write_text(
        '{"duration": 10.0, "cues": [{"type": "vineboom", "t": 2.5}, {"type": "boom", "t": 5.0}]}',
        encoding='utf-8')
    (proj / 'script.json').write_text('{}', encoding='utf-8')
    if with_assets:
        sfx = proj / 'assets' / 'sfx'
        for name in mix.SFX_FILES:
            _write(sfx / name)
    return proj


def test_main_viral_path_runs_one_ffmpeg_mix(tmp_path, monkeypatch):
    proj = _project(tmp_path, with_assets=True)
    monkeypatch.setenv('SFX_DIR', str(proj / 'assets' / 'sfx'))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(mix, 'P', proj)
    with patch.object(mix.subprocess, 'run') as run:
        run.return_value = subprocess.CompletedProcess(args=[], returncode=0)
        mix.main()
    run.assert_called_once()
    argv = run.call_args[0][0]
    assert run.call_args[1] == {'check': True}
    joined = ' '.join(argv)
    assert '-stream_loop' in joined and 'volume=0.22' in joined
    assert 'volume=0.85' in joined and 'adelay=2500|2500' in joined
    assert 'volume=1.0' in joined  # twist = last major cut (5.0)
    assert argv[-1] == str(proj / 'data' / 'mix.wav')


def test_main_missing_assets_falls_back_with_warning(tmp_path, monkeypatch, capsys):
    proj = _project(tmp_path, with_assets=False)
    empty_sfx = tmp_path / 'empty-sfx'
    empty_sfx.mkdir()
    monkeypatch.setenv('SFX_DIR', str(empty_sfx))
    monkeypatch.chdir(tmp_path)  # no ./assets/sfx here; repo assets/ absent too
    monkeypatch.setattr(mix, 'P', proj)
    with patch.object(mix.subprocess, 'run') as run:
        if mix.np is None:
            # Synthesized fallback needs numpy+scipy (absent in this env):
            # main must warn first, then fail clearly -- never viral ffmpeg.
            with pytest.raises(SystemExit, match='numpy and scipy'):
                mix.main()
        else:
            pytest.skip('synthesized fallback needs real numpy render; '
                        'warning branch covered by the no-numpy case')
    run.assert_not_called()
    err = capsys.readouterr().err
    assert 'missing SFX assets: bgm.mp3, bam.mp3, huss.mp3' in err
    assert mix.FETCH_SFX_CMD in err


# ---------- fetch_sfx.sh with stub yt-dlp ----------

STUB_YTDLP = '''#!/usr/bin/env python3
import os, sys
from pathlib import Path
with open(os.environ['YTDLP_LOG'], 'a', encoding='utf-8') as fh:
    fh.write(' '.join(sys.argv[1:]) + '\\n')
args = sys.argv[1:]
out = args[args.index('-o') + 1].replace('.%(ext)s', '.mp3')
p = Path(out)
p.parent.mkdir(parents=True, exist_ok=True)
p.write_bytes(b'stub-audio')
'''


def _stub_bin(tmp_path: Path) -> Path:
    bin_dir = tmp_path / 'bin'
    bin_dir.mkdir(parents=True, exist_ok=True)
    stub = bin_dir / 'yt-dlp'
    stub.write_text(STUB_YTDLP, encoding='utf-8')
    stub.chmod(0o755)
    return bin_dir


def _run_fetch(script: Path, env_extra: dict, log: Path) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.pop('SFX_DIR', None)
    env.update(env_extra)
    env['YTDLP_LOG'] = str(log)
    return subprocess.run(['bash', str(script)], capture_output=True, text=True, env=env, cwd=ROOT)


def test_fetch_downloads_then_skips_existing(tmp_path):
    # Copy script into a fake repo so the default <repo>/assets/sfx applies.
    fake_repo = tmp_path / 'repo'
    script = fake_repo / 'scripts' / 'fetch_sfx.sh'
    script.parent.mkdir(parents=True)
    script.write_bytes(FETCH_SCRIPT.read_bytes())
    script.chmod(0o755)
    log = tmp_path / 'ytdlp.log'
    env = {'PATH': f"{_stub_bin(tmp_path)}:{os.environ['PATH']}"}

    result = _run_fetch(script, env, log)
    assert result.returncode == 0, result.stderr
    sfx = fake_repo / 'assets' / 'sfx'
    for name in ('bgm.mp3', 'bam.mp3', 'huss.mp3'):
        assert (sfx / name).stat().st_size > 0
    logged = log.read_text(encoding='utf-8')
    assert 'bestaudio' in logged and 'mp3' in logged
    assert 'ytsearch1:Numbers TEMPOREX Instrumental' in logged
    assert 'ytsearch1:Vine Boom Sound Effect original' in logged
    assert 'ytsearch1:Huss Huss Huss sound effect' in logged
    assert log.read_text(encoding='utf-8').count('\n') == 3

    # Idempotent: second run skips everything, yt-dlp not called again.
    result2 = _run_fetch(script, env, log)
    assert result2.returncode == 0, result2.stderr
    assert 'skip' in result2.stdout
    assert log.read_text(encoding='utf-8').count('\n') == 3


def test_fetch_skip_existing_without_calling_ytdlp(tmp_path):
    fake_repo = tmp_path / 'repo'
    script = fake_repo / 'scripts' / 'fetch_sfx.sh'
    script.parent.mkdir(parents=True)
    script.write_bytes(FETCH_SCRIPT.read_bytes())
    for name in ('bgm.mp3', 'bam.mp3', 'huss.mp3'):
        _write(fake_repo / 'assets' / 'sfx' / name)
    log = tmp_path / 'ytdlp.log'
    env = {'PATH': f"{_stub_bin(tmp_path)}:{os.environ['PATH']}"}
    result = _run_fetch(script, env, log)
    assert result.returncode == 0, result.stderr
    assert not log.exists()


def test_fetch_missing_ytdlp_clear_error(tmp_path):
    empty_bin = tmp_path / 'empty-bin'
    empty_bin.mkdir()
    dest = tmp_path / 'sfx'
    log = tmp_path / 'ytdlp.log'
    # Minimal PATH (coreutils only, no yt-dlp anywhere) + SFX_DIR override.
    env = {'PATH': f"{empty_bin}:/usr/bin:/bin", 'SFX_DIR': str(dest)}
    result = _run_fetch(FETCH_SCRIPT, env, log)
    assert result.returncode != 0
    assert 'yt-dlp' in result.stderr
    assert 'not found' in result.stderr
