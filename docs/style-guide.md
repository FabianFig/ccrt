# CCRT maintainer style guide

## Purpose and authority

This document establishes the maintainer's preferred coding, commenting, documentation, terminology, and research communication conventions for the Conflict Casualty Reconciliation Toolkit (CCRT).

Explicit preferences in this document take precedence over stylistic patterns inferred from historical code.

These conventions apply to new contributions and relevant modifications. They do not authorise unrelated stylistic rewrites, identifier changes, or repository-wide formatting changes.

Preserve existing public interfaces, scientific principles and compatibility requirements. Follow the contribution requirements and report any substantive conflict with this guide. [Contributing and learning](../CONTRIBUTING.md)

Where this guide does not establish a preference, follow the surrounding implementation and exercise reasonable judgement.

## General development style

Write readable, purposeful, and technically precise code.

Prefer straightforward implementations over unnecessary abstractions. Use established project terminology and implementation patterns unless there is a demonstrated reason to change them.

Code should be approachable to someone learning about the implementation while remaining suitable for an experienced developer or researcher.

Use descriptive comments, blank lines, appropriately scoped functions, and meaningful section headers to organise code.

Avoid:

- Unnecessary abstraction and indirection.
- Excessively compressed or clever implementations.
- Unnecessarily verbose variable and function names.
- Generic assistant-generated boilerplate.
- Stylistic rewrites unrelated to the task.
- Introducing new conventions without a clear benefit.

Readability and maintainability should take precedence over stylistic minimalism.

## Comments and code organisation

### Capitalisation and punctuation

Begin comments with a capital letter unless the first word is a literal identifier, command, or other case-sensitive value.

Use punctuation naturally. Complete sentences may end with a full stop, while short descriptive fragments may omit terminal punctuation.

Both of the following are acceptable:

```python
# Missing geographic coordinates
```

```python
# Preserve the original source date for provenance.
```

Do not enforce a universal terminal punctuation rule.

Preserve the spelling and capitalisation of literal code identifiers and external names.

### Comment frequency and purpose

Use comments moderately.

Comments may describe:

- Logical operations and implementation stages.
- Non-obvious behaviour.
- Mathematical and methodological assumptions.
- Data-integrity requirements.
- Compatibility considerations.
- Source-specific conventions.
- Reasons for implementation decisions.
- Important edge cases and failure modes.

Comments do not need to exclusively explain non-obvious behaviour. Describing relatively straightforward operations is acceptable when it helps a reader follow the implementation sequentially.

For example:

```python
# Parse the original source date.
reference_date = parse_date(raw_date)

# Determine the candidate search interval.
start, end = date_interval(reference_date, precision)

# Preserve the original source values.
raw_json = serialize_record(record)
```

Avoid commenting on every individual statement or adding commentary that contributes nothing to the reader's understanding.

Place comments immediately above the relevant operation or logical block.

Prefer standalone comments over trailing comments, although trailing comments are acceptable for short, locally relevant details.

### Section headers

Use descriptive comment headers to organise longer functions, modules, and scripts into meaningful stages.

Preferred format:

```python
# === DATE PROCESSING ===
```

Use uppercase descriptive labels surrounded by three equals signs on each side.

For example:

```python
# === DATE PROCESSING ===

# Parse the date.
reference_date = parse_date(raw_date)

# Determine the candidate search interval.
start, end = date_interval(reference_date, precision)


# === GEOGRAPHIC VALIDATION ===

# Check whether the coordinates are valid.
validate_coordinates(latitude, longitude)

# Normalize the country name.
country = normalize_country(raw_country)


# === CANDIDATE GENERATION ===

# Calculate the distance between the reported locations.
distance_km = haversine(left, right)

# Exclude records outside the configured distance threshold.
if distance_km > max_km:
    return None
```

Use section headers when they improve readability and navigation. Do not require them in every short function or straightforward module.

Use ordinary blank lines to separate logical blocks.

Avoid unnecessarily elaborate ASCII art, large decorative banners, or repeated separators that add visual clutter without improving organisation.

