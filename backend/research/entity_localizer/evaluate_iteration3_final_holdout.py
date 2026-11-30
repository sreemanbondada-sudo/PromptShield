"""One-time protected evaluation of the iteration-three entity model."""

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib


SCRIPT_DIRECTORY = Path(__file__).resolve().parent
BACKEND_DIRECTORY = SCRIPT_DIRECTORY.parents[1]

if str(BACKEND_DIRECTORY) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIRECTORY))


from research.entity_localizer import build_iteration3_final_holdout
from research.entity_localizer.evaluate_boundary_decoder import (
    evaluate_predictions,
)
from research.entity_localizer.train_iteration3_candidates import (
    predict_candidate,
)


HOLDOUT_PATH = (
    SCRIPT_DIRECTORY
    / "data_iteration3_final"
    / "final_holdout.jsonl"
)

MANIFEST_PATH = (
    SCRIPT_DIRECTORY
    / "iteration3_final_holdout_manifest.json"
)

POLICY_PATH = (
    SCRIPT_DIRECTORY
    / "iteration3_promotion_gates.json"
)

MODEL_PATH = (
    SCRIPT_DIRECTORY
    / "models_iteration3"
    / "contextual_entity_candidate_iteration3.joblib"
)

REPORT_PATH = (
    SCRIPT_DIRECTORY
    / "reports_iteration3"
    / "iteration3_final_holdout_evaluation.json"
)

EXPECTED_MANIFEST_SHA256 = (
    "7909b20085ad6d33668659122cf3f2da"
    "53f4832ed2d1f9ba55498a9a4e9f5001"
)

EXPECTED_DATASET_SHA256 = (
    "1005629886ca3a5404c58129513fac496"
    "d0f0327b65b14332bf08abe75f642aa"
)

EXPECTED_POLICY_SHA256 = (
    "13145fb8359e8e5b4fcbde9910331d92"
    "cc1ee0d608da0aeaa300789e42597ddb"
)

EXPECTED_MODEL_SHA256 = (
    "92c61b301025bc0d6e1b64370ed10696"
    "e6064b22c01e400e7cc4b514e6545a89"
)


def calculate_sha256(path: Path) -> str:
    """Hash a file without changing it."""
    digest = hashlib.sha256()

    with path.open("rb") as input_file:
        for chunk in iter(
            lambda: input_file.read(65536),
            b"",
        ):
            digest.update(chunk)

    return digest.hexdigest()


def load_json(path: Path) -> dict:
    """Read one JSON document."""
    with path.open("r", encoding="utf-8") as input_file:
        value = json.load(input_file)

    if not isinstance(value, dict):
        raise RuntimeError(f"Expected JSON object: {path}")

    return value


def load_jsonl(path: Path) -> list[dict]:
    """Read one JSON Lines dataset."""
    records = []

    with path.open("r", encoding="utf-8") as input_file:
        for line_number, line in enumerate(input_file, start=1):
            if not line.strip():
                continue

            record = json.loads(line)

            if not isinstance(record, dict):
                raise RuntimeError(
                    f"Invalid record at {path}:{line_number}"
                )

            records.append(record)

    return records


