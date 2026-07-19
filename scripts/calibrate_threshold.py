"""
Threshold Calibration Script
=============================
Runs a set of known answerable and out-of-scope questions against the
vectorstore and measures the max similarity score for each. The output
helps pick a RELEVANCE_THRESHOLD that cleanly separates the two groups.

Usage:
    python -m scripts.calibrate_threshold

The script does NOT require a running server — it talks directly to the
vectorstore via the ingestion pipeline module.
"""

import sys
import os

# Ensure project root is on path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from ingestion.pipeline import get_chroma_db

# ── Test Set ──────────────────────────────────────────────────────────────
# 3 answerable + 2 out-of-scope questions
TEST_QUESTIONS = [
    # Answerable — should score HIGH
    {"question": "How many sick leave days do I get?", "expected": "answerable"},
    {"question": "What hardware does a new employee receive?", "expected": "answerable"},
    {"question": "How do I submit an expense report?", "expected": "answerable"},
    # Out-of-scope — should score LOW
    {"question": "What is the weather like on Mars?", "expected": "out_of_scope"},
    {"question": "How do I cook pasta carbonara?", "expected": "out_of_scope"},
]


def run_calibration():
    db = get_chroma_db()

    print("=" * 70)
    print("THRESHOLD CALIBRATION")
    print("=" * 70)

    answerable_scores = []
    oos_scores = []

    for item in TEST_QUESTIONS:
        q = item["question"]
        expected = item["expected"]

        # Get top-4 results with scores
        results = db.similarity_search_with_relevance_scores(q, k=4)

        if results:
            max_score = max(score for _, score in results)
            all_scores = [round(score, 4) for _, score in results]
        else:
            max_score = 0.0
            all_scores = []

        label = "✅ ANSWERABLE" if expected == "answerable" else "❌ OUT-OF-SCOPE"
        print(f"\n{label}: {q}")
        print(f"  Max score: {max_score:.4f}")
        print(f"  All scores: {all_scores}")

        if expected == "answerable":
            answerable_scores.append(max_score)
        else:
            oos_scores.append(max_score)

    # ── Analysis ──────────────────────────────────────────────────────────
    print("\n" + "=" * 70)
    print("ANALYSIS")
    print("=" * 70)

    min_answerable = min(answerable_scores) if answerable_scores else 0
    max_oos = max(oos_scores) if oos_scores else 0
    gap = min_answerable - max_oos

    print(f"\n  Answerable scores: {[round(s, 4) for s in answerable_scores]}")
    print(f"    Min: {min_answerable:.4f}")
    print(f"    Median: {sorted(answerable_scores)[len(answerable_scores)//2]:.4f}")
    print(f"\n  Out-of-scope scores: {[round(s, 4) for s in oos_scores]}")
    print(f"    Max: {max_oos:.4f}")

    if gap > 0:
        suggested = round((min_answerable + max_oos) / 2, 2)
        print(f"\n  ✅ Clean separation! Gap = {gap:.4f}")
        print(f"  📌 Suggested RELEVANCE_THRESHOLD = {suggested}")
        print(f"     (midpoint between max_oos={max_oos:.4f} and min_answerable={min_answerable:.4f})")
    else:
        print(f"\n  ⚠️  Overlap detected! Gap = {gap:.4f}")
        print("  Consider adjusting chunk size, embedding model, or adding more SOPs.")
        suggested = round(max_oos + 0.05, 2)
        print(f"  📌 Suggested RELEVANCE_THRESHOLD = {suggested} (max_oos + 0.05 buffer)")

    # ── Confidence Ranges ─────────────────────────────────────────────────
    print(f"\n  Suggested confidence ranges:")
    high_threshold = round(sorted(answerable_scores)[len(answerable_scores)//2], 2)
    print(f"    LOW:    < {suggested}")
    print(f"    MEDIUM: {suggested} – {high_threshold}")
    print(f"    HIGH:   >= {high_threshold}")

    print("\n" + "=" * 70)
    return suggested


if __name__ == "__main__":
    run_calibration()
