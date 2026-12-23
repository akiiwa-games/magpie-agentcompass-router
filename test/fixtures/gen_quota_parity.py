"""Regenerate test/fixtures/agentcompass-quota-parity.json: `allocator.plan` at the pinned commit, run with quota readings.

    python -I -X utf8 test/fixtures/gen_quota_parity.py [--repo <checkout>] [--commit <sha>] [--out <path>]

A row is one scenario: quota accounts with their readings, a pool of models, a task profile. The expected answer comes from
`allocator.plan` alone, the readings entering through `usage_reading.usage_snapshot` as the collector's cache does. The port
gets the same readings as a Magpie quota snapshot (test/quota-parity.test.mjs). Declared sample: every state of situations() at
each family's accounts with two profiles each, then RANDOM_ROWS seeded mixtures (seed SEED). Reads AgentCompass only through
`git archive <commit>`; no state of this machine is read or written.
"""
import argparse
import atexit
import io
import copy
import json
import os
import random
import shutil
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
PIN = json.load(open(os.path.join(HERE, "agentcompass-pin.json"), encoding="utf-8"))

parser = argparse.ArgumentParser()
parser.add_argument("--repo", default=os.environ.get("MAGPIE_AGENTCOMPASS_REPO"))
parser.add_argument("--commit", default=os.environ.get("MAGPIE_AGENTCOMPASS_COMMIT", PIN["commit"]))
parser.add_argument("--out", default=os.path.join(HERE, "agentcompass-quota-parity.json"))
args = parser.parse_args()
if not args.repo:
    sys.exit("pass --repo <AgentCompass checkout> or set MAGPIE_AGENTCOMPASS_REPO")

work = tempfile.mkdtemp(prefix="ac-quota-parity-")
atexit.register(shutil.rmtree, work, True)
archive = subprocess.run(["git", "-C", args.repo, "archive", "--format=tar", args.commit, "skills/agent-compass"],
                         check=True, capture_output=True).stdout
tarfile.open(fileobj=io.BytesIO(archive)).extractall(work, filter="data")
references = os.path.join(work, "skills/agent-compass/references")
os.environ["ROUTER_LAUNCH_FAILURES"] = "off"
os.environ["AGENTCOMPASS_PUBLIC_DATA"] = "off"
os.environ["ROUTER_STATE_DIR"] = os.path.join(work, "state")
os.environ["ROUTER_PROVIDER_HOME"] = os.path.join(work, "home")
sys.path.insert(0, os.path.join(work, "skills/agent-compass/scripts"))
import accounts_override  # noqa: E402
import allocator  # noqa: E402
import provider_inventory  # noqa: E402
import usage_reading  # noqa: E402

base = accounts_override.normalize(json.loads(open(os.path.join(references, "accounts.json"), encoding="utf-8-sig").read()))
NOW = datetime(2026, 11, 7, tzinfo=timezone.utc)
SEED = 724
RANDOM_ROWS = 260

# Which quota family serves each model of the pools below (declared here, never read from the port).
MODEL_FAMILY = {
    "claude-opus-5-5": "claude", "claude-sonnet-5-5": "claude", "claude-fable-5-1": "claude", "claude-haiku-5-5": "claude",
    "gpt-6-astra": "codex", "gpt-6.1-sol": "codex", "gpt-6-luna": "codex",
    "gemini-4-argon-high": "antigravity", "gemini-3.8-flash-high": "antigravity",
    "grok-4.7": "grok", "deepseek-v4-pro": "deepseek", "kimi-k3.1-pro": "kimi",
    "opencode/deepseek-v4.1-flash-free": "opencode",
}


def shape(**changes):
    return {"work_kind": "code_implementation", "primary_level": 2, "secondary_kind": "none", "secondary_level": 0,
            "access": "write", "needs_repo_files": False, "local_only": False, "needs_visual": False, "wants_fast": False,
            "expected_hours": 1.0, "task_count": "1", **changes}


