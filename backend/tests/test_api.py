"""API-level tests (offline mode): persistence endpoints + explicit errors instead of fake data."""
import io

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_and_sources():
    assert client.get("/api/health").json()["status"] == "ok"
    src = client.get("/api/sources").json()
    ids = {s["id"] for s in src}
    assert {"yahoo", "fred", "ecb", "eurostat", "sec", "coingecko"} <= ids
    assert all("health" in s for s in src)


def test_network_endpoints_fail_explicitly_offline():
    r = client.get("/api/market/monitor/indices")
    body = r.json()
    # monitor degrades per row: every price is None and the status says error - never invented values
    assert r.status_code == 200
    assert all(row["price"] is None for row in body["data"])
    assert body["provenance"]["status"] == "error"
    r = client.get("/api/macro/series/US.cpi_yoy")
    assert r.status_code == 503 and r.json()["detail"]["status"] == "error"
    assert client.get("/api/macro/series/NOPE").status_code == 404
    assert client.get("/api/market/history/AAPL?range=7y").status_code == 400


def test_macro_catalog():
    c = client.get("/api/macro/catalog").json()
    assert set(c["countries"]) == {"US", "EA", "FR", "DE", "UK", "JP", "CN"}
    assert all({"unit", "frequency", "definition", "source"} <= set(s) for s in c["series"])


def test_portfolio_crud_and_csv_import():
    p = client.post("/api/portfolios", json={"name": "T", "base_currency": "EUR"}).json()
    pid = p["id"]
    assert client.post("/api/portfolios", json={"name": "T"}).status_code == 409
    r = client.post(f"/api/portfolios/{pid}/transactions", json={"date": "2024-01-02", "type": "BUY", "symbol": "aapl",
                                                                  "quantity": 1, "price": 100, "currency": "USD"})
    assert r.json()["inserted"] == 1
    assert client.post(f"/api/portfolios/{pid}/transactions", json={"date": "2024-01-02", "type": "BUY",
                                                                     "symbol": ""}).status_code == 400
    bad = io.BytesIO(b"date,symbol,type,quantity,price\n2024-01-01,X,BUY,0,1\n")
    r = client.post(f"/api/portfolios/{pid}/import", files={"file": ("t.csv", bad, "text/csv")}).json()
    assert r["inserted"] == 0 and r["errors"]
    good = io.BytesIO(b"date,symbol,type,quantity,price,fees,currency\n2024-02-01,MSFT,BUY,2,400,1,USD\n")
    r = client.post(f"/api/portfolios/{pid}/import", files={"file": ("t.csv", good, "text/csv")}).json()
    assert r["inserted"] == 1
    txs = client.get(f"/api/portfolios/{pid}/transactions").json()
    assert [t["symbol"] for t in txs] == ["AAPL", "MSFT"]
    csv = client.get(f"/api/portfolios/{pid}/export").text
    assert csv.splitlines()[0].startswith("date,symbol,type")
    client.delete(f"/api/portfolios/{pid}/transactions/{txs[0]['id']}")
    assert len(client.get(f"/api/portfolios/{pid}/transactions").json()) == 1
    client.delete(f"/api/portfolios/{pid}")
    assert client.get(f"/api/portfolios/{pid}/transactions").status_code == 404


def test_alerts_workspaces_settings_roundtrip():
    a = client.post("/api/alerts", json={"kind": "price_above", "symbol": "aapl", "params": {"level": 1}}).json()
    assert a["symbol"] == "AAPL" and a["active"] == 1
    client.patch(f"/api/alerts/{a['id']}", json={"active": False})
    assert client.get("/api/alerts").json()[0]["active"] == 0
    assert client.post("/api/alerts", json={"kind": "price_above", "params": {"level": 1}}).status_code == 400
    client.delete(f"/api/alerts/{a['id']}")
    assert client.get("/api/alerts").json() == []
    layout = {"id": "user-x", "name": "Mine", "panels": [{"i": "a", "type": "chart", "x": 0, "y": 0, "w": 4, "h": 4}]}
    assert client.put("/api/workspaces/user-x", json={"name": "Mine", "layout": layout}).json()["ok"]
    assert client.get("/api/workspaces").json()[0]["layout"]["panels"][0]["type"] == "chart"
    client.put("/api/settings/watchlist", json={"value": ["AAPL", "MC.PA"]})
    assert client.get("/api/settings/watchlist").json()["value"] == ["AAPL", "MC.PA"]
    client.put("/api/equity/screens/saved/value", json={"regions": ["fr"]})
    assert "value" in client.get("/api/equity/screens/saved").json()
