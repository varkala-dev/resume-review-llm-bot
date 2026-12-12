"""Local-only API for the evidence-first résumé reviewer."""

from pathlib import Path
import hmac

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from model_notes import make_preview, request_coaching
from resume_parser import MAX_PDF, extract_text
from review_engine import MAX_TEXT, compare

app = FastAPI(title="Evidence-first résumé review", version="2.0.0")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
UI = Path(__file__).with_name("index.html")
MAX_JSON_BYTES = 200_000


class ReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resume: str = Field(max_length=MAX_TEXT)
    posting: str = Field(max_length=MAX_TEXT)


class CoachInput(ReviewInput):
    confirmation_digest: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]+$")


async def bounded_body(request: Request, limit: int) -> bytes:
    body = bytearray()
    async for chunk in request.stream():
        if len(chunk) + len(body) > limit:
            raise HTTPException(status_code=413, detail="The input is too large.")
        body.extend(chunk)
    return bytes(body)


async def read_input(request: Request, schema: type[ReviewInput]) -> ReviewInput:
    if request.headers.get("content-type", "").split(";", 1)[0].lower() != "application/json":
        raise HTTPException(status_code=415, detail="Send a JSON request.")
    try:
        return schema.model_validate_json(await bounded_body(request, MAX_JSON_BYTES))
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail="Enter a résumé and job posting of at most 16,000 characters each.") from exc


def report_for(inputs: ReviewInput) -> dict:
    try:
        return compare(inputs.resume, inputs.posting)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    html = UI.read_text(encoding="utf-8").replace('<body data-mode="demo">', '<body data-mode="local">', 1)
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})


@app.post("/pdf")
async def pdf(request: Request) -> dict:
    if request.headers.get("content-type", "").split(";", 1)[0].lower() != "application/pdf":
        raise HTTPException(status_code=415, detail="Send a PDF file.")
    try:
        return {"text": await run_in_threadpool(extract_text, await bounded_body(request, MAX_PDF))}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/review")
async def review(request: Request) -> dict:
    return report_for(await read_input(request, ReviewInput))


@app.post("/coaching/preview")
async def coaching_preview(request: Request) -> dict:
    excerpts, digest = make_preview(report_for(await read_input(request, ReviewInput)))
    return {"excerpts": excerpts, "confirmation_digest": digest}


@app.post("/coaching")
async def coaching(request: Request) -> dict:
    inputs = await read_input(request, CoachInput)
    excerpts, digest = make_preview(report_for(inputs))
    if not hmac.compare_digest(inputs.confirmation_digest, digest):
        raise HTTPException(status_code=409, detail="The excerpts changed. Review the preview again before sending.")
    if not excerpts:
        raise HTTPException(status_code=422, detail="No résumé evidence was found to coach on.")
    try:
        return {"questions": await run_in_threadpool(request_coaching, excerpts)}
    except RuntimeError as exc:
        # Local configuration errors are fixed messages. Do not expose provider or input details.
        if str(exc).startswith(("Configure ", "Install requirements-ai.txt")):
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        raise HTTPException(status_code=502, detail="Coaching is unavailable. Your offline report still works.") from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Coaching is unavailable. Your offline report still works.") from exc
