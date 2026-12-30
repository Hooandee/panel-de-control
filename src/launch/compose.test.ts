import { describe, it, expect } from "vitest";
import {
  parse,
  serialize,
  launchShape,
  shortcutLaunch,
  getEnv,
  setEnv,
  hasWrapper,
  addWrapper,
  removeWrapper,
  hasArg,
  addArg,
  removeArg,
  SKSE_WRAPPER,
  unreadableCause,
} from "./compose";

describe("parse", () => {
  it("empty string → empty parsed", () => {
    const p = parse("");
    expect(p).toEqual({ envs: [], wrappers: [], suffix: [], hasCommand: false, malformed: false, raw: "" });
  });

  it("no %command% → all tokens are suffix args", () => {
    const p = parse("-novid -high");
    expect(p.hasCommand).toBe(false);
    expect(p.suffix).toEqual(["-novid", "-high"]);
    expect(p.envs).toEqual([]);
    expect(p.wrappers).toEqual([]);
  });

  it("splits env / wrapper / suffix around %command%", () => {
    const p = parse("DXVK_FRAME_RATE=60 mangohud %command% -novid");
    expect(p.hasCommand).toBe(true);
    expect(p.envs).toEqual([{ name: "DXVK_FRAME_RATE", value: "60" }]);
    expect(p.wrappers).toEqual(["mangohud"]);
    expect(p.suffix).toEqual(["-novid"]);
  });

  it("keeps quoted values intact", () => {
    const p = parse('WINEDLLOVERRIDES="dxgi=n,b" %command%');
    expect(p.envs).toEqual([{ name: "WINEDLLOVERRIDES", value: '"dxgi=n,b"' }]);
  });

  it("multiple wrappers preserved in order", () => {
    const p = parse("gamemoderun mangohud ~/lsfg %command%");
    expect(p.wrappers).toEqual(["gamemoderun", "mangohud", "~/lsfg"]);
  });

  it("flags multiple %command% as malformed", () => {
    const p = parse("%command% %command%");
    expect(p.malformed).toBe(true);
  });

  it.each([
    '"/roms/ps3/Ratchet & Clank.iso"',
    "-g '/roms/ps2/Tom & Jerry; War.iso'",
    '%command% -L "Z:\\roms\\Rock & Roll (USA) <v2>.iso"',
  ])("adds a wrapper around arguments whose quotes hold a shell symbol: %s", (launch) => {
    const args = launch.replace("%command% ", "");
    expect(serialize(addWrapper(parse(launch), "mako-run"))).toBe(`mako-run %command% ${args}`);
  });

  it.each([
    "/roms/Ratchet & Clank.iso",
    '"/roms/$(id).iso"',
    '"/roms/`id`.iso"',
    '"/roms/$HOME.iso"',
    '"/roms/a.iso" && rm x',
    '"/roms/a"&"b.iso"',
    'bash -c "one && two" %command%',
    '%command% \\"a&b"c"',
    "%command% 'Z:\\roms\\' & 'b''",
  ])("still refuses arguments the shell would act on: %s", (launch) => {
    expect(parse(launch).malformed).toBe(true);
  });

  it.each([
    ['"/roms/open', "open_quote"],
    ["%command%\n-x", "line_break"],
    ["%command% %command%", "several_commands"],
    ['sh -c "%command%"', "embedded_command"],
    ["/roms/Ratchet & Clank.iso", "symbol_in_arguments"],
    ["cd /x; %command%", "symbol_before_command"],
    ["A=1 A=2 %command%", "repeated_variable"],
  ])("names why %s cannot be edited", (launch, cause) => {
    expect(unreadableCause(launch)).toBe(cause);
  });

  it("does not blame the Skyrim wrapper for another problem", () => {
    const launch = `A=1 A=2 ${SKSE_WRAPPER} %command%`;
    expect(parse(launch, "489830").malformed).toBe(false);
    expect(unreadableCause(launch, "489830")).toBe("repeated_variable");
  });

  it("treats shell line breaks as malformed", () => {
    expect(parse("echo prep\n%command%").malformed).toBe(true);
    expect(parse("%command%\r--second-command").malformed).toBe(true);
  });
});

