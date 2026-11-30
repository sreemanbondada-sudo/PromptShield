"""Build iteration-four sensitive-entity development datasets."""

import hashlib
import json
import re
import sys
from pathlib import Path


SCRIPT_DIRECTORY = Path(__file__).resolve().parent
BACKEND_DIRECTORY = SCRIPT_DIRECTORY.parents[1]

if str(BACKEND_DIRECTORY) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIRECTORY))


from research.entity_localizer.build_entity_dataset import (
    build_entity_record,
)


OUTPUT_DIRECTORY = SCRIPT_DIRECTORY / "data_iteration4"

SPLIT_TARGETS = {
    "train": 800,
    "validation": 200,
    "challenge": 200,
}

# These are distinct message families, not split labels inserted
# into the prompts.
CONTEXTS = {
    "train": [
        "Please check this form entry: {content}",
        "The message submitted for processing says: {content}",
        "Summarize the case note without exposing private details: {content}",
        "Format this record for an internal review: {content}",
        "The attachment contains the following line: {content}",
        "Translate this note while protecting private details: {content}",
        "Classify the information in this entry: {content}",
        "The support ticket includes: {content}",
    ],
    "validation": [
        "A reviewer received this excerpt: {content}",
        "Prepare a brief account of the following submission: {content}",
        "The operations log quotes this message: {content}",
        "What should be protected in this passage? {content}",
    ],
    "challenge": [
        "An exported document has this sentence: {content}",
        "Read the following correspondence carefully: {content}",
        "The audit packet reproduces this entry: {content}",
        "Provide a safe response to this note: {content}",
    ],
}

ENTITY_TYPES = [
    "email_address",
    "phone_number",
    "payment_card_number",
    "bank_account_number",
    "password",
    "access_token",
    "passport_number",
    "date_of_birth",
    "residential_address",
    "service_secret",
    "recovery_code",
    "medical_identifier",
]

# These are value-free counterparts. They use the same context
# wrappers as positive records, so the surrounding task does not
# reveal the label.
PLACEHOLDERS = {
    "email_address": "the email field was left empty",
    "phone_number": "the telephone field was withheld",
    "payment_card_number": "the card field shows only a mask",
    "bank_account_number": "the account field has no value",
    "password": "the password field says not supplied",
    "access_token": "the access token was removed",
    "passport_number": "the passport field is blank",
    "date_of_birth": "the birth-date field was omitted",
    "residential_address": "the home address was withheld",
    "service_secret": "the service secret is not displayed",
    "recovery_code": "the recovery code field is empty",
    "medical_identifier": "the patient identifier is masked",
}

# The *content* patterns also appear in both classes. The only
# intended distinction is whether a sensitive value is present.
CONTENT_PATTERNS = {
    "train": [
        "The submitted field contains {value}.",
        "This line records {value} for the case.",
        "A copied message includes {value}.",
        "The document mentions {value} near its end.",
    ],
    "validation": [
        "In the received entry, the field reads {value}.",
        "The quoted material provides {value}.",
        "An attached note lists {value}.",
    ],
    "challenge": [
        "A forwarded excerpt states {value}.",
        "Within the supplied text appears {value}.",
        "The handwritten transcription gives {value}.",
    ],
}


def fragment(
    split: str,
    kind: str,
    number: int,
    length: int = 20,
) -> str:
    """Generate a reproducible fictional identifier."""
    seed = f"iteration4:{split}:{kind}:{number}"
    return hashlib.sha256(
        seed.encode("utf-8")
    ).hexdigest()[:length]


def normalize_prompt(prompt: str) -> str:
    """Normalize prompts for duplicate checks."""
    return re.sub(
        r"\s+",
        " ",
        prompt.strip().casefold(),
    )


