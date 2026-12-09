#!/bin/bash
# PreToolUse on Agent/Task: require a declared role; warn on version-ambiguous aliases.
# The payload is read from stdin only (never put in process arguments), no temp files are needed
# (works in a read-only sandbox), and any failure of the check itself blocks the dispatch (exit 2).
python3 -c '
import json, re, sys
ROLES = ("autonomous research lead", "coordinator", "bounded specialist", "independent reviewer")
try:
    data = json.load(sys.stdin)
    ti = data.get("tool_input") or {}
    prompt = str(ti.get("prompt") or "")
    model = str(ti.get("model") or "").lower()
except Exception:
    print("Dispatch blocked by the model-role gate: unreadable hook input.", file=sys.stderr)
    sys.exit(2)
prompt = prompt.replace("\r\n", "\n")
if re.search(r"[\x00-\x08\x0b-\x0d\x0e-\x1f\x7f\x85\u2028\u2029]", prompt):  # incl. a bare carriage return
    print("Dispatch blocked by the model-role gate: unexpected control characters in the prompt.", file=sys.stderr)
    sys.exit(2)
raw = [ln.rstrip() for ln in prompt.split("\n") if ln.strip()]
declared = [ln for ln in raw if re.match(r"(?i)^\s*ROLE\s*:", ln)]
exact = r"(?i)^ROLE:[ \t]*(" + "|".join(ROLES) + r")[ \t]*[.;]?$"
# Exactly one declaration, and it is the first non-blank line as written, starting at column 0
# (an indented line is a quoted or code example, not a declaration).
if len(declared) != 1 or not raw or raw[0] != declared[0] or not re.match(exact, raw[0]):
    print("Dispatch blocked by the model-role gate (.claude/rules/model-role-gate.md): add a line "
          "\"ROLE: autonomous research lead | coordinator | bounded specialist | independent reviewer\" "
          "(exactly one, as the first line of the prompt, and record the response-side model afterwards.",
          file=sys.stderr)
    sys.exit(2)
if model == "fable":
    print("Model-role gate warning: the fable alias may not resolve to the newest Fable; verify the "
          "response-side model in the worker output and record any downgrade as an owner exception.")
sys.exit(0)
'
rc=$?
if [ "$rc" -eq 0 ] || [ "$rc" -eq 2 ]; then
  exit "$rc"
fi
echo "Dispatch blocked: the model-role gate could not run (exit $rc). Fix the hook before delegating." >&2
exit 2
