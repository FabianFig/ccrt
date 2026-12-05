# CCRT agent instructions

## Project overview

CCRT (Conflict Casualty Reconciliation Toolkit) is a Python research library for comparing independent conflict-event source accounts while preserving provenance, uncertainty, and disagreement.

Read the relevant repository documentation and inspect the current implementation before making architectural or methodological assumptions.

## Repository guidance

Consult the relevant repository documentation for each task.

- [Project overview and supported functionality](README.md)
- [Contribution and development requirements](CONTRIBUTING.md)
- [Maintainer style guide](docs/style-guide.md)
- [Public API contracts](docs/api.md)
- [Source mappings and research assumptions](docs/source-mappings.md)
- [Usage guide](docs/usage.md)
- [Validation methodology and limitations](docs/validation.md)
- [Release requirements](docs/releasing.md)
- [Changelog and compatibility history](CHANGELOG.md)
- [Dependencies and tooling configuration](pyproject.toml)

Report material discrepancies between documentation, configuration and implementation before changing an established contract.

## Maintainer style

Read and follow the [maintainer style guide](docs/style-guide.md) before writing or modifying code, tests, documentation, comments, docstrings, CLI strings or commit messages. Keep style changes within the scope of the task and follow the repository's Ruff configuration.

## Scientific principles

Preserve the independence and provenance of source accounts.

- A source record is not necessarily a unique real-world incident.
- Candidate pairs are proposed correspondences, not confirmed matches.
- Candidate scores are uncalibrated ranking signals, not probabilities or credibility measures.
- Human review decisions do not establish the factual accuracy of every underlying source claim.
- Missing casualty values are distinct from reported zero values.
- Total fatalities and civilian fatalities are distinct measures.
- Repeated candidate rows must not be treated as independent casualty observations.
- Absence from a dataset does not independently establish underreporting.
- Synthetic benchmarks and passing software tests do not establish real-world matching accuracy.

Preserve original source values, dataset versions, record identifiers, processing assumptions, algorithm settings, and review decisions.

Do not introduce changes that silently erase uncertainty or source disagreement.

## Implementation workflow

Before modifying files:

1. Inspect the current branch, commit, and working-tree state.
2. Identify the relevant implementation, tests, and documentation.
3. Establish the existing behavioural and compatibility contracts.
4. Determine the smallest coherent change that addresses the requested objective.

During implementation:

- Preserve unrelated working-tree changes.
- Limit modifications to the agreed scope.
- Prefer straightforward implementations over unnecessary abstractions.
- Preserve existing valid artefacts, identifiers, and public interfaces unless a change has been explicitly approved.
- Do not silently alter schema, algorithm, fingerprint, or run-identity semantics.
- Update the algorithm ID and evaluation notes when changing date uncertainty or candidate ranking, as required by [CONTRIBUTING.md](CONTRIBUTING.md).
- Update relevant documentation when behaviour changes.
- Avoid adding dependencies or infrastructure without a demonstrated need.

## Testing and verification

Use synthetic fixtures and mocked external requests.

For bug fixes, reproduce the original failure and add targeted regression coverage.

When compatibility matters, verify it with concrete tests against established outputs, identifiers, or versioned fixtures.

Run the relevant tests and, where practical, the full test suite:

```bash
python -m pytest -q
ruff check .
ruff format --check .
```

Inspect the current project configuration for additional verification requirements.

Report checks that failed, were skipped, or could not be executed. Do not present unexecuted checks as successful.

Distinguish software correctness from scientific validation.

## Data access and safety

Do not expose or redistribute credentials, restricted conflict records, private annotations, or sensitive research evidence.

Do not access authenticated external APIs or retrieve live conflict datasets without explicit authorisation.

Use invented examples for public tests, documentation, and reproducible demonstrations.

Follow the applicable access and redistribution terms when retaining, sharing or uploading third-party data.

## Git and release permissions

Unless explicitly authorised:

- Do not commit or push changes.
- Do not publish packages or create releases.
- Do not deploy anything.
- Do not perform destructive Git operations.
- Do not discard unrelated changes.

Follow Conventional Commits when committing is authorised.

## Completion reports

After completing a task, provide a concise report containing:

- What changed and why.
- Relevant modified files.
- Regression tests added or updated.
- Commands executed and actual results.
- Compatibility considerations.
- Scientific implications, where relevant.
- Unresolved issues or limitations.
- Any unexpected changes or decisions requiring maintainer input.

Ground important claims in inspected code and reproducible evidence. Clearly distinguish verified findings from hypotheses, recommendations, and unverified observations.