## Docstrings

Use descriptive but selective docstrings.

Provide docstrings when they help explain a module, class, public interface, complicated operation, important assumption, or consequential contract.

Do not require a docstring for every trivial function or private helper.

Use triple double quotes.

Short docstrings may occupy a single line:

```python
"""Generate candidate pairs while preserving source ambiguity."""
```

Multiline docstrings should start with a concise description, followed by a blank line and any additional explanation:

```python
"""Calculate the minimum separation between two date intervals.

Overlapping intervals have a gap of zero regardless of their
duration or precision.
"""
```

Docstrings should explain purpose, behaviour, assumptions, and meaningful limitations rather than merely restating function names or signatures.

Formal `Args`, `Returns`, and `Raises` sections are not mandatory.

Use structured parameter documentation where the complexity of an interface genuinely warrants it.

Use American English in Python docstrings.

## Naming conventions

Preserve established Python naming conventions:

- `snake_case` for functions, variables, parameters, and fields.
- `PascalCase` for classes.
- `UPPER_SNAKE_CASE` for module-level constants.
- Leading underscores for implementation-private helpers where appropriate.

Prefer descriptive domain-specific names without unnecessary verbosity.

Use meaningful unit suffixes where relevant:

```python
distance_km
days_apart
timeout_seconds
```

Preserve established acronym capitalisation, such as `UCDPClient`.

Use American English for new code identifiers.

Prefer names that communicate the actual meaning of a value rather than relying on vague abstractions.

For example:

```python
candidate_count
source_id
reference_date
review_status
```

Do not rename existing public identifiers or source-native fields merely to standardise spelling or style.

Preserve the literal field names used by external datasets and APIs where necessary.

## Type annotations

Annotate all new functions and methods, including private helpers.

Include parameter and return annotations where applicable. Follow ordinary Python conventions for `self` and `cls`.

Use syntax compatible with CCRT's supported Python versions, including Python 3.10.

For example:

```python
def normalize_country(
    country: str,
    aliases: dict[str, str],
) -> str:
    ...
```

Prefer modern supported annotation syntax:

```python
str | None
list[SourceRecord]
dict[str, int]
```

Use `-> None` for functions that do not return a value.

Avoid unnecessary use of `Any` when a meaningful type can be established.

Use type aliases or more specialised annotations when they materially improve readability or correctness.

When modifying an existing function, improve its annotations where relevant to the task and safe to do so.

Do not introduce repository-wide annotation changes or new type-checking infrastructure as part of unrelated work.

Preserve existing public function signatures unless an interface change has been explicitly approved.

## Imports and formatting

Follow the existing Ruff configuration in `pyproject.toml`.

At the audited v0.1.0 baseline, Ruff targets Python 3.10, uses a configured line length of 110, and enables the following lint rules:

```text
E4, E7, E9, F, I
```

Inspect the current configuration before relying on these values.

Organise imports into the established groups:

1. Future imports, where required.
2. Standard-library imports.
3. Third-party imports.
4. Project imports.

Separate groups with blank lines.

Use deferred imports where justified by optional dependencies or execution requirements.

Preserve the established approach to optional dependencies.

Do not introduce new formatting tools or change the existing Ruff configuration without a demonstrated need.

Run the relevant lint and formatting checks after modifications:

```bash
ruff check .
ruff format --check .
```

Do not manually enforce formatting rules that conflict with the configured formatter.

## Spelling and punctuation

### British English for documentation

Use British English in human-facing project documentation, including:

- README files.
- Research and methodology documentation.
- API documentation.
- Usage guides.
- Explanatory notebook Markdown.
- Contribution guides.
- Changelog prose.
- Research reports.
- Project planning documents.

Examples include:

| British English |
|---|
| normalise |
| normalisation |
| behaviour |
| labelled |
| organisation |
| modelling |
| analyse |
| artefact |
| licence as a noun |
| license as a verb |

### American English for code-facing text

Use American English in:

- Python identifiers.
- Comments.
- Docstrings.
- Test names.
- CLI help and output.
- Error and warning messages.
- Other code-facing strings.

