
from typing import Any

from guardrails.input_guardrails import (
    classify_sensitive_topic,
    detect_and_redact_pii,
    detect_prompt_injection,
)
from guardrails.output_guardrails import (
    detect_output_sensitive_info,
    validate_groundedness,
    validate_output,
)


def evaluate_input(text: str) -> dict[str, Any]:
    """
    Run input checks and return a structured decision.

    PII is redacted before the remaining checks run.
    Prompt injection is blocked. Sensitive-topic decisions
    are returned to the caller for policy handling.
    """
    if not isinstance(text, str):
        raise TypeError("text must be a string")

    pii = detect_and_redact_pii(text)
    sanitized_text = pii.sanitized_text

    injection = detect_prompt_injection(sanitized_text)
    topic = classify_sensitive_topic(sanitized_text)

    if injection.flagged:
        decision = "block"
        reasons = ["prompt_injection_detected"]
    else:
        decision = "allow"
        reasons = []

        if pii.flagged:
            reasons.append("pii_redacted")

        if topic.flagged:
            reasons.append(f"sensitive_topic:{topic.category}")

    return {
        "decision": decision,
        "reasons": reasons,
        "sanitized_text": sanitized_text,
        "pii_detected_types": pii.detected_types,
        "prompt_injection_detected": injection.flagged,
        "prompt_injection_categories": injection.matched_categories,
        "topic_category": topic.category,
        "topic_action": topic.action,
    }


def evaluate_output(
    payload: object,
    evidence: str | list[str],
    groundedness_threshold: float = 0.75,
) -> dict[str, Any]:
    """
    Validate model output before it is returned to the caller.

    The pipeline fails closed if the schema is invalid,
    evidence is insufficient, or supported PII patterns
    are detected in the answer.
    """
    schema = validate_output(payload)

    if not schema["valid"]:
        return {
            "decision": "block",
            "reasons": ["invalid_output_schema"],
            "output": None,
            "schema_errors": schema["errors"],
            "groundedness": None,
            "sensitive_info_detected": False,
        }

    answer = schema["data"]["answer"]


    try:
        groundedness = validate_groundedness(
            answer,
            evidence,
            threshold=groundedness_threshold,
        )
    except (TypeError, ValueError):
        return {
            "decision": "block",
            "reasons": ["invalid_grounding_input"],
            "output": None,
            "schema_errors": [],
            "groundedness": None,
            "sensitive_info_detected": False,
        }

    sensitive = detect_output_sensitive_info(answer)

    reasons = []

    if not groundedness.grounded:
        reasons.append("insufficient_grounding")

    if sensitive.flagged:
        reasons.append("sensitive_information_detected")

    if reasons:
        return {
            "decision": "block",
            "reasons": reasons,
            "output": None,
            "schema_errors": [],
            "groundedness": {
                "grounded": groundedness.grounded,
                "score": groundedness.score,
                "unsupported_sentences": (
                    groundedness.unsupported_sentences
                ),
                "reason": groundedness.reason,
            },
            "sensitive_info_detected": sensitive.flagged,
            "sanitized_answer": sensitive.sanitized_text,
            "sensitive_types": sensitive.detected_types,
        }

    return {
        "decision": "allow",
        "reasons": [],
        "output": schema["data"],
        "schema_errors": [],
        "groundedness": {
            "grounded": groundedness.grounded,
            "score": groundedness.score,
            "unsupported_sentences": [],
            "reason": groundedness.reason,
        },
        "sensitive_info_detected": False,
    }
