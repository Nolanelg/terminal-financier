from __future__ import annotations

from fastapi import APIRouter, Body, File, HTTPException, UploadFile
from fastapi.responses import PlainTextResponse

from app.analytics import portfolio as pa
from app.services import portfolio as ps

router = APIRouter(prefix="/api/portfolios", tags=["portfolio"])


@router.get("")
async def list_portfolios():
    return ps.list_portfolios()


@router.post("")
async def create(body: dict = Body(...)):
    if not body.get("name"):
        raise HTTPException(400, "name required")
    return ps.create_portfolio(body["name"], body.get("base_currency", "EUR"), body.get("benchmark", "URTH"))


@router.patch("/{pid}")
async def update(pid: int, body: dict = Body(...)):
    return ps.update_portfolio(pid, body)


@router.delete("/{pid}")
async def delete(pid: int):
    ps.delete_portfolio(pid)
    return {"ok": True}


@router.get("/{pid}/transactions")
async def transactions(pid: int):
    return ps.transactions(pid)


@router.post("/{pid}/transactions")
async def add_transaction(pid: int, body: dict = Body(...)):
    rows = body.get("rows") or [body]
    for r in rows:
        if r.get("type", "").upper() in ("BUY", "SELL") and (not r.get("symbol") or float(r.get("quantity") or 0) <= 0):
            raise HTTPException(400, "BUY/SELL require symbol and quantity > 0")
    return {"inserted": ps.add_transactions(pid, rows)}


@router.delete("/{pid}/transactions/{tx_id}")
async def delete_transaction(pid: int, tx_id: int):
    ps.delete_transaction(pid, tx_id)
    return {"ok": True}


@router.post("/{pid}/import")
async def import_csv(pid: int, file: UploadFile = File(...), dry_run: bool = False):
    raw = await file.read()
    if len(raw) > 5_000_000:
        raise HTTPException(413, "file too large")
    rows, errors = pa.parse_csv(raw.decode("utf-8-sig", errors="replace"))
    inserted = 0
    if rows and not errors and not dry_run:
        inserted = ps.add_transactions(pid, rows)
    return {"parsed": len(rows), "inserted": inserted, "errors": errors,
            "note": "Nothing imported because of errors - fix them and retry." if errors else None}


@router.get("/{pid}/export", response_class=PlainTextResponse)
async def export(pid: int):
    return ps.export_csv(pid)


@router.get("/{pid}/valuation")
async def valuation(pid: int):
    return await ps.valuation(pid)


@router.get("/{pid}/var")
async def value_at_risk(pid: int):
    return await ps.value_at_risk(pid)


@router.get("/{pid}/analytics")
async def analytics(pid: int):
    return await ps.analytics(pid)