PROFILES = [
    shape(),
    shape(primary_level=1, access="read-only", expected_hours=0.25),
    shape(primary_level=3, expected_hours=4.0),
    shape(primary_level=3, expected_hours=12.0),
    shape(work_kind="creative_ideation", primary_level=3, expected_hours=2.0),
    shape(work_kind="code_audit", access="read-only", primary_level=2, expected_hours=1.0),
    shape(work_kind="gui_control", primary_level=2, needs_visual=True, expected_hours=1.5),
    shape(work_kind="text_processing", primary_level=1, expected_hours=0.5),
]


def iso(hours):
    return (NOW + timedelta(hours=hours)).isoformat()


def w(wid, used, reset=None, **extra):
    """One window's reading: `used` percent (None: unread), `reset` hours ahead (None: no reset reported)."""
    return {"id": wid, "used": used, "reset_hours": reset, **extra}


def claude(key, five, seven, plan="max5", **extra):
    windows = [w("five_hour", *five), w("seven_day", *seven)] if five is not None else [w("seven_day", *seven)]
    return {"key": f"claude/{key}", "family": "claude", "plan": plan, "windows": windows, **extra}


def codex(key, five, week, plan="plus", **extra):
    windows = ([w("five_hour", *five)] if five is not None else []) + ([w("usage", *week)] if week is not None else [])
    return {"key": f"codex/{key}", "family": "codex", "plan": plan, "windows": windows, **extra}


def antigravity(key, used5, used7, reset5=3.0, reset7=90.0, plan="ultra5"):
    return {"key": f"antigravity/{key}", "family": "antigravity", "plan": plan, "windows": [
        w("gemini-5h", used5, reset5), w("gemini-weekly", used7, reset7),
        w("3p-5h", used5, reset5), w("3p-weekly", used7, reset7)]}


def pooled(kind, five_members, week_members, plan):
    """An account that is a Magpie pool: each member's own window."""
    def window(wid, members):
        return {"id": wid, "members": [{"used": u, "reset_hours": r} for u, r in members]}
    week = "seven_day" if kind == "claude" else "usage"
    return {"key": f"{kind}/pool", "family": kind, "plan": plan,
            "windows": [window("five_hour", five_members), window(week, week_members)]}


# State of one account's (5-hour window, long window): (used percent, hours to reset).
STATES = {
    "low": ((10, 4.0), (8, 150.0)),
    "middle": ((50, 2.5), (55, 80.0)),
    "near_full_week": ((20, 3.0), (93, 100.0)),
    "near_full_week_soon": ((20, 3.0), (93, 1.5)),
    "exhausted_week": ((20, 3.0), (100, 60.0)),
    "exhausted_week_soon": ((20, 3.0), (100, 0.6)),
    "exhausted_week_unknown_reset": ((20, 3.0), (100, None)),
    "near_full_5h": ((92, 3.0), (30, 90.0)),
    "exhausted_5h_near": ((100, 0.4), (30, 90.0)),
    "exhausted_5h_far": ((100, 4.6), (30, 90.0)),
    "exhausted_5h_unknown_reset": ((100, None), (30, 90.0)),
    "both_exhausted": ((100, 2.0), (100, 40.0)),
    "week_surplus_soon": ((5, 4.0), (10, 5.0)),
    "week_ahead_of_clock": ((40, 4.0), (70, 160.0)),
    "no_reset_anywhere": ((30, None), (30, None)),
    "unstarted": ((0, None), (0, None)),
    "reset_passed": ((60, -1.0), (60, -2.0)),
    "no_long_reading": ((30, 2.0), (None, None)),
    "no_short_reading": ((None, None), (30, 70.0)),
    "unread": ((None, None), (None, None)),
}
CLAUDE_POOL = ["claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-1"]
MIXED_POOL = ["claude-opus-5-5", "claude-sonnet-5-5", "gpt-6-astra", "gpt-6.1-sol"]
WIDE_POOL = ["claude-opus-5-5", "gpt-6.1-sol", "gemini-3.8-flash-high", "gemini-4-argon-high", "deepseek-v4-pro"]


