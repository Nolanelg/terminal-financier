"""Alert engine: user-defined rules evaluated periodically in the background.

Kinds
-----
price_above / price_below   params: {"level": float}                       (symbol = Yahoo symbol)
change_above / change_below params: {"pct": float}  daily % change crosses  (symbol)
macro_release               params: {"series_id": "US.cpi_yoy"}           fires when a new observation appears
earnings                    params: {"days": int}  earnings within N days   (symbol)
news_keyword                params: {"keyword": str}                         fires on new matching headline
crypto_above / crypto_below params: {"level": float, "coin": "bitcoin"}     CoinGecko USD price

One-shot alerts deactivate after firing; ``repeat`` alerts re-arm when the condition
becomes false again (no spam while the condition stays true).
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from datetime import date, datetime, timezone

from fastapi import HTTPException

from app.config import get_settings
from app.core.db import get_db

log = logging.getLogger(__name__)

KINDS = {"price_above", "price_below", "change_above", "change_below", "macro_release", "earnings",
         "news_keyword", "crypto_above", "crypto_below"}


def evaluate_price(kind: str, params: dict, quote: dict) -> tuple[bool, float | None, str]:
    """Pure condition check for quote-based alerts (unit-tested)."""
    price, chg = quote.get("price"), quote.get("change_pct")
    sym = quote.get("symbol")
    if quote.get("price_source") == "history":
        sym = f"{sym} (price history)"
    if kind == "price_above" and price is not None:
        return price >= params["level"], price, f"{sym} at {price:,.4g} >= {params['level']:,.4g}"
    if kind == "price_below" and price is not None:
        return price <= params["level"], price, f"{sym} at {price:,.4g} <= {params['level']:,.4g}"
    if kind == "change_above" and chg is not None:
        return chg >= params["pct"], chg, f"{sym} {chg:+.2f}% today (threshold {params['pct']:+.2f}%)"
    if kind == "change_below" and chg is not None:
        return chg <= params["pct"], chg, f"{sym} {chg:+.2f}% today (threshold {params['pct']:+.2f}%)"
    return False, None, ""


def list_alerts() -> list[dict]:
    rows = get_db().query("SELECT * FROM alerts ORDER BY id DESC")
    for r in rows:
        r["params"] = json.loads(r["params"])
        r["state"] = json.loads(r["state"])
    return rows


def create_alert(kind: str, symbol: str | None, params: dict, label: str | None, repeat: bool) -> dict:
    if kind not in KINDS:
        raise HTTPException(400, f"kind must be one of {sorted(KINDS)}")
    req = {"price_above": "level", "price_below": "level", "change_above": "pct", "change_below": "pct",
           "macro_release": "series_id", "earnings": "days", "news_keyword": "keyword", "crypto_above": "level",
           "crypto_below": "level"}[kind]
    if req not in params:
        raise HTTPException(400, f"params.{req} required for {kind}")
    if kind in ("price_above", "price_below", "change_above", "change_below", "earnings") and not symbol:
        raise HTTPException(400, "symbol required")
    if kind == "macro_release":
        from app.services.macro_catalog import BY_ID

        if params["series_id"] not in BY_ID:
            raise HTTPException(400, "unknown series_id")
    db = get_db()
    aid = db.execute("INSERT INTO alerts(kind, symbol, params, label, repeat) VALUES(?,?,?,?,?)",
                     (kind, symbol.upper() if symbol and not symbol.startswith("^") else symbol, json.dumps(params),
                      label, int(repeat)))
    return next(a for a in list_alerts() if a["id"] == aid)


def update_alert(aid: int, fields: dict) -> None:
    db = get_db()
    if "active" in fields:
        db.execute("UPDATE alerts SET active=?, state='{}' WHERE id=?", (int(bool(fields["active"])), aid))
    if "label" in fields:
        db.execute("UPDATE alerts SET label=? WHERE id=?", (fields["label"], aid))


def delete_alert(aid: int) -> None:
    get_db().execute("DELETE FROM alerts WHERE id=?", (aid,))


def events(limit: int = 100, unseen_only: bool = False) -> list[dict]:
    sql = "SELECT * FROM alert_events" + (" WHERE seen=0" if unseen_only else "") + " ORDER BY id DESC LIMIT ?"
    return get_db().query(sql, (limit,))


def mark_seen(ids: list[int] | None = None) -> None:
    db = get_db()
    if ids:
        db.execute(f"UPDATE alert_events SET seen=1 WHERE id IN ({','.join('?' * len(ids))})", tuple(ids))
    else:
        db.execute("UPDATE alert_events SET seen=1")


def _fire(a: dict, message: str, value: float | None) -> None:
    db = get_db()
    db.execute("INSERT INTO alert_events(alert_id, kind, symbol, message, value) VALUES(?,?,?,?,?)",
               (a["id"], a["kind"], a["symbol"], (a.get("label") + ": " if a.get("label") else "") + message, value))
    now = datetime.now(timezone.utc).isoformat()
    if a["repeat"]:
        db.execute("UPDATE alerts SET last_triggered=?, state=? WHERE id=?",
                   (now, json.dumps({**a["state"], "armed": False}), a["id"]))
    else:
        db.execute("UPDATE alerts SET last_triggered=?, active=0 WHERE id=?", (now, a["id"]))
    log.info("alert fired: %s", message)


def _set_state(a: dict, state: dict) -> None:
    get_db().execute("UPDATE alerts SET state=?, last_checked=? WHERE id=?",
                     (json.dumps(state), datetime.now(timezone.utc).isoformat(), a["id"]))


async def evaluate_all() -> int:
    """Evaluate every active alert once. Returns the number of alerts fired."""
    alerts_ = [a for a in list_alerts() if a["active"]]
    if not alerts_:
        return 0
    fired = 0
    # --- quote based
    qa = [a for a in alerts_ if a["kind"] in ("price_above", "price_below", "change_above", "change_below")]
    if qa:
        from app.services.market import get_quotes

        try:
            qmap, _ = await get_quotes([a["symbol"] for a in qa])
        except Exception as exc:
            qmap = {}
            log.warning("alert quotes failed: %s", exc)
        for a in qa:
            q = qmap.get(a["symbol"])
            if not q:
                continue
            cond, value, msg = evaluate_price(a["kind"], a["params"], q)
            armed = a["state"].get("armed", True)
            if cond and armed:
                _fire(a, msg, value)
                fired += 1
            elif not cond and not armed:
                _set_state(a, {**a["state"], "armed": True})
            else:
                _set_state(a, a["state"])
    # --- crypto
    ca = [a for a in alerts_ if a["kind"] in ("crypto_above", "crypto_below")]
    if ca:
        from app.services.crypto import markets

        try:
            rows = {r["id"]: r for r in (await markets())["data"]}
        except Exception:
            rows = {}
        for a in ca:
            coin = a["params"].get("coin") or (a["symbol"] or "bitcoin").lower()
            r = rows.get(coin)
            if not r or r.get("price") is None:
                continue
            lvl = a["params"]["level"]
            cond = r["price"] >= lvl if a["kind"] == "crypto_above" else r["price"] <= lvl
            armed = a["state"].get("armed", True)
            if cond and armed:
                _fire(a, f"{r['name']} at ${r['price']:,.2f} ({'>=' if a['kind'] == 'crypto_above' else '<='} "
                         f"${lvl:,.2f})", r["price"])
                fired += 1
            elif not cond and not armed:
                _set_state(a, {**a["state"], "armed": True})
    # --- macro releases
    for a in [a for a in alerts_ if a["kind"] == "macro_release"]:
        from app.services.macro import get_series

        try:
            res, _ = await get_series(a["params"]["series_id"])
        except Exception:
            continue
        if not res["points"]:
            continue
        last = res["points"][-1]
        seen = a["state"].get("last_date")
        if seen is None:
            _set_state(a, {"last_date": last["date"]})
        elif last["date"] > seen:
            _fire(a, f"New release {a['params']['series_id']}: {last['date']} = {last['value']:.4g}", last["value"])
            if a["repeat"]:
                _set_state(a, {"last_date": last["date"], "armed": True})
            fired += 1
    # --- earnings within N days
    for a in [a for a in alerts_ if a["kind"] == "earnings"]:
        from app.services.equity import _summary

        try:
            s, _ = await _summary(a["symbol"])
        except Exception:
            continue
        dates = [(x.get("raw") if isinstance(x, dict) else x) for x in
                 ((s.get("calendarEvents") or {}).get("earnings") or {}).get("earningsDate") or []]
        dates = [datetime.fromtimestamp(d, tz=timezone.utc).date() for d in dates if isinstance(d, (int, float))]
        upcoming = [d for d in dates if 0 <= (d - date.today()).days <= int(a["params"]["days"])]
        if upcoming and a["state"].get("notified") != upcoming[0].isoformat():
            _fire(a, f"{a['symbol']} reports earnings on {upcoming[0].isoformat()}", None)
            _set_state(a, {"notified": upcoming[0].isoformat()})
            fired += 1
    # --- news keyword
    ka = [a for a in alerts_ if a["kind"] == "news_keyword"]
    if ka:
        from app.services.news import all_feeds

        items, _ = await all_feeds()
        for a in ka:
            kw = a["params"]["keyword"].lower()
            since = a["state"].get("since") or int(time.time()) - 3600
            hits = [i for i in items if kw in (i.get("title", "") + " " + i.get("summary", "")).lower()
                    and (i.get("published") or 0) > since]
            if hits:
                h = max(hits, key=lambda i: i.get("published") or 0)
                _fire(a, f"News '{a['params']['keyword']}': {h['title']} ({h['source']})", None)
                fired += 1
            _set_state(a, {"since": max([since] + [i.get("published") or 0 for i in hits])})
    return fired


async def engine_loop() -> None:
    interval = max(get_settings().alert_interval, 15)
    await asyncio.sleep(5)
    while True:
        try:
            await evaluate_all()
        except Exception as exc:  # the loop must never die
            log.exception("alert engine error: %s", exc)
        await asyncio.sleep(interval)
