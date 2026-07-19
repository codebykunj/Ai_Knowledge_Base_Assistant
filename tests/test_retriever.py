import pytest
from app.retriever import ask_question

# 3 answerable questions, 2 unanswerable
TEST_QUESTIONS = [
    {
        "q": "How many days of sick leave do I get?",
        "answerable": True,
        "expected_source": "leave_policy.md"
    },
    {
        "q": "What comes in the standard IT hardware bundle?",
        "answerable": True,
        "expected_source": "it_asset_request.md"
    },
    {
        "q": "When is the first client check-in meeting?",
        "answerable": True,
        "expected_source": "client_onboarding.md"
    },
    {
        "q": "How do I book a flight to the moon?",
        "answerable": False,
        "expected_source": None
    },
    {
        "q": "What is the policy for traveling to Mars?",
        "answerable": False,
        "expected_source": None
    }
]

def test_retriever_answers():
    for test_case in TEST_QUESTIONS:
        res = ask_question(test_case["q"])
        answer = res["answer"]
        sources = res["sources"]
        
        if test_case["answerable"]:
            # Answer should NOT be the fallback
            assert "I couldn't find this in the provided documents" not in answer
            
            # The expected source file should be in the sources list
            source_files = [s["filename"] for s in sources]
            assert test_case["expected_source"] in source_files, f"Expected {test_case['expected_source']} but got {source_files}"
            
            # Also check that section metadata is present
            assert any("section" in s for s in sources), "Section metadata is missing from citations!"
        else:
            # Answer MUST be the exact fallback string
            assert "I couldn't find this in the provided documents" in answer
