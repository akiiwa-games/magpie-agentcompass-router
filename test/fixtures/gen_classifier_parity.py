"""Regenerate test/fixtures/agentcompass-classifier-parity.json: the classifier's texts, schema and question set as AgentCompass's
`task_intake.py` and `scorer_client.py` hold them at a pinned commit.

    python -I -X utf8 test/fixtures/gen_classifier_parity.py [--repo <checkout>] [--commit <sha>] [--out <path>]

The checkout comes from --repo or MAGPIE_AGENTCOMPASS_REPO; the commit from --commit, MAGPIE_AGENTCOMPASS_COMMIT, or
test/fixtures/agentcompass-pin.json. Reads AgentCompass only through `git archive <commit>`, never a working tree.
test/classifier-parity.test.mjs compares the JS port's texts, schema, question set and effort bands with this file.
"""
import argparse
import atexit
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
parser.add_argument("--out", default=os.path.join(HERE, "agentcompass-classifier-parity.json"))
args = parser.parse_args()
if not args.repo:
    sys.exit("pass --repo <AgentCompass checkout> or set MAGPIE_AGENTCOMPASS_REPO")

work = tempfile.mkdtemp(prefix="ac-classifier-")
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
os.environ["AGENTCOMPASS_PUBLIC_DATA"] = "off"
os.environ["ROUTER_STATE_DIR"] = os.path.join(work, "state")
sys.path.insert(0, scripts)
import accounts_override  # noqa: E402
import scorer_client  # noqa: E402
import task_intake  # noqa: E402
from capability_catalog import compose  # noqa: E402

base = accounts_override.normalize(json.loads(open(os.path.join(references, "accounts.json"), encoding="utf-8-sig").read()))
capabilities = compose(base)

TEXTS = [
    "WORK_KIND_QUESTION", "SECONDARY_KIND_QUESTION", "SECONDARY_LEVEL_QUESTION", "PRIMARY_LEVEL_QUESTION", "ACCESS_QUESTION",
    "NEEDS_REPO_FILES_QUESTION", "LOCAL_ONLY_QUESTION", "NEEDS_VISUAL_QUESTION", "WANTS_FAST_QUESTION", "TASK_COUNT_QUESTION",
]
questions = scorer_client.profile_questions(capabilities)
out = {
    "source": {"repo": "AgentCompass", "commit": args.commit, "files": [
        "skills/agent-compass/scripts/task_intake.py", "skills/agent-compass/scripts/scorer_client.py"]},
    "texts": {name: getattr(task_intake, name) for name in TEXTS},
    "schema": task_intake.TASK_PROFILE_SCHEMA,
    "integers": task_intake.PROFILE_INTEGERS,
    "required_bool_flags": list(task_intake.REQUIRED_BOOL_FLAGS),
    "work_kinds": list(task_intake.WORK_KINDS),
    "secondary_kinds": list(task_intake.SECONDARY_KINDS),
    "task_counts": list(task_intake.TASK_COUNTS),
    "scorer_prompt": scorer_client.SCORER_PROMPT,
    "score_questions": {k: [v[0], list(v[1])] for k, v in scorer_client.PROFILE_SCORE_QUESTIONS.items()},
    "effort_bands": {k: [v[0], v[1]] for k, v in scorer_client.PROFILE_EFFORT_BANDS.items()},
    "noul_questions": scorer_client.PROFILE_NOUL_QUESTIONS,
    "questions": questions,
    "classifier_cases": scorer_client.load_classifier_cases(),
}
with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
    json.dump(out, fh, ensure_ascii=False, indent=1, sort_keys=True)
    fh.write("\n")
print(f"{len(questions)} questions, {len(out['texts'])} texts -> {args.out}")
