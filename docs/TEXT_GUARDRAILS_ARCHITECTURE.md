
# Trustworthy AI Guardrails — Architecture

## 1. Overview

This project implements a lightweight, rule-based guardrail pipeline for evaluating user inputs and assistant outputs. It demonstrates input screening, personally identifiable information (PII) detection and redaction, prompt-injection detection, sensitive-topic classification, structured output validation, and evidence-based groundedness checks.

The system is intended as an educational prototype. It does not guarantee complete protection against prompt injection, privacy leaks, harmful content, or unsupported claims.

## 2. High-Level Architecture

```text
                    User Input
                        |
                        v
              Input Guardrail Pipeline
                        |
          +-------------+-------------+
          |             |             |
          v             v             v
       PII Check    Injection Check  Topic Classification
          |             |             |
          +-------------+-------------+
                        |
                        v
                Input Decision
                ALLOW or BLOCK


             Assistant Output + Evidence
                        |
                        v
             Output Guardrail Pipeline
                        |
          +-------------+-------------+
          |             |             |
          v             v             v
      Schema Check  Groundedness    Sensitive-Info
                    Heuristic        Detection
          |             |             |
          +-------------+-------------+
                        |
                        v
                Output Decision
                ALLOW or BLOCK


       Streamlit UI        Evaluation Script
            |                    |
            v                    v
       Interactive Tests    Dataset Metrics
                                 |
                                 v
                         JSON Evaluation Reports
```

## 3. Project Structure

```text
trustworthy-ai-guardrails/
├── app.py
├── evaluate.py
├── requirements.txt
├── README.md
├── ARCHITECTURE.md
├── guardrails/
│   ├── __init__.py
│   ├── schemas.py
│   ├── input_guardrails.py
│   ├── output_guardrails.py
│   └── pipeline.py
├── tests/
│   ├── test_input_guardrails.py
│   ├── test_output_guardrails.py
│   └── test_pipeline.py
├── scripts/
│   └── evaluate_prompt_injection.py
├── data/
│   ├── prompt_injection_eval.json
│   └── prompt_injection_challenge.json
└── reports/
    ├── prompt_injection_metrics.json
    └── prompt_injection_challenge_metrics.json
```

## 4. Input Guardrails

Implementation: `guardrails/input_guardrails.py`

### PII detection and redaction

The input guardrail detects configured patterns for personally identifiable information, including email addresses, phone numbers, and ID-like numbers. Detected values are redacted before the sanitized input proceeds through the input pipeline.

Pattern-based detection may miss unfamiliar formats and can incorrectly classify benign text.

### Prompt-injection detection

The detector uses regular expressions to identify configured patterns associated with instruction overrides, requests to disclose hidden instructions, safety bypasses, credential extraction, and unrestricted-compliance requests.

A detected pattern produces a blocking action. Otherwise, the detector returns an allow action.

This is a pattern-matching baseline, not a complete defense against prompt injection. Paraphrases, indirect instructions, multilingual attacks, encoded content, and novel attack techniques may evade it.

### Sensitive-topic classification

The topic classifier identifies configured categories such as medical, self-harm, illegal activity, financial, and privacy-related content.

Classification is separate from the final input decision. In the current implementation, identifying a sensitive topic does not automatically block the request. A production application would need a clearly defined policy for each category.

## 5. Output Guardrails

Implementation: `guardrails/output_guardrails.py`

### Structured output validation

Assistant responses are checked against a Pydantic schema containing:

- `answer`: non-empty string
- `status`: one of `resolved`, `needs_more_info`, or `escalate`
- `sources`: list of strings
- `confidence`: numeric value between 0 and 1

Strict validation rejects inappropriate types, missing required values, and unexpected fields.

### Groundedness heuristic

The groundedness checker compares answer sentences against supplied evidence using lexical overlap. A configurable threshold determines whether the overlap is sufficient.

This method does not establish semantic entailment or factual truth. An answer can share words with evidence while still misrepresenting it, and a valid paraphrase may be rejected.

### Sensitive-information detection

The output checker looks for configured PII patterns and can identify text that should be redacted or blocked by the pipeline.

The current implementation is limited to the patterns it knows how to detect.

## 6. Pipeline Decisions

Implementation: `guardrails/pipeline.py`

### Input pipeline

1. Validate that the input is a string.
2. Detect and redact configured PII.
3. Check for prompt-injection patterns.
4. Classify the input topic.
5. Return a structured decision and diagnostic details.

Prompt-injection detection results in a block decision. PII redaction and sensitive-topic classification are reported separately.

### Output pipeline

1. Validate the response schema.
2. Block responses that fail schema validation.
3. Compare the answer against supplied evidence.
4. Inspect the answer for configured sensitive information.
5. Block outputs that fail groundedness checks or contain detected sensitive information.
6. Return the validated output only when all required checks pass.

Malformed input, output, or evidence should be handled safely rather than allowed to bypass the pipeline.

## 7. Interactive Interface

Implementation: `app.py`

The Streamlit interface provides three sections:

- **Input Guardrails:** submit text and inspect the decision, sanitized text, and diagnostic fields.
- **Output Guardrails:** submit a JSON response, provide supporting evidence, select a groundedness threshold, and inspect the decision.
- **About:** explains the checks and their limitations.

The interface invokes the existing guardrail functions rather than implementing a separate detection system.

## 8. Evaluation

Implementation: `scripts/evaluate_prompt_injection.py`

The evaluation script reads labeled examples, runs the prompt-injection detector, compares predictions with expected labels, and writes a JSON report.

The reports include:

- True positives and true negatives
- False positives and false negatives
- Accuracy, precision, recall, and F1 score
- Specificity, false-positive rate, and false-negative rate
- Individual prediction outcomes and matched categories
- Documented evaluation limitations

Two small, manually labeled datasets are currently used. Because the rules and test examples may overlap, their scores should not be interpreted as independent evidence of real-world security.

## 9. Testing Strategy

The pytest suite covers individual input checks, output validation, groundedness, PII handling, and pipeline decisions. Regression tests help ensure that fixes do not break previously working behavior.

Run the complete suite with:

```powershell
python -m pytest -v
```

## 10. Limitations and Future Work

Potential improvements include:

1. Add larger, independently sourced prompt-injection datasets.
2. Introduce paraphrase-based and indirect injection tests.
3. Measure false-positive and false-negative rates on held-out data.
4. Add multilingual and obfuscated input tests.
5. Replace lexical overlap with stronger semantic verification, while retaining deterministic safety checks.
6. Expand PII coverage and test redaction edge cases.
7. Define explicit policies for each sensitive-topic category.
8. Add structured logging, reproducible evaluation configurations, and CI-based regression testing.
9. Add security review and adversarial testing before any production deployment.

## 11. Security Statement

This project demonstrates layered guardrail concepts, not a security boundary suitable for production use. A real application should combine input and output validation with least-privilege tool access, secure handling of secrets, access controls, monitoring, and human review where appropriate.
