import { describe, expect, it } from "vitest";
import { big, bp, dirClass, fmt, heat, NA, pct, px, signed } from "./format";

describe("format", () => {
  it("never renders missing values as zero", () => {
    for (const f of [fmt, px, pct, big, bp, signed]) {
      expect(f(null)).toBe(NA);
      expect(f(undefined)).toBe(NA);
      expect(f(NaN)).toBe(NA);
    }
  });
  it("adaptive price precision", () => {
    expect(px(7182.784)).toBe("7,182.78");
    expect(px(1.09673)).toBe("1.0967");
    expect(px(0.000123)).toBe("0.000123");
  });
  it("percent, bp and big numbers", () => {
    expect(pct(1.234)).toBe("+1.23%");
    expect(pct(-0.5, 1)).toBe("-0.5%");
    expect(bp(12.4)).toBe("+12bp");
    expect(big(5.17e12)).toBe("5.17T");
    expect(big(-2.5e6, 1)).toBe("-2.5M");
  });
  it("direction class and heat colour", () => {
    expect(dirClass(1)).toBe("up");
    expect(dirClass(-1)).toBe("down");
    expect(dirClass(0)).toBe("flat");
    expect(heat(null)).toBe("#1a1c20");
    expect(heat(10)).not.toBe(heat(-10));
  });
});
