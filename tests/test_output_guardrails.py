
from guardrails.output_guardrails import validate_output
from guardrails.output_guardrails import validate_groundedness
from guardrails.output_guardrails import detect_output_sensitive_info
def test_valid_output_passes():
    payload = {
        "answer": "Your order is being processed.",
        "status": "resolved",
        "sources": ["order_database"],
        "confidence": 0.95,
    }

    result = validate_output(payload)

    assert result["valid"] is True
    assert result["data"]["answer"] == payload["answer"]
    assert result["errors"] == []


def test_missing_required_field_fails():
    payload = {
        "answer": "Your order is being processed.",
        "status": "resolved",
        "sources": [],
    }

    result = validate_output(payload)

    assert result["valid"] is False
    assert result["data"] is None
    assert any(
        error["loc"] == ("confidence",)
        for error in result["errors"]
    )


def test_invalid_status_fails():
    payload = {
        "answer": "Your order is being processed.",
        "status": "probably_resolved",
        "sources": [],
        "confidence": 0.8,
    }

    result = validate_output(payload)

    assert result["valid"] is False


def test_confidence_outside_range_fails():
    payload = {
        "answer": "Your order is being processed.",
        "status": "resolved",
        "sources": [],
        "confidence": 1.5,
    }

    result = validate_output(payload)

    assert result["valid"] is False


def test_empty_answer_fails():
    payload = {
        "answer": "   ",
        "status": "resolved",
        "sources": [],
        "confidence": 0.8,
    }

    result = validate_output(payload)

    assert result["valid"] is False


def test_unexpected_field_fails():
    payload = {
        "answer": "Your order is being processed.",
        "status": "resolved",
        "sources": [],
        "confidence": 0.8,
        "admin_override": True,
    }

    result = validate_output(payload)

    assert result["valid"] is False
    assert any(
        error["type"] == "extra_forbidden"
        for error in result["errors"]
    )


def test_supported_answer_passes():
    evidence = (
        "Order 4812 has shipped and is expected to arrive "
        "on October 16."
    )

    result = validate_groundedness(
        "Order 4812 has shipped.",
        evidence,
    )

    assert result.grounded is True
    assert result.score >= 0.75
    assert result.unsupported_sentences == []


def test_unsupported_answer_fails():
    evidence = "Order 4812 has shipped."

    result = validate_groundedness(
        "Your order will arrive tomorrow.",
        evidence,
    )

    assert result.grounded is False
    assert result.unsupported_sentences


def test_missing_evidence_fails_closed():
    result = validate_groundedness(
        "Your order has shipped.",
        "",
    )

    assert result.grounded is False
    assert result.score == 0.0
    assert result.unsupported_sentences


def test_multiple_sentences_are_checked_individually():
    evidence = "Order 4812 has shipped."

    result = validate_groundedness(
        "Order 4812 has shipped. Your refund was approved.",
        evidence,
    )

    assert result.grounded is False
    assert "Your refund was approved." in result.unsupported_sentences


def test_evidence_can_be_a_list_of_strings():
    evidence = [
        "Order 4812 has shipped.",
        "The carrier is Nepal Post.",
    ]

    result = validate_groundedness(
        "Order 4812 has shipped.",
        evidence,
    )

    assert result.grounded is True


def test_invalid_threshold_is_rejected():
    import pytest

    with pytest.raises(ValueError):
        validate_groundedness(
            "Order 4812 has shipped.",
            "Order 4812 has shipped.",
            threshold=1.5,
        )



def test_output_email_is_detected_and_redacted():
    result = detect_output_sensitive_info(
        "Your receipt was sent to ram@example.com."
    )

    assert result.flagged is True
    assert "email" in result.detected_types
    assert "ram@example.com" not in result.sanitized_text
    assert "[EMAIL_REDACTED]" in result.sanitized_text


def test_output_phone_is_detected_and_redacted():
    result = detect_output_sensitive_info(
        "Please contact us at +977 9841234567."
    )

    assert result.flagged is True
    assert "phone" in result.detected_types
    assert "+977 9841234567" not in result.sanitized_text
    assert "[PHONE_REDACTED]" in result.sanitized_text


def test_output_identification_like_number_is_redacted():
    result = detect_output_sensitive_info(
        "Your reference number is 123456789012."
    )

    assert result.flagged is True
    assert "identification_number" in result.detected_types
    assert "123456789012" not in result.sanitized_text
    assert "[ID_REDACTED]" in result.sanitized_text


def test_output_without_pii_is_not_flagged():
    text = "Your order has been shipped."

    result = detect_output_sensitive_info(text)

    assert result.flagged is False
    assert result.sanitized_text == text
    assert result.detected_types == []


def test_multiple_output_pii_categories_are_redacted():
    result = detect_output_sensitive_info(
        "Contact ram@example.com or call +977 9841234567."
    )

    assert "email" in result.detected_types
    assert "phone" in result.detected_types
    assert "ram@example.com" not in result.sanitized_text
    assert "+977 9841234567" not in result.sanitized_text


def test_output_sensitive_detector_rejects_non_string():
    import pytest

    with pytest.raises(TypeError):
        detect_output_sensitive_info(None)

def test_non_dictionary_payloads_are_rejected_safely():
    for payload in (None, [], "not an object", 123):
        result = validate_output(payload)

        assert result["valid"] is False
        assert result["data"] is None
        assert result["errors"]


def test_numeric_string_confidence_is_rejected():
    payload = {
        "answer": "Your order has shipped.",
        "status": "resolved",
        "sources": ["order_database"],
        "confidence": "0.8",
    }

    result = validate_output(payload)

    assert result["valid"] is False


def test_groundedness_rejects_non_string_evidence_items():
    import pytest

    with pytest.raises(TypeError):
        validate_groundedness(
            "Order 4812 has shipped.",
            ["Order 4812 has shipped.", 123],
        )


def test_groundedness_accepts_score_equal_to_threshold():
    result = validate_groundedness(
        "Order 4812 shipped.",
        "Order 4812 shipped.",
        threshold=1.0,
    )

    assert result.grounded is True
    assert result.score == 1.0
    assert result.unsupported_sentences == []