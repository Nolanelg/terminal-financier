import { describe, expect, it } from "vitest";
import { functionSuggestions, moduleSuggestions, parseCommand } from "./commands";

describe("parseCommand", () => {
  it("opens module workspaces via command and alias", () => {
    expect(parseCommand("MARKET")).toEqual({ kind: "workspace", id: "global" });
    expect(parseCommand("wei")).toEqual({ kind: "workspace", id: "global" });
    expect(parseCommand("ECO <GO>")).toEqual({ kind: "workspace", id: "macro" });
    expect(parseCommand("port")).toEqual({ kind: "workspace", id: "portfolio" });
  });
  it("help", () => {
    expect(parseCommand("HELP").kind).toBe("help");
    expect(parseCommand("?").kind).toBe("help");
  });
  it("ticker defaults to DES", () => {
    expect(parseCommand("aapl")).toEqual({ kind: "security", symbol: "AAPL", func: "DES" });
  });
  it("ticker with function", () => {
    expect(parseCommand("MSFT FA")).toEqual({ kind: "security", symbol: "MSFT", func: "FA" });
    expect(parseCommand("AAPL US GP")).toEqual({ kind: "security", symbol: "AAPL", func: "GP" });
    expect(parseCommand("NVDA DCF")).toEqual({ kind: "security", symbol: "NVDA", func: "DCF" });
  });
  it("maps Two-letter exchange codes to Yahoo suffixes", () => {
    expect(parseCommand("MC FP")).toEqual({ kind: "security", symbol: "MC.PA", func: "DES" });
    expect(parseCommand("SAP GY FA")).toEqual({ kind: "security", symbol: "SAP.DE", func: "FA" });
    expect(parseCommand("7203 JP")).toEqual({ kind: "security", symbol: "7203.T", func: "DES" });
  });
  it("accepts index / fx / crypto symbols", () => {
    expect(parseCommand("^GSPC GP")).toEqual({ kind: "security", symbol: "^GSPC", func: "GP" });
    expect(parseCommand("EURUSD=X")).toEqual({ kind: "security", symbol: "EURUSD=X", func: "DES" });
    expect(parseCommand("BTC-USD GP")).toEqual({ kind: "security", symbol: "BTC-USD", func: "GP" });
  });
  it("compare", () => {
    expect(parseCommand("COMP AAPL MSFT ^GSPC")).toEqual({ kind: "compare", symbols: ["AAPL", "MSFT", "^GSPC"] });
  });
  it("new widget and workspace switch", () => {
    expect(parseCommand("NEW CHART")).toEqual({ kind: "addWidget", type: "chart" });
    expect(parseCommand("NEW XYZ").kind).toBe("error");
    expect(parseCommand("WS 2")).toEqual({ kind: "switchWs", target: "2" });
  });
  it("rejects garbage", () => {
    expect(parseCommand("").kind).toBe("error");
    expect(parseCommand("AAPL ZZ").kind).toBe("error");
    expect(parseCommand("A B C D").kind).toBe("error");
  });
});

describe("suggestions", () => {
  it("module prefix", () => {
    const s = moduleSuggestions("CR");
    expect(s[0].value).toBe("CRYPTO");
  });
  it("security functions", () => {
    const s = functionSuggestions("AAPL ");
    expect(s.map((x) => x.value)).toContain("AAPL FA");
    expect(functionSuggestions("AAPL F").map((x) => x.value)).toEqual(["AAPL FA", "AAPL FIL"]);
  });
});
