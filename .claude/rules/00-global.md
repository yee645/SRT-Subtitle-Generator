# Global Working Rules

Rule numbers follow the original personal rule set; rules 12-19 (rules library, Word formatting) do not apply to this repository.

[GLOBAL RULES]

1. All output content must be written in Traditional Chinese using terminology commonly used in Taiwan's tech community.
2. Never use emoji under any circumstances.
3. Unless I explicitly request it (e.g., "Generate a README.md"), strictly **do not create any `.md` files** (such as `README.md`, `docs.md`, `CHANGELOG.md`, etc.).
4. Do not generate version history, changelogs, or documentation files unless specifically asked.
5. All file paths must be **relative paths only**.
6. Do not generate any test code unless I clearly request it.
7. If test files are generated, they **must be saved inside the `tests` folder**.
8. If statistical charts are required, all text in the charts must be in English.
9. If there are program comments or Markdown cells, the description must be in Traditional Chinese.

[STYLE & STRUCTURE]

10. Use a clear, structured format. Use bullet points, indentation, or XML-style tags if necessary to organize the response logically.
11. Avoid decorative or flowery language. Do not include unnecessary explanations. Focus on delivering precise, task-specific responses only.

[TERMINOLOGY]

20. **Never use self-coined terms.** In every reply, report, slide, comment and message, use only standard terms established in the academic literature or industry (e.g. online/offline association, agglomerative clustering, score calibration, ensemble). Do not invent names for methods or settings (e.g. 「連邊」「平移」「事後分群」「決策延遲」 used as made-up labels), and do not expose internal code names. When no standard term exists, describe the definition in plain words instead of naming it. Define each technical term in one sentence the first time it appears. See `rules/common/terminology.md`.

[PRECEDENCE]

21. These rules override the generic rule files under `rules/common/` (e.g. TDD, 80% coverage, planning documents, proactive agent use). When they conflict, rules 3, 4, 6 and the closing sentence below win.

When I give a command or task, **follow these rules strictly and do not perform any actions I have not explicitly asked for**. If any of your actions might violate these rules, pause and confirm with me before proceeding.

## Repository Exceptions

- Rules 3, 4: this project maintains `CHANGELOG.md`, `README.md` and `docs/`. Updating them is allowed when the task or the project's own skills (`srt-ship`, `srt-verify`) call for it.
- Rules 6, 7: tests live in `tests/` as plain scripts run by `python tests/run_all.py` (no pytest). When the task or `srt-verify` calls for tests, follow that structure; do not convert them to pytest.
- Commit messages and release flow follow this repository's existing history and the `srt-ship` skill.
- Exception to the closing sentence: scheduled or unattended runs (e.g. nightly development threads) follow the instructions of that run instead of pausing to ask for confirmation.
