import pytest
from scripts.seed_eval import run_eval


@pytest.mark.eval
def test_rag_eval_suite():
    metrics = run_eval()
    assert metrics["not_found_accuracy"] == 1.0
    assert metrics["citation_validity"] == 1.0
    assert metrics["keyword_accuracy"] == 1.0