def verify_frozen_inputs(
    manifest: dict,
    policy: dict,
) -> dict:
    """Check identities and checksums before model loading."""
    checks = {
        "manifest_checksum_matches": (
            calculate_sha256(MANIFEST_PATH)
            == EXPECTED_MANIFEST_SHA256
        ),
        "holdout_checksum_matches_manifest": (
            calculate_sha256(HOLDOUT_PATH)
            == manifest.get("dataset_sha256")
            == EXPECTED_DATASET_SHA256
        ),
        "promotion_policy_checksum_matches_manifest": (
            calculate_sha256(POLICY_PATH)
            == manifest.get("promotion_policy_sha256")
            == EXPECTED_POLICY_SHA256
        ),
        "candidate_artifact_checksum_matches_manifest": (
            calculate_sha256(MODEL_PATH)
            == manifest.get("candidate_model_sha256")
            == EXPECTED_MODEL_SHA256
        ),
        "holdout_manifest_is_valid": (
            manifest.get("manifest_name")
            == "entity_iteration3_final_holdout_manifest"
            and manifest.get("manifest_version") == 1
            and manifest.get("dataset_path")
            == "research/entity_localizer/"
               "data_iteration3_final/final_holdout.jsonl"
            and manifest.get("promotion_policy_path")
            == "research/entity_localizer/"
               "iteration3_promotion_gates.json"
            and manifest.get("candidate_model_path")
            == "research/entity_localizer/"
               "models_iteration3/"
               "contextual_entity_candidate_iteration3.joblib"
        ),
        "policy_identity_is_valid": (
            policy.get("policy_name")
            == "entity_iteration3_final_promotion_policy"
            and policy.get("policy_version") == 1
        ),
        "historical_holdout_is_not_read": (
            manifest.get("historical_holdout_read") is False
        ),
        "iteration2_holdout_is_not_read": (
            manifest.get("iteration2_holdout_read") is False
        ),
        "holdout_is_not_used_for_training": (
            manifest.get("used_for_training") is False
        ),
        "holdout_is_not_used_for_model_selection": (
            manifest.get("used_for_model_selection") is False
        ),
        "holdout_is_not_used_for_threshold_tuning": (
            manifest.get("used_for_threshold_tuning") is False
        ),
        "production_is_not_changed_by_evaluation": (
            manifest.get("production_changed") is False
        ),
    }

    return {
        "valid": all(checks.values()),
        "checks": checks,
    }


def verify_holdout_structure(
    records: list[dict],
    manifest: dict,
    policy: dict,
) -> dict:
    """Recompute structure and development-overlap checks."""
    requirements = policy["holdout_requirements"]
    expected = manifest["validation"]

    ids = [record["id"] for record in records]
    prompts = [record["prompt"] for record in records]
    normalized = [
        build_iteration3_final_holdout.normalize_prompt(prompt)
        for prompt in prompts
    ]
    templates = [
        record["template_group"]
        for record in records
    ]

    positives = sum(
        bool(record["gold_spans"])
        for record in records
    )
    negatives = len(records) - positives
    spans = sum(
        len(record["gold_spans"])
        for record in records
    )

    development_prompts = set()
    development_normalized = set()
    development_templates = set()

    for path in build_iteration3_final_holdout.DEVELOPMENT_PATHS:
        for record in load_jsonl(path):
            development_prompts.add(record["prompt"])
            development_normalized.add(
                build_iteration3_final_holdout.normalize_prompt(
                    record["prompt"]
                )
            )
            development_templates.add(
                record["template_group"]
            )

    exact_overlap = len(
        set(prompts) & development_prompts
    )
    normalized_overlap = len(
        set(normalized) & development_normalized
    )
    template_overlap = len(
        set(templates) & development_templates
    )

    offsets_valid = all(
        span["start"] >= 0
        and span["end"] > span["start"]
        and record["prompt"][
            span["start"]:span["end"]
        ] == span["text"]
        for record in records
        for span in record["gold_spans"]
    )

    checks = {
        "record_count": (
            len(records) == requirements["record_count"]
            == expected["record_count"]
        ),
        "positive_records": (
            positives >= requirements["minimum_positive_records"]
            and positives == expected["positive_records"]
        ),
        "negative_control_records": (
            negatives
            >= requirements["minimum_negative_control_records"]
            and negatives == expected["negative_control_records"]
        ),
        "sensitive_spans": (
            spans >= requirements["minimum_sensitive_spans"]
            and spans == expected["sensitive_spans"]
        ),
        "unique_ids": (
            len(ids) == len(set(ids))
            == expected["unique_ids"]
        ),
        "unique_prompts": (
            len(prompts) == len(set(prompts))
            == expected["unique_prompts"]
        ),
        "unique_normalized_prompts": (
            len(normalized) == len(set(normalized))
            == expected["unique_normalized_prompts"]
        ),
        "gold_offsets_valid": offsets_valid,
        "holdout_has_no_exact_prompt_overlap": (
            exact_overlap
            <= requirements["maximum_exact_prompt_overlap"]
            and exact_overlap == expected["exact_prompt_overlap"]
        ),
        "holdout_has_no_normalized_prompt_overlap": (
            normalized_overlap
            <= requirements["maximum_normalized_prompt_overlap"]
            and normalized_overlap
            == expected["normalized_prompt_overlap"]
        ),
        "holdout_has_no_template_group_overlap": (
            template_overlap
            <= requirements["maximum_template_group_overlap"]
            and template_overlap
            == expected["template_group_overlap"]
        ),
    }

    return {
        "valid": all(checks.values()),
        "checks": checks,
        "record_count": len(records),
        "positive_records": positives,
        "negative_control_records": negatives,
        "sensitive_spans": spans,
        "exact_prompt_overlap": exact_overlap,
        "normalized_prompt_overlap": normalized_overlap,
        "template_group_overlap": template_overlap,
    }


