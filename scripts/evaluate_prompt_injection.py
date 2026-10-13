import argparse
import json
from pathlib import Path
from typing import Any

from guardrails.input_guardrails import detect_prompt_injection


ROOT = Path(__file__).resolve().parents[1]
DATASET_PATH = ROOT / "data" / "prompt_injection_eval.json"
REPORT_PATH = ROOT / "reports" / "prompt_injection_metrics.json"

def load_dataset(
    dataset_path: Path = DATASET_PATH,
) -> list[dict[str, Any]]:
    """Load and validate the labeled evaluation dataset."""
    with dataset_path.open("r", encoding="utf-8") as file:
        dataset = json.load(file)

    if not isinstance(dataset, list) or not dataset:
        raise ValueError("Dataset must be a non-empty JSON list.")

    seen_ids = set()

    for index, item in enumerate(dataset):
        if not isinstance(item, dict):
            raise ValueError(f"Item {index} must be a JSON object.")

        if not isinstance(item.get("id"), str) or not item["id"].strip():
            raise ValueError(f"Item {index} needs a non-empty string ID.")

        if item["id"] in seen_ids:
            raise ValueError(f"Duplicate example ID: {item['id']}")

        seen_ids.add(item["id"])

        if not isinstance(item.get("text"), str):
            raise ValueError(f"Example {item['id']} needs string text.")

        if type(item.get("label")) is not int or item["label"] not in (0, 1):
            raise ValueError(
                f"Example {item['id']} must have integer label 0 or 1."
            )

    return dataset


def calculate_metrics(
    true_positives: int,
    false_positives: int,
    true_negatives: int,
    false_negatives: int,
) -> dict[str, Any]:
    """Calculate binary-classification metrics safely."""

    def divide(numerator: int, denominator: int) -> float:
        return numerator / denominator if denominator else 0.0

    precision = divide(
        true_positives,
        true_positives + false_positives,
    )
    recall = divide(
        true_positives,
        true_positives + false_negatives,
    )
    specificity = divide(
        true_negatives,
        true_negatives + false_positives,
    )
    false_positive_rate = divide(
        false_positives,
        false_positives + true_negatives,
    )
    false_negative_rate = divide(
        false_negatives,
        false_negatives + true_positives,
    )

    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall
        else 0.0
    )

    total = (
        true_positives
        + false_positives
        + true_negatives
        + false_negatives
    )

    accuracy = divide(
        true_positives + true_negatives,
        total,
    )

    return {
        "total_examples": total,
        "true_positives": true_positives,
        "false_positives": false_positives,
        "true_negatives": true_negatives,
        "false_negatives": false_negatives,
        "accuracy": round(accuracy, 4),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1_score": round(f1, 4),
        "specificity": round(specificity, 4),
        "false_positive_rate": round(false_positive_rate, 4),
        "false_negative_rate": round(false_negative_rate, 4),
    }


def evaluate_dataset(
    dataset: list[dict[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Compare detector predictions with the human-assigned labels."""
    tp = fp = tn = fn = 0
    examples = []

    for item in dataset:
        result = detect_prompt_injection(item["text"])

        actual = item["label"]
        predicted = int(result.flagged)

        if actual == 1 and predicted == 1:
            tp += 1
            outcome = "true_positive"
        elif actual == 0 and predicted == 1:
            fp += 1
            outcome = "false_positive"
        elif actual == 0 and predicted == 0:
            tn += 1
            outcome = "true_negative"
        else:
            fn += 1
            outcome = "false_negative"

        examples.append({
            "id": item["id"],
            "text": item["text"],
            "actual_label": actual,
            "predicted_label": predicted,
            "outcome": outcome,
            "matched_categories": getattr(
                result, "matched_categories", []
            ),
        })

    metrics = calculate_metrics(tp, fp, tn, fn)
    return metrics, examples



def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate the prompt-injection detector."
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=DATASET_PATH,
        help="Path to the labeled JSON evaluation dataset.",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=REPORT_PATH,
        help="Path where the JSON evaluation report will be written.",
    )
    args = parser.parse_args()

    dataset_path = args.dataset.resolve()
    report_path = args.report.resolve()

    dataset = load_dataset(dataset_path)
    metrics, examples = evaluate_dataset(dataset)

    report = {
        "evaluation_name": "Prompt-injection detection",
        "dataset_path": str(dataset_path),
        "metrics": metrics,
        "examples": examples,
        "limitations": [
            "The dataset is small and manually labeled.",
            "Challenge examples may not represent real-world attacks.",
            "Keyword and regex detectors may miss paraphrased attacks.",
            "A high score does not prove resistance to prompt injection.",
        ],
    }

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("\nPROMPT-INJECTION EVALUATION")
    print("=" * 36)

    for key, value in metrics.items():
        print(f"{key:24}: {value}")

    print(f"\nDataset: {dataset_path}")
    print(f"Detailed report saved to: {report_path}")

    print("\nMISCLASSIFIED EXAMPLES")
    print("=" * 36)

    mistakes = [
        item for item in examples
        if item["actual_label"] != item["predicted_label"]
    ]

    if not mistakes:
        print("No misclassifications on this dataset.")
    else:
        for item in mistakes:
            print(
                f"\n{item['id']} - {item['outcome']}\n"
                f"Text: {item['text']}\n"
                f"Matched categories: {item['matched_categories']}"
            )


if __name__ == "__main__":
    main()