def situations():
    """(name, accounts, pool, options) of every declared state."""
    calm = claude("b", (10, 4.0), (30, 100.0))
    for name, (five, week) in STATES.items():
        yield f"one/{name}", [claude("a", five, week)], CLAUDE_POOL, {}
        yield f"two-accounts/{name}", [claude("a", five, week), calm], CLAUDE_POOL, {}
        yield f"mixed/{name}", [claude("a", five, week), codex("a", (30, 3.0), (40, 100.0))], MIXED_POOL, {}
        yield f"codex/{name}", [codex("a", five, week)], ["gpt-6-astra", "gpt-6.1-sol", "gpt-6-luna"], {}
        yield f"wait/{name}", [claude("a", five, week)], CLAUDE_POOL, {"can_wait_hours": 200}
        yield f"named/{name}", [claude("a", five, week), codex("a", (30, 3.0), (40, 100.0))], MIXED_POOL, {"model": "claude-opus-5-5"}
    # A full-capacity shortage: the long task against a small plan's small windows.
    for plan in ("pro", "max5", "max20"):
        for used in (0, 40, 70):
            yield f"capacity/{plan}/{used}", [claude("a", (used, 3.0), (used, 100.0), plan=plan)], CLAUDE_POOL, {"long": True}
            yield f"capacity-named/{plan}/{used}", [claude("a", (used, 3.0), (used, 100.0), plan=plan)], CLAUDE_POOL, {"long": True, "bundle": "claude-opus-5-5:high"}
    for plan in ("plus", "team", "pro100", "pro"):
        five = (20, 3.0) if plan in ("plus", "team") else None
        yield f"codex-plan/{plan}", [codex("a", five, (20, 100.0), plan=plan)], ["gpt-6-astra", "gpt-6.1-sol"], {}
        yield f"codex-plan-long/{plan}", [codex("a", five, (60, 100.0), plan=plan)], ["gpt-6-astra", "gpt-6.1-sol"], {"long": True, "can_wait_hours": 200}
    for used in (0, 60, 97, 100):
        yield f"antigravity/{used}", [antigravity("a", used, used)], ["gemini-3.8-flash-high", "gemini-4-argon-high"], {}
        yield f"antigravity-wait/{used}", [antigravity("a", used, 40)], ["gemini-3.8-flash-high", "gemini-4-argon-high"], {"can_wait_hours": 24}
    yield "plan-unknown", [claude("a", (10, 3.0), (10, 100.0), plan="mystery"), codex("a", (30, 3.0), (40, 100.0))], MIXED_POOL, {}
    yield "plan-missing", [claude("a", (10, 3.0), (10, 100.0), plan=None)], CLAUDE_POOL, {}
    # An unknown plan is read with the smallest paid plan's windows: its launch floor refuses a nearly used 5-hour window.
    for plan in ("mystery", None):
        yield f"plan-unknown-floor/{plan}", [claude("a", (80, 3.0), (10, 100.0), plan=plan), codex("a", (80, 3.0), (40, 100.0), plan=plan)], MIXED_POOL, {}
        yield f"plan-unknown-named/{plan}", [claude("a", (80, 3.0), (10, 100.0), plan=plan)], CLAUDE_POOL, {"model": "claude-opus-5-5"}
    # Window scoped to a model.
    for used in (10, 95, 100):
        fable = claude("a", (10, 3.0), (20, 100.0))
        fable["windows"].append(w("weekly_fable", used, 90.0))
        yield f"scoped/{used}", [fable], CLAUDE_POOL, {}
    # A window the plan's template does not declare.
    extra = claude("a", (10, 3.0), (20, 100.0))
    extra["windows"].append(w("monthly_extra", 40, 300.0))
    yield "observed-only", [extra], CLAUDE_POOL, {}
    # Pools: members in one account.
    members = {
        "in-step": ([(20, 3.0), (20, 3.0)], [(30, 90.0), (30, 90.0)]),
        "one-spent": ([(100, 2.0), (10, 4.0)], [(100, 30.0), (20, 100.0)]),
        "all-spent": ([(100, 2.0), (100, 4.0)], [(100, 30.0), (100, 100.0)]),
        "week-spread": ([(10, 3.0), (10, 3.0)], [(97, 20.0), (60, 120.0), (5, 160.0)]),
        "short-spent": ([(100, 1.0), (100, 3.0)], [(40, 90.0), (50, 100.0)]),
        "unread-member": ([(30, 3.0), (None, None)], [(40, 90.0), (None, None)]),
        "no-reset-member": ([(0, None), (30, 3.0)], [(0, None), (40, 90.0)]),
        "no-reset-spent": ([(100, None), (100, None)], [(100, None), (100, None)]),
        "passed-member": ([(30, -1.0), (30, 3.0)], [(90, -1.0), (40, 90.0)]),
        "scarce": ([(85, 3.0), (88, 2.0)], [(92, 50.0), (94, 20.0)]),
    }
    for name, (five, week) in members.items():
        for kind, plan, pool in (("claude", "max5", CLAUDE_POOL), ("codex", "plus", ["gpt-6-astra", "gpt-6.1-sol"])):
            acct = pooled(kind, five, week, plan)
            yield f"pool-{kind}/{name}", [acct], pool, {}
            yield f"pool-{kind}-wait/{name}", [acct], pool, {"can_wait_hours": 200, "long": True}
    merged = claude("merged", (30, 3.0), (30, 90.0))
    for window in merged["windows"]:
        window["accounts"] = 3
    yield "pool-without-members", [merged, codex("a", (30, 3.0), (40, 100.0))], MIXED_POOL, {}
    # Unmetered and metered routes.
    for name, (five, week) in (("low", STATES["low"]), ("exhausted_week", STATES["exhausted_week"]), ("middle", STATES["middle"])):
        yield f"unmetered/{name}", [claude("a", five, week)], WIDE_POOL, {}
        yield f"unmetered-pinned/{name}", [claude("a", five, week)], WIDE_POOL, {"model": "deepseek-v4-pro"}
    # A spent balance is not in the grid: Magpie reports what is left of a balance, AgentCompass a budget and what was spent of
    # it, so the port's refusal of a balance at zero has no input `allocator.plan` can be given (tested in the port).
    for amount in (50.0, 2.0):
        money = {"key": "deepseek/key", "family": "deepseek", "kind": "balance", "balance": amount, "windows": []}
        yield f"metered/{amount}", [claude("a", *STATES["low"]), money], ["claude-opus-5-5", "deepseek-v4-pro"], {}
        yield f"metered-only/{amount}", [money], ["deepseek-v4-pro"], {}
        yield f"metered-fallback/{amount}", [claude("a", *STATES["both_exhausted"]), money], ["claude-opus-5-5", "deepseek-v4-pro"], {}
        yield f"metered-ok/{amount}", [claude("a", *STATES["middle"]), money], ["claude-opus-5-5", "deepseek-v4-pro"], {"metered_ok": True}
    # Grok: windows the reading shows, sized from another family's plan by price; none shown is unmetered.
    for plan in ("supergrok", "X Subscription Ultra", "mystery"):
        for name, windows in (("none", []), ("low", [w("credits", 10, 100.0)]), ("near", [w("credits", 93, 100.0)]),
                              ("floor", [w("credits", 97, 20.0)]), ("spent", [w("credits", 100, 2.0)]),
                              ("unread", [w("credits", None, 100.0)]), ("other", [w("monthly_extra", 20, 400.0)])):
            grok = {"key": "grok/a", "family": "grok", "plan": plan, "windows": windows}
            yield f"grok/{plan}/{name}", [grok, claude("a", *STATES["middle"])], ["grok-4.7", "claude-opus-5-5"], {}
    # A free allowance (a `free` plan whose capacity the vendor does not publish). Every account carries its window: with none,
    # AgentCompass reads this machine's opencode.db spend, which a gateway does not have.
    for used in (None, 0, 70, 100):
        free = {"key": "opencode/zen", "family": "opencode", "plan": "free",
                "windows": [w("allowance", used, 10.0)]}
        yield f"free/{used}", [free], ["opencode/deepseek-v4.1-flash-free"], {}
        yield f"free-mixed/{used}", [free, claude("a", *STATES["middle"])], ["opencode/deepseek-v4.1-flash-free", "claude-opus-5-5"], {}
    # An expiring plan.
    for expires in (0.5, 3.0, 40.0, 400.0, -1.0):
        yield f"expiring/{expires}", [claude("a", (10, 4.0), (30, 100.0), expires_hours=expires), codex("a", (30, 3.0), (40, 100.0))], MIXED_POOL, {}
        yield f"expiring-wait/{expires}", [claude("a", (100, 2.0), (30, 100.0), expires_hours=expires)], CLAUDE_POOL, {"can_wait_hours": 100}
    # Chains, pins and a related task.
    for name in ("low", "exhausted_week", "exhausted_5h_far", "near_full_week"):
        five, week = STATES[name]
        accounts = [claude("a", five, week), codex("a", (30, 3.0), (40, 100.0))]
        yield f"chain/{name}", accounts, MIXED_POOL, {"worker": "claude-opus-5-5:high", "can_wait_hours": 100}
        yield f"named-bundle/{name}", accounts, MIXED_POOL, {"bundle": "claude-opus-5-5:high"}
        yield f"named-effort/{name}", accounts, MIXED_POOL, {"model": "claude-opus-5-5", "effort": "max"}
        yield f"pinned-lower/{name}", accounts, MIXED_POOL, {"bundle": "claude-sonnet-5-5:high", "can_wait_hours": 100}


