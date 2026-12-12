# Résumé Review Workbench

Compare a résumé with a particular job posting. The result is a review checklist with traceable lines, not a match percentage or a claim to predict an ATS.

**[Open the public demo](https://varkala-dev.github.io/resume-review-llm-bot/)** · Fictional examples only. The public demo does not accept uploads or call an API.

## What the app shows

- **Work example found:** a catalog skill appears in a line with action language. Open the row to see the posting line and exact supporting résumé lines.
- **Mention only:** the term appears without clear work context, or the text describes learning it.
- **Not found in text:** no supporting line was identified. This does not mean the person lacks the skill.

Required and preferred terms are prioritized separately when the job posting makes the distinction explicit. A downloadable report gives editing next steps without inventing employers, credentials, experience, or results.

## Run the full reviewer locally

Use Python 3.11 or 3.12. From the repository root:

~~~bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app:app --host 127.0.0.1 --port 8000
~~~

Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/). Paste résumé text or upload a text-based PDF, then paste the job posting. Select **Compare evidence**. No key or model download is required. Local mode reads PDFs in memory, caps uploads at 5 MiB and 12 pages, and never writes an uploaded PDF to disk. Use the browser’s download control to keep a copy of a report if you choose.

## Optional AI coaching

Install the optional requirements and set an OpenAI key and a model that supports [Structured Outputs with the Responses API](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=responses):

~~~bash
python -m pip install -r requirements-ai.txt
export OPENAI_MODEL="your-structured-output-model"
# Set OPENAI_API_KEY through your local secret manager or shell.
~~~

Restart the local server. Use **Preview selected excerpts**, check the exact data, then choose **Send these excerpts to OpenAI** only if you want to proceed. No full PDF or whole posting is sent. The preview strips common emails, URLs and phone numbers, but is not comprehensive de-identification. The request uses the Responses API with *store* set to false; that is not a promise of zero provider retention. Keep your key out of Git and don’t expose this local app as a public service.

Coaching returns editing questions, not résumé bullets. Each question has a known requirement and résumé line reference. Unknown IDs and unsupported additions are discarded, and the offline report remains available if the provider cannot respond.

## Architecture and tradeoffs

| File | Responsibility |
| --- | --- |
| [review_engine.py](review_engine.py) | Bounded text analysis, priority labels, exact line references, and a deterministic local report |
| [resume_parser.py](resume_parser.py) | PDF text extraction from bytes in memory |
| [app.py](app.py) | Local FastAPI endpoints, size limits, and excerpt confirmation |
| [model_notes.py](model_notes.py) | Optional structured model call and output validation |
| [fixtures.py](fixtures.py), [export_demo.py](export_demo.py) | Fictional cases and a reproducible, self-contained browser preview |
| [test_review.py](test_review.py) | Matching, PDF, API/privacy, and model boundary regression tests |

The small skill catalog is strongest for software, ML and data jobs. It misses synonyms, uncataloged requirements, context across lines, and some negation. Image-only PDFs need OCR elsewhere, and multicolumn PDF extraction can change line order. Nothing here measures a commercial ATS, hiring odds, or candidate ability.

~~~bash
python -m pip install -r requirements-dev.txt
python export_demo.py
python -m unittest discover -v
~~~

The tests use fictional inputs and an SDK test double, not a paid model call. The original archived prototype remains in the repo for reference; the commands above run the current version.