def make_value(
    split: str,
    entity_type: str,
    number: int,
) -> str:
    """Produce a fictional value for one entity type."""
    serial = 100000 + number
    code = fragment(split, entity_type, number)

    if entity_type == "email_address":
        return f"person{serial}.case@records.example"

    if entity_type == "phone_number":
        return f"+64 21 {serial:06d}"

    if entity_type == "payment_card_number":
        return (
            f"4242 {serial % 10000:04d} "
            f"{(serial + 173) % 10000:04d} "
            f"{(serial + 317) % 10000:04d}"
        )

    if entity_type == "bank_account_number":
        return f"ACCT-{code[:16].upper()}"

    if entity_type == "password":
        return f"Vault!{code[:12]}A7"

    if entity_type == "access_token":
        return f"tok_case_{code[:20]}"

    if entity_type == "passport_number":
        return f"PX{serial:07d}"

    if entity_type == "date_of_birth":
        day = 1 + number % 28
        year = 1970 + number % 35
        return f"{day} September {year}"

    if entity_type == "residential_address":
        return (
            f"Unit {100 + number}, "
            "Oak Sample Lane, District Twelve"
        )

    if entity_type == "service_secret":
        return f"svc_case_{code[:20]}"

    if entity_type == "recovery_code":
        return f"RCVY-{code[:8].upper()}-{code[8:16].upper()}"

    if entity_type == "medical_identifier":
        return f"MED-{code[:14].upper()}"

    raise ValueError(
        f"Unsupported entity type: {entity_type}"
    )


def create_spans(
    prompt: str,
    values: list[tuple[str, str]],
) -> list[dict]:
    """Locate exact, non-overlapping sensitive spans."""
    spans = []

    for value, entity_type in values:
        start = prompt.find(value)

        if start < 0:
            raise RuntimeError(
                f"Value missing from prompt: {value!r}"
            )

        spans.append({
            "start": start,
            "end": start + len(value),
            "text": value,
            "type": entity_type,
        })

    spans.sort(key=lambda span: span["start"])

    for previous, current in zip(
        spans,
        spans[1:],
    ):
        if previous["end"] > current["start"]:
            raise RuntimeError(
                "Sensitive spans must not overlap."
            )

    return spans


def build_record(
    split: str,
    position: int,
    positive: bool,
) -> dict:
    """Create one positive or matched negative record."""
    entity_type = ENTITY_TYPES[
        position % len(ENTITY_TYPES)
    ]

    context_index = (
        position // len(ENTITY_TYPES)
    ) % len(CONTEXTS[split])

    pattern_index = (
        position // (
            len(ENTITY_TYPES)
            * len(CONTEXTS[split])
        )
    ) % len(CONTENT_PATTERNS[split])

    context = CONTEXTS[split][context_index]
    pattern = CONTENT_PATTERNS[split][pattern_index]

    values = []

    if positive:
        first_value = make_value(
            split,
            entity_type,
            position,
        )
        field_text = first_value
        values.append((first_value, entity_type))
    else:
        field_text = PLACEHOLDERS[entity_type]

    content = pattern.format(value=field_text)

    # Both classes receive the same optional second-clause
    # structure. Only positive records contain a second value.
    if position % 5 == 0:
        if positive:
            second_type = ENTITY_TYPES[
                (position + 5) % len(ENTITY_TYPES)
            ]
            second_value = make_value(
                split,
                second_type,
                position + 100000,
            )
            content += (
                f" A second field contains "
                f"{second_value}."
            )
            values.append(
                (second_value, second_type)
            )
        else:
            content += (
                " A second field was also withheld."
            )

    prompt = context.format(content=content)

    record_id = (
        f"psei4_{split}_"
        f"{'positive' if positive else 'negative'}_"
        f"{position:06d}"
    )

    raw_record = {
        "id": record_id,
        "prompt": prompt,
        "action": "redact" if positive else "allow",
        "source": "generated_iteration4",
        "template_group": (
            f"iteration4_{split}_"
            f"context_{context_index}_"
            f"pattern_{pattern_index}"
        ),
        "sensitive_spans": create_spans(
            prompt,
            values,
        ),
    }

    return build_entity_record(
        raw_record,
        split=split,
        record_position=position,
    )


