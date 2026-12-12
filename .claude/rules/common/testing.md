# Testing Requirements

> Scope: applies only when I have explicitly asked for tests. Global CLAUDE.md rule 6 (no test code unless requested) and rule 7 (tests go in `tests/`) take precedence over everything in this file.

## Minimum Test Coverage: 80%

Test types (all required):
1. **Unit tests**: individual functions, utilities, components
2. **Integration tests**: API endpoints, database operations
3. **E2E tests**: critical user flows (framework chosen per language)

## Test-Driven Development

Write the test first and confirm it fails (RED), write the minimal implementation that passes (GREEN), refactor (IMPROVE), then verify coverage is 80% or higher.

## Test Failures

Check test isolation and mocks first. Fix the implementation, not the test, unless the test itself is wrong.

## Test Structure

Prefer Arrange-Act-Assert structure, and test names that describe the behavior under test (e.g. `returns empty array when no markets match query`).
