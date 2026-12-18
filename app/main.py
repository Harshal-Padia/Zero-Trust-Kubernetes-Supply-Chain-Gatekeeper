import os
from fastapi import FastAPI

app = FastAPI(title="Supply Chain Gatekeeper Demo")

@app.get("/")
def root():
    return {
        "service": "supply-chain-demo",
        "version": os.getenv("APP_VERSION", "unsigned-local"),
    }

@app.get("/health")
def health():
    return {"status": "ok"}
