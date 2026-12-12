import { openFilePicker } from "@decky/api";
import { holdPage } from "./pageMemory";

const archives = ["zip", "7z", "rar"];

export async function pickUserFile(folder?: string | null, extensions = archives) {
  holdPage();
  const picked = await openFilePicker(0 as never, folder ?? "/home", true, true, undefined, extensions).catch(() => null);
  return picked?.realpath;
}
