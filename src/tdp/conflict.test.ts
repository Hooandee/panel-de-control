import { describe, it, expect } from "vitest";
import { tdpConflict, monitorOnly, conflictCardVisible } from "./conflict";

describe("tdpConflict", () => {
  const base = {
    plugins: [] as string[],
    hhdManaging: false,
    powerstationActive: false,
    weControl: true,
    tdpSupported: true,
  };
  it("no rivals -> false", () => {
    expect(tdpConflict(base).conflict).toBe(false);
  });
  it("another TDP plugin active and we control -> true", () => {
    expect(tdpConflict({ ...base, plugins: ["PowerTools"] }).conflict).toBe(true);
  });
  it("HHD managing and we control -> true", () => {
    expect(tdpConflict({ ...base, hhdManaging: true }).conflict).toBe(true);
  });
  it("active PowerStation TDP interface -> true without a takeover path", () => {
    const result = tdpConflict({ ...base, powerstationActive: true });
    expect(result.conflict).toBe(true);
    expect(result.rivals.powerstation).toBe(true);
    expect(result.takeoverAvailable).toBe(false);
  });
  it("offers release, not daemon takeover, for SteamOS Manager", () => {
    const result = tdpConflict({ ...base, steamOsManagerActive: true });
    expect(result.conflict).toBe(true);
    expect(result.rivals.steamOsManager).toBe(true);
    expect(result.takeoverAvailable).toBe(false);
    expect(tdpConflict({ ...base, steamOsManagerActive: true, weControl: false }).conflict).toBe(false);
    expect(tdpConflict({ ...base, steamOsManagerActive: true, tdpSupported: false }).conflict).toBe(false);
    expect(tdpConflict({ ...base, steamOsManagerActive: true, hhdManaging: true }).takeoverAvailable).toBe(false);
  });
  it("we don't control (toggle off) -> false", () => {
    expect(tdpConflict({ ...base, plugins: ["PowerTools"], weControl: false }).conflict).toBe(false);
  });
  it("no hardware support -> false", () => {
    expect(tdpConflict({ ...base, hhdManaging: true, tdpSupported: false }).conflict).toBe(false);
  });
  it("reports which rivals are active", () => {
    const r = tdpConflict({ ...base, plugins: ["PowerTools"], hhdManaging: false });
    expect(r.rivals).toEqual({ plugins: ["PowerTools"], hhd: false, powerstation: false });
  });
  it("keeps the reversible takeover for plugins and HHD", () => {
    expect(tdpConflict({ ...base, plugins: ["PowerTools"] }).takeoverAvailable).toBe(true);
    expect(tdpConflict({ ...base, hhdManaging: true }).takeoverAvailable).toBe(true);
  });
  it("still offers to turn off a plugin while SteamOS Manager is running", () => {
    const r = tdpConflict({ ...base, plugins: ["SimpleDeckyTDP"], steamOsManagerActive: true });
    expect(r.takeoverAvailable).toBe(true);
  });
  it("does not offer partial takeover when PowerStation is also active", () => {
    const r = tdpConflict({ ...base, hhdManaging: true, powerstationActive: true });
    expect(r.takeoverAvailable).toBe(false);
  });
});

describe("monitorOnly", () => {
  it("true without hardware support", () => {
    expect(monitorOnly(false, true)).toBe(true);
  });
  it("true when control is off", () => {
    expect(monitorOnly(true, false)).toBe(true);
  });
  it("false when supported and controlling", () => {
    expect(monitorOnly(true, true)).toBe(false);
  });
});

describe("conflictCardVisible", () => {
  const steam = tdpConflict({
    plugins: [], hhdManaging: false, powerstationActive: false,
    steamOsManagerActive: true, weControl: true, tdpSupported: true,
  });
  it("closing the SteamOS Manager card hides it", () => {
    expect(conflictCardVisible(steam, false)).toBe(true);
    expect(conflictCardVisible(steam, true)).toBe(false);
  });
  it("does not change who controls: the conflict itself stays", () => {
    expect(steam.conflict).toBe(true);
    expect(monitorOnly(true, true)).toBe(false);
  });
  it("a closed card still shows for another rival", () => {
    const both = tdpConflict({
      plugins: ["PowerTools"], hhdManaging: false, powerstationActive: false,
      steamOsManagerActive: true, weControl: true, tdpSupported: true,
    });
    expect(conflictCardVisible(both, true)).toBe(true);
  });
});
