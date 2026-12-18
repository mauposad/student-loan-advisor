from __future__ import annotations
import os
import time
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from calculator import route_calculation, format_calculator_block
from citations import audit_citations
from llm_client import answer
from logging_utils import append_log
from prompts import SYSTEM_PROMPT, POLICY_VERSION, build_user_prompt
from repayment_visual import balance_frame, summary_frame, visual_record
from rag import Retriever, STUDENT_LOAN_CORPUS_PATTERNS, format_context
from runtime_manifest import build_manifest

load_dotenv()
ROOT = Path(__file__).parent
CORPUS = ROOT / "corpus"
TOP_K = int(os.getenv("RAG_TOP_K", "4"))
MIN_RETRIEVAL_SCORE = float(os.getenv("RAG_MIN_SCORE", "0.15"))
HISTORY_MESSAGES = int(os.getenv("CHAT_HISTORY_MESSAGES", "6"))


@st.cache_resource
def get_retriever():
    return Retriever(CORPUS, include_patterns=STUDENT_LOAN_CORPUS_PATTERNS)


def render_repayment_visual(scenarios):
    """Balance-over-time chart + summary table for amortization-routed questions."""
    st.markdown("**Repayment plan: remaining balance by month**")
    st.line_chart(balance_frame(scenarios), x_label="Month", y_label="Balance ($)")
    st.dataframe(summary_frame(scenarios).style.format("${:,.2f}"))
    st.caption(
        "Deterministic calculator output. Assumes a fixed rate, monthly compounding, level "
        "monthly payments and no fees; your servicer's figures govern."
    )


st.set_page_config(page_title="Student Loan & Debt Advisor", layout="wide")
st.title("Student Loan & Debt-Management Advisor")
st.caption("Inspectable RAG + bounded deterministic calculation + repayment visual + citations + logging")

backend = os.getenv("LLM_BACKEND", "mock")
with st.sidebar:
    st.subheader("Runtime")
    st.write(f"LLM backend: **{backend}**")
    if backend == "openai":
        st.write(f"Model: `{os.getenv('OPENAI_MODEL', 'gpt-5.6-luna')}`")
    elif backend == "ollama":
        st.write(f"Model: `{os.getenv('OLLAMA_MODEL', 'qwen3:4b')}`")
    st.write(f"Retrieval top-k: **{TOP_K}**")
    st.write(f"Minimum retrieval score: **{MIN_RETRIEVAL_SCORE:.2f}**")
    st.write(f"Conversation context: last **{HISTORY_MESSAGES}** messages")
    st.write(f"Policy version: `{POLICY_VERSION}`")
    st.caption(
        "Calculator routing: CALC:, loan amortization ($balance, rate %, term), "
        "X% of Y, and $X/month for Y months/years."
    )
    if st.button("Reload corpus"):
        get_retriever.clear()
        st.success("Corpus cache cleared. The next query will rebuild retrieval.")

if "messages" not in st.session_state:
    st.session_state.messages = []

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        if message.get("scenarios"):
            render_repayment_visual(message["scenarios"])

query = st.chat_input("Ask about student loans, repayment plans, PSLF or debt management")
if query:
    prior_messages = [
        {"role": m["role"], "content": m["content"]}
        for m in list(st.session_state.messages)[-HISTORY_MESSAGES:]
    ]
    st.session_state.messages.append({"role": "user", "content": query})
    with st.chat_message("user"):
        st.markdown(query)

    retriever = get_retriever()
    hits = retriever.search(query, TOP_K, MIN_RETRIEVAL_SCORE)
    context = format_context(hits)
    calc = route_calculation(query)
    calc_block = format_calculator_block(calc)
    user_prompt = build_user_prompt(query, context, calc_block, prior_messages)

    started = time.perf_counter()
    error = None
    try:
        response_text, used_backend, model = answer(SYSTEM_PROMPT, user_prompt)
    except Exception as e:
        response_text = f"LLM call failed: {e}"
        used_backend, model, error = backend, "unknown", repr(e)
    latency = time.perf_counter() - started

    retrieved_ids = [h.chunk_id for h in hits]
    citation_audit = audit_citations(response_text, retrieved_ids)
    manifest = build_manifest(ROOT, SYSTEM_PROMPT, TOP_K)

    with st.chat_message("assistant"):
        st.markdown(response_text)
        if calc is not None:
            if calc.error:
                st.warning(f"Calculator error ({calc.route}): {calc.error}")
            else:
                if calc.scenarios:
                    payments = " · ".join(
                        f"**${sc['monthly_payment']:,.2f}/mo** over {sc['months']} mo at {sc['annual_rate_pct']:g}%"
                        for sc in calc.scenarios
                    )
                    st.info(f"Deterministic calculation ({calc.route}): {payments}")
                else:
                    st.info(f"Deterministic calculation ({calc.route}): `{calc.expression}` = **{calc.result:g}**")
            if calc.scenarios:
                render_repayment_visual(calc.scenarios)

        with st.expander("Inspect retrieval and system behavior", expanded=True):
            st.write("**Retrieved passages**")
            for h in hits:
                st.markdown(f"**[{h.chunk_id}] {h.source} — score {h.score:.3f}**")
                st.write(h.text)
            st.write("**Citation audit**")
            st.write(citation_audit)
            st.write("**Prompt context sent to model**")
            st.code(user_prompt)
            st.write(f"**Backend/model:** {used_backend} / {model}   **Latency:** {latency:.2f}s")
            st.write(
                "**Run identity:** "
                f"prompt `{manifest['system_prompt_sha256'][:12]}` / "
                f"corpus `{manifest['corpus_fingerprint_sha256'][:12]}`"
            )

    st.session_state.messages.append({
        "role": "assistant",
        "content": response_text,
        "scenarios": calc.scenarios if calc and calc.scenarios else None,
    })

    append_log({
        "query": query,
        "prior_messages": prior_messages,
        "backend": used_backend,
        "model": model,
        "retrieved": [h.to_dict() for h in hits],
        "calculator": calc.to_dict() if calc else None,
        "repayment_visual": visual_record(calc.scenarios) if calc and calc.scenarios else None,
        "prompt_context": user_prompt,
        "response": response_text,
        "citation_audit": citation_audit,
        "latency_seconds": latency,
        "error": error,
        "run_identity": {
            "app_version": manifest["app_version"],
            "rag_top_k": manifest["rag_top_k"],
            "system_prompt_sha256": manifest["system_prompt_sha256"],
            "corpus_fingerprint_sha256": manifest["corpus_fingerprint_sha256"],
        },
    }, ROOT / "logs")
