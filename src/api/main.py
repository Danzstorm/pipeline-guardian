"""API local de pedidos sintéticos. No exponer en internet con fallos habilitados."""
import json
from pathlib import Path
from typing import Literal
from fastapi import FastAPI, HTTPException, Query

ROOT = Path(__file__).resolve().parents[2] / "demo" / "fixtures"
app = FastAPI(title="Pipeline Guardian | DevFest")


@app.get("/manifest")
def manifest(batch: Literal["A", "B", "C"]):
    manifests = json.loads((ROOT / "manifests.json").read_text(encoding="utf-8"))
    if batch not in manifests:
        raise HTTPException(404, "Manifiesto no disponible")
    return manifests[batch]


@app.get("/orders")
def orders(batch: Literal["A", "B", "C"], page: int = Query(1, ge=1),
           size: int = Query(2, ge=1, le=100), fail: bool = False):
    if fail:
        raise HTTPException(503, "Interrupción simulada")
    data = (ROOT / f"{batch}.ndjson").read_text(encoding="utf-8")
    rows = [json.loads(line) for line in data.splitlines()]
    end = page * size
    return {"batch": batch, "page": page, "items": rows[end-size:end],
            "next_page": page + 1 if end < len(rows) else None}
