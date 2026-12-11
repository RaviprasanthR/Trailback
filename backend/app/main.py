"""HTTP API: login, error handlers and the routers in app/routes. Run: uvicorn app.main:app --reload"""
from secrets import compare_digest

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from . import config
from .routes import policies, requests
from .service import Refused


def require_login(cred: HTTPBasicCredentials = Depends(HTTPBasic())) -> None:
    if not (config.USER and config.PASSWORD):
        raise HTTPException(503, "Login is not set up: set TRAILBACK_USER and TRAILBACK_PASSWORD.")
    # both compared, in constant time, so a wrong name and a wrong password look the same
    name_ok = compare_digest(cred.username.encode(), config.USER.encode())
    if not (compare_digest(cred.password.encode(), config.PASSWORD.encode()) and name_ok):
        raise HTTPException(401, "Wrong user name or password.", headers={"WWW-Authenticate": "Basic"})


app = FastAPI(title="Trailback", dependencies=[Depends(require_login)])
app.include_router(requests.router)
app.include_router(policies.router)


@app.exception_handler(Refused)
def refused(_: Request, exc: Refused):
    return JSONResponse({"detail": exc.message}, status_code=exc.status)


@app.exception_handler(RequestValidationError)
def invalid(_: Request, exc: RequestValidationError):
    problems = "; ".join(f"{e['loc'][-1]}: {e['msg']}" for e in exc.errors())
    return JSONResponse({"detail": f"Invalid input ({problems})."}, status_code=400)
