# Coding Style

## Immutability (CRITICAL)

ALWAYS create new objects, NEVER mutate existing ones: return an updated copy instead of modifying the original in place. Immutable data prevents hidden side effects, simplifies debugging, and enables safe concurrency.

## Core Principles

- **KISS**: the simplest solution that works; clarity over cleverness; no premature optimization.
- **DRY**: extract logic that is actually repeated; do not abstract speculative repetition.
- **YAGNI**: no features or abstractions before they are needed.

## File Organization

- Many small, cohesive files over few large ones; organize by feature or domain, not by type
- 200-400 lines typical, with 800 lines as a soft maintainability ceiling for source files
- Test, generated, and vendored files may exceed the ceiling when their size is justified by their role

## Error Handling and Input Validation

- Handle errors explicitly at every level; never silently swallow them
- User-friendly messages in UI-facing code; detailed context in server-side logs
- Validate at system boundaries, schema-based where available, and fail fast with clear messages
- Never trust external data (API responses, user input, file content)

## Naming Conventions

Casing and framework-specific prefixes belong to the applicable language or package rule. Language-independent:

- Names say what the thing holds or does, without needing a comment
- Boolean names read clearly as claims under the language's convention
- Where the language draws the distinction, constants and types are visually distinct from ordinary values

## Code Quality Checklist

Before marking work complete:
- [ ] Code is readable and well-named
- [ ] Functions are small (<50 lines)
- [ ] Files are focused (under the 800-line soft ceiling, or the exception is justified)
- [ ] No deep nesting (>4 levels); use early returns
- [ ] Proper error handling
- [ ] No hardcoded values or magic numbers (use named constants or config)
- [ ] No mutation (immutable patterns used)
