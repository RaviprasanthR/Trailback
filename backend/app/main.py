"""HTTP API (specs/002-requests-refunds/contracts/http-api.md). Run: uvicorn app.main:app --reload"""
import csv
import io

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session

from . import config, service
from .db import get_session
from .service import Refused

app = FastAPI(title="Trailback")


@app.exception_handler(Refused)
def refused(_: Request, exc: Refused):
    return JSONResponse({"detail": exc.message}, status_code=exc.status)


@app.get("/api/config")
def get_config():
    return {"user": config.USER}


@app.get("/api/requests")
def list_requests(session: Session = Depends(get_session)):
    return service.list_requests(session)


@app.get("/api/requests.csv")
def export_requests(session: Session = Depends(get_session)):
    rows = service.list_requests(session)
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows({**r, "flags": ";".join(r["flags"])} for r in rows)
    return Response(out.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=requests.csv"})


@app.get("/api/requests/{request_id}")
def get_request(request_id: str, session: Session = Depends(get_session)):
    return service.request_detail(session, request_id)
