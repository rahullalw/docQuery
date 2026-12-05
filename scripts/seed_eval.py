import json
from pathlib import Path
import pymupdf

from app.db import SessionLocal
from app.models import Chunk
from app.services.answer import answer
from app.services.ingest import create_document_record, ingest_document

EVAL_CASES_PATH = Path(__file__).resolve().parent.parent / "tests" / "eval" / "eval_cases.json"


def build_sample_pdf(dest: Path) -> Path:
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_text(
        (72, 72),
        "Acme Store Return Policy\n\n"
        "Customers may return unopened items within 30 days of delivery for a full refund.\n"
        "Original proof of purchase is required for all returns.",
    )
    p2 = doc.new_page()
    p2.insert_text(
        (72, 72),
        "Customer Support\n\n"
        "For billing or return questions, contact support@docquery.example Monday through Friday.",
    )
    doc.save(dest)
    doc.close()
    return dest


def run_eval() -> dict:
    cases = json.loads(EVAL_CASES_PATH.read_text(encoding="utf-8"))
    sample_pdf = build_sample_pdf(Path(EVAL_CASES_PATH.parent / "sample_eval.pdf"))

    with SessionLocal() as db:
        doc = create_document_record(db, sample_pdf.name, sample_pdf.read_bytes())
        ingest_document(doc.id)
        db.refresh(doc)
        if doc.status != "ready":
            raise RuntimeError(f"Eval ingestion failed: {doc.error}")

        chunk_texts = {
            c.id: c.text
            for c in db.query(Chunk).filter(Chunk.document_id == doc.id).all()
        }

        total = len(cases)
        correct_answerable = 0
        valid_citations = 0
        total_citations = 0
        keyword_hits = 0
        answerable_total = 0

        for case in cases:
            res = answer(db, doc.id, case["question"])
            expected_ans = case["expected_answerable"]
            if res.answerable == expected_ans:
                correct_answerable += 1

            if expected_ans:
                answerable_total += 1
                lowered = res.answer.lower()
                if all(kw.lower() in lowered for kw in case["expected_keywords"]):
                    keyword_hits += 1

            for cit in res.citations:
                total_citations += 1
                text = chunk_texts.get(cit.chunk_id, "")
                if " ".join(cit.quote.split()) in " ".join(text.split()):
                    valid_citations += 1

            print(f"[{case['id']}] answerable={res.answerable} (expected={expected_ans}) -> {res.answer}")

        return {
            "total": total,
            "not_found_accuracy": correct_answerable / total if total else 1.0,
            "keyword_accuracy": keyword_hits / answerable_total if answerable_total else 1.0,
            "citation_validity": valid_citations / total_citations if total_citations else 1.0,
        }


if __name__ == "__main__":
    metrics = run_eval()
    print("Metrics:", metrics)
    if metrics["not_found_accuracy"] < 1.0 or metrics["citation_validity"] < 1.0:
        raise SystemExit(1)

