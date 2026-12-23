"""Regenerate test/fixtures/agentcompass-routing-parity.json from AgentCompass's allocator.py at a pinned commit.

    python -I -X utf8 test/fixtures/gen_routing_parity.py [--repo <checkout>] [--commit <sha>] [--sample N] [--out <path>]

The checkout comes from --repo or the MAGPIE_AGENTCOMPASS_REPO environment variable; the commit from --commit,
MAGPIE_AGENTCOMPASS_COMMIT, or test/fixtures/agentcompass-pin.json. Nothing about any machine is written to the pin.

The grid crosses model spellings, effort subsets, how the user pins, and task profiles (the 11 work kinds at each depth, a second
kind, access, image input, fast, hours, the task count, and explicit demands beside the projected ones). Both sides get the same explicit bundles and the same profile, no usage and
no local state; `allocator.plan` is the reference. test/routing-parity.test.mjs routes each row with the JS port and compares
the winner and its score. Beside the grid: names read by `model_resolution.resolve_model` (multi-slash spellings, endpoints
whose ids differ, a constructed table), Magpie list ids read through `expand_host_providers` (`host_rows`), row keys bound to
quota windows as they are (`window_rows`), and named models over pools of several providers with a filter on one bundle, in both
orders (`pin_rows`: the winner and the bundles `account_fleet.pin_matching_bundles` names), a chain's worker under each pin of
those pools (`hold_rows`: whether the resume stays, the pin not moving it, allocator.plan's `pin_moved`, and it able to run), accounts of one provider named by their
account id (`seat_rows`), and the malformed-name check on the round-5 review's fuzz corpus and on values that are not text
(`pin_names`: whether a value is a pin at all, `task_intake.named_pin`, and `model_pin_problem`'s sentence; `pin_refusals`: what
`plan` answers for each as `constraints.model` and as `constraints.bundle`). Without --sample the whole grid is
written, for a local report; the committed fixture is a sample.
Reads AgentCompass only through `git archive <commit>`, never a working tree.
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
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
PIN = json.load(open(os.path.join(HERE, "agentcompass-pin.json"), encoding="utf-8"))

parser = argparse.ArgumentParser()
parser.add_argument("--repo", default=os.environ.get("MAGPIE_AGENTCOMPASS_REPO"))
parser.add_argument("--commit", default=os.environ.get("MAGPIE_AGENTCOMPASS_COMMIT", PIN["commit"]))
parser.add_argument("--sample", type=int, default=1)
parser.add_argument("--out", default=os.path.join(HERE, "agentcompass-routing-parity.json"))
args = parser.parse_args()
if not args.repo:
    sys.exit("pass --repo <AgentCompass checkout> or set MAGPIE_AGENTCOMPASS_REPO")

work = tempfile.mkdtemp(prefix="ac-parity-")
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
import allocator  # noqa: E402
import account_fleet  # noqa: E402
import axis_scores  # noqa: E402
import user_scores  # noqa: E402
import task_intake  # noqa: E402
import quota_pools  # noqa: E402
from capability_catalog import compose  # noqa: E402

base = accounts_override.normalize(json.loads(open(os.path.join(references, "accounts.json"), encoding="utf-8-sig").read()))
capabilities = compose(base)
dispatch = base.get("dispatch_efforts") or {}
NOW = datetime(2026, 11, 7, tzinfo=timezone.utc)

MODEL_KEYS = [k for k, v in base["models"].items() if isinstance(v, dict) and k != "basis"]
SPELLINGS = MODEL_KEYS + [
    "claude-opus-5-5-20261001", "claude-opus-4-6@20250514", "gpt-6-astra-preview", "gpt-6.1-sol-latest",
    "openrouter/anthropic/claude-opus-4-6:free", "OpenAI/GPT-6-Astra-Latest", "CLAUDE-OPUS-5-5",
    "claude-opus-9", "claude-sonnet-6", "gpt-6.2-sol-preview", "gemini-4-pro-exp", "grok-4-fast",
    "deepseek-r2-preview", "minimax-m4", "glm-6-flash", "claude-opus-5-5[1m]", "gpt-5.4",
    "o4-mini-2025-04-16", "totally-unknown-model", "gpt-6-astra-medium", "claude-opus-5-5-medium", "gemini-2.5-pro",
    # provider_names (model_resolution.resolve_model): names under a maker's default, plain, as a Magpie preset or a Cindy
    # harness lists them (`<provider>/<name>`) and decorated; a repository id; a provider's declared spelling of a row; a retired
    # pair and `other_weights` pairs (no row on that provider: out of automatic routing, launched when named).
    "deepseek-v4-pro", "deepseek-v4-flash", "deepseek-v4.1-flash", "deepseek/deepseek-v4-pro", "openrouter/deepseek/deepseek-v4-pro",
    "DeepSeek-V4-Pro-high", "deepseek-v4-flash-latest", "deepseek-ai/DeepSeek-V4-Pro", "siliconflow/deepseek-ai/DeepSeek-V4-Pro",
    "mistral/ministral-14b-2512", "google/gemini-3.1-flash-lite-preview", "opencode/deepseek-v4-flash", "vivgrid/deepseek-v4-flash-high",
    # `<preset>/<publisher>/<model>` (model_resolution.slash_suffixes): the full id, then what follows each `/`, then the last segment.
    "google-vertex/openai/gpt-oss-120b-maas", "google-vertex/deepseek-ai/deepseek-v4.1-flash-maas", "google-vertex/openai/gpt-oss-120b-maas-high",
]
# `default` alone is a model listed with no levels (its one configuration, audit/gateway_coverage.py); `none`, `minimal` and `ultra`
# are the efforts off the panel's measured scale. The last subset is also the whole-catalog row's.
EFFORT_SUBSETS = [
    ["high"], ["low", "high"], ["medium", "high", "xhigh"], ["default"], ["none", "minimal", "high", "ultra"],
    ["low", "medium", "high", "xhigh", "max"],
]
POOLS = [
    ["claude-opus-5-5", "claude-sonnet-5-5", "gpt-6-astra", "gpt-6.1-sol"],
    ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5", "claude-fable-5-1"],
    ["gpt-6-astra", "gpt-6.1-sol", "gpt-6.1-terra", "gpt-6-luna"],
    ["gemini-4-argon-high", "gemini-3.8-flash-high", "grok-4.7", "deepseek-v4-pro"],
    ["claude-opus-5-5-20261001", "gpt-6-astra-preview", "gemini-4-pro-exp", "claude-opus-9"],
    ["claude-sonnet-5-5", "gpt-6.1-sol", "gemini-3.8-flash-high", "kimi-k3.1-pro", "glm-5.3", "qwen3.8-max"],
    ["grok-bot", "gpt-6-pro", "claude-opus-5-5", "gpt-6-luna"],
    ["deepseek-v4.1-flash-free", "glm-5.3-flash-free", "minimax-m3.1-flash", "mimo-v2.6-flash-free"],
    ["gpt-6-luna", "gemini-3.8-flash-high"],
    # A family row beside the model it folds to, each pinned in turn: it is another model.
    ["claude-opus-5-5", "claude-opus-9"],
    ["claude-opus-9", "claude-opus-5-5"],
    # A pair with no row on its provider first (pinned in turn), beside the row the same name is elsewhere; a moved name beside
    # the snapshot it reads and the repository id of the weights it served before.
    ["opencode/deepseek-v4-flash", "deepseek/deepseek-v4-flash", "deepseek-v4.1-flash-1017", "gpt-6-luna"],
    ["google/gemini-3.1-flash-lite-preview", "gemini-3.1-flash-lite", "mistral/ministral-8b-2512", "deepseek-v4-pro"],
    ["deepseek-v4-pro", "deepseek-v4-pro-0813", "deepseek-ai/DeepSeek-V4-Pro", "vivgrid/deepseek-v4-flash"],
]
EVERY_ROW = list(MODEL_KEYS)
KINDS = list(task_intake.WORK_KINDS)
BASE = {"work_kind": "code_implementation", "primary_level": 2, "secondary_kind": "none", "secondary_level": 0,
        "access": "write", "needs_repo_files": False, "local_only": False, "needs_visual": False, "wants_fast": False,
        "expected_hours": 1.0, "task_count": "1"}


def shape(demand=None, **changes):
    out = {**BASE, **changes}
    if demand is not None:
        out["axis_demand"] = demand
    return out


# Without `demand` the profile's axis_demand is projected from its kinds and levels (task_intake.project_axis_demand); with
# it the demand stands as given. A shape a kind contradicts (code_audit with write, a kind beside itself) is not routed.
SHAPES = {
    "routine": shape(primary_level=1, access="read-only"),
    "standard": shape(),
    "deep": shape(primary_level=3, expected_hours=4.0),
    "review": shape(access="read-only"),
    "composite": shape(secondary_kind="creative_ideation", secondary_level=2),
    "composite_gui": shape(secondary_kind="gui_control", secondary_level=2, needs_visual=True),
    "visual": shape(needs_visual=True),
    "local": shape(local_only=True),
    "repo": shape(needs_repo_files=True),
    "fast": shape(wants_fast=True, expected_hours=0.25),
    "relaxed": shape(expected_hours=12.0),
    "multi": shape(task_count="2"),
    "frontier": shape({"creativity": 3, "coding": 3, "aesthetics": 1, "tool_operation": 1}, primary_level=3, expected_hours=8.0),
    "aesthetic": shape({"creativity": 1, "coding": 2, "aesthetics": 3, "tool_operation": 0}),
    "tools": shape({"creativity": 0, "coding": 1, "aesthetics": 0, "tool_operation": 2}),
}
SHAPE_NAMES = list(SHAPES)
PROFILES = []
for kind in KINDS:
    for name in SHAPE_NAMES:
        PROFILES.append({**SHAPES[name], "work_kind": kind})
# One representative of each shape for the single-model grid, the standard kind only.
SINGLE_MODEL_PROFILES = [i for i, p in enumerate(PROFILES) if p["work_kind"] == "code_implementation"]
PIN_MODES = ["none", "model", "model+effort", "model:effort"]  # none / the model / the model and an effort / `model:effort`.


def own_provider(name):
    # A real launch provider for the model; a gateway, with no dispatch row, otherwise.
    key = account_fleet.row_key(name, base)
    return next((p for p, table in dispatch.items() if key in table), "openrouter")


def make_bundles(models, efforts):
    out = {}
    for name in models:
        provider = own_provider(name)
        for effort in efforts:
            out[f"{name}:{effort}"] = {"provider": provider, "model": name, "effort": effort}
    return out


def account_spec(bundles):
    accounts = {}
    for bundle_id, bundle in bundles.items():
        spec = accounts.setdefault(bundle["provider"], {"family": None, "billing": "subscription", "verified": True,
                                                         "unmetered": True, "windows": {}, "capacity_usd": {}, "bundles": {}})
        spec["bundles"][bundle_id] = bundle
    return {**base, "accounts": accounts}


def valid(profile):
    try:
        task_intake.normalize_task({"objective": "parity", "profile": profile}, base["scoring"], capabilities, base)
    except Exception as err:  # noqa: BLE001
        if os.environ.get('PARITY_DEBUG'):
            print('invalid profile:', err, file=sys.stderr)
        return False
    return True


def route(bundles, profile, pin, pin_model, pin_effort):
    task_raw = {"objective": "parity", "profile": profile, "expected_hours": profile["expected_hours"]}
    if pin == "model":
        task_raw["constraints"] = {"model": pin_model}
    elif pin == "model+effort":
        task_raw["constraints"] = {"model": pin_model, "effort": pin_effort}
    elif pin == "model:effort":
        task_raw["constraints"] = {"model": f"{pin_model}:{pin_effort}"}
    accounts = account_spec(bundles)
    result = allocator.plan(task_raw, {"accounts": {}}, NOW, unavailable=(), accounts=accounts, overrides=[],
                            host_policy_config={"allowed_accounts": list(accounts["accounts"])}, read_local_state=False)
    if result.get("choice") in (None, "none"):
        return None
    top = next(c for c in result["ranking"] if c["id"] == result["choice"])
    return [top["bundle"]["model"], top["bundle"].get("effort"), top["score"]]


rows = []
seen = 0
VALID = {}


def emit(pool_ref, subset, profile_index, pin, models):
    global seen
    if profile_index not in VALID:
        VALID[profile_index] = valid(PROFILES[profile_index])
    if not VALID[profile_index]:
        return
    seen += 1
    if (seen - 1) % args.sample:
        return
    bundles = make_bundles(models, EFFORT_SUBSETS[subset])
    pin_model = models[0]
    pin_effort = EFFORT_SUBSETS[subset][0]
    try:
        result = route(bundles, PROFILES[profile_index], PIN_MODES[pin], pin_model, pin_effort)
    except Exception as err:  # noqa: BLE001 - a refusal is a result to compare, not a crash of the generator
        result = ["!" + type(err).__name__, None, None]
    rows.append([pool_ref, subset, profile_index, pin, result])


for spelling_index, spelling in enumerate(SPELLINGS):
    for subset in range(len(EFFORT_SUBSETS)):
        for pin in range(len(PIN_MODES)):
            for profile_index in SINGLE_MODEL_PROFILES:
                emit(spelling_index, subset, profile_index, pin, [spelling])
for pool_index, pool in enumerate(POOLS):
    for subset in range(len(EFFORT_SUBSETS)):
        for pin in range(len(PIN_MODES)):
            for profile_index in range(len(PROFILES)):
                emit(len(SPELLINGS) + pool_index, subset, profile_index, pin, pool)
# The whole catalog at every effort, unpinned: what the default pool of a gateway would pick from.
for profile_index in range(len(PROFILES)):
    emit(len(SPELLINGS) + len(POOLS), len(EFFORT_SUBSETS) - 1, profile_index, 0, EVERY_ROW)

# Bare names on a provider: a pool entry with no effort, as a gateway user writes it. The launch table decides what a provider offers
# (`account_fleet.dispatch_allowed_efforts`): the listed efforts when it lists the model, nothing when it has a table that does not
# list it (one row with no effort of its own), and, with no table at all (a gateway), the efforts the data times. Each case puts
# every catalog model on one provider; both sides get the same rows (Python spells out the efforts the table or the data gives).
BARE_PROVIDERS = ["claude", "codex", "grok", "pi", "opencode", "omp", "antigravity-resilient", "antigravity", "claude-2", "openrouter"]
scored = axis_scores.five_axis_overlay(copy.deepcopy(base), read_local_state=False)


def timed_efforts(name):
    key = account_fleet.row_key(name, base)
    by_effort = ((((scored["models"].get(key) or {}).get("five_axis") or {}).get("duration") or {}).get("by_effort") or {})
    return [e for e in user_scores.EFFORTS if e in by_effort]


def bare_bundles(provider, models):
    out = {}
    for name in models:
        allowed = account_fleet.dispatch_allowed_efforts({"provider": provider, "model": name}, base, name)
        fixed = bool(((scored["models"].get(account_fleet.row_key(name, base)) or {}).get("fixed_effort")))
        if fixed or (allowed is not None and len(allowed) == 0):
            out[name] = {"provider": provider, "model": name}
            continue
        efforts = [e for e in user_scores.EFFORTS if e in (allowed if allowed is not None else timed_efforts(name))]
        if not efforts:
            out[name] = {"provider": provider, "model": name}
        for effort in efforts:
            out[f"{name}:{effort}"] = {"provider": provider, "model": name, "effort": effort}
    return out


bare_rows = []
for case, provider in enumerate(BARE_PROVIDERS):
    bundles = bare_bundles(provider, EVERY_ROW)
    for profile_index in SINGLE_MODEL_PROFILES:
        if not VALID.get(profile_index, valid(PROFILES[profile_index])):
            continue
        for pin_model in (None, EVERY_ROW[(profile_index * 7 + case) % len(EVERY_ROW)]):
            try:
                result = route(bundles, PROFILES[profile_index], "none" if pin_model is None else "model", pin_model, None)
            except Exception as err:  # noqa: BLE001
                result = ["!" + type(err).__name__, None, None]
            bare_rows.append([case, profile_index, pin_model, result])

# Resolution itself (model_resolution.resolve_model) for names on the endpoints a caller knows serve them, against the shipped
# provider_names table and against a constructed one (both sides read the table from the fixture) whose providers declare one
# name differently, which no shipped declaration does: `conflict`. On the shipped table each case also gives row_key (no
# endpoint, as a bundle's model is read), the model a name is on its endpoints as a value read again later (the spelling
# auto_bundles.default_profile gives a bundle for a row a provider declares whose id reads another row, and for a name with no
# row there; else account_fleet.stored_form's: the key when it reads back to itself, else the name as given; a family guess or
# an unknown name is its own model) and the row a score keyed by the name lands on (user_scores.resolve_model_key).
from model_resolution import DIRECT_SOURCES, PROVIDER_NAME_STATUSES, family_patterns, provider_name_table, resolve_model  # noqa: E402

CONSTRUCTED = copy.deepcopy(provider_name_table(base))
CONSTRUCTED["rows"].setdefault("alpha", {})["deepseek-v4-pro"] = {"model": "deepseek-v4-pro-0813"}
CONSTRUCTED["rows"].setdefault("beta", {})["deepseek-v4-pro"] = {"model": "deepseek-v4-pro"}
CONSTRUCTED["rows"].setdefault("gamma", {})["deepseek-v4-pro"] = {"model": "deepseek-v4-pro-0813"}
CONSTRUCTED["rows"].setdefault("delta", {})["deepseek-v4-pro"] = {"model": None, "status": "retired"}
RESOLUTION_NAMES = [
    "deepseek-v4-pro", "DeepSeek-V4-Pro", "deepseek-v4-pro-high", "deepseek-v4-pro:max", "deepseek-v4-pro-latest", "deepseek-v4-pro-20260813",
    "deepseek-v4-flash", "deepseek-v4.1-flash", "deepseek-v4.1-flash-preview", "deepseek/deepseek-v4-pro", "openrouter/deepseek/deepseek-v4-pro",
    "deepseek-ai/DeepSeek-V4-Pro", "deepseek-ai/deepseek-v4-flash", "siliconflow/deepseek-ai/DeepSeek-V4-Pro", "nvidia/deepseek-ai/deepseek-v4.1-flash",
    "deepseek-v4-pro-0813", "deepseek-v4.1-flash-1017", "opencode/deepseek-v4-flash", "OpenCode/DeepSeek-V4-Flash", "vivgrid/deepseek-v4-flash-high",
    "google/gemini-3.1-flash-lite-preview", "gemini-3.1-flash-lite-preview", "Google/Gemini-3.1-Flash-Lite-Preview:low", "mistral/ministral-14b-2512",
    "mistral/Ministral-3B-2512", "ministral-8b-2512", "claude-opus-5-5", "claude-opus-9", "totally-unknown-model",
    "google-vertex/openai/gpt-oss-120b-maas", "openai/gpt-oss-120b-maas", "Google-Vertex/OpenAI/GPT-OSS-120B-MAAS:high",
    "google-vertex/deepseek-ai/deepseek-v4.1-flash-maas-latest", "opencode-zen/deepseek-v4-flash", "opencode/opencode/deepseek-v4-flash",
]
RESOLUTION_ENDPOINTS = [[], ["deepseek"], ["opencode"], ["vivgrid"], ["Google"], ["mistral"], ["opencode", "vivgrid"], ["opencode", "deepseek"],
                        ["alpha", "beta"], ["beta", "alpha"], ["alpha", "gamma"], ["alpha", "delta"], ["google-vertex"], ["opencode-zen"]]
TABLES = {"shipped": provider_name_table(base), "constructed": CONSTRUCTED}


def resolved_on(name, endpoints, table):
    try:
        r = resolve_model(name, base["models"], base.get("aliases") or {}, family_patterns(base), table, tuple(endpoints))
    except Exception as err:  # noqa: BLE001 - a refusal is a result to compare
        return ["!" + type(err).__name__]
    out = [r["key"], r["source"], r["provider"], r["effort"], r["bare"]]
    if table is TABLES["shipped"]:
        own = (f"{r['provider']}/{r['bare']}" if r["source"] in PROVIDER_NAME_STATUSES
               else f"{r['provider']}/{account_fleet.model_leaf(name)}").lower()
        reads_back = r["key"] is not None and account_fleet.canonical(r["key"], base) == r["key"]
        if r["source"] in PROVIDER_NAME_STATUSES:
            stored = own
        elif r["source"] not in DIRECT_SOURCES or r["key"] is None:
            stored = name
        elif reads_back:
            stored = r["key"]
        else:
            stored = own if r["source"] == "provider" else account_fleet.split_model_effort(name)[0]
        out += [account_fleet.row_key(name, base), stored, user_scores.resolve_model_key(name, base)]
    return out


resolution = [[t, n, list(e), resolved_on(n, e, TABLES[t])] for t in TABLES for n in RESOLUTION_NAMES for e in RESOLUTION_ENDPOINTS]

# Magpie list ids `<preset>/<model>` (gateway.go modelObject). Where a Magpie preset id is held, model_resolution.expand_host_providers
# replaces it by the models.dev catalogs `provider_names.host_providers.magpie` maps it to (auto_bundles.endpoint_providers on a
# Magpie account); the same text with no endpoint reads its prefix as a provider (`plain`), and an account of another host whose
# provider id is the same reads the preset id itself (`same_id`). Each: [key, source, provider, effort, bare].
from model_resolution import expand_host_providers  # noqa: E402

HOST_NAMES = ["opencode-zen/deepseek-v4-flash", "opencode-zen/DeepSeek-V4-Flash-high", "opencode-zen/deepseek-v4-flash:max",
              "opencode-zen/deepseek-v4-pro", "opencode-zen/deepseek-ai/DeepSeek-V4-Pro", "together/deepseek-ai/DeepSeek-V4-Pro",
              "moonshot/kimi-k3.1-pro", "qwen/qwen3.8-max", "xiaomi/mimo-v2.6-flash-free", "google-vertex/openai/gpt-oss-120b-maas",
              "opencode/deepseek-v4-flash", "deepseek/deepseek-v4-pro"]


def plain_on(name, endpoints):
    try:
        r = resolve_model(name, base["models"], base.get("aliases") or {}, family_patterns(base), TABLES["shipped"], tuple(endpoints))
    except Exception as err:  # noqa: BLE001
        return ["!" + type(err).__name__]
    return [r["key"], r["source"], r["provider"], r["effort"], r["bare"]]


host_rows = []
for name in HOST_NAMES:
    preset, rest = name.split("/", 1)
    served = list(expand_host_providers([preset], "magpie", base))
    magpie = plain_on(rest, served) if served != [preset] else plain_on(name, [])
    host_rows.append([name, served, magpie, plain_on(name, []), plain_on(rest, [preset])])

# A resolved row key is never read again as a name (account_fleet.row_spec; quota_pools.applicable_windows binds the row directly when
# given a row key): each row id that is also a declared name (a moved name's undated row) against windows scoped to it, to the snapshot
# its name reads, and to neither.
MOVED_ROWS = sorted(k for k in TABLES["shipped"]["defaults"] if k in base["models"])
window_rows = []
for key in MOVED_ROWS:
    snapshot = TABLES["shipped"]["defaults"][key]["model"]
    spec = {"windows": {"own": {"hours": 168, "models": [key]}, "snapshot": {"hours": 168, "models": [snapshot]}, "any": {"hours": 168}}}
    found = [wid for wid, _, _ in quota_pools.applicable_windows(spec, key, {"windows": []}, None, base)]
    window_rows.append([key, spec, found])

# Named models over a pool of several providers (account_fleet.pin_pool -> pin_matching_bundles; candidate_eval.pin_matched_ids): the
# pool is every bundle before any filter, a name names the bundles of its row as each reads names, and the filters apply to the named
# bundles only (owner, 2026-11-20): a bare name names its row on every account, a prefix `P/` is obeyed (the bundles `P` names, never
# replaced when they cannot run), a prefix that names nothing in the pool is dropped and the rest read again from the start, and a
# Magpie preset id (`_presets`) is a prefix that names its bundles. Each pool is routed in both orders. A filter is one of:
# `disabled` (the user's checkbox), `discovery_unavailable`, `unavailable` (marked by the parent), `other_effort` (the bundle offers
# only another effort than the one named). Of the states that keep a named bundle from running, host policy and holds are not in the
# grid (the port has neither: its pool is the host's list, and it reads none of the launcher's records), nor an exhausted window (the
# grid routes with no usage; the port's own tests cover it). Each row: [pool, filter, filtered bundle, order, pin, result, named ids].
B = lambda bid, provider, model, **extra: {"id": bid, "provider": provider, "model": model, "effort": "high", **extra}
PIN_POOLS = {
    # a no-row pair beside the scored name
    "no_row": [B("oc", "opencode", "opencode/deepseek-v4-flash"), B("ds", "deepseek", "deepseek/deepseek-v4-flash")],
    # a repository id beside the moved bare name, and the snapshot it reads
    "repository": [B("repo", "codex", "deepseek-ai/DeepSeek-V4-Pro"), B("bare", "claude", "deepseek-v4-pro"),
                   B("snap", "pi", "deepseek-v4-pro-0813")],
    # two unmeasured `vendor/name` pairs
    "unmeasured": [B("va", "vendor-a", "vendor-a/novel-unmeasured"), B("vb", "vendor-b", "vendor-b/novel-unmeasured")],
    # one row under two spellings on two providers
    "one_row": [B("dsp", "deepseek", "deepseek/deepseek-v4-pro"), B("snap", "pi", "deepseek-v4-pro-0813")],
    # a bare moved name on a serving endpoint (a derived bundle keeps the provider's qualified name and the name as listed)
    "endpoint": [B("ep", "opencode", "opencode/deepseek-v4-flash", launch_model="deepseek-v4-flash", _served=["opencode"]),
                 B("ds", "deepseek", "deepseek-v4.1-flash-1017", launch_model="deepseek/deepseek-v4-flash")],
    # `<preset>/<publisher>/<model>` beside the row it reads
    "slash": [B("gv", "google-vertex", "google-vertex/openai/gpt-oss-120b-maas"), B("oss", "codex", "gpt-oss-120b")],
    # one row on two accounts, bare on one and `<maker>/<model>` on the other
    "accounts": [B("a", "codex", "gpt-6.1-sol"), B("b", "pi", "openai/gpt-6.1-sol")],
    # a Magpie preset whose id is not the catalog it serves (the unexpanded id kept beside the catalog), beside the maker's own
    "preset": [B("oz", "magpie", "opencode/deepseek-v4-flash", launch_model="deepseek-v4-flash", _served=["opencode"],
                 _presets=["opencode-zen"]), B("ds", "deepseek", "deepseek/deepseek-v4-flash")],
}
PIN_TEXTS = {
    "no_row": ["opencode/deepseek-v4-flash", "OpenCode/DeepSeek-V4-Flash", "opencode/deepseek-v4-flash:high", "opencode/deepseek-v4-flash-high",
               "deepseek/deepseek-v4-flash", "deepseek-v4-flash", "deepseek-v4-flash-high", "deepseek-v4.1-flash-1017"],
    "repository": ["deepseek-ai/DeepSeek-V4-Pro", "DeepSeek-AI/DeepSeek-V4-Pro-high", "deepseek-ai/deepseek-v4-pro:high", "deepseek-v4-pro",
                   "deepseek-v4-pro:high", "deepseek-v4-pro-0813", "deepseek/deepseek-v4-pro"],
    "unmeasured": ["vendor-a/novel-unmeasured", "Vendor-A/Novel-Unmeasured:high", "vendor-a/novel-unmeasured-high", "novel-unmeasured",
                   "openai/novel-unmeasured"],
    "one_row": ["deepseek/deepseek-v4-pro", "deepseek-v4-pro-0813", "deepseek-v4-pro-0813:high"],
    "endpoint": ["deepseek-v4-flash", "DeepSeek-V4-Flash:high", "deepseek-v4-flash-high", "opencode/deepseek-v4-flash",
                 "deepseek/deepseek-v4-flash", "deepseek-v4.1-flash-1017"],
    "slash": ["google-vertex/openai/gpt-oss-120b-maas", "openai/gpt-oss-120b-maas", "gpt-oss-120b", "gpt-oss-120b-maas:high",
              "google-vertex/openai/gpt-oss-120b-maas-high", "vendorx/google-vertex/openai/gpt-oss-120b-maas", "codex/openai/gpt-oss-120b"],
    "accounts": ["gpt-6.1-sol", "GPT-6.1-Sol:high", "openai/gpt-6.1-sol", "codex/gpt-6.1-sol", "pi/gpt-6.1-sol:high", "vendorx/gpt-6.1-sol",
                 "vendorx/codex/gpt-6.1-sol", "vendorx/vendory/gpt-6.1-sol", "claude/gpt-6.1-sol", "codex/gpt-6.1-astra"],
    "preset": ["opencode-zen/deepseek-v4-flash", "OpenCode-Zen/deepseek-v4-flash:high", "opencode/deepseek-v4-flash", "deepseek-v4-flash",
               "deepseek/deepseek-v4-flash", "magpie/deepseek-v4-flash", "vendorx/opencode-zen/deepseek-v4-flash", "opencode-zen/deepseek-v4-pro"],
}
# Names refused where the caller hands them over (`model_resolution.model_pin_problem`): each [name, malformed].
PIN_NAMES = ["/gpt-6.1-sol", "openai/", "a//b", ":high", "openai/:high", "  ", "", None, 5, "auto:acct", "auto::codex:x", "auto:a/b:codex:x",
             "auto:a:codex:", "gpt-6.1-sol", "openai/gpt-6.1-sol:high", "google-vertex/openai/gpt-oss-120b-maas", "auto:a:codex:gpt-6.1-sol@high#2",
             "gpt-6.1-sol-high", "a:b", "a: /b"]
# The adversarial corpus of the round-5 review (blanks Python strips and JavaScript's trim() does not, and the other way round,
# empty segments, effort suffixes, auto ids, controls, long and non-ASCII names), then values a JSON request can carry that are not text.
FUZZ_NAMES = [
    "", " ", "   ", "\t", "\n", "\r", "\r\n", "\x0b", "\x0c",
    "\x1c", "\x1d", "\x1e", "\x1f", "\x85", "\u00a0", "\u200b", "\u2028", "\u2029", "\ufeff",
    "gpt-6.1-sol", "  gpt-6.1-sol  ", "\x85gpt-6.1-sol", "gpt-6.1-sol\x85", "openai/\x85", "\x85/gpt-6.1-sol", "openai/\x1cgpt-6.1-sol",
    "/", "//", "///", "/gpt-6.1-sol", "openai/", "openai//gpt-6.1-sol", "a/b//c", "a/ /b", " /a", "a/ ",
    ":", "::", ":high", "gpt-6.1-sol:", "gpt-6.1-sol: ", "gpt-6.1-sol:high:low",
    "gpt-6.1-sol:high\r", "gpt-6.1-sol:high\n", "gpt-6.1-sol:hi gh", "gpt-6.1-sol:123",
    "gpt-6.1-sol:high_2", "gpt-6.1-sol:ultra", "gpt-6.1-sol:notaneffort",
    "openai/:high", "/gpt-6.1-sol:high", "openai/gpt-6.1-sol:",
    "auto:", "auto: ", "AUTO:", "Auto:foo", "auto:/bar", "auto:a:codex:gpt-6.1-sol@high#2",
    "auto:a:codex:openai/gpt-6.1-sol@high", "auto:a:codex:/gpt-6.1-sol", "auto:a:codex:gpt-6.1-sol/",
    "auto:a:codex:a//b", "auto:a :b", "auto:a\tb:c",
    "gpt 6.1 sol", "openai/gpt 6.1", "gpt\t6.1", "gpt\x00sol", "gpt\x07sol",
    "google-vertex/deepseek-ai/deepseek-v4.1-flash-maas", "google-vertex/deepseek-ai/deepseek-v4.1-flash-maas:high",
    "google-vertex/deepseek-ai/deepseek-v4.1-flash-maas-high", "google-vertex/openai/gpt-oss-120b-maas:medium",
    "opencode-zen/deepseek-v4-flash", "opencode-zen/deepseek-v4-flash:high", "opencode-zen/deepseek-v4-flash-high",
    "ghost/opencode/deepseek-v4-flash", "ghost/a/b/c/deepseek-v4-pro-preview-latest:xhigh", "claude-sonnet-5-5-20261001-preview:max",
    "x" * 5000, "\u6a21\u578b/\u6d4b\u8bd5-v1", "it's", "say \"hi\"", "\U0001f600/model", "\x7f",
]
FUZZ_NAMES += ["﻿:medium", "gpt-6.1-sol:medium", "gpt-6.1-sol:﻿medium", "﻿gpt-6.1-sol:high"]
NOT_TEXT = [0, False, True, 1.5, -3, [], {}, ["gpt-6.1-sol"], {"model": "gpt-6.1-sol"}, [1, True, None, "a'b", {"k": []}],
            {"a": [1.5, False], "b": {"c": None}}, [["gpt-6.1-sol", "x	y"]]]
FILTERS = ["none", "disabled", "discovery_unavailable", "unavailable", "other_effort"]
PIN_PROFILE = SINGLE_MODEL_PROFILES[1]


def filtered(pool, flt, target):
    out = []
    for b in pool:
        b = dict(b)
        if b["id"] == target:
            if flt == "disabled":
                b["disabled"] = True
            elif flt == "discovery_unavailable":
                b["discovery_unavailable"] = "model not detected by discovery for 7+ days"
            elif flt == "other_effort":
                b["effort"], b["efforts"] = "low", ["low"]
        out.append(b)
    return out


def route_pool(pool, pin, unavailable):
    accounts = {}
    for b in pool:
        spec = accounts.setdefault(b["provider"], {"family": None, "billing": "subscription", "verified": True, "unmetered": True,
                                                   "windows": {}, "capacity_usd": {}, "bundles": {}})
        spec["bundles"][b["id"]] = {k: v for k, v in b.items() if k != "id"}
    doc = {**base, "accounts": accounts}
    constraints = {"model": pin}
    task_raw = {"objective": "parity", "profile": PROFILES[PIN_PROFILE], "expected_hours": PROFILES[PIN_PROFILE]["expected_hours"],
                "constraints": constraints, "disable_fast": True}
    result = allocator.plan(task_raw, {"accounts": {}}, NOW, unavailable=tuple(unavailable), accounts=doc, overrides=[],
                            host_policy_config={"allowed_accounts": list(accounts)}, read_local_state=False)
    named = sorted(c["id"] for c in result["ranking"] if "explicit model constraint" not in c["excluded"])
    if result.get("choice") in (None, "none"):
        return None, named
    top = next(c for c in result["ranking"] if c["id"] == result["choice"])
    return [top["bundle"]["model"], top["bundle"].get("effort"), top["score"]], named


pin_rows = []
for pool_name, pool in PIN_POOLS.items():
    for flt in FILTERS:
        for target in ([None] if flt == "none" else [b["id"] for b in pool]):
            bundles = filtered(pool, flt, target)
            unavailable = [target] if flt == "unavailable" else []
            for order in (0, 1):
                ordered = bundles if order == 0 else list(reversed(bundles))
                for pin in PIN_TEXTS[pool_name]:
                    try:
                        result, named = route_pool(ordered, pin, unavailable)
                    except Exception as err:  # noqa: BLE001
                        result, named = ["!" + type(err).__name__, None, None], []
                    pin_rows.append([pool_name, flt, target, order, pin, result, named])



def account_doc(bundles, key):
    accounts = {}
    for b in bundles:
        spec = accounts.setdefault(b[key], {"family": None, "billing": "subscription", "verified": True, "unmetered": True,
                                            "windows": {}, "capacity_usd": {}, "bundles": {}})
        spec["bundles"][b["id"]] = {k: v for k, v in b.items() if k not in ("id", "account")}
    return {**base, "accounts": accounts}


def plan_pin(doc, constraints, unavailable=(), **extra):
    task_raw = {"objective": "parity", "profile": PROFILES[PIN_PROFILE], "expected_hours": PROFILES[PIN_PROFILE]["expected_hours"],
                "constraints": constraints, "disable_fast": True, **extra}
    return allocator.plan(task_raw, {"accounts": {}}, NOW, unavailable=unavailable, accounts=doc, overrides=[],
                          host_policy_config={"allowed_accounts": list(doc["accounts"])}, read_local_state=False)


# A chain's worker on each bundle of a pin pool whose model is its own (a Magpie session keeps the model it sends, not the account:
# two bundles of one model text are one route there), under each pin of that pool: whether the resume stays, i.e. the pin does not
# move it (allocator.plan `pin_moved`: the resume is out on 'explicit model constraint' or 'explicit effort constraint') and it can
# run (nothing else excludes it: Magpie cannot ask the user to wait, so a resume that cannot run routes as a cold request does), or the
# refusal. With no pin ("") only the move is compared: what keeps an unpinned hold is the continuity rules', not a pin's.
HOLD_EXTRA = ["", "/gpt-6.1-sol", "vendorx/"]
hold_rows = []
for pool_name, pool in PIN_POOLS.items():
    doc = account_doc(pool, "provider")
    for held in pool:
        if sum(1 for b in pool if b["model"].lower() == held["model"].lower() and b.get("effort") == held.get("effort")) != 1:
            continue
        for pin in [*PIN_TEXTS[pool_name], *HOLD_EXTRA]:
            try:
                result = plan_pin(doc, {"model": pin}, chain={"worker": {"bundle": held["id"]}, "coupling": "high"})
                resume = next((c for c in result["ranking"] if c["id"] == held["id"]), None)
                moved = resume is None or "explicit model constraint" in resume["excluded"] or "explicit effort constraint" in resume["excluded"]
                kept = (not moved and not resume["excluded"]) if pin else not moved
            except ValueError as err:
                kept = str(err)
            hold_rows.append([pool_name, held["id"], pin, kept])

# Accounts of one provider (Magpie's seats `claude/work` and `claude/personal`, as AgentCompass accounts `work` and `personal` of the
# provider `claude`) beside another provider's account: a prefix that is an account id names that account only, the provider names
# every account of it (account_fleet._bundle_has_prefix). Both sides use the same bundle ids; one bundle at a time is unavailable.
SEAT_BUNDLES = [
    {"id": "claude-sonnet-5-5:high@claude/work", "account": "work", "provider": "claude", "model": "claude-sonnet-5-5", "effort": "high"},
    {"id": "claude-sonnet-5-5:high@claude/personal", "account": "personal", "provider": "claude", "model": "claude-sonnet-5-5", "effort": "high"},
    {"id": "gpt-6.1-sol:high", "account": "codex", "provider": "codex", "model": "gpt-6.1-sol", "effort": "high"},
]
SEAT_PINS = ["work/claude-sonnet-5-5", "Work/claude-sonnet-5-5:high", "personal/claude-sonnet-5-5", "claude/claude-sonnet-5-5",
             "claude-sonnet-5-5", "vendorx/claude-sonnet-5-5", "work/gpt-6.1-sol", "codex/gpt-6.1-sol", "personal/gpt-6.1-sol:high"]
seat_rows = []
seat_doc = account_doc(SEAT_BUNDLES, "account")
for target in [None, *[b["id"] for b in SEAT_BUNDLES]]:
    for pin in SEAT_PINS:
        result = plan_pin(seat_doc, {"model": pin}, unavailable=(target,) if target else ())
        named = sorted(c["id"] for c in result["ranking"] if "explicit model constraint" not in c["excluded"])
        top = None if result.get("choice") in (None, "none") else next(c for c in result["ranking"] if c["id"] == result["choice"])
        seat_rows.append([target, pin, [top["bundle"]["model"], top["bundle"].get("effort")] if top else None, named])

from model_resolution import model_pin_problem  # noqa: E402
NAMES = [*PIN_NAMES, *FUZZ_NAMES, *NOT_TEXT]
# [value, a pin at all (task_intake.named_pin: absent is None or "" only), model_pin_problem's sentence or None]
pin_names = [[name, name not in (None, ""), model_pin_problem(name)] for name in NAMES]
refusal_doc = account_doc([{"id": "gpt-6.1-sol:high", "provider": "codex", "model": "gpt-6.1-sol", "effort": "high"}], "provider")
pin_refusals = []
for name in NAMES:
    for field in ("model", "bundle"):
        try:
            plan_pin(refusal_doc, {field: name})
            refusal = None
        except ValueError as err:
            refusal = str(err) if str(err).startswith("invalid_model_pin") else "!" + str(err)
        pin_refusals.append([name, field, refusal])

fixture = {
    "source": {"repo": "AgentCompass", "commit": args.commit, "file": "skills/agent-compass/scripts/allocator.py"},
    "now": NOW.isoformat(),
    "grid_size": seen,
    "sample": args.sample,
    "spellings": SPELLINGS,
    "pools": [*POOLS, EVERY_ROW],
    "providers": {name: own_provider(name) for pool in [SPELLINGS, *POOLS] for name in pool},
    "effort_subsets": EFFORT_SUBSETS,
    "pin_modes": PIN_MODES,
    "profiles": PROFILES,
    "rows": rows,
    "bare_providers": BARE_PROVIDERS,
    "bare_models": EVERY_ROW,
    "bare_rows": bare_rows,
    "provider_tables": TABLES,
    "resolution": resolution,
    "host_rows": host_rows,
    "window_rows": window_rows,
    "pin_pools": PIN_POOLS,
    "pin_profile": PIN_PROFILE,
    "pin_rows": pin_rows,
    "pin_names": pin_names,
    "pin_refusals": pin_refusals,
    "hold_rows": hold_rows,
    "seat_bundles": SEAT_BUNDLES,
    "seat_rows": seat_rows,
}
with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
    json.dump(fixture, fh, ensure_ascii=False, separators=(",", ":"))
print(f"{len(rows)} of {seen} rows, {len(bare_rows)} bare-name rows, {len(pin_rows)} pin rows, {len(pin_names)} pin names, {len(pin_refusals)} pin refusals, "
      f"{len(hold_rows)} hold rows, {len(seat_rows)} seat rows -> {args.out}")
