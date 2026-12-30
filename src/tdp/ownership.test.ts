import { describe, expect, it } from "vitest";

import { ownershipMessage, ownershipView } from "./ownership";

const base = {
  status: "in_sync" as const,
  reason: "",
  requested: { pl1: 25 },
  target: { pl1: 25 },
  applied: { pl1: 25 },
  surfaces: {},
  conflict_persistent: false,
  failures: 0,
};

describe("ownershipView", () => {
  it("hides the normal synchronized state", () => {
    expect(ownershipView(base).show).toBe(false);
  });

  it("shows requested, target and applied while constrained", () => {
    expect(ownershipView({
      ...base,
      status: "constrained",
      reason: "live_max",
      target: { pl1: 15 },
      applied: { pl1: 15 },
    })).toEqual({
      show: true,
      kind: "constrained",
      requested: 25,
      target: 15,
      applied: 15,
      persistent: false,
      boostFloor: null,
    });
  });

  it("hides a secondary-rail constraint when sustained power matches", () => {
    expect(ownershipView({
      ...base,
      status: "constrained",
      reason: "safe_min",
      requested: { pl1: 15, pl2: 15, pl3: 15 },
      target: { pl1: 15, pl2: 15, pl3: 20 },
      applied: { pl1: 15, pl2: 15, pl3: 20 },
    }).show).toBe(false);
  });

  it("reports boost rails held above the request instead of hiding them", () => {
    expect(ownershipView({
      ...base,
      status: "constrained",
      reason: "safe_min",
      requested: { pl1: 5, pl2: 5, pl3: 5 },
      target: { pl1: 5, pl2: 15, pl3: 20 },
      applied: { pl1: 5, pl2: 15, pl3: 20 },
    }).boostFloor).toEqual({ pl2: 15, pl3: 20 });
  });

  it("reports raised boost rails next to a confirmed sustained floor", () => {
    expect(ownershipView({
      ...base,
      status: "constrained",
      reason: "live_min",
      requested: { pl1: 3, pl2: 3, pl3: 3 },
      target: { pl1: 7, pl2: 13, pl3: 19 },
      applied: { pl1: 7, pl2: 13, pl3: 19 },
    }, 7).boostFloor).toEqual({ pl2: 13, pl3: 19 });
  });

  it("has no boost floor while the rails match the request", () => {
    expect(ownershipView({
      ...base,
      requested: { pl1: 5, pl2: 5, pl3: 5 },
      target: { pl1: 5, pl2: 5, pl3: 5 },
      applied: { pl1: 5, pl2: 5, pl3: 5 },
    }).boostFloor).toBeNull();
  });

  it("has no boost floor until the raised rails are confirmed", () => {
    expect(ownershipView({
      ...base,
      status: "constrained",
      reason: "safe_min",
      requested: { pl1: 5, pl2: 5, pl3: 5 },
      target: { pl1: 5, pl2: 15, pl3: 20 },
      applied: { pl1: 5, pl2: 5, pl3: 5 },
    }).boostFloor).toBeNull();
  });

  it.each(["safe_min", "live_min"])(
    "hides the stable %s sustained-floor constraint covered by the inline firmware notice",
    (reason) => {
      expect(ownershipView({
        ...base,
        status: "constrained",
        reason,
        requested: { pl1: 3, pl2: 3, pl3: 3 },
        target: { pl1: 5, pl2: 15, pl3: 20 },
        applied: { pl1: 5, pl2: 15, pl3: 20 },
      }, 5).show).toBe(false);
    },
  );

  it("shows a dynamic minimum above the physical floor because the inline notice is absent", () => {
    expect(ownershipView({
      ...base,
      status: "constrained",
      reason: "live_min",
      requested: { pl1: 6, pl2: 15, pl3: 20 },
      target: { pl1: 10, pl2: 15, pl3: 20 },
      applied: { pl1: 10, pl2: 15, pl3: 20 },
    }, 5).show).toBe(true);
  });

  it("shows a dynamic floor above the physical minimum alongside the inline notice", () => {
    expect(ownershipView({
      ...base,
      status: "constrained",
      reason: "live_min",
      requested: { pl1: 3, pl2: 15, pl3: 20 },
      target: { pl1: 10, pl2: 15, pl3: 20 },
      applied: { pl1: 10, pl2: 15, pl3: 20 },
    }, 5).show).toBe(true);
  });

  it("shows a secondary ceiling while the sustained rail is at the physical floor", () => {
    expect(ownershipView({
      ...base,
      status: "constrained",
      reason: "safe_min",
      requested: { pl1: 3, pl2: 3, pl3: 100 },
      target: { pl1: 5, pl2: 15, pl3: 49 },
      applied: { pl1: 5, pl2: 15, pl3: 49 },
    }, 5).show).toBe(true);
  });

  it("shows a minimum constraint until every target rail is confirmed", () => {
    expect(ownershipView({
      ...base,
      status: "constrained",
      reason: "live_min",
      requested: { pl1: 3, pl2: 3, pl3: 3 },
      target: { pl1: 5, pl2: 15, pl3: 20 },
      applied: { pl1: 5, pl2: 14, pl3: 20 },
    }, 5).show).toBe(true);
  });

  it("keeps showing a sustained-floor constraint until the target is confirmed", () => {
    expect(ownershipView({
      ...base,
      status: "constrained",
      reason: "live_min",
      requested: { pl1: 3, pl2: 3, pl3: 3 },
      target: { pl1: 5, pl2: 15, pl3: 20 },
      applied: { pl1: 4, pl2: 15, pl3: 20 },
    }, 5).show).toBe(true);
  });

  it("shows a persistent conflict despite a secondary-rail constraint", () => {
    const view = ownershipView({
      ...base,
      status: "constrained",
      reason: "safe_min",
      requested: { pl1: 15, pl2: 15, pl3: 15 },
      target: { pl1: 15, pl2: 15, pl3: 20 },
      applied: { pl1: 15, pl2: 15, pl3: 20 },
      conflict_persistent: true,
    });

    expect(view.show).toBe(true);
    expect(view.kind).toBe("conflict");
  });

  it.each(["safe_max", "live_max"])(
    "shows a secondary-rail %s constraint",
    (reason) => {
      const view = ownershipView({
        ...base,
        status: "constrained",
        reason,
        requested: { pl1: 15, pl2: 30, pl3: 30 },
        target: { pl1: 15, pl2: 20, pl3: 25 },
        applied: { pl1: 15, pl2: 20, pl3: 25 },
      });

      expect(view.show).toBe(true);
      expect(view.kind).toBe("constrained");
    },
  );

  it("shows a mixed secondary floor and ceiling constraint", () => {
    const view = ownershipView({
      ...base,
      status: "constrained",
      reason: "safe_min",
      requested: { pl1: 5, pl2: 5, pl3: 100 },
      target: { pl1: 5, pl2: 15, pl3: 49 },
      applied: { pl1: 5, pl2: 15, pl3: 49 },
    });

    expect(view.show).toBe(true);
    expect(view.kind).toBe("constrained");
  });

  it("shows a persistent conflict even while correcting", () => {
    const view = ownershipView({
      ...base,
      status: "drift",
      conflict_persistent: true,
      applied: { pl1: 30 },
    });
    expect(view.show).toBe(true);
    expect(view.kind).toBe("conflict");
  });

  it("hides ownership status while a named firmware mode owns the rails", () => {
    expect(ownershipView({
      ...base,
      status: "unverifiable",
      reason: "firmware_mode",
    }).show).toBe(false);
  });
});

