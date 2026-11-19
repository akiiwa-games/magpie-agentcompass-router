"""Regenerate test/fixtures/agentcompass-overlay-parity.json from AgentCompass's user-score overlay at a pinned commit.

    python -I -X utf8 test/fixtures/gen_overlay_parity.py [--repo <checkout>] [--commit <sha>] [--out <path>]

The checkout comes from --repo or the MAGPIE_AGENTCOMPASS_REPO environment variable; the commit from --commit,
MAGPIE_AGENTCOMPASS_COMMIT, or test/fixtures/agentcompass-pin.json. Nothing about any machine is written to the fixture.

For each user-score document below (none; a schema 3 table with names v0.7.0 resolved through aliases v0.7.1 removed, two names
that land on one row and a name with no row; schema 4 tables on rows with an operating point, a fixed effort and facets derived
from a larger row), `axis_scores.five_axis_overlay` with that document as the local layer is the reference: every model's cells
(value, value per effort, status, and per facet the measured efforts, `operating_point_floor` and what it `follows`), its scores,
its manual targets and `user_scores.applied_note` at every effort of `user_scores.EFFORTS` and at no effort (key `null`). The document with no local
layer is written whole; each other document only where a model's record differs from it. test/overlay-parity.test.mjs computes the
same with the JS port and compares. Reads AgentCompass only through `git archive <commit>`, never a working tree.
"""
import argparse
import atexit
import copy
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PIN = json.load(open(os.path.join(HERE, "agentcompass-pin.json"), encoding="utf-8"))

parser = argparse.ArgumentParser()
parser.add_argument("--repo", default=os.environ.get("MAGPIE_AGENTCOMPASS_REPO"))
parser.add_argument("--commit", default=os.environ.get("MAGPIE_AGENTCOMPASS_COMMIT", PIN["commit"]))
parser.add_argument("--out", default=os.path.join(HERE, "agentcompass-overlay-parity.json"))
args = parser.parse_args()
if not args.repo:
    sys.exit("pass --repo <AgentCompass checkout> or set MAGPIE_AGENTCOMPASS_REPO")

work = tempfile.mkdtemp(prefix="ac-overlay-")
atexit.register(shutil.rmtree, work, True)
archive = subprocess.run(
    ["git", "-C", args.repo, "archive", "--format=tar", args.commit, "skills/agent-compass"],
    check=True,
    capture_output=True,
).stdout
tarfile.open(fileobj=io.BytesIO(archive)).extractall(work, filter="data")
scripts = os.path.join(work, "skills/agent-compass/scripts")
references = os.path.join(work, "skills/agent-compass/references")
os.environ["ROUTER_LAUNCH_FAILURES"] = "off"
# The shipped references of the pinned commit, never a reference set fetched into the machine's state directory.
os.environ["AGENTCOMPASS_PUBLIC_DATA"] = "off"
# No state of the machine is read or written: the state directory is inside the scratch directory, removed at exit.
os.environ["ROUTER_STATE_DIR"] = os.path.join(work, "state")
sys.path.insert(0, scripts)
import accounts_override  # noqa: E402
import axis_scores  # noqa: E402
import user_scores  # noqa: E402

base = accounts_override.normalize(json.loads(open(os.path.join(references, "accounts.json"), encoding="utf-8-sig").read()))
NOTE_EFFORTS = [*user_scores.EFFORTS, None]
FACET_KEYS = ("value", "by_effort", "status", "measured_efforts", "operating_point_floor", "follows")


def entry(level, as_of):
    return {"level": level, "as_of": as_of}