Examples include:

| American English |
|---|
| normalize |
| normalization |
| behavior |
| labeled |
| organization |
| modeling |
| analyze |
| artifact |
| license |

Preserve existing public identifiers, external source fields, official names, quoted material, and dependency terminology.

Do not rename established interfaces merely to enforce spelling preferences.

### Dashes and punctuation

Use ordinary ASCII hyphens instead of em dashes or en dashes in newly authored prose and code-facing text.

For example:

```text
Python 3.10-3.14
UCDP-ACLED comparison
source-specific validation
```

Avoid decorative or rhetorical dash usage.

Use commas, colons, semicolons, or separate sentences when they communicate the relationship more clearly.

For example:

Preferred:

"The candidate score is a proximity ranking, not a probability."

Avoid unnecessarily dramatic punctuation or sentence constructions.

Do not alter mathematical notation, exact quotations, external identifiers, bibliographic titles, or existing compatibility-sensitive strings merely to enforce punctuation preferences.

## Errors, warnings, and CLI wording

### Errors and warnings

Use direct, informative, and actionable error messages wherever possible.

Identify the relevant failed condition and include useful context, such as:

- Field name.
- Source identifier.
- File path.
- Input line.
- Configuration option.
- Expected value or format.

Where a clear recovery action exists, include it.

For example:

```python
raise ValueError(
    f"output exists: {path}; choose another destination"
)
```

```python
raise ValueError(
    f"invalid CSV at line {line_number}; check field quoting"
)
```

Prefer concise lowercase diagnostic fragments without a final full stop, consistent with the existing repository.

Use appropriate capitalisation for provider names, literal identifiers, and complete instructional messages.

Avoid vague diagnostics:

```python
raise ValueError("Something went wrong")
```

Do not invent a recovery action when one cannot be established.

Distinguish a physical input line from a logical CSV record or row when that distinction matters.

Do not expose credentials, restricted record contents, or unnecessary sensitive information through error messages.

### CLI help

Use concise, capitalised phrases for CLI help, generally without a terminal full stop.

Describe the purpose of an argument or the relevant behaviour rather than restating its name.

For example:

```python
help="GED release or export snapshot label"
```

```python
help="Maximum distance between candidate records in kilometers"
```

Preserve kebab-case for multiword CLI flags.

### CLI output

Batch command output should prioritise meaningful counts, paths, and outcomes.

For example:

```text
Imported 120 records; 2 validation issues
Generated 45 candidate pairs
Wrote results/run.json
```

Interactive prompts should be clear, compact, and sufficiently descriptive.

Avoid unnecessary success messages, excessive visual decoration, or generic assistant-style commentary.

Preserve established exit-code and diagnostic contracts.

## Testing conventions

Use the existing pytest-based testing structure.

Prefer standalone test functions with descriptive behaviour-oriented names:

```python
def test_candidates_preserve_overlapping_intervals() -> None:
    ...
```

Use plain assertions, shared fixtures, `pytest.mark.parametrize`, `tmp_path`, `pytest.raises` and `pytest.approx` where appropriate.

Tests should verify observable behaviour and meaningful invariants rather than simply reproducing implementation details.

For regression fixes, reproduce the original failure and demonstrate that the corrected implementation addresses it.

When compatibility matters, include concrete checks against established outputs, fingerprints, identifiers, or versioned fixtures.

Use comments in tests where they explain:

- Important assumptions.
- Fixture choices.
- Expected values.
- Mathematical reasoning.
- Regression conditions.
- The stages of a more complicated test.

Ordinary Arrange, Act, and Assert comments are not required. They may be used when they genuinely improve the readability of a longer test.

Use synthetic or invented source records and mocked external requests.

Do not introduce restricted conflict records into public tests or examples.

Do not claim that passing software tests demonstrates scientific validity or real-world matching accuracy.

## Documentation style

### General approach

Write explanatory, research-oriented documentation in natural and technically precise British English.

Explain how the software works and provide sufficient context for readers to understand the relevant scientific or technical concepts.

