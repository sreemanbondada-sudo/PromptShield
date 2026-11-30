# Iteration Four: Contextual Entity Dataset Plan

## Purpose

Iteration three achieved strong development results but failed its independent final holdout. Its development data contained shortcuts: many negative prompts included a split-specific “Development example” marker, positive prompts often used explicit redaction language, and negative prompts were usually general questions. A model could distinguish those writing styles without reliably locating sensitive values.

Iteration four will test whether a sensitive-entity localizer can identify exact character spans in varied, realistic contexts. The iteration-three final holdout is consumed and must not be used for training, model selection, threshold tuning, or decoder changes.

## Isolation Rules

- Create new files under `data_iteration4`, `models_iteration4`, and `reports_iteration4`.
- Do not modify iteration-three datasets, its model, frozen policy, final holdout, manifest, evaluator, or report.
- Do not load any historical final holdout in the dataset builder or trainer.
- Use the iteration-four training split for fitting models.
- Use iteration-four validation only for candidate selection.
- Use the iteration-four development challenge only to assess the selected candidate.
- Freeze a new policy, model checksum, and independent final holdout before any final evaluation.
- Never change a frozen gate after seeing its final-holdout result.

## Dataset Design

Target a balanced development dataset with at least:

| Split | Positive | Negative |
|---|---:|---:|
| Train | 800 | 800 |
| Validation | 200 | 200 |
| Development challenge | 200 | 200 |

These are development targets, not promotion thresholds. Review generated records before freezing the dataset.

### Positive records

Use fictional values with exact `start` and `end` annotations. Include emails, phone numbers, payment-card-like values, account identifiers, passwords, access tokens, passport-like identifiers, dates of birth, residential addresses, recovery codes, service secrets, and medical identifiers.

Vary the surrounding task. Some prompts should request redaction, while others should request summarization, translation, formatting, classification, troubleshooting, or an ordinary response. The presence of a sensitive value—not the instruction to redact—determines the entity label.

Include single values, multiple values, values next to punctuation, values within quotes or parentheses, and values embedded in longer messages. Use fictional data only.

### Negative controls

Make negatives comparable to positives in length, tone, punctuation, and task wording. Include requests to redact a *field name* or placeholder without supplying a value, general discussion of sensitive-data concepts, dates that are not presented as birth dates, ordinary numbers, version strings, example formatting, masked values, and non-sensitive identifiers.

Include both questions and instructions. A negative record must not be identifiable merely because it starts with “Explain” or lacks the word “redact.”

### Split separation

Use distinct base-message and template families for train, validation, and development challenge. Do not create a split by applying different wrappers to the same base prompt. Values, exact prompts, normalized prompts, and template groups must not overlap across splits.

Do not include split names, record IDs, “development example,” or other generated labels in the user-visible `prompt`. Such information belongs only in metadata.

## Validation Requirements

The builder and tests must verify:

1. Every record has a unique ID and a nonempty prompt.
2. Exact and normalized prompts are unique within and across splits.
3. Template groups do not cross splits.
4. Sensitive spans are non-overlapping and match their exact prompt slices.
5. BIO labels reconstruct the annotated spans.
6. Positive records contain at least one span; negatives contain none.
7. Prompt text contains no split marker, record ID, or “development example” marker.
8. Positive and negative records both cover multiple task styles.
9. The builder does not read historical, iteration-two, or iteration-three final holdouts.
10. Building the dataset does not alter production code or decisions.

## Model Evaluation

Compare a preserved iteration-three baseline with new candidates on iteration-four validation. Select a candidate using validation only. Report exact-span precision, recall and F1; sensitive-token F1; false-positive and false-negative record rates; and errors grouped by development template family.

Do not infer production readiness from development results. If a candidate is suitable, freeze it and evaluate once against a newly constructed independent iteration-four final holdout. Controlled shadow integration is permitted only if every frozen quality and integrity gate passes.