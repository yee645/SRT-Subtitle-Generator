# Agent Orchestration

Agents available in this repository (`.claude/agents/`, from ECC, MIT License):

| Agent |
|-------|
| planner |
| code-reviewer |
| security-reviewer |
| python-reviewer |

## When to Delegate

Subject to the global rules (no unrequested actions, tests or documents):
- Code just written or modified: code-reviewer
- Complex feature or refactoring: planner
- Independent operations: run them in parallel in a single message

## Delegation Completion Contract

1. A subagent's final message is its deliverable. Never end with "waiting for background agents": collect and integrate results first.
2. Decompose only when the work cannot fit in one context.
