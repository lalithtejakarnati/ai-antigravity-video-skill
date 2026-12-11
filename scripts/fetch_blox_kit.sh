#!/usr/bin/env bash
# Fetch the blox-kit (BetaVersionHQ/beta-version-blox-studio) into ./blox-kit/.
#
# Idempotent: if ./blox-kit already exists the fetch is skipped, but the
# CI resolution/engine patch below is (re)applied either way.
# The kit is cloned to a temp dir, its kit/ payload copied to ./blox-kit/,
# and the temp clone deleted. The kit is never committed (see .gitignore).
#
# Usage: scripts/fetch_blox_kit.sh [target_dir]
#   target_dir defaults to "<repo-root>/blox-kit" (or $BLOX_KIT_DIR).
set -euo pipefail

REPO_URL="https://github.com/BetaVersionHQ/beta-version-blox-studio.git"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
TARGET="${1:-${BLOX_KIT_DIR:-${REPO_ROOT}/blox-kit}}"

apply_ci_patch() {
  # Upstream setup_render() hardcodes 1080x1920/30/EEVEE. Patch the fetched
  # copy (never committed) to honour BLOX_WIDTH/BLOX_HEIGHT/BLOX_FPS/
  # BLOX_ENGINE so Shorts and 16:9 long-form both render correctly in CI.
  python3 - "${TARGET}" <<'PY'
import re
import sys
from pathlib import Path

target = Path(sys.argv[1])
sets_py = target / "blox" / "sets.py"
if not sets_py.is_file():
    raise SystemExit(f"blox-kit CI patch: missing {sets_py}")
text = sets_py.read_text(encoding="utf-8")
patched = re.sub(
    r"scene\.render\.engine = .*",
    "scene.render.engine = (os.environ.get('BLOX_ENGINE') if os.environ.get('BLOX_ENGINE') in items else None) or ('BLENDER_EEVEE' if 'BLENDER_EEVEE' in items else 'BLENDER_EEVEE_NEXT')",
    text,
    count=1,
)
patched = re.sub(
    r"r\.resolution_x, r\.resolution_y, r\.resolution_percentage = .*",
    "r.resolution_x = int(os.environ.get('BLOX_WIDTH', '1080')); r.resolution_y = int(os.environ.get('BLOX_HEIGHT', '1920')); r.resolution_percentage = 100",
    patched,
    count=1,
)
patched = re.sub(
    r"r\.fps = 30\b",
    "r.fps = int(os.environ.get('BLOX_FPS', '30'))",
    patched,
    count=1,
)
if "if scene.render.engine == 'BLENDER_WORKBENCH':" not in patched:
    patched = patched.replace(
        "    ee = scene.eevee\n",
        "    if scene.render.engine == 'BLENDER_WORKBENCH':\n        return\n    ee = scene.eevee\n",
        1,
    )
if "BLOX_WIDTH" not in patched:
    raise SystemExit("blox-kit CI patch: upstream sets.py changed; resolution patch did not apply")
if patched != text:
    sets_py.write_text(patched, encoding="utf-8")
    print(f"blox-kit CI patch applied to {sets_py}", file=sys.stderr)

# Surface Blender errors in CI logs: upstream render_par.py sends renderer
# stderr to DEVNULL and run.py hides compile/render logs on failure, which
# made the 2026-12-10 CI failure (0 frames, no diagnostics) undebuggable.
run_py = target / "run.py"
if run_py.is_file():
    rtext = run_py.read_text(encoding="utf-8")
    old_sh = "    if r.returncode: sys.exit(f'failed ({r.returncode}) {log or \"\"}')"
    new_sh = (
        "    if r.returncode:\n"
        "        if log:\n"
        "            try: print(open(log, encoding='utf8', errors='replace').read()[-6000:])\n"
        "            except Exception: pass\n"
        "        sys.exit(f'failed ({r.returncode}) {log or \"\"}')"
    )
    if old_sh in rtext:
        run_py.write_text(rtext.replace(old_sh, new_sh, 1), encoding="utf-8")
        print(f"blox-kit CI patch applied to {run_py}", file=sys.stderr)

rp_py = target / "blox" / "render_par.py"
if rp_py.is_file():
    ptext = rp_py.read_text(encoding="utf-8")
    old_ps = (
        "ps = [subprocess.Popen(c, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT) for c in cmds]\n"
        "for p in ps: p.wait()\n"
    )
    new_ps = (
        "log_paths = [os.path.join(ep, f'render_proc{i}.log') for i in range(len(cmds))]\n"
        "log_files = [open(p, 'w') for p in log_paths]\n"
        "ps = [subprocess.Popen(c, stdout=log_files[i], stderr=subprocess.STDOUT) for i, c in enumerate(cmds)]\n"
        "rcs = [p.wait() for p in ps]\n"
        "for lf in log_files: lf.close()\n"
        "print('render returncodes', rcs)\n"
        "if any(rc != 0 for rc in rcs):\n"
        "    for lp in log_paths:\n"
        "        print('---', lp); print(open(lp, encoding='utf8', errors='replace').read()[-3000:])\n"
        "    sys.exit(3)\n"
    )
    if old_ps in ptext:
        rp_py.write_text(ptext.replace(old_ps, new_ps, 1), encoding="utf-8")
        print(f"blox-kit CI patch applied to {rp_py}", file=sys.stderr)

# Linux RAM detection: upstream free_gb() is Windows-only and falls back to
# 8 GB on Linux, forcing 1 render process. Read /proc/meminfo instead so CI
# runners (16 GB) use 2 parallel Blender processes.
if run_py.is_file():
    rtext = run_py.read_text(encoding="utf-8")
    if "MemAvailable" not in rtext and "def free_gb():" in rtext:
        rtext = rtext.replace(
            "def free_gb():\n    try:",
            "def free_gb():\n"
            "    try:\n"
            "        for line in open('/proc/meminfo'):\n"
            "            if line.startswith('MemAvailable:'): return int(line.split()[1]) / 1048576\n"
            "    except Exception: pass\n"
            "    try:",
            1,
        )
        run_py.write_text(rtext, encoding="utf-8")
        print(f"blox-kit CI patch applied to {run_py} (free_gb)", file=sys.stderr)

# Headless GL: EEVEE/Workbench frame rendering needs an OpenGL context;
# on display-less CI runners Blender dies instantly (0 frames). Wrap the
# render processes with xvfb-run when available.
if rp_py.is_file():
    ptext = rp_py.read_text(encoding="utf-8")
    if "XVFB" not in ptext:
        ptext = ptext.replace(
            "BL = os.environ.get('BLENDER') or 'blender'",
            "BL = os.environ.get('BLENDER') or 'blender'\nXVFB = ['/usr/bin/xvfb-run', '-a'] if os.path.exists('/usr/bin/xvfb-run') else []",
            1,
        )
        ptext = ptext.replace("cmds = [[BL, '-b', blend,", "cmds = [XVFB + [BL, '-b', blend,", 1)
        ptext = ptext.replace("cmds.append(args)", "cmds.append(XVFB + args)", 1)
        rp_py.write_text(ptext, encoding="utf-8")
        print(f"blox-kit CI patch applied to {rp_py} (xvfb)", file=sys.stderr)

# FPS from env: long-form renders at lower fps to fit CI time budgets.
_fps_new = "FPS = int(os.environ.get('BLOX_FPS', '30'))"
for _rel in ("run.py", "blox/compile.py"):
    _p = target / _rel
    if _p.is_file():
        _t = _p.read_text(encoding="utf-8")
        _t2 = re.sub(r"FPS = (?:30|int\(os\.environ\.get\('BLOX_FPS', '30'\)\))", _fps_new, _t, count=1)
        if _t2 != _t:
            _p.write_text(_t2, encoding="utf-8")
            print(f"blox-kit CI patch applied to {_p} (fps)", file=sys.stderr)
if rp_py.is_file():
    _t = rp_py.read_text(encoding="utf-8")
    if "BLOX_FPS" not in _t and "['dur'] * 30" in _t:
        rp_py.write_text(
            _t.replace("['dur'] * 30", "['dur'] * int(os.environ.get('BLOX_FPS', '30'))", 1),
            encoding="utf-8",
        )
        print(f"blox-kit CI patch applied to {rp_py} (fps)", file=sys.stderr)

# Parallelism: cpu//2 caps at 2 on 4-core runners; allow cpu-1 (MAX_PROCS caps).
# PER_PROC_GB 4.0 assumes 1 proc on ~8 GB runners; Workbench scene procs use
# ~2 GB, so allow 3 procs within the same memory budget.
if run_py.is_file():
    rtext = run_py.read_text(encoding="utf-8")
    if "PER_PROC_GB, MAX_PROCS = 4.0, 3" in rtext:
        run_py.write_text(
            rtext.replace("PER_PROC_GB, MAX_PROCS = 4.0, 3", "PER_PROC_GB, MAX_PROCS = 2.0, 3", 1),
            encoding="utf-8",
        )
        print(f"blox-kit CI patch applied to {run_py} (per-proc mem)", file=sys.stderr)
if run_py.is_file():
    rtext = run_py.read_text(encoding="utf-8")
    if "os.cpu_count() // 2" in rtext:
        run_py.write_text(
            rtext.replace("os.cpu_count() // 2", "max(1, (os.cpu_count() or 2) - 1)", 1),
            encoding="utf-8",
        )
        print(f"blox-kit CI patch applied to {run_py} (procs)", file=sys.stderr)

# CI-tuned parallelism: parallel llvmpipe Blender processes thrash/hang on
# 4-core runners (verified repeatedly 2026-12-10/11: >2-3h timeouts at
# 720p and 1080p with 2-3 procs). A single process is the only config that
# reliably completes in CI (~46 min per 40s Short at 1080p). Force 1 proc.
if run_py.is_file():
    rtext = run_py.read_text(encoding="utf-8")
    if "return 1  # CI-tuned-proven" not in rtext:
        rtext = re.sub(
            r"def procs\(\): return .*",
            "def procs(): return 1  # CI-tuned-proven: parallel llvmpipe procs thrash on 4-core runners",
            rtext,
            count=1,
        )
        run_py.write_text(rtext, encoding="utf-8")
        print(f"blox-kit CI patch applied to {run_py} (1-proc proven)", file=sys.stderr)
if rp_py.is_file():
    # NOTE: capping LP_NUM_THREADS throttled the single proven render
    # process to half the cores and caused 180m timeouts (2026-12-11).
    # The proven config uses llvmpipe's default threads with 1 proc.
    ptext = rp_py.read_text(encoding="utf-8")
    if "LP_NUM_THREADS" in ptext:
        ptext = ptext.replace(
            ", env={**os.environ, 'LP_NUM_THREADS': '2', 'OMP_NUM_THREADS': '2'}",
            "",
            1,
        )
        rp_py.write_text(ptext, encoding="utf-8")
        print(f"blox-kit CI patch applied to {rp_py} (lp threads removed)", file=sys.stderr)

# No third-party shirt branding: strip Beta Version chest/back/cap prints
# from characters (visible logo in close-ups looks like an ad in our videos).
chars_py = target / "blox" / "chars.py"
if chars_py.is_file():
    ctext = chars_py.read_text(encoding="utf-8")
    if "CI patch: no shirt prints" not in ctext:
        ctext = re.sub(
            r"    prints = \[\]\n    if not \(\{'tie', 'apron', 'cardigan'\} & set\(extras\)\):\n        prints\.append\(_print_plane\(name \+ '_print_chest'[^\n]*\n    prints\.append\(_print_plane\(name \+ '_print_back'[^\n]*\n",
            "    prints = []  # CI patch: no shirt prints (no third-party branding)\n",
            ctext,
            count=1,
        )
        ctext = ctext.replace(
            "    if spec.get('hair') == 'cap':",
            "    if spec.get('hair') == 'cap' and False:  # CI patch: no cap print",
            1,
        )
        chars_py.write_text(ctext, encoding="utf-8")
        print(f"blox-kit CI patch applied to {chars_py} (no shirt prints)", file=sys.stderr)

# Hide set/intro brand plates + posters (Beta Version wordmarks baked into
# Street/Library sets look like ads in our videos).
props_py = target / "blox" / "props.py"
if props_py.is_file():
    ptext2 = props_py.read_text(encoding="utf-8")
    if "CI patch: hide brand" not in ptext2:
        ptext2 = ptext2.replace(
            "    q['brand'] = 1\n",
            "    q['brand'] = 1; q.hide_render = True; q.hide_viewport = True  # CI patch: hide brand\n",
            1,
        )
        ptext2 = ptext2.replace(
            "        coll.objects.link(p)\n",
            "        coll.objects.link(p); p.hide_render = True; p.hide_viewport = True  # CI patch: hide brand plate\n",
            1,
        )
        props_py.write_text(ptext2, encoding="utf-8")
        print(f"blox-kit CI patch applied to {props_py} (hide brand)", file=sys.stderr)

# Surface compile.py failures: Blender exits 0 even when the script raises,
# so run.py would die reading the missing clash.txt with no diagnostics.
if run_py.is_file():
    rtext = run_py.read_text(encoding="utf-8")
    if "compile.py failed before writing clash.txt" not in rtext:
        _guard = (
            "        if not os.path.exists(s.p('clash.txt')):\n"
            "            print(open(s.p('compile.log'), encoding='utf8', errors='replace').read()[-6000:])\n"
            "            raise SystemExit('compile.py failed before writing clash.txt (see compile.log above)')\n"
        )
        _old = "        n = len([x for x in open(s.p('clash.txt'))"
        if _old in rtext:
            run_py.write_text(rtext.replace(_old, _guard + _old, 1), encoding="utf-8")
            print(f"blox-kit CI patch applied to {run_py} (compile log)", file=sys.stderr)
PY
}

if [ -d "${TARGET}" ]; then
  echo "blox-kit already present at ${TARGET} (skipping fetch)" >&2
  apply_ci_patch
  exit 0
fi

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "${TMP_DIR}"' EXIT

echo "Cloning ${REPO_URL} ..." >&2
git clone --depth 1 "${REPO_URL}" "${TMP_DIR}/repo"

if [ ! -d "${TMP_DIR}/repo/kit" ]; then
  echo "blox-kit: upstream repo has no kit/ directory; aborting" >&2
  exit 1
fi

mkdir -p "${TARGET}"
cp -R "${TMP_DIR}/repo/kit/." "${TARGET}/"
apply_ci_patch
echo "blox-kit fetched to ${TARGET}" >&2
