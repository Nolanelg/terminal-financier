import { useEffect, useRef } from "react";
import * as echarts from "echarts";

export const AX = {
  axisLine: { lineStyle: { color: "#33373f" } },
  axisLabel: { color: "#8a8f98", fontSize: 10, fontFamily: "IBM Plex Mono" },
  splitLine: { lineStyle: { color: "#16181c" } },
};
export const PALETTE = ["#ff9e1b", "#4ea7ff", "#26d67b", "#b48cff", "#ff4d4d", "#5ad2f4", "#ffd23f", "#e86bb0", "#9aa3ad"];
export const TOOLTIP = {
  trigger: "axis" as const,
  backgroundColor: "#0d0f12",
  borderColor: "#33373f",
  textStyle: { color: "#e8e6e3", fontSize: 11, fontFamily: "IBM Plex Mono" },
  axisPointer: { lineStyle: { color: "#ff9e1b", width: 1, type: "dashed" as const } },
};

/** Thin ECharts wrapper: owns the instance, resizes with its container, disposes on unmount. */
export function EChart({ option, className = "w-full h-full", onClick }: {
  option: echarts.EChartsOption;
  className?: string;
  onClick?: (p: echarts.ECElementEvent) => void;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const chart = useRef<echarts.ECharts | null>(null);
  useEffect(() => {
    if (!ref.current) return;
    chart.current = echarts.init(ref.current, undefined, { renderer: "canvas" });
    const ro = new ResizeObserver(() => chart.current?.resize());
    ro.observe(ref.current);
    return () => {
      ro.disconnect();
      chart.current?.dispose();
      chart.current = null;
    };
  }, []);
  useEffect(() => {
    chart.current?.setOption({ backgroundColor: "transparent", color: PALETTE, animation: false, ...option }, true);
  }, [option]);
  useEffect(() => {
    if (!chart.current || !onClick) return;
    chart.current.on("click", onClick);
    return () => {
      chart.current?.off("click");
    };
  }, [onClick]);
  return <div ref={ref} className={className} />;
}
