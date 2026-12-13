export const callable = (method: string) => async () => {
  if (method === "list_hud_screenshots") return [];
  throw new Error(`Unavailable in the HUD WebView: ${method}`);
};

export const toaster = { toast() {} };
