"""Same-origin HTTP service for the staff console and the separate customer portal."""

from __future__ import annotations

import json
import os
from contextlib import ExitStack, asynccontextmanager
from secrets import compare_digest
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import access, database, model, retrieval, views
from . import contracts as c
from . import workflow as w
from .jobs import Worker
from .notify import Changes

ROOT = database.ROOT


def bearer(req):
    auth = req.headers.get("authorization", "")
    return auth[7:] if auth.startswith("Bearer ") else ""


def operator(request: Request, space: c.Space):
    return access.identify(space, bearer(request))


def connection(request: Request):
    with request.app.state.pool.connection() as db:
        yield db


def transact(db, person, route, cmd, execute):
    key = person.space + ":" + person.role
    return w.once(db, key, cmd.request_id, [route, cmd.model_dump(mode="json")], execute)


DB = Annotated[object, Depends(connection, scope="function")]
Staff = Annotated[access.Identity, Depends(operator)]


def create_app(background=True):
    @asynccontextmanager
    async def lifespan(app):
        access.secret()
        with database.pool() as pool:
            app.state.pool = pool
            with pool.connection() as db:
                database.schema(db)
            with Changes() as changes, ExitStack() as stack:
                app.state.workers = (
                    [
                        stack.enter_context(Worker(pool.connection, engine))
                        for engine in ("local", "deepseek")
                    ]
                    if background
                    else []
                )
                app.state.changes = changes
                yield

    app = FastAPI(
        title="RikkaBridge Support", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def local_api(request, call_next):
        if request.method not in ("GET", "HEAD") and request.headers.get("x-desk-request") != "1":
            return JSONResponse({"message": "请从工作台发起操作。"}, status_code=403)
        response = await call_next(request)
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        if request.url.path.startswith("/api"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(w.Problem)
    async def problem(_, exc):
        return JSONResponse({"message": exc.message}, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def invalid(_, exc):
        key = str(exc.errors()[0]["loc"][-1])
        return JSONResponse({"message": f"输入不符合要求，请检查字段 {key}。"}, status_code=422)

    @app.get("/api/health")
    def health(db: DB):
        count = db.execute("SELECT count(*) AS n FROM upstream").fetchone()["n"]
        alive = background and all(w.thread.is_alive() for w in app.state.workers)
        return {"status": "ok", "service": "RikkaSupport", "public_cases": count, "worker": alive}

    @app.get("/api/{space}/changes")
    async def changes(person: Staff, request: Request):
        return request.app.state.changes.stream(person.space)

    @app.get("/api/{space}/workspace")
    def workspace(person: Staff, db: DB):
        space = person.space
        return {
            "role": person.role,
            "name": person.name,
            "space": space,
            "external": person.external and model.CONFIG.is_file(),
            "tickets": views.queue(db, space),
            "defects": views.defects(db, space),
            "articles": views.articles(db, space),
            "metrics": views.metrics(db, space),
            "public_cases": db.execute("SELECT count(*) AS n FROM upstream").fetchone()["n"],
        }

    @app.get("/api/{space}/tickets/{n}")
    def detail(person: Staff, db: DB, n: int):
        result = views.detail(db, person.space, n)
        if (
            person.space == "demo"
            and person.role in ("demo", "support", "owner")
            or person.role in ("support", "owner")
            and result["history"][0]["actor"] != "客户"
        ):
            result["receipt"] = access.receipt(person.space, n)
        return result

    @app.get("/api/{space}/tickets/{n}/runs/{run_id}")
    def run(person: Staff, db: DB, n: int, run_id: int):
        item = db.execute(
            "SELECT * FROM work WHERE origin=%s AND ticket=%s AND id=%s", (person.space, n, run_id)
        ).fetchone()
        w.require(item, "诊断记录不存在。", 404)
        return item

    @app.post("/api/{space}/tickets")
    def create(person: Staff, db: DB, cmd: c.Create):
        person.check("support")
        return transact(db, person, "create", cmd, lambda: w.create(db, person.space, cmd, person.name))

    @app.post("/api/{space}/tickets/{n}/act")
    def act(person: Staff, db: DB, n: int, cmd: c.Action):
        person.check("support")
        return transact(
            db, person, f"act:{n}", cmd, lambda: w.staff(db, person.space, n, cmd, person.name)
        )

    @app.post("/api/{space}/tickets/{n}/analyze")
    def analyze(person: Staff, db: DB, n: int, cmd: c.Analyze):
        person.check("support")
        if cmd.engine == "deepseek":
            w.require(
                person.external and cmd.allow_external and model.CONFIG.is_file(),
                "需要本机授权并明确同意使用官方模型。",
                403,
            )

        def submit():
            t = w.row(db, "tickets", person.space, n, cmd.revision)
            return w.enqueue(db, t, cmd.engine, cmd.kind)

        return transact(db, person, f"analyze:{n}", cmd, submit)

    @app.post("/api/{space}/defects/{n}/fix")
    def fix(person: Staff, db: DB, n: int, cmd: c.Fix):
        person.check("engineer")
        return transact(
            db, person, f"fix:{n}", cmd, lambda: w.fix(db, person.space, n, cmd, person.name)
        )

    @app.post("/api/{space}/tickets/{n}/draft")
    def draft(person: Staff, db: DB, n: int, cmd: c.Draft):
        person.check("support")
        return transact(
            db, person, f"draft:{n}", cmd, lambda: w.draft(db, person.space, n, cmd, person.name)
        )

    @app.post("/api/{space}/articles/{n}")
    def review(person: Staff, db: DB, n: int, cmd: c.Review):
        person.check("reviewer")
        return transact(
            db, person, f"review:{n}", cmd, lambda: w.review(db, person.space, n, cmd, person.name)
        )

    @app.get("/api/{space}/search")
    def search(person: Staff, db: DB, q: str):
        w.require(1 <= len(q.strip()) <= 180, "检索词应为 1 到 180 个字符。")
        return retrieval.search(db, q, 10)

    @app.get("/api/{space}/evidence")
    def evidence(person: Staff):
        reports = {}
        for name in ("historical", "local", "model", "review", "triage", "current", "benchmark"):
            path = ROOT / "evidence" / (name + ".json")
            if path.is_file():
                report = json.loads(path.read_text(encoding="utf-8"))
                if name == "benchmark":
                    report.pop("rounds")
                if name == "triage":
                    report = {"groups": report["groups"], "comparison": report["comparison"]}
                reports[name] = report
        return reports

    @app.post("/api/{space}/portal")
    def submit(db: DB, space: c.Space, cmd: c.Create):
        result = w.once(
            db,
            "customer:" + space,
            cmd.request_id,
            cmd.model_dump(mode="json"),
            lambda: w.create(db, space, cmd),
        )
        return {"id": result["id"], "receipt": access.receipt(space, result["id"])}

    def verify(request: Request, space: c.Space, n: int):
        w.require(
            compare_digest(bearer(request), access.receipt(space, n)), "该回执不能访问这张工单。", 403
        )

    @app.get("/api/{space}/portal/{n}/changes", dependencies=[Depends(verify)])
    async def portal_changes(request: Request, space: c.Space, n: int):
        return request.app.state.changes.stream(space, n)

    @app.get("/api/{space}/portal/{n}", dependencies=[Depends(verify)])
    def portal(db: DB, space: c.Space, n: int):
        return views.portal(db, space, n)

    @app.post("/api/{space}/portal/{n}", dependencies=[Depends(verify)])
    def feedback(db: DB, space: c.Space, n: int, cmd: c.Customer):
        def update():
            receipt = w.customer(db, space, n, cmd)
            return {"id": n, "revision": receipt["revision"], "state": receipt["state"]}

        return w.once(db, f"customer:{space}:{n}", cmd.request_id, cmd.model_dump(mode="json"), update)

    if not os.environ.get("DESK_NO_WEB") and (ROOT / "web" / "dist").is_dir():
        app.mount("/", StaticFiles(directory=ROOT / "web" / "dist", html=True))
    return app


app = create_app()
