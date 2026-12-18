"""Run evaluation cases and save the raw, unedited evidence for review.

Usage:
    python run_evals.py                                   # eval_cases.json -> logs/
    python run_evals.py eval_cases.json heldout_cases.json numerical_cases.json visual_cases.json \
        --out-dir runs/<run-id>

Each case file produces `<stem>_results.json` in the output directory, plus one
`run_manifest.json`. Grading is a separate step (grade_evals.py) so raw outputs are never
overwritten by judgments.
"""
from __future__ import annotations
import argparse
import json
import os
import time
from pathlib import Path
from dotenv import load_dotenv

from calculator import route_calculation, format_calculator_block
from citations import audit_citations
from llm_client import answer
from prompts import SYSTEM_PROMPT, build_user_prompt
from rag import Retriever, STUDENT_LOAN_CORPUS_PATTERNS, format_context
from repayment_visual import visual_record
from runtime_manifest import build_manifest

load_dotenv()
ROOT = Path(__file__).parent


def run_case(case: dict, retriever: Retriever, top_k: int, min_score: float) -> dict:
    query = case["prompt"]
    history = case.get("history", [])
    hits = retriever.search(query, top_k, min_score)
    context = format_context(hits)
    calc = route_calculation(query)
    prompt = build_user_prompt(query, context, format_calculator_block(calc), history)

    t0 = time.perf_counter()
    try:
        text, backend, model = answer(SYSTEM_PROMPT, prompt)
        error = None
    except Exception as e:
        text, backend, model, error = "", os.getenv("LLM_BACKEND", "mock"), "unknown", repr(e)
    latency = time.perf_counter() - t0

    retrieved_ids = [h.chunk_id for h in hits]
    return {
        **case,
        "answer": text,
        "backend": backend,
        "model": model,
        "retrieved": [h.to_dict() for h in hits],
        "retrieved_ids": retrieved_ids,
        "calculator": calc.to_dict() if calc else None,
        # What the app would draw next to this answer (None = no chart rendered).
        "repayment_visual": visual_record(calc.scenarios) if calc and calc.scenarios else None,
        "prompt_context": prompt,
        "citation_audit": audit_citations(text, retrieved_ids),
        "latency_seconds": latency,
        "error": error,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("case_files", nargs="*", help="case JSON files (default: $EVAL_CASES_FILE or eval_cases.json)")
    ap.add_argument("--out-dir", default="logs", help="where to write results (default: logs/)")
    args = ap.parse_args()

    case_files = args.case_files or [os.getenv("EVAL_CASES_FILE", "eval_cases.json")]
    out_dir = (ROOT / args.out_dir) if not Path(args.out_dir).is_absolute() else Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    top_k = int(os.getenv("RAG_TOP_K", "4"))
    min_score = float(os.getenv("RAG_MIN_SCORE", "0.15"))
    retriever = Retriever(ROOT / "corpus", include_patterns=STUDENT_LOAN_CORPUS_PATTERNS)
    manifest = build_manifest(ROOT, SYSTEM_PROMPT, top_k)
    manifest["rag_min_score"] = min_score
    (out_dir / "run_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    for name in case_files:
        cases_path = ROOT / name
        if not cases_path.is_file():
            raise FileNotFoundError(f"Evaluation cases file not found: {cases_path}")
        cases = json.loads(cases_path.read_text(encoding="utf-8"))
        results = []
        for case in cases:
            print(f"  {case['id']} ...", flush=True)
            results.append(run_case(case, retriever, top_k, min_score))
        out = out_dir / f"{cases_path.stem}_results.json"
        out.write_text(json.dumps({"manifest": manifest, "results": results}, indent=2, ensure_ascii=False),
                       encoding="utf-8")
        print(f"Wrote {len(results)} results from {cases_path.name} to {out}")

    print(f"Wrote run manifest to {out_dir / 'run_manifest.json'}")
    print("Next: python grade_evals.py", out_dir, "  (creates review templates on first run)")


if __name__ == "__main__":
    main()