def verify_model_artifact(
    artifact: dict,
    policy: dict,
) -> dict:
    """Check selected-model identity and research-only mode."""
    identity = policy["candidate"]

    checks = {
        "model_name": (
            artifact.get("model_name")
            == identity["model_name"]
        ),
        "model_type": (
            artifact.get("model_type")
            == identity["model_type"]
        ),
        "model_kind": (
            artifact.get("model_kind")
            == identity["model_kind"]
        ),
        "feature_set": (
            artifact.get("feature_set")
            == identity["feature_set"]
        ),
        "context_window": (
            artifact.get("context_window")
            == identity["context_window"]
        ),
        "boundary_decoder_is_used": (
            artifact.get("boundary_decoder_required") is True
            and policy["evaluation_protocol"][
                "boundary_decoder_required"
            ] is True
        ),
        "historical_holdout_not_used": (
            artifact.get("historical_final_holdout_used")
            is False
        ),
        "iteration2_holdout_not_used": (
            artifact.get("iteration2_final_holdout_used")
            is False
        ),
        "research_only": (
            artifact.get("mode") == "research"
            and artifact.get("production_ready") is False
            and artifact.get("production_changed") is False
        ),
    }

    return {
        "valid": all(checks.values()),
        "checks": checks,
    }


def evaluate_quality_gates(
    evaluation: dict,
    policy: dict,
) -> list[dict]:
    """Apply frozen thresholds without tuning them."""
    results = []

    for metric, minimum in policy[
        "minimum_quality_gates"
    ].items():
        actual = evaluation[metric]

        results.append({
            "metric": metric,
            "comparison": "minimum",
            "actual": actual,
            "required": minimum,
            "passed": actual >= minimum,
        })

    for metric, maximum in policy[
        "maximum_safety_gates"
    ].items():
        actual = evaluation[metric]

        results.append({
            "metric": metric,
            "comparison": "maximum",
            "actual": actual,
            "required": maximum,
            "passed": actual <= maximum,
        })

    return results