DOCUMENTS = {
    "none": None,
    # A table plugin 0.3.0 kept (AgentCompass v0.7.0): released names move to the row v0.7.0 meant (`released_names.V0_7_0`);
    # `claude-opus-5` and `claude-opus-5-5` land on one row; `gemini-4-pro` and `gemini-4-ultra` both meant gemini-4-argon-high;
    # `no-such-model` resolves to no row and is kept and ignored.
    "schema_3": {
        "schema_version": 3,
        "scores": {
            "claude-opus-5-5": {"coding": entry(2.1, "2026-11-10"), "creativity": entry(2.2, "2026-11-10")},
            "anthropic/claude-opus-5": {"coding": entry(2.9, "2026-11-10"), "aesthetics.design": entry(1.7, "2026-11-10")},
            "gemini-4-pro": {"creativity": entry(2.5, "2026-11-10")},
            "gemini-4-ultra": {"coding.execution": entry(2.7, "2026-11-10")},
            "deepseek-flash": {"coding": entry(1.4, "2026-11-10")},
            "kimi-k3.1-pro-highspeed": {"tool_operation.responsiveness": entry(3.0, "2026-11-10")},
            "no-such-model": {"coding": entry(2.0, "2026-11-10")},
        },
    },
    # Scores on rows with a declared operating point and a fixed effort, above 3 and below 1, and a spelling of a row.
    "schema_4_rows": {
        "schema_version": 4,
        "scores": {
            "gpt-6-pro": {"coding": entry(1.2, "2026-11-19"), "creativity.creative_writing": entry(3.4, "2026-11-19")},
            "grok-bot": {"aesthetics": entry(2.5, "2026-11-19"), "tool_operation.responsiveness": entry(1.5, "2026-11-19")},
            "claude-sonnet-5-5": {"coding.execution": entry(1.1, "2026-11-19"), "tool_operation.responsiveness": entry(2.9, "2026-11-19")},
            "qwen3.8-max": {"coding": entry(3.3, "2026-11-19")},
            "deepseek-v4.1-flash-free": {"tool_operation": entry(2.2, "2026-11-19")},
            "openai/gpt-6-astra": {"aesthetics.design": entry(2.6, "2026-11-19")},
            "no-such-model": {"coding": entry(2.0, "2026-11-19")},
        },
    },
    # Scores on larger rows that facets of smaller rows are derived from, and on those smaller rows themselves.
    "schema_4_follow": {
        "schema_version": 4,
        "scores": {
            "glm-5.3": {"coding": entry(3.6, "2026-11-19"), "creativity": entry(0.5, "2026-11-19")},
            "glm-5.3-flashx": {"coding.faithfulness": entry(1.0, "2026-11-19")},
            "hy4": {"creativity": entry(3.5, "2026-11-19"), "tool_operation": entry(2.8, "2026-11-19"), "coding": entry(0.9, "2026-11-19")},
            "gpt-6-astra": {"coding": entry(3.9, "2026-11-19")},
            "gpt-6-pro": {"aesthetics": entry(0.4, "2026-11-19")},
            "claude-sonnet-5-5": {"coding.faithfulness": entry(0.8, "2026-11-19")},
        },
    },
    # Keys under `provider_names` (user_scores.resolve_model_key, score_layer): a moved name lands on the snapshot its maker
    # moved it to, and the row's own id wins over it for a target both hold, whichever comes first in the file; a repository id
    # lands on its own undated row; a provider-qualified key reads the maker's default, never the provider's declaration (an
    # `other_weights` pair, a provider's spelling of a row, a retired name: the last lands on no row and is kept and ignored).
    "schema_4_provider_names": {
        "schema_version": 4,
        "scores": {
            "deepseek-v4-pro-0813": {"coding": entry(2.4, "2026-11-19"), "creativity": entry(2.0, "2026-11-19")},
            "deepseek-v4-pro": {"coding": entry(1.3, "2026-11-19"), "tool_operation": entry(1.9, "2026-11-19")},
            "deepseek-ai/deepseek-v4-pro": {"aesthetics": entry(2.2, "2026-11-19")},
            "DeepSeek/DeepSeek-V4-Flash": {"tool_operation": entry(2.6, "2026-11-19"), "coding.execution": entry(1.6, "2026-11-19")},
            "deepseek-v4.1-flash-1017": {"tool_operation": entry(1.1, "2026-11-19")},
            "opencode/deepseek-v4-flash": {"creativity": entry(3.0, "2026-11-19")},
            "mistral/ministral-14b-2512": {"coding": entry(2.0, "2026-11-19")},
            "google/gemini-3.1-flash-lite-preview": {"coding": entry(2.0, "2026-11-19")},
        },
    },
}


def record(info):
    fa = info["five_axis"]
    categories = {}
    for cat, cell in (fa.get("categories") or {}).items():
        categories[cat] = {
            "value": cell.get("value"),
            "by_effort": cell.get("by_effort"),
            "status": cell.get("status"),
            "facets": {f: {k: fc.get(k) for k in FACET_KEYS} for f, fc in (cell.get("facets") or {}).items()},
        }
    notes = {}
    for effort in NOTE_EFFORTS:
        note = user_scores.applied_note(user_scores.applied_scores(fa, effort), effort)
        if note is not None:
            notes["null" if effort is None else effort] = note
    return {
        "categories": categories,
        "scores": fa.get("scores"),
        "manual": sorted((fa.get("manual_scores") or {}).keys()),
        "notes": notes,
    }


def overlay(local):
    table = axis_scores.five_axis_overlay(copy.deepcopy(base), read_local_state=False, local_scores=local)
    return {
        m: record(info)
        for m, info in table["models"].items()
        if isinstance(info, dict) and isinstance(info.get("five_axis"), dict)
    }


baseline = overlay(None)
upgraded = {}
changed = {}
for name, raw in DOCUMENTS.items():
    if raw is None:
        continue
    local = user_scores.validate_document(user_scores.upgrade_local_document(copy.deepcopy(raw)), expected_kind="user")
    upgraded[name] = local["scores"]
    models = overlay(local)
    assert set(models) == set(baseline), name
    changed[name] = {m: r for m, r in models.items() if r != baseline[m]}

fixture = {
    "source": {"repo": "AgentCompass", "commit": args.commit, "file": "skills/agent-compass/scripts/axis_scores.py"},
    "note_efforts": NOTE_EFFORTS,
    "documents": DOCUMENTS,
    "upgraded": upgraded,
    "baseline": baseline,
    "changed": changed,
}
with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
    # Key order is kept: entries of a schema 3 table that meet on one row merge in file order.
    json.dump(fixture, fh, ensure_ascii=False, separators=(",", ":"))
print(f"{len(baseline)} models, " + ", ".join(f"{n}: {len(c)} changed" for n, c in changed.items()) + f" -> {args.out}")