Keep the README relatively concise. Use dedicated documentation for:

- Detailed workflows.
- Source semantics.
- API contracts.
- Research assumptions.
- Evaluation methodology.
- Experimental results.
- Important architectural decisions.

Avoid:

- Marketing language.
- Generic assistant-generated introductions.
- Excessive formality.
- Repetitive disclaimers.
- Unnecessary summaries of preceding paragraphs.
- Unsupported claims of accuracy, robustness, or scientific validity.
- Descriptions that merely reproduce source code in prose.

### Technical and research prose

Maintain an appropriate level of academic and technical precision without making the prose unnecessarily dense, convoluted, or jargon-heavy.

Use established scientific and technical terminology where it communicates a specific concept more accurately.

Terms such as the following are appropriate when relevant:

- Candidate retrieval.
- Data provenance.
- Geographic precision.
- Temporal uncertainty.
- Record linkage.
- Inter-annotator agreement.
- Information retrieval.
- Statistical inference.
- Evaluation leakage.
- Semantic similarity.

Introduce unfamiliar terminology with a concise explanation when appropriate.

Do not use unnecessarily sophisticated vocabulary merely to make the writing sound more scholarly.

Avoid both excessive simplification and excessive technical abstraction.

For example:

Too convoluted:

"The reconciliation framework operationalises a spatiotemporal proximity-based candidate retrieval paradigm to facilitate cross-source incident correspondence while preserving epistemic uncertainty inherent in heterogeneous observational datasets."

Too simplified:

"CCRT checks whether events happened near each other."

Preferred:

"CCRT compares the dates and reported locations of conflict events to identify potential matches between sources. These matches are treated as candidates because proximity alone cannot establish that two records describe the same incident."

The preferred style retains technical substance while remaining straightforward to read.

### Markdown formatting

Use sentence-case headings.

Use backticks for literal paths, commands, identifiers, field names, and stored status values.

Use language-tagged code blocks.

Use tables when comparison benefits from a structured presentation.

Use numbered steps for actual procedures rather than imposing numbered structures on ordinary explanatory prose.

Prefer coherent paragraphs for explanations of scientific and methodological concepts.

Avoid excessive nesting of headings, lists, and subsections.

Use bold emphasis selectively for genuinely important terms or findings.

Do not use decorative badges, emojis, or visual embellishments unless they serve an explicit practical purpose.

## Methodological explanations and further reading

CCRT is both a research software project and an opportunity for the maintainer and future contributors to develop a deeper understanding of conflict-event analysis, data science, mathematics, statistics, and related research methods.

Where CCRT introduces a meaningful mathematical, statistical, scientific, or methodological concept, provide a concise explanation and, where appropriate, a link to a relevant learning resource.

Ordinarily, explain:

- What the method or concept does.
- Why it is relevant to CCRT.
- Any immediately important assumptions or limitations.

A few sentences will generally be sufficient.

Do not turn routine documentation into an extensive literature review, textbook chapter, or exhaustive justification of every mathematical function.

The purpose is to give readers enough context to understand the implementation and an opportunity to study the underlying topic independently.

### Example of Haversine distance

