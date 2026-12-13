export const callable = (method: string) => async () => {
  throw new Error(`Unavailable in the HUD WebView: ${method}`);
};

export const toaster = { toast() {} };