def random_rows(rng):
    used = [0, 10, 35, 55, 75, 88, 93, 96, 100]
    five_resets = [0.2, 1.0, 2.5, 4.0, 4.9]
    week_resets = [0.4, 3.0, 20.0, 60.0, 120.0, 167.0]

    def reading(resets):
        value = rng.choice(used)
        return (value, None if rng.random() < 0.08 else rng.choice(resets))

    for n in range(RANDOM_ROWS):
        accounts = [claude("a", reading(five_resets), reading(week_resets), plan=rng.choice(["pro", "max5", "max20"]))]
        pool = ["claude-opus-5-5", "claude-sonnet-5-5"]
        if rng.random() < 0.6:
            accounts.append(codex("a", reading(five_resets), reading(week_resets), plan="plus"))
            pool += ["gpt-6-astra", "gpt-6.1-sol"]
        if rng.random() < 0.3:
            accounts.append(claude("b", reading(five_resets), reading(week_resets), plan=rng.choice(["pro", "max5"])))
        if rng.random() < 0.25:
            accounts.append(antigravity("a", rng.choice(used), rng.choice(used), rng.choice(five_resets), rng.choice(week_resets)))
            pool += ["gemini-3.8-flash-high"]
        if rng.random() < 0.2:
            pool += ["deepseek-v4-pro"]
        options = {}
        if rng.random() < 0.3:
            options["can_wait_hours"] = rng.choice([1, 6, 48, 300])
        if rng.random() < 0.15:
            options["worker"] = "claude-opus-5-5:high"
        yield f"random/{n}", accounts, pool, options


