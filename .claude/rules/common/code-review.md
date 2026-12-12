# Code Review Standards

## When to Review

- After writing or modifying code
- Before committing to a shared branch or merging a pull request
- Always when the change touches auth, payments, user data, or architecture

## Review Checklist

Use the Code Quality Checklist in [coding-style.md](coding-style.md) and the Mandatory Security Checks in [security.md](security.md). Additionally:

- [ ] No console.log / print debug statements left behind
- [ ] No path traversal (unsanitized file paths)
- [ ] No N+1 queries, unbounded queries, or missing pagination
- [ ] Test-related items apply only when tests were requested (global rules (`00-global.md`) rule 6)

## Review Severity Levels

| Level | Meaning | Action |
|-------|---------|--------|
| CRITICAL | Security vulnerability or data loss risk | **BLOCK** - Must fix before merge |
| HIGH | Bug or significant quality issue | **WARN** - Should fix before merge |
| MEDIUM | Maintainability concern, including an unexplained source file over the soft 800-line ceiling | **INFO** - Consider fixing |
| LOW | Style or minor suggestion | **NOTE** - Optional |

Approve with no CRITICAL or HIGH issues; merge with caution when only HIGH issues remain; block on any CRITICAL issue.

## Agent Usage

- **code-reviewer**
- **security-reviewer**
- **python-reviewer**