The Haversine formula calculates great-circle distance between two points on a sphere. CCRT uses it to compare reported coordinates. The calculation models the Earth as a sphere and uses point locations. [Haversine formula](https://en.wikipedia.org/wiki/Haversine_formula) · [CCRT candidate selection and ranking](source-mappings.md#candidate-selection-and-ranking)

### Example of precision and recall

Precision measures the share of retrieved candidate pairs labelled as true links. Recall measures the share of all true links in the evaluation sample that were retrieved. For empirical evaluation, use independently adjudicated labels covering the declared sample, including true links the matcher missed. [Introduction to Information Retrieval, section 8.3](https://nlp.stanford.edu/IR-book/pdf/irbookonlinereading.pdf#page=192) · [CCRT validation methodology](validation.md#prior-source-import-checks-and-future-linkage-validation)

### Selecting resources

Prefer accessible and credible resources, such as:

- University teaching materials.
- Textbooks and openly available textbook chapters.
- Relevant research papers.
- Authoritative reference articles.
- Official methodological documentation.
- Established research institutions.
- Educational resources explaining mathematical or statistical concepts.

Formal academic papers are not necessary for every concept. An accessible explanation may be more useful when introducing a subject.

For consequential scientific claims, methodological decisions, or literature comparisons, prioritise primary literature and authoritative sources.

Resources should help the reader understand the underlying concept rather than merely reproduce its programming implementation.

For example, when introducing a geographic distance function, link to an explanation of the mathematics rather than a generic Python implementation tutorial.

Verify references and URLs before including them in project documentation. Do not fabricate citations or add references solely to make documentation appear more academic.

### Placement of methodological explanations

Place explanations and further-reading links in the most relevant documentation or docstring.

A short code comment may introduce the concept where it helps explain the implementation:

```python
# Calculate the great-circle distance using the Haversine formula.
distance_km = haversine(left, right)
```

The corresponding documentation can provide the concise explanation and further-reading link.

Do not duplicate the same explanation and link throughout multiple files unnecessarily.

More extensive methodological justification belongs in dedicated research documentation, experimental reports, or discussions of consequential scientific decisions.

## Scientific terminology and wording

Use the terminology below to preserve the distinctions between source records, proposed links, review judgements and evaluation results. [Source mappings and research assumptions](source-mappings.md) · [Public API](api.md) · [Validation status and practical limits](validation.md)

### Source accounts and records

Use **source account** or **source record** when referring to a record supplied by an individual publisher.

Do not automatically describe a source record as a unique real-world incident.

### Candidate pairs and links

Use **candidate pair** or **candidate link** when referring to a proposed cross-source correspondence.

Do not describe an unreviewed candidate as a confirmed match.

### Review decisions

Use **review decision** when referring to a human correspondence judgement.

Preserve the established stored statuses:

```text
accepted
rejected
unresolved
```

Changing status values in serialised formats requires an approved interface change.

### Candidate scores

Describe the current candidate score as an uncalibrated proximity ranking or ranking signal.

Do not describe it as:

- A probability of event identity.
- A calibrated confidence score.
- A source credibility measure.
- Proof that two records describe the same incident.
- A measure of the factual accuracy of a casualty estimate.

### Unlinked records

Use **unlinked** for records that have no generated candidate under the relevant matching configuration.

Do not equate an unlinked record with an unreported incident, false claim, or confirmed coverage gap.

### Casualty terminology

Distinguish between:

- Total fatalities.
- Civilian fatalities.
- Other source-specific casualty measures.
- Missing values.
- Reported zero values.
- Estimates, bounds, and source observations.

Do not use these terms interchangeably.

### Dataset terminology

Distinguish a UCDP GED release from an ACLED export snapshot label.

Preserve source-specific definitions and terminology where methodological differences matter.

### Evaluation terminology

Distinguish between:

- Software correctness.
- Synthetic benchmark results.
- Candidate retrieval quality.
- Human review quality.
- Empirical linkage accuracy.
- Scientific validity.

Do not present one as evidence of another without a justified evaluation design.

### Preferred spellings and compounds

Use consistent wording in newly authored material:

- underreporting
- source-specific
- non-empty in ordinary prose
- real-world
- cross-source
- many-to-many
- ground truth, where methodologically appropriate
- candidate-blind
- data integrity

Preserve existing identifiers, diagnostic contracts, and quoted terminology where changes would affect compatibility or accuracy.

## Commit messages

Follow the [Conventional Commits specification](https://www.conventionalcommits.org/en/v1.0.0/) when authorised to commit.

Preferred structure:

```text
<type>(<optional scope>): <description>
```

Use concise, action-led descriptions.

Examples:

```text
fix(loaders): reject malformed CSV input
```

```text
fix(storage): prevent stale review writes
```

```text
test(export): cover Parquet coordinate round trips
```

```text
docs(methodology): explain temporal interval matching
```

```text
feat(review): support additional correspondence types
```

Common commit types include:

| Type | Purpose |
|---|---|
| feat | New functionality |
| fix | Correction of defective behaviour |
| docs | Documentation changes |
| test | Test additions or modifications |
| refactor | Internal restructuring without intended behavioural change |
| perf | Performance improvements |
| build | Build or dependency changes |
| ci | Continuous integration changes |
| chore | Routine maintenance |

Use scopes where they help identify the affected subsystem.

Avoid unnecessarily long subjects.

Use a commit body when additional context, compatibility implications, methodological considerations, or important implementation decisions need to be recorded.

Clearly identify breaking changes when applicable.

Do not commit, push, publish, deploy, or perform destructive Git operations without the maintainer's authorisation.

These conventions describe how commits should be written when committing has been authorised.

## Changelog and release wording

Use clear, concise descriptions of user-visible changes.

Use British English for changelog prose.

Prefer past-tense action-led entries:

```markdown
- Added validation for malformed CSV input.
- Preserved existing dataset fingerprints during Parquet export.
- Fixed stale review sessions overwriting saved decisions.
- Clarified the interpretation of candidate scores.
```

Explain compatibility implications when relevant.

Distinguish bug fixes from deliberate changes to algorithmic behaviour, source mappings, or scientific assumptions.

Do not describe an unvalidated matching improvement as an established accuracy improvement.

Use version headings and appropriate subsections when the size of a release warrants them.

Preserve the existing changelog structure unless there is a demonstrated reason to change it.

## Application by coding agents

These conventions apply to contributions produced with coding assistants.

Agents should inspect neighbouring code, existing tests, and relevant documentation before making changes.

Preserve established project conventions and explicitly stated maintainer preferences.

When preparing implementation prompts, include the style requirements relevant to the requested task.

Do not reproduce the entire style guide in every prompt when the agent can access an approved local copy.

Do not introduce unrelated stylistic changes while implementing a bug fix, feature, or research experiment.

Where existing code differs from this guide, preserve surrounding code unless:

- The relevant code is already being meaningfully modified.
- The change is necessary for correctness or readability.
- The maintainer explicitly requests stylistic consolidation.

Do not sacrifice correctness, scientific validity, reproducibility, compatibility, or security merely to satisfy a stylistic preference.

When a substantive conflict arises between these concerns and the style guide, explain the conflict and recommend an appropriate resolution.

## Application by research and planning assistants

Research and planning assistants should use this guide for the following work.

- Development plans.
- Technical explanations.
- Research discussions.
- Architectural recommendations.
- Coding-agent prompts.
- Documentation drafts.
- Reviews of implementation reports.
- Experimental proposals.

Communicate in clear, technically informed English.

Do not turn ordinary project discussions into unnecessarily formal research reports.

When explaining a mathematical or methodological concept, provide a concise explanation and relevant further reading where useful.

Retain enough technical detail to support informed decision-making without overwhelming the maintainer with jargon or unnecessarily convoluted explanations.

Base plans and reviews on the public repository's documented requirements and inspected implementation. State assumptions and open questions, distinguish proposed changes from verified findings and record any decision that needs maintainer input. Give implementation prompts the relevant repository references, task scope, compatibility constraints and verification criteria. Review reports against the actual changes and checks performed.

The level of detail required in a coding-agent implementation prompt may be considerably greater than the level of detail needed in an ordinary conversation.

Preserve this distinction.

## Maintaining the style guide

This guide records explicit maintainer preferences alongside established repository conventions.

It is a living document and may be revised as CCRT develops.

Do not infer that an isolated historical example overrides an explicitly stated preference.

When new inconsistencies arise, distinguish between:

- Established maintainer preferences.
- Existing repository conventions.
- External requirements.
- Compatibility-sensitive behaviour.
- Decisions that remain unspecified.

Recommend reasonable defaults where appropriate. Seek maintainer input when a stylistic decision is consequential or likely to affect a substantial amount of future work.

Avoid repeatedly revisiting settled preferences without a meaningful reason.

The objective is to maintain a recognisable, coherent development style throughout CCRT while preserving the technical and scientific quality of the project.