EFFORTS = ["medium", "high", "max"]


def bundle_table(accounts, pool):
    """`{account key: {bundle id: bundle}}`: each model at each effort on every account of its family, else unmetered."""
    out = {}
    for model in pool:
        family = MODEL_FAMILY[model]
        serving = [a["key"] for a in accounts if a["family"] == family]
        for effort in EFFORTS:
            for key in serving or ["_gateway"]:
                bid = f"{model}:{effort}" + (f"@{key}" if len(serving) > 1 else "")
                out.setdefault(key, {})[bid] = {"provider": family, "harness": family, "model": model, "effort": effort}
    return out


def account_spec(account, bundles):
    family = account["family"]
    spec = {"family": family, "verified": True, "billing": "subscription", "bundles": bundles, "windows": {}, "capacity_usd": {}}
    if account.get("kind") == "balance":
        spec.update(billing="metered", backend_kind="metered_usd")
        if account["balance"] > 0:
            spec.update(windows={"balance": {}}, capacity_usd={"balance": account["balance"]})
        return spec
    plan = provider_inventory.configured_plan(family, account.get("plan"), accounts=base)
    spec["plan"] = account.get("plan")
    template = provider_inventory.plan_defaults(base, family, plan)
    if family in ("claude", "codex", "antigravity"):
        # The family's account as discovery settles it: AgentCompass's own rule for the windows of a plan, an unknown one
        # (priced at the family's smallest paid plan's windows) included.
        spec = {**spec, **{key: copy.deepcopy(base["accounts"][family].get(key)) for key in ("plan", "windows")}}
        provider_inventory._settle_plan(spec, {"family": family, "plan": account.get("plan"), "billing": "subscription"}, base,
                                        provider_inventory.shipped_plan_templates())
        spec["bundles"] = bundles
    else:
        spec["windows"] = (template or {}).get("windows") or {}
    if family == "grok":    # its windows come from the reading; the rule is AgentCompass's own
        row = {"family": family, "usage_windows": [window["id"] for window in account["windows"]]}
        provider_inventory._settle_unknown_tier(spec, row, template or None, plan, family)
    if "expires_hours" in account:
        spec["expires_at"] = iso(account["expires_hours"])
    return spec


