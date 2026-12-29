/** Steam repeats the selection in several menu sections. Never act on a mixed selection. */
export function singleMenuApp(items: unknown[]): number | undefined {
  let appid: number | undefined;
  for (const item of items) {
    const apps = (item as { props?: { rgApps?: unknown } } | null)?.props?.rgApps;
    if (apps === undefined) continue;
    if (!Array.isArray(apps) || apps.length !== 1) return;
    const id = apps[0]?.appid;
    if (!Number.isSafeInteger(id) || id <= 0 || (appid !== undefined && id !== appid)) return;
    appid = id;
  }
  return appid;
}

export function replaceMenuItem<T extends { key?: unknown }>(
  items: unknown,
  key: string,
  item: T,
  before: (candidate: T) => boolean,
): boolean {
  if (!Array.isArray(items)) return false;
  const menu = items as T[];
  for (let i = menu.length - 1; i >= 0; i -= 1) {
    if (menu[i]?.key === key) menu.splice(i, 1);
  }
  const index = menu.findIndex(before);
  if (index >= 0) menu.splice(index, 0, item);
  else menu.push(item);
  return true;
}
