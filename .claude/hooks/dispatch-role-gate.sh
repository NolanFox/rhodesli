#!/bin/bash
# PreToolUse on Agent/Task: require a declared role; warn on version-ambiguous aliases.
INPUT=$(cat)
python3 - "$INPUT" <<'PY'
import json, re, sys
try:
    data = json.loads(sys.argv[1])
except Exception:
    sys.exit(0)  # malformed hook input: do not block unrelated work
ti = data.get("tool_input") or {}
prompt = str(ti.get("prompt") or "")
roles = r"(autonomous research lead|coordinator|bounded specialist|independent reviewer)"
if not re.search(r"^\s*ROLE:\s*" + roles, prompt, re.I | re.M):
    print("Dispatch blocked by the model-role gate (.claude/rules/model-role-gate.md): add a line "
          "'ROLE: autonomous research lead | coordinator | bounded specialist | independent reviewer' "
          "to the prompt, and record the response-side model afterwards.", file=sys.stderr)
    sys.exit(2)
if str(ti.get("model") or "").lower() == "fable":
    print("Model-role gate warning: the 'fable' alias may not resolve to the newest Fable; verify the "
          "response-side model in the worker's output and record any downgrade as an owner exception.")
sys.exit(0)
PY
