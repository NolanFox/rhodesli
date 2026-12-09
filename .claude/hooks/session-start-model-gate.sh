#!/bin/bash
# SessionStart: surface the model/role/autonomy gate and prove the receipt validator runs.
cd "$CLAUDE_PROJECT_DIR" 2>/dev/null || exit 0
if node scripts/model_role_preflight.mjs --self-test >/dev/null 2>&1; then
  st="PASS"
else
  st="FAIL (fix before delegating)"
fi
echo "MODEL-ROLE GATE: read .claude/rules/model-role-gate.md before delegating. Verify newest model and effort from response-side evidence; declare ROLE: on every agent dispatch. Validator self-test: $st"
exit 0