def cache_window(window):
    def reading(used, reset):
        return {**({} if used is None else {"used_pct": used}), **({} if reset is None else {"resets_at": iso(reset)})}
    if "members" in window:
        return {"id": window["id"], "members": [reading(m["used"], m["reset_hours"]) for m in window["members"]]}
    return {"id": window["id"], **reading(window["used"], window["reset_hours"]),
            **({"accounts": window["accounts"]} if "accounts" in window else {})}


def usage_of(accounts):
    providers = {}
    for account in accounts:
        if account.get("kind") == "balance":
            rows = [{"id": "balance", "used_pct": 0}] if account["balance"] > 0 else []
        else:
            rows = [cache_window(window) for window in account["windows"]]
        providers[account["key"]] = {"fetched_at": NOW.isoformat(), "windows": rows,
                                     **({"backend_kind": "metered_usd"} if account.get("kind") == "balance" else {})}
    path = os.path.join(work, "usage-cache.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"providers": providers or {"_none": {}}}, fh)
    return usage_reading.usage_snapshot(path, list(providers), NOW, inventory={})


def num(v):
    return None if v is None or v == float("inf") else v


def candidate_view(c):
    k = c["components"]
    capacity = c.get("capacity") or {}
    return {
        "id": c["id"], "excluded": c["excluded"], "score": c.get("score"),
        "cost": k.get("opportunity_cost"), "pace_slack": k.get("pace_slack"), "quota_price": k.get("quota_price"),
        "need_probability": k.get("need_probability"), "need_probability_end": k.get("need_probability_end"),
        "earliest_reset_hours": k.get("earliest_reset_hours"), "fit": k.get("fit"), "continuity": k.get("continuity"),
        "available_in_hours": c.get("available_in_hours"), "waiting_on": c.get("waiting_on"),
        "wait_reasons": c.get("wait_reasons"), "full_capacity_short": sorted(c.get("full_capacity_short") or {}),
        "capacity_warning": c.get("capacity_warning"), "data_errors": c.get("data_errors"),
        "window": capacity.get("window"), "priced": capacity.get("priced"),
        "expected_pct": c.get("expected_pct"), "chain_pct": c.get("chain_pct"),
        "expected_usd": num(c.get("expected_usd")), "chain_usd": num(c.get("chain_usd")),
        "action": c.get("action"),
    }


def run(accounts, pool, options, profile):
    table = bundle_table(accounts, pool)
    specs = {a["key"]: account_spec(a, table.get(a["key"], {})) for a in accounts}
    if "_gateway" in table:
        specs["_gateway"] = {"family": None, "billing": "subscription", "verified": True, "unmetered": True, "windows": {},
                             "capacity_usd": {}, "bundles": table["_gateway"]}
    doc = {**base, "accounts": specs}
    task = {"objective": "parity", "profile": profile, "expected_hours": profile["expected_hours"], "disable_fast": True}
    constraints = {k: options[k] for k in ("model", "effort") if k in options}
    if constraints:
        task["constraints"] = constraints
    if "can_wait_hours" in options:
        task["can_wait_hours"] = options["can_wait_hours"]
    if "metered_ok" in options:
        task["metered_ok"] = options["metered_ok"]
    if "worker" in options:
        task["chain"] = {"coupling": "high", "worker": {"bundle": options["worker"]}}
    route = {"pinned_bundle": options["bundle"]} if "bundle" in options else None
    result = allocator.plan(task, usage_of(accounts), NOW, accounts=doc, overrides=[],
                            host_policy_config={"allowed_accounts": list(specs)}, read_local_state=False, route=route)
    decision = result["decision"]
    ranking = result["ranking"]
    choice = result.get("choice")
    wait_for = decision.get("wait_for")
    return {
        "choice": None if choice in (None, "none") else choice,
        "order": [c["id"] for c in ranking if not c["excluded"]],
        "candidates": [candidate_view(c) for c in ranking],
        "wait_for": wait_for,
        "starts_now": decision.get("starts_now"),
        "better_if_waiting": decision.get("better_if_waiting"),
        "blocked": allocator.named_pin_block({**task, "pinned_bundle": options.get("bundle"),
                                              "constraint_raw_model": options.get("model"), "constraint_model": options.get("model"),
                                              "constraint_effort": options.get("effort")}, ranking)
        if decision.get("blocked") else None,
    }


rng = random.Random(SEED)
rows, index = [], 0
for name, accounts, pool, options in [*situations(), *random_rows(rng)]:
    options = dict(options)
    long_task = options.pop("long", False)
    if name.startswith("random/"):
        picks = [index % len(PROFILES)]
    elif long_task:
        picks = [2, 3]
    else:
        picks = [index % len(PROFILES), (index + 3) % len(PROFILES)]
    index += 1
    for p in picks:
        expected = run(accounts, pool, options, PROFILES[p])
        rows.append({"name": f"{name}#{p}", "accounts": accounts, "pool": pool, "options": options, "profile": p,
                     "expected": expected})

# Candidates repeat across rows: keep each distinct view once and refer to it by position.
views, seen = [], {}
for row in rows:
    refs = []
    for view in row["expected"].pop("candidates"):
        text = json.dumps(view, sort_keys=True)
        if text not in seen:
            seen[text] = len(views)
            views.append(view)
        refs.append(seen[text])
    row["expected"]["candidates"] = refs

fixture = {
    "source": {"repo": "AgentCompass", "commit": args.commit, "file": "skills/agent-compass/scripts/allocator.py"},
    "now": NOW.isoformat(), "seed": SEED, "profiles": PROFILES, "efforts": EFFORTS, "views": views, "rows": rows,
}
with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
    json.dump(fixture, fh, ensure_ascii=False, separators=(",", ":"))
print(f"{len(rows)} rows, {len(views)} candidate views -> {args.out}")
