import json
import os
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
import pymupdf

import app as application
from export_demo import render
from fixtures import EXAMPLES
from model_notes import CoachingResponse, make_preview, request_coaching, validate_prompts
from resume_parser import extract_text
from review_engine import compare


def findings(report):
    return {r["requirement"]["skill"]: r for r in report["requirements"]}


class ReviewEngineTests(unittest.TestCase):
    def test_example_distinguishes_work_bare_mention_and_absence(self):
        r = findings(compare(EXAMPLES[0]["resume"], EXAMPLES[0]["posting"]))
        self.assertEqual(r["Python"]["status"], "demonstrated")
        self.assertEqual(r["Python"]["evidence"][0]["number"], 2)
        self.assertEqual(r["LangGraph"]["status"], "mentioned")
        self.assertEqual(r["AWS"]["status"], "not_found")
        self.assertEqual(r["AWS"]["evidence"], ())
        self.assertEqual(r["Docker"]["requirement"]["priority"], "preferred")

    def test_keyword_boundaries_and_literal_languages(self):
        r = findings(compare("Built JavaScript and a C++ utility.", "Required: Java, JavaScript and C++."))
        self.assertEqual(r["Java"]["status"], "not_found")
        self.assertEqual(r["JavaScript"]["status"], "demonstrated")
        self.assertEqual(r["C++"]["status"], "demonstrated")

    def test_negation_and_learning_are_not_demonstrated(self):
        r = findings(compare("AWS: no experience\nBuilt a service; currently learning Kubernetes.",
                             "AWS and Kubernetes required"))
        self.assertEqual(r["AWS"]["status"], "not_found")
        self.assertEqual(r["Kubernetes"]["status"], "mentioned")

    def test_job_section_precedence_and_actual_source_offsets(self):
        r = findings(compare("Skills: SQL.", "Preferred qualifications:\nSQL\n\nRequirements:\nSQL"))
        self.assertEqual(r["SQL"]["requirement"]["posting"]["number"], 5)
        self.assertEqual(r["SQL"]["requirement"]["priority"], "required")

    def test_empty_and_unknown_inputs_remain_honest(self):
        with self.assertRaises(ValueError):
            compare("   ", "Python")
        self.assertEqual(compare("Built tools.", "Field research and writing.")["requirements"], [])

    def test_generated_demo_is_exactly_reproducible(self):
        self.assertEqual(Path("index.html").read_text(encoding="utf-8"), render())


class BoundedIoTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(application.app)
        self.sample = {k: EXAMPLES[0][k] for k in ("resume", "posting")}

    def test_local_html_uses_local_mode_not_demo(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn('<body data-mode="local">', r.text)
        self.assertEqual(r.headers["cache-control"], "no-store")

    def test_pdf_extracted_in_memory_with_no_path(self):
        with pymupdf.open() as doc:
            doc.new_page().insert_text((72, 72), "Built Python APIs.")
            data = doc.tobytes()
        r = self.client.post("/pdf", content=data, headers={"Content-Type": "application/pdf"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["text"], "Built Python APIs.")
        self.assertEqual(extract_text(data), "Built Python APIs.")

    def test_nonpdf_and_scan_are_rejected(self):
        with pymupdf.open() as doc:
            doc.new_page()
            data = doc.tobytes()
        with self.assertRaisesRegex(ValueError, "selectable text"):
            extract_text(data)
        r = self.client.post("/pdf", content=b"hello", headers={"Content-Type": "application/pdf"})
        self.assertEqual(r.status_code, 422)

    def test_size_bound_is_enforced_before_parsing(self):
        r = self.client.post("/pdf", content=b"x" * (5 * 1024 * 1024 + 1),
                             headers={"Content-Type": "application/pdf"})
        self.assertEqual(r.status_code, 413)
        self.assertEqual(self.client.post("/review", json={**self.sample, "other":"unused"}).status_code, 422)

    def test_offline_review_never_calls_model_and_stale_preview_fails(self):
        with patch.object(application, "request_coaching") as fn:
            self.assertEqual(self.client.post("/review", json=self.sample).status_code, 200)
            result = self.client.post("/coaching/preview", json=self.sample).json()
            self.assertTrue(result["excerpts"])
            wrong = self.client.post("/coaching", json={**self.sample, "confirmation_digest": "0" * 64})
            self.assertEqual(wrong.status_code, 409)
            fn.assert_not_called()
            fn.return_value = []
            right = self.client.post("/coaching", json={
                **self.sample, "confirmation_digest": result["confirmation_digest"]
            })
            self.assertEqual(right.status_code, 200)
            fn.assert_called_once_with(result["excerpts"])


class ModelBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.excerpts, self.digest = make_preview(compare(
            "Wrote a biography nobody asked for.\nBuilt Python tools (555) 010-0200, person@example.com.",
            "Required: Python. Apply through https://example.com/apply.",
        ))

    def test_preview_minimizes_and_masks_basic_contact_data(self):
        s = json.dumps(self.excerpts)
        self.assertIn("[email removed]", s)
        self.assertIn("[link removed]", s)
        self.assertNotIn("010-0200", s)
        self.assertNotIn("biography", s)
        self.assertEqual(len(self.digest), 64)

    def test_rejects_unknown_citations_and_new_numbers(self):
        parsed = CoachingResponse.model_validate({"questions": [
            {"requirement_id":"R01","resume_line":99,"focus":"scope","question":"What did you deliver?"},
            {"requirement_id":"R01","resume_line":2,"focus":"scope","question":"Did you save 22 hours?"},
            {"requirement_id":"R01","resume_line":2,"focus":"ownership","question":"Which part of the work did you own?"},
        ]})
        kept = validate_prompts(parsed, self.excerpts)
        self.assertEqual([x["focus"] for x in kept], ["ownership"])

    def test_provider_uses_structured_outputs_and_no_store(self):
        client = Mock()
        client.responses.parse.return_value.output_parsed = CoachingResponse.model_validate(
            {"questions":[{"requirement_id":"R01","resume_line":2,"focus":"scope",
                           "question":"What problem did the Python tool solve?"}]})
        with patch.dict(os.environ, {"OPENAI_MODEL":"fictional-structured"}):
            self.assertEqual(len(request_coaching(self.excerpts, client=client)), 1)
        kwargs = client.responses.parse.call_args.kwargs
        self.assertIs(kwargs["text_format"], CoachingResponse)
        self.assertIs(kwargs["store"], False)
        self.assertNotIn("person@example.com", json.dumps(kwargs["input"]))


if __name__ == "__main__":
    unittest.main()
