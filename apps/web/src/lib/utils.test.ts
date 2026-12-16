import { describe, expect, it } from "vitest";
import i18n from "./i18n";
import { fmtINR, fmtNumber, hoursLabel, localName } from "./utils";

describe("formatting helpers", () => {
  it("shows a dash for missing values instead of 0", () => {
    expect(fmtNumber(null)).toBe("—");
    expect(fmtNumber(undefined)).toBe("—");
    expect(hoursLabel(null)).toBe("—");
    expect(fmtINR(null)).toBe("—");
  });

  it("formats numbers with Indian digit grouping", () => {
    expect(fmtNumber(1234567)).toBe("12,34,567");
  });

  it("shows hours under two days and days beyond", () => {
    expect(hoursLabel(5)).toBe("5.0 h");
    expect(hoursLabel(47.9)).toBe("47.9 h");
    expect(hoursLabel(72)).toBe("3.0 d");
  });

  it("picks the localised name for the current language, falling back to English", async () => {
    const ward = { name: "Sample Ward 06", name_pa: "ਨਮੂਨਾ ਵਾਰਡ 06", name_hi: null };
    await i18n.changeLanguage("pa");
    expect(localName(ward)).toBe("ਨਮੂਨਾ ਵਾਰਡ 06");
    await i18n.changeLanguage("hi");
    expect(localName(ward)).toBe("Sample Ward 06");
    await i18n.changeLanguage("en");
    expect(localName(ward)).toBe("Sample Ward 06");
    expect(localName(null)).toBe("—");
  });
});