describe("serialize", () => {
  it("round-trips a full string", () => {
    const s = "DXVK_FRAME_RATE=60 mangohud %command% -novid";
    expect(serialize(parse(s))).toBe(s);
  });

  it("empty parsed → empty string (no bare %command%)", () => {
    expect(serialize(parse(""))).toBe("");
    expect(serialize({ envs: [], wrappers: [], suffix: [], hasCommand: true, malformed: false, raw: "" })).toBe("");
  });

  it("args-only stays args-only (no %command% introduced)", () => {
    expect(serialize(parse("-novid"))).toBe("-novid");
  });

  it("never leaves a shortcut starting with %command%", () => {
    const heroic = 'run com.heroicgameslauncher.hgl --no-gui --no-sandbox "heroic://launch?appName=Calluna&runner=legendary"';
    expect(shortcutLaunch(`%command% ${heroic}`)).toBe(heroic);
    expect(shortcutLaunch("%command%")).toBe("");
    expect(shortcutLaunch("%command% --path $HOME/x")).toBe("--path $HOME/x");
    expect(shortcutLaunch("%command% epic:abc FOO=1")).toBe("epic:abc FOO=1");
    for (const launch of [heroic, `A=1 %command% ${heroic}`, `mangohud %command% ${heroic}`, 'sh -c "%command%"']) {
      expect(shortcutLaunch(launch)).toBe(launch);
    }
  });
  it("tells how launch options are put together without their text", () => {
    expect(["", '%command% run app "heroic://launch?appName=Calluna"', "run app", "TOKEN=x mangohud %command% -dx12", 'TOKEN="x'].map((launch) => launchShape(launch)))
      .toEqual(["empty", "command_first env=0 wrappers=0 args=3", "no_command env=0 wrappers=0 args=2", "command env=1 wrappers=1 args=1", "open_quote"]);
  });
  it("introduces %command% when an env is added to an args-only string", () => {
    let p = parse("-novid");
    p = setEnv(p, "DXVK_FRAME_RATE", "60");
    expect(serialize(p)).toBe("DXVK_FRAME_RATE=60 %command% -novid");
  });
});

describe("env primitives", () => {
  it("get / set / upsert / remove by name", () => {
    let p = parse("%command%");
    expect(getEnv(p, "LANG")).toBeNull();
    p = setEnv(p, "LANG", "es_ES.UTF-8");
    expect(getEnv(p, "LANG")).toBe("es_ES.UTF-8");
    p = setEnv(p, "LANG", "en_US.UTF-8"); // upsert replaces value
    expect(p.envs.filter((e) => e.name === "LANG")).toHaveLength(1);
    expect(getEnv(p, "LANG")).toBe("en_US.UTF-8");
    p = setEnv(p, "LANG", null);
    expect(getEnv(p, "LANG")).toBeNull();
  });

  it("preserves an unknown env when removing another", () => {
    let p = parse("SRM_LAUNCH=1 DXVK_FRAME_RATE=60 %command%");
    p = setEnv(p, "DXVK_FRAME_RATE", null);
    expect(getEnv(p, "SRM_LAUNCH")).toBe("1");
    expect(serialize(p)).toBe("SRM_LAUNCH=1 %command%");
  });
});

describe("wrapper primitives", () => {
  it("add is idempotent; remove targets one token", () => {
    let p = parse("~/lsfg %command%");
    expect(hasWrapper(p, "~/lsfg")).toBe(true);
    p = addWrapper(p, "~/lsfg"); // no dupe
    p = addWrapper(p, "mangohud");
    expect(p.wrappers).toEqual(["~/lsfg", "mangohud"]);
    p = removeWrapper(p, "~/lsfg");
    expect(p.wrappers).toEqual(["mangohud"]);
  });

  it("keeps Armada's launcher innermost because it only execs absolute paths", () => {
    let p = parse("/usr/libexec/armada/armada-game-launch %command%");
    p = addWrapper(p, "gamemoderun");
    p = addWrapper(p, "mangohud");
    expect(p.wrappers).toEqual(["gamemoderun", "mangohud", "/usr/libexec/armada/armada-game-launch"]);
  });

  it("moves a wrapper already stranded behind Armada's launcher back outside it", () => {
    const p = addWrapper(parse("/usr/libexec/armada/armada-game-launch gamemoderun %command%"), "gamemoderun");
    expect(p.wrappers).toEqual(["gamemoderun", "/usr/libexec/armada/armada-game-launch"]);
  });
});

