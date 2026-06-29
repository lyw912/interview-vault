from fastapi import FastAPI

from job_intel import __version__

app = FastAPI(title="Job Intel Knowledge Agent", version=__version__)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/readyz")
def readyz() -> dict[str, str]:
    return {"status": "ready"}
