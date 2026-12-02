from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .config import SETTINGS
from .extract import Generator, Reviewer
from .index import Index
from .ingest import load_corpus
from .providers import configured_generator
from .retrieve import question_field
from .schemas import (
    BundleID,
    BundleItem,
    BundlesResponse,
    Context,
    EvidenceResponse,
    Extraction,
    FieldName,
    FieldResult,
    Identifier,
    Question,
    Reason,
    ReviewResponse,
    Status,
    Target,
)


def aggregate(results: tuple[FieldResult, ...]) -> Status:
    for status in (Status.CONFLICTING, Status.INSUFFICIENT):
        if any(result.status is status for result in results):
            return status
    return Status.SUPPORTED


def create_app(index: Index | None = None, generator: Generator | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        active = index if index is not None else Index(load_corpus())
        try:
            provider = configured_generator() if index is None and generator is None else generator
            app.state.reviewer = Reviewer(active, provider)
            yield
        finally:
            if index is None:
                active.close()

    app = FastAPI(title="Evidence First", version="0.1.0", lifespan=lifespan)

    @app.middleware("http")
    async def identify(request: Request, call_next):
        request.state.request_id = uuid4().hex
        if request.method == "POST" and request.url.path in {"/questions", "/extractions"}:
            content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
            length = request.headers.get("content-length", "")
            if content_type != "application/json":
                response = failure(request, 415, "expected_json")
            elif not length.isascii() or not length.isdecimal():
                response = failure(request, 411, "content_length_required")
            elif len(length) > 10 or int(length) > SETTINGS.max_request_bytes:
                response = failure(request, 413, "body_too_large")
            else:
                response = await call_next(request)
        else:
            response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["Cache-Control"] = "no-store"
        return response

    def diagnostics(request: Request) -> dict[str, str]:
        return {
            "request_id": request.state.request_id,
            "index_version": request.app.state.reviewer.index.version,
        }

    def failure(request: Request, http_status: int, code: str) -> JSONResponse:
        return JSONResponse(
            {**diagnostics(request), "status": "error", "code": code}, status_code=http_status
        )

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, _error: RequestValidationError) -> JSONResponse:
        return failure(request, 422, "invalid_request")

    def get_context(request: Request, payload: Context) -> tuple[Reviewer, Context] | JSONResponse:
        reviewer: Reviewer = request.app.state.reviewer
        bundle = reviewer.index.bundles.get(payload.bundle_id)
        if bundle is None:
            return failure(request, 404, "unknown_bundle")
        if payload.scope not in bundle.spec.scopes:
            return failure(request, 422, "unknown_scope")
        return reviewer, Context(bundle_id=payload.bundle_id, scope=payload.scope, as_of=payload.as_of)

    @app.get("/bundles", response_model=BundlesResponse)
    def bundles(request: Request) -> BundlesResponse:
        reviewer: Reviewer = request.app.state.reviewer
        return BundlesResponse(
            **diagnostics(request),
            bundles=tuple(
                BundleItem(id=spec.id, title=spec.title, entity=spec.entity, scopes=spec.scopes)
                for spec in (bundle.spec for bundle in reviewer.index.bundles.values())
            ),
            generator_configured=reviewer.generator is not None,
        )

    @app.post("/questions", response_model=ReviewResponse)
    def ask(request: Request, payload: Question) -> ReviewResponse | JSONResponse:
        checked = get_context(request, payload)
        if isinstance(checked, JSONResponse):
            return checked
        reviewer, context = checked
        field = question_field(payload.question)
        if field is None:
            return ReviewResponse(
                **diagnostics(request),
                context=context,
                status=Status.INSUFFICIENT,
                results=(),
                reason=Reason.UNSUPPORTED,
            )
        field_result = reviewer.review(Target(**context.model_dump(), field=field), payload.mode)
        return ReviewResponse(
            **diagnostics(request),
            context=context,
            status=field_result.status,
            results=(field_result,),
        )

    @app.post("/extractions", response_model=ReviewResponse)
    def extract(request: Request, payload: Extraction) -> ReviewResponse | JSONResponse:
        checked = get_context(request, payload)
        if isinstance(checked, JSONResponse):
            return checked
        reviewer, context = checked
        results = tuple(
            reviewer.review(Target(**context.model_dump(), field=field), payload.mode)
            for field in FieldName
        )
        return ReviewResponse(
            **diagnostics(request), context=context, status=aggregate(results), results=results
        )

    @app.get("/bundles/{bundle_id}/evidence/{span_id}", response_model=EvidenceResponse)
    def evidence(
        request: Request, bundle_id: BundleID, span_id: Identifier
    ) -> EvidenceResponse | JSONResponse:
        reviewer: Reviewer = request.app.state.reviewer
        try:
            citation, doc, page = reviewer.index.evidence(bundle_id, span_id)
        except KeyError:
            return failure(request, 404, "unknown_evidence")
        return EvidenceResponse(
            **diagnostics(request),
            bundle_id=bundle_id,
            document_key=doc.spec.key,
            format=doc.spec.format,
            citation=citation,
            page_text=page.text,
        )

    return app


app = create_app()