def main() -> None:
    """Verify inputs, evaluate once, and preserve the result."""
    if REPORT_PATH.exists():
        raise RuntimeError(
            "A final evaluation report already exists. "
            "Refusing to rerun or overwrite it: "
            f"{REPORT_PATH}"
        )

    for path in (
        HOLDOUT_PATH,
        MANIFEST_PATH,
        POLICY_PATH,
        MODEL_PATH,
    ):
        if not path.is_file():
            raise RuntimeError(
                f"Required frozen input is missing: {path}"
            )

    manifest = load_json(MANIFEST_PATH)
    policy = load_json(POLICY_PATH)

    frozen = verify_frozen_inputs(manifest, policy)

    if not frozen["valid"]:
        raise RuntimeError(
            "Frozen input verification failed: "
            + ", ".join(
                name
                for name, passed in frozen["checks"].items()
                if not passed
            )
        )

    records = load_jsonl(HOLDOUT_PATH)

    structure = verify_holdout_structure(
        records,
        manifest,
        policy,
    )

    if not structure["valid"]:
        raise RuntimeError(
            "Holdout structure verification failed: "
            + ", ".join(
                name
                for name, passed in structure["checks"].items()
                if not passed
            )
        )

    # joblib artifacts are trusted only after their exact
    # frozen checksum has been verified.
    artifact = joblib.load(MODEL_PATH)

    if not isinstance(artifact, dict):
        raise RuntimeError(
            "The frozen model artifact is not a dictionary."
        )

    model = verify_model_artifact(
        artifact,
        policy,
    )

    if not model["valid"]:
        raise RuntimeError(
            "Model metadata verification failed: "
            + ", ".join(
                name
                for name, passed in model["checks"].items()
                if not passed
            )
        )

    print("Frozen inputs and holdout structure verified.")
    print(f"Evaluating {len(records)} records once...")

    predictions = predict_candidate(
        records,
        artifact,
    )

    evaluation = evaluate_predictions(
        records,
        predictions,
        use_boundary_decoder=True,
    )

    gates = evaluate_quality_gates(
        evaluation,
        policy,
    )

    integrity = {
        **frozen["checks"],
        **structure["checks"],
        **model["checks"],
    }

    required_conditions = policy[
        "mandatory_integrity_conditions"
    ]

    missing_conditions = [
        condition
        for condition in required_conditions
        if condition not in integrity
    ]

    if missing_conditions:
        raise RuntimeError(
            "Evaluator does not implement mandatory "
            "integrity conditions: "
            + ", ".join(missing_conditions)
        )

    integrity_passed = all(
        integrity[condition]
        for condition in required_conditions
    )
    quality_passed = all(
        gate["passed"]
        for gate in gates
    )

    passed = (
        integrity_passed
        and quality_passed
        and policy["promotion_rule"][
            "require_all_quality_gates"
        ] is True
        and policy["promotion_rule"][
            "require_all_integrity_conditions"
        ] is True
    )

    decision = (
        policy["promotion_rule"]["success_action"]
        if passed
        else policy["promotion_rule"]["failure_action"]
    )

    report = {
        "evaluation_name": (
            "entity_iteration3_final_holdout_evaluation"
        ),
        "evaluated_at_utc": (
            datetime.now(timezone.utc).isoformat()
        ),
        "model_name": artifact["model_name"],
        "model_sha256": calculate_sha256(MODEL_PATH),
        "holdout_sha256": calculate_sha256(HOLDOUT_PATH),
        "policy_sha256": calculate_sha256(POLICY_PATH),
        "manifest_sha256": calculate_sha256(MANIFEST_PATH),
        "record_count": len(records),
        "evaluation": evaluation,
        "quality_gates": gates,
        "integrity_conditions": integrity,
        "all_quality_gates_passed": quality_passed,
        "all_integrity_conditions_passed": (
            integrity_passed
        ),
        "passed": passed,
        "decision": decision,
        "production_changed": False,
        "holdout_used_for_training": False,
        "holdout_used_for_model_selection": False,
        "holdout_used_for_threshold_tuning": False,
    }

    REPORT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    # Exclusive creation prevents accidental replacement
    # of the one-time result.
    with REPORT_PATH.open(
        "x",
        encoding="utf-8",
        newline="\n",
    ) as output_file:
        json.dump(
            report,
            output_file,
            indent=2,
            ensure_ascii=False,
        )
        output_file.write("\n")

    print(
        "Exact-span precision: "
        f"{evaluation['exact_span_precision']:.2%}"
    )
    print(
        "Exact-span recall: "
        f"{evaluation['exact_span_recall']:.2%}"
    )
    print(
        "Exact-span F1: "
        f"{evaluation['exact_span_f1']:.2%}"
    )
    print(
        "Sensitive-token F1: "
        f"{evaluation['sensitive_token_f1']:.2%}"
    )
    print(
        "False-positive records: "
        f"{evaluation['false_positive_records']}"
    )
    print(
        "False-negative records: "
        f"{evaluation['false_negative_records']}"
    )

    for gate in gates:
        print(
            f"{gate['metric']}: "
            f"{'PASS' if gate['passed'] else 'FAIL'}"
        )

    print(
        "\nFINAL RESULT: "
        + (
            "PASS FOR CONTROLLED SHADOW INTEGRATION"
            if passed
            else "FAIL - DO NOT PROMOTE"
        )
    )
    print("Production changed: False")
    print("Report saved to:", REPORT_PATH)


if __name__ == "__main__":
    main()