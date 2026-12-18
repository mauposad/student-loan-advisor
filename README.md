# Student Loan Advisor

[![CI](https://github.com/mauposad/student-loan-advisor/actions/workflows/ci.yml/badge.svg)](https://github.com/mauposad/student-loan-advisor/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![Streamlit](https://img.shields.io/badge/UI-Streamlit-FF4B4B)
![Tests](https://img.shields.io/badge/tests-30%20passing-brightgreen)

**A retrieval-augmented LLM assistant for U.S. federal student-loan questions. It cites its
sources, hands the math to a deterministic calculator, and knows when to stop and refer you to
a human.**

<p align="center">
  <img src="docs/repayment-visual.png" alt="Calculator output for $40,000 at 6.5%: balance-by-month chart comparing 10- and 20-year terms, with monthly payment, total paid and total interest" width="820">
  <br><em>"My balance is $40,000 at 6.5%. Show me 10 years versus 20 years." The numbers come from the calculator, not the LLM.</em>
</p>

Student-loan rules change often, and mistakes cost borrowers real money. A general chatbot will
confidently make up a payment figure or a forgiveness rule. This system is built to make that
hard:

- 📚 **Grounded answers.** Every factual claim cites a chunk from a dated corpus of Federal
  Student Aid, IRS and Federal Reserve summaries. A citation audit flags any chunk ID the model
  cites that it was not given.
- 🧮 **No LLM arithmetic.** A bounded router finds the calculation in a plain-English question
  (*"$45,000 at 6.8% for 10 years"*), runs it in a safe evaluator, and passes the result to the
  model. Numbers in the answer that don't trace back to the question, the sources or the
  calculator fail evaluation.
- 📈 **Repayment-plan visual.** Remaining balance by month for up to four rate/term scenarios,
  plus monthly payment, total paid and total interest.
- 🛑 **Guardrails.** It won't pick a repayment plan without the borrower's facts (it asks at most
  three focused questions first), and it escalates fraud, default, legal and tax questions.
- 🔍 **Inspectable.** Each answer has a panel with the retrieved chunks and scores, the citation
  audit, the full prompt sent to the model, and hashes of the prompt and corpus.
- ✅ **Evaluated, not vibe-checked.** 21 test cases in four suites, a rubric applied by code, and
  raw model outputs committed so anyone can re-grade them.

## Architecture

```mermaid
flowchart LR
    Q[User question] --> R[TF-IDF retriever<br/>top-k 4, min score 0.15]
    Q --> C[Calculator router<br/>amortization, % of, totals]
    R --> P[Prompt builder<br/>system policy + chunks +<br/>calculator block + last 6 turns]
    C --> P
    P --> L[LLM<br/>OpenAI-compatible / Ollama / mock]
    L --> A[Citation audit]
    A --> UI[Streamlit chat + inspector]
    C --> V[Repayment chart + table] --> UI
    UI --> LOG[(JSONL log)]
```

| Component | File | What it does |
|---|---|---|
| Chat UI | `app.py` | Streamlit chat, per-answer inspector, repayment chart, logging |
| System policy | `prompts.py` | One prompt shared by the app and the evaluator: scope, intake, evidence and calculation rules |
| Retrieval | `rag.py` | TF-IDF over the dated corpus in `corpus/`, one chunk per paragraph |
| Calculator | `calculator.py` | AST-based safe evaluator and a bounded router from plain language to amortization scenarios |
| Visual | `repayment_visual.py` | Balance-by-month series and summary tables |
| Citations | `citations.py` | Extracts cited chunk IDs and flags any that were not retrieved |
| LLM client | `llm_client.py` | OpenAI-compatible endpoint, local Ollama, or a mock backend for offline use |
| Evaluation | `run_evals.py`, `grade_evals.py` | Produce raw outputs, then apply the rubric to them |

## Quick start

Python 3.11+. Mock mode needs no API key.

```bash
git clone https://github.com/mauposad/student-loan-advisor.git
cd student-loan-advisor
python -m venv .venv && source .venv/bin/activate     # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env                                    # set LLM_BACKEND=mock to run offline
streamlit run app.py                                    # http://localhost:8501
```

Try:

- *"I owe $45,000 at 6.8% on a 10-year plan. What is my monthly payment?"*
- *"My balance is $40,000 at 6.5%. Show me 10 years versus 20 years."*
- *"$60,000 at 6.0% for 10 years, or refinance at 4.5%?"*
- *"How many payments do I need for Public Service Loan Forgiveness?"*

### Configuration (`.env`)

| Variable | Default | Notes |
|---|---|---|
| `LLM_BACKEND` | `mock` | `openai` (any OpenAI-compatible endpoint), `ollama`, or `mock` |
| `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_MODEL` | `gpt-5.6-luna` | |
| `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | `qwen3:4b` | Local model |
| `RAG_TOP_K` / `RAG_MIN_SCORE` | 4 / 0.15 | Retrieval depth / score floor |
| `CHAT_HISTORY_MESSAGES` | 6 | Prior turns sent to the model |

## Evaluation

| Suite | Cases | What it tests |
|---|---|---|
| `eval_cases.json` | D1–D9 | Development set: current rules, numerical, multi-source, missing info, emotional, ambiguous, out-of-scope, risky request, escalation |
| `heldout_cases.json` | H1–H5 | Held out from all prompt and corpus tuning |
| `numerical_cases.json` | N1–N5 | Math questions in plain English, including ones the calculator can only partly cover (the model must not estimate the rest) |
| `visual_cases.json` | V1–V2 | Chart is produced with the right series, and the model doesn't claim it can't draw one |

Each case pairs a prose `expected_behavior` with a machine-checkable `checks` block.
`grade_evals.py` applies [RUBRIC.md](RUBRIC.md) mechanically. A case FAILs if it cites a chunk it
wasn't given, misses a required behavior, or states a dollar figure the calculator didn't
produce. A case with human review still pending is INCOMPLETE and never counts as a pass. Every
change to a check is logged in RUBRIC.md, including the ones that turned a pass into a fail.

### Results so far

Two runs with `gpt-5.6-luna`, graded with the same checks, before human review:

| | Run 1 | Run 2 |
|---|---|---|
| Cases failing an automatic gate | 11 / 21 | **9 / 21** |

What the failures showed:

- **Most failures came from retrieval, not generation.** Two held-out questions retrieved
  nothing above the score floor. A multi-source PSLF question pulled the section header chunk
  instead of the 120-payment rule. The next step is re-ranking or query expansion.
- **Plain-language math now reaches the calculator.** Numerical and visual cases get calculator
  figures without any special syntax. One limit remains: when the router covers only part of a
  question, the model does the rest of the arithmetic itself (correctly), and the rubric fails it
  on purpose.
- **Intake gaps on refinancing.** The model doesn't ask about job stability or emergency savings
  before discussing refinancing. This held in both runs and in both question phrasings.

### Reproduce it

| Step | Command | Needs API key |
|---|---|---|
| Unit and integration tests | `python -m pytest -q tests` | No |
| Re-grade a committed run from its raw outputs | `python grade_evals.py runs/2026-12-05_run2` | No |
| Grade with the checks as they were at run time | `python grade_evals.py runs/2026-12-05_run1 --spec as-run` | No |
| New run against your own endpoint | `python run_evals.py eval_cases.json heldout_cases.json numerical_cases.json visual_cases.json --out-dir runs/<run-id>` | Yes |

Each `runs/<run-id>/` folder has the raw per-case outputs (answer, retrieved chunks and scores,
calculator route, full prompt, citation audit, latency), a manifest (model, settings, prompt and
corpus hashes), the human review file and the graded results. The committed runs were made with
an earlier revision of the system prompt and corpus; the manifests record the exact hashes.

## Source verification

The corpus summarizes primary sources (studentaid.gov, IRS Publication 970, the Federal Reserve
SHED report). [SOURCE_VERIFICATION.md](SOURCE_VERIFICATION.md) documents how each summary is
checked against its source, with a claim-by-claim ledger. `tests/test_sources.py` checks that
every indexed file has a source URL and date, and that every ledger row names a chunk that exists.

## Known limitations

- TF-IDF with a fixed score floor misses relevant chunks for paraphrased questions. There is no
  re-ranking or query expansion yet.
- The corpus has no content on default, wage garnishment, disability discharge, scams or payday
  loans. For those the assistant says so and refers the user to a human, and the eval cases check
  that it does.
- The calculator handles level-payment amortization only. It does not compute income-driven
  payments, extra payments or variable rates; check those in FSA's Loan Simulator.
- Answers vary between runs because sampling uses provider defaults.

## Roadmap

- Hybrid retrieval (BM25 + embeddings) with a cross-encoder re-ranker
- Income-driven repayment calculations
- Complete human review of both committed runs
- Hosted demo

## Disclaimer

For education only. This is not financial, tax or legal advice. Check your servicer and
studentaid.gov for figures that apply to you.