describe("ownershipMessage boost floor", () => {
  const allyEightWatts = {
    ...base,
    status: "constrained" as const,
    reason: "live_min",
    requested: { pl1: 8, pl2: 8, pl3: 8 },
    target: { pl1: 8, pl2: 15, pl3: 15 },
    applied: { pl1: 8, pl2: 15, pl3: 15 },
  };

  it("explains short boost peaks when only the boost rails sit on the firmware minimum", () => {
    expect(ownershipMessage(allyEightWatts, 7)).toEqual({
      key: "tdp.ownership.boostFloor",
      vars: { applied: 8, boost: 15 },
      warn: false,
    });
  });

  it("never claims the sustained limit is a minimum the device refuses to go below", () => {
    expect(ownershipMessage(allyEightWatts, 7)?.key).not.toBe("tdp.ownership.minimum");
  });

  it("waits until the boost rails are confirmed", () => {
    expect(ownershipMessage({ ...allyEightWatts, applied: { pl1: 8, pl2: 8, pl3: 8 } }, 7)?.key)
      .not.toBe("tdp.ownership.boostFloor");
  });

  it("keeps Panel's own safety floors silent", () => {
    expect(ownershipMessage({ ...allyEightWatts, reason: "safe_min" }, 7)).toBeNull();
  });

  it("does not replace a sustained-floor notice", () => {
    expect(ownershipMessage({
      ...allyEightWatts,
      requested: { pl1: 5, pl2: 5, pl3: 5 },
      target: { pl1: 7, pl2: 15, pl3: 15 },
      applied: { pl1: 7, pl2: 15, pl3: 15 },
    }, 7)).toBeNull();
  });

  it("names the low battery when the Legion Go 2 firmware keeps its own limits", () => {
    const report = {
      ...base,
      status: "rejected" as const,
      reason: "write_rejected",
      requested: { pl1: 20, pl2: 20, pl3: 20 },
      target: { pl1: 20, pl2: 20, pl3: 20 },
      applied: { pl1: 22, pl2: 18, pl3: 37 },
    };
    const message = {
      key: "tdp.ownership.lowBattery",
      vars: { target: 20, applied: 22 },
      warn: true,
    };
    expect(ownershipMessage({ ...report, low_battery_limited: true })).toEqual(message);
    expect(ownershipMessage({ ...report, status: "settling", failures: 1, low_battery_limited: true })).toEqual(message);
    expect(ownershipMessage({ ...report, status: "settling", failures: 0, low_battery_limited: true })).toBeNull();
    expect(ownershipMessage(report)?.key).toBe("tdp.ownership.rejected");
  });
});

describe("power Panel leaves alone", () => {
  it.each([
    ["awaiting_first_choice", "tdp.ownership.untouched", false],
    ["yielded_to_plugin", "tdp.ownership.yielded", true],
    ["external_owner", "tdp.ownership.elsewhere", false],
    ["game_power_owner", "tdp.ownership.elsewhere", false],
    ["steam_download_mode", "tdp.ownership.elsewhere", false],
  ])("explains %s", (reason, key, warn) => {
    expect(ownershipMessage({
      ...base, status: "unverifiable", reason, target: {}, applied: { pl1: 30 },
      conflict_persistent: warn,
    })).toEqual({ key, vars: {}, warn });
  });
});
