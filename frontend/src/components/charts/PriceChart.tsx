import { useEffect, useRef } from "react";
import {
  createChart, CrosshairMode, LineStyle, type IChartApi, type ISeriesApi, type UTCTimestamp,
} from "lightweight-charts";
import type { Bar } from "@/lib/types";

export interface Overlay { name: string; color: string; data: { t: number; v: number }[] }

/**
 * TradingView Lightweight Charts price chart: candles or line, volume pane, optional SMAs and
 * comparison overlays (overlays switch the scale to % mode so series are comparable).
 */
export function PriceChart({ bars, mode = "candles", showVolume = true, sma = [], overlays = [], intraday = false }: {
  bars: Bar[];
  mode?: "candles" | "line" | "area";
  showVolume?: boolean;
  sma?: number[];
  overlays?: Overlay[];
  intraday?: boolean;
}) {
  const el = useRef<HTMLDivElement>(null);
  const chart = useRef<IChartApi | null>(null);
  const series = useRef<ISeriesApi<"Candlestick" | "Line" | "Area" | "Histogram">[]>([]);

  useEffect(() => {
    if (!el.current) return;
    const c = createChart(el.current, {
      layout: { background: { color: "transparent" }, textColor: "#8a8f98", fontFamily: "IBM Plex Mono", fontSize: 10 },
      grid: { vertLines: { color: "#121418" }, horzLines: { color: "#121418" } },
      crosshair: { mode: CrosshairMode.Normal, vertLine: { color: "#ff9e1b", style: LineStyle.Dashed, width: 1, labelBackgroundColor: "#ff9e1b" }, horzLine: { color: "#ff9e1b", style: LineStyle.Dashed, width: 1, labelBackgroundColor: "#ff9e1b" } },
      rightPriceScale: { borderColor: "#23262c" },
      timeScale: { borderColor: "#23262c", timeVisible: intraday, secondsVisible: false },
      autoSize: true,
    });
    chart.current = c;
    return () => {
      c.remove();
      chart.current = null;
      series.current = [];
    };
  }, [intraday]);

  useEffect(() => {
    const c = chart.current;
    if (!c) return;
    for (const s of series.current) c.removeSeries(s);
    series.current = [];
    if (!bars.length) return;
    const pctMode = overlays.length > 0;
    c.priceScale("right").applyOptions({ mode: pctMode ? 2 : 0, scaleMargins: { top: 0.06, bottom: showVolume ? 0.22 : 0.04 } });
    const t = (x: number) => x as UTCTimestamp;
    if (mode === "candles" && !pctMode && bars.every((b) => b.o !== null && b.h !== null && b.l !== null)) {
      const s = c.addCandlestickSeries({ upColor: "#26d67b", downColor: "#ff4d4d", borderVisible: false, wickUpColor: "#26d67b", wickDownColor: "#ff4d4d", priceLineColor: "#ff9e1b" });
      s.setData(bars.map((b) => ({ time: t(b.t), open: b.o!, high: b.h!, low: b.l!, close: b.c })));
      series.current.push(s);
    } else if (mode === "area" && !pctMode) {
      const s = c.addAreaSeries({ lineColor: "#ff9e1b", topColor: "rgba(255,158,27,.25)", bottomColor: "rgba(255,158,27,0)", lineWidth: 1, priceLineColor: "#ff9e1b" });
      s.setData(bars.map((b) => ({ time: t(b.t), value: b.c })));
      series.current.push(s);
    } else {
      const s = c.addLineSeries({ color: "#ff9e1b", lineWidth: 2, priceLineColor: "#ff9e1b" });
      s.setData(bars.map((b) => ({ time: t(b.t), value: b.c })));
      series.current.push(s);
    }
    const colors = ["#4ea7ff", "#b48cff"];
    sma.forEach((n, k) => {
      if (bars.length < n) return;
      const out: { time: UTCTimestamp; value: number }[] = [];
      let sum = 0;
      bars.forEach((b, i) => {
        sum += b.c;
        if (i >= n) sum -= bars[i - n].c;
        if (i >= n - 1) out.push({ time: t(b.t), value: sum / n });
      });
      const s = c.addLineSeries({ color: colors[k % 2], lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
      s.setData(out);
      series.current.push(s);
    });
    for (const o of overlays) {
      const s = c.addLineSeries({ color: o.color, lineWidth: 1, priceLineVisible: false, title: o.name });
      s.setData(o.data.map((d) => ({ time: t(d.t), value: d.v })));
      series.current.push(s);
    }
    if (showVolume && bars.some((b) => b.v)) {
      const v = c.addHistogramSeries({ priceFormat: { type: "volume" }, priceScaleId: "vol", priceLineVisible: false, lastValueVisible: false });
      c.priceScale("vol").applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
      v.setData(bars.map((b, i) => ({ time: t(b.t), value: b.v ?? 0, color: i > 0 && b.c < bars[i - 1].c ? "rgba(255,77,77,.4)" : "rgba(38,214,123,.4)" })));
      series.current.push(v);
    }
    c.timeScale().fitContent();
  }, [bars, mode, showVolume, sma, overlays]);

  return <div ref={el} className="w-full h-full" />;
}