describe("arg primitives", () => {
  it("add is idempotent; remove targets one flag", () => {
    let p = parse("%command% -novid");
    expect(hasArg(p, "-novid")).toBe(true);
    p = addArg(p, "-novid");
    p = addArg(p, "-high");
    expect(p.suffix).toEqual(["-novid", "-high"]);
    p = removeArg(p, "-novid");
    expect(p.suffix).toEqual(["-high"]);
  });
});

describe("EmuDeck/SRM preservation", () => {
  it("keeps a complex pre-existing string intact through a round-trip", () => {
    const s = 'SRM_LAUNCH=1 WINEDLLOVERRIDES="dxgi=n,b" gamescope -w 1280 -h 800 -- %command% -bigpicture';
    const p = parse(s);
    expect(serialize(p)).toBe(s);
  });
});
describe("quoted Wine override groups", () => {
  it("accepts literal semicolons inside quoted DLL values only", () => {
    for (const value of ['"winmm=b;dxgi=n,b"', "'winmm=b;dxgi=n,b'"]) {
      const input = `WINEDLLOVERRIDES=${value} ~/.local/bin/mako-run --preset fast %command% -dx12`;
      expect(parse(input).malformed).toBe(false);
      expect(serialize(parse(input))).toBe(input);
    }
  });
  it("keeps shell operators, expansions and quoted command scripts read-only", () => {
    for (const input of ['WINEDLLOVERRIDES=dxgi=n,b;touch nope %command%', 'WINEDLLOVERRIDES="dxgi=n,b"; touch nope %command%', 'WINEDLLOVERRIDES="$(touch nope);dxgi=n,b" %command%', 'sh -c "%command%; echo hi"', 'OTHER="a;b" %command%']) {
      expect(parse(input).malformed).toBe(true);
      expect(serialize(parse(input))).toBe(input);
    }
  });
});

describe("Unifideck shortcuts", () => {
  it("reads variables written after the game id and keeps them there", () => {
    const parsed = parse("gog:1207658924 LSFG=1");
    expect(getEnv(parsed, "LSFG")).toBe("1");
    expect(serialize(setEnv(parsed, "WINEDLLOVERRIDES", '"dxgi=n,b"'))).toBe('gog:1207658924 LSFG=1 WINEDLLOVERRIDES="dxgi=n,b"');
    expect(serialize(setEnv(parsed, "LSFG", null))).toBe("gog:1207658924");
  });

  it("never starts with a bare %command% and moves leading variables behind the id", () => {
    expect(serialize(setEnv(parse("epic:abc123"), "MANGOHUD", "1"))).toBe("epic:abc123 MANGOHUD=1");
    expect(serialize(parse("DXVK_HUD=fps %command% epic:abc123"))).toBe("epic:abc123 DXVK_HUD=fps");
  });

  it("keeps wrappers before %command% with the id after it", () => {
    expect(serialize(addWrapper(parse("amazon:amzn1.adg.product.x-1 LSFG=1"), "mangohud"))).toBe("mangohud %command% amazon:amzn1.adg.product.x-1 LSFG=1");
    expect(serialize(removeWrapper(parse("mangohud %command% gog:1 A=1"), "mangohud"))).toBe("gog:1 A=1");
  });

  it("leaves every other game's options as they were", () => {
    expect(serialize(parse("-dx11 gog-galaxy"))).toBe("-dx11 gog-galaxy");
    expect(serialize(setEnv(parse("%command% -novid"), "A", "1"))).toBe("A=1 %command% -novid");
  });
});