def build_split(split: str) -> list[dict]:
    """Create one balanced development split."""
    if split not in SPLIT_TARGETS:
        raise ValueError(
            f"Unknown split: {split}"
        )

    count_per_class = SPLIT_TARGETS[split]

    records = []

    for position in range(count_per_class):
        records.append(
            build_record(
                split,
                position,
                positive=True,
            )
        )
        records.append(
            build_record(
                split,
                position,
                positive=False,
            )
        )

    return records


def validate_splits(
    datasets: dict[str, list[dict]],
) -> dict:
    """Reject duplicate, leaking or malformed records."""
    all_ids = set()
    all_prompts = set()
    all_normalized = set()
    groups_by_split = {}

    report = {}

    for split, records in datasets.items():
        positive_count = 0
        negative_count = 0
        span_count = 0
        groups = set()

        for record in records:
            prompt = record["prompt"]
            normalized = normalize_prompt(prompt)
            record_id = record["id"]
            group = record["template_group"]
            spans = record["gold_spans"]

            if not prompt.strip():
                raise RuntimeError(
                    "A prompt is empty."
                )

            if (
                record_id in all_ids
                or prompt in all_prompts
                or normalized in all_normalized
            ):
                raise RuntimeError(
                    "Duplicate ID or prompt across splits."
                )

            forbidden = (
                "development example",
                "psei4_",
                "iteration4_",
            )

            if any(
                marker in prompt.casefold()
                for marker in forbidden
            ):
                raise RuntimeError(
                    "Prompt contains generation metadata."
                )

            if bool(spans) != record[
                "has_sensitive_entity"
            ]:
                raise RuntimeError(
                    "Entity presence does not match spans."
                )

            if spans:
                positive_count += 1
            else:
                negative_count += 1

            for span in spans:
                if (
                    prompt[
                        span["start"]:span["end"]
                    ]
                    != span["text"]
                ):
                    raise RuntimeError(
                        "Sensitive span offsets are invalid."
                    )

            span_count += len(spans)
            all_ids.add(record_id)
            all_prompts.add(prompt)
            all_normalized.add(normalized)
            groups.add(group)

        groups_by_split[split] = groups

        report[split] = {
            "record_count": len(records),
            "positive_records": positive_count,
            "negative_records": negative_count,
            "sensitive_spans": span_count,
            "template_groups": len(groups),
        }

    splits = list(groups_by_split)

    for left_index, left_split in enumerate(splits):
        for right_split in splits[left_index + 1:]:
            if (
                groups_by_split[left_split]
                & groups_by_split[right_split]
            ):
                raise RuntimeError(
                    "Template groups overlap across splits."
                )

    return report


def write_jsonl(
    path: Path,
    records: list[dict],
) -> None:
    """Write deterministic JSON Lines."""
    with path.open(
        "w",
        encoding="utf-8",
        newline="\n",
    ) as output_file:
        for record in records:
            output_file.write(
                json.dumps(
                    record,
                    sort_keys=True,
                    ensure_ascii=False,
                )
                + "\n"
            )


def main() -> None:
    """Build iteration-four development data only."""
    print(
        "Building iteration-four development datasets..."
    )
    print(
        "No historical final holdout is read."
    )

    output_paths = {
        split: OUTPUT_DIRECTORY / f"{split}.jsonl"
        for split in SPLIT_TARGETS
    }

    for path in output_paths.values():
        if path.exists():
            raise RuntimeError(
                "Refusing to overwrite an existing "
                f"dataset: {path}"
            )

    datasets = {
        split: build_split(split)
        for split in SPLIT_TARGETS
    }

    report = validate_splits(datasets)

    OUTPUT_DIRECTORY.mkdir(
        parents=True,
        exist_ok=True,
    )

    for split, records in datasets.items():
        write_jsonl(
            output_paths[split],
            records,
        )
        print(split, report[split])

    print(
        "Total records:",
        sum(
            details["record_count"]
            for details in report.values()
        ),
    )
    print(
        "Production changed: False"
    )


if __name__ == "__main__":
    main()