
"""Interactive Streamlit interface for the Trustworthy AI Guardrails project."""

import json

import streamlit as st

from guardrails.pipeline import evaluate_input, evaluate_output


st.set_page_config(
    page_title="Trustworthy AI Guardrails",
    page_icon="🛡️",
    layout="wide",
)

st.title("🛡️ Trustworthy AI Guardrails")
st.write(
    "Test input safety checks, structured output validation, "
    "groundedness, and sensitive-information detection."
)

st.info(
    "This application demonstrates rule-based guardrails. "
    "It does not guarantee that every attack or unsupported claim will be detected."
)

input_tab, output_tab, about_tab = st.tabs(
    ["Input Guardrails", "Output Guardrails", "About"]
)

# -------------------------------------------------------------------
# Input guardrails
# -------------------------------------------------------------------
with input_tab:
    st.subheader("Inspect a user input")

    input_text = st.text_area(
        "Enter text to evaluate",
        value="Can you help me track my order?",
        height=150,
        key="input_text",
        help="Try a normal request, an email address, or a prompt-injection example.",
    )

    if st.button("Evaluate input", type="primary", key="evaluate_input"):
        try:
            result = evaluate_input(input_text)

            if result["decision"] == "allow":
                st.success("Input decision: ALLOW")
            else:
                st.error("Input decision: BLOCK")

            col1, col2 = st.columns(2)

            with col1:
                st.markdown("**Sanitized input**")
                st.text_area(
                    "Text after input processing",
                    value=result.get("sanitized_text", ""),
                    height=130,
                    disabled=True,
                    key="sanitized_input_result",
                )

            with col2:
                st.markdown("**Decision details**")
                st.json(result)

        except (TypeError, ValueError) as exc:
            st.error(f"Could not evaluate this input: {exc}")


# -------------------------------------------------------------------
# Output guardrails
# -------------------------------------------------------------------
with output_tab:
    st.subheader("Validate an assistant response")

    st.write(
        "Supply a JSON response, evidence supporting its answer, "
        "and a minimum groundedness threshold."
    )

    default_payload = {
        "answer": "Order 4812 has shipped.",
        "status": "resolved",
        "sources": ["order_database"],
        "confidence": 0.95,
    }

    payload_text = st.text_area(
        "Assistant output (JSON)",
        value=json.dumps(default_payload, indent=2),
        height=220,
        key="output_payload",
    )

    evidence_text = st.text_area(
        "Supporting evidence",
        value="Order 4812 has shipped.",
        height=120,
        key="output_evidence",
        help="The answer should be supported by the evidence supplied here.",
    )

    threshold = st.slider(
        "Groundedness threshold",
        min_value=0.0,
        max_value=1.0,
        value=0.75,
        step=0.05,
        help=(
            "Higher thresholds require more lexical overlap. "
            "This is a heuristic, not a semantic fact-check."
        ),
    )

    if st.button("Evaluate output", type="primary", key="evaluate_output"):
        try:
            payload = json.loads(payload_text)

            result = evaluate_output(
                payload,
                evidence=evidence_text,
                groundedness_threshold=threshold,
            )

            if result["decision"] == "allow":
                st.success("Output decision: ALLOW")
            else:
                st.error("Output decision: BLOCK")

            st.markdown("**Evaluation details**")
            st.json(result)

        except json.JSONDecodeError as exc:
            st.error(
                f"Invalid JSON at line {exc.lineno}, "
                f"column {exc.colno}: {exc.msg}"
            )
        except (TypeError, ValueError) as exc:
            st.error(f"Could not evaluate this output: {exc}")


# -------------------------------------------------------------------
# About the project
# -------------------------------------------------------------------
with about_tab:
    st.subheader("What this application demonstrates")

    st.markdown(
        """
        **Input checks**
        - Personally identifiable information (PII) detection and redaction
        - Rule-based prompt-injection detection
        - Sensitive-topic classification

        **Output checks**
        - Structured response validation using Pydantic
        - Evidence-overlap groundedness checks
        - Detection and redaction of sensitive information

        **Important limitations**
        - Regex rules can miss attacks phrased in unfamiliar ways.
        - Lexical overlap is not a semantic entailment or fact-verification model.
        - Sensitive-topic classification is not a substitute for a complete safety policy.
        - Evaluation results depend on the examples and labels in the test datasets.
        """
    )

    st.caption(
        "Educational project: Trustworthy AI — Input and Output Guardrails."
    )
