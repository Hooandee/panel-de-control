// @vitest-environment happy-dom
import { forwardRef, useState, type ReactNode } from "react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
const focus = vi.hoisted(() => vi.fn());
vi.mock("../themes/runtime/navigationAccess", () => ({ createThemeNavigationAccess: () => ({ focus }) }));
vi.mock("../i18n", () => ({ useI18n: () => ({ t: (key: string) => key }) }));
vi.mock("@decky/ui", () => ({
  Focusable: forwardRef<HTMLDivElement, any>(({ onActivate, onCancel, children, ...props }, ref) =>
    <div {...props} ref={ref} onKeyDown={event => { if (event.key === "Escape") onCancel?.(event); }}>{children}</div>),
  Dropdown: ({ menuLabel, selectedOption, renderButtonValue, rgOptions }: {
    menuLabel: string; selectedOption: string; renderButtonValue: (label: ReactNode) => ReactNode;
    rgOptions: { data: string; label: ReactNode }[];
  }) => {
    const [open, setOpen] = useState(false);
    return <>
      <button aria-label={menuLabel} onClick={() => setOpen(true)}>
        {renderButtonValue(rgOptions.find(({ data }) => data === selectedOption)?.label)}
      </button>
      {open && <div role="menu">{rgOptions.map(({ data, label }) => <div key={data} role="menuitem">{label}</div>)}</div>}
    </>;
  },
}));
import { ModelPicker } from "./ModelPicker";
import type { BuildInfo, UpscalerChoice } from "./types";
afterEach(() => { cleanup(); vi.clearAllMocks(); });
const base: BuildInfo = { id: "fsr", family: "fsr", version: "4.1.2", image: 1, cost: 1, available: true, supported: true, download_bytes: 1, models: ["lite", "full"] };
const choice: UpscalerChoice = { build: "fsr", quality: "balanced", sharpness: "soft", fg: "off" };
const provider = "amd_fidelityfx_upscaler_dx12.dll";
const loader = "amd_fidelityfx_loader_dx12.dll";
const framegen = "amd_fidelityfx_framegeneration_dx12.dll";

it("keeps compatible Skyrim DLL packages selectable alongside the tested OptiScaler Lite model", () => {
  const opti = { ...base, id: "fsr-4.1.2-beta" };
  const direct: BuildInfo = { ...base, id: "direct", version: "4.1.1", engine: "dll", way: "fsr", models: [], dll_names: [loader, provider, framegen] };
  const onChange = vi.fn();
  const draft = { ...choice, build: opti.id, model: "lite" };
  render(<ModelPicker appid="489830" gpu="rdna3" builds={[opti, direct]} choice={draft} protonEnv={null}
    inputs={{ dlss: ["nvngx_dlss.dll"], fsr31: [loader] }} dllTargets={[loader, framegen].map(file => `Data/Shaders/Upscaling/FidelityFX/${file}`)}
    testedDefault={{ mode: "optiscaler", build: opti.id, model: "lite" }} onChange={onChange} />);
  const modes = screen.getByRole("button", { name: "up.models.title" });
  fireEvent.click(modes);
  fireEvent.click(screen.getByRole("radio", { name: "DLL" }));
  fireEvent.click(screen.getByRole("radio", { name: "FSR 4.1.1" }));
  expect(onChange).toHaveBeenCalledWith({ ...draft, build: direct.id, model: null });
  fireEvent.click(modes);
  fireEvent.click(screen.getByRole("radio", { name: "OptiScaler" }));
  const lite = screen.getByRole("radio", { name: "FSR 4.1.2 Lite" });
  expect(lite.getAttribute("aria-description")).toBe("up.model.tested");
  fireEvent.click(lite);
  expect(onChange).toHaveBeenLastCalledWith(draft);
});
