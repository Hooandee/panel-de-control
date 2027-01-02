import { KNOWN_WRAPPERS, looksRunnable, wrapperFamily } from "../upscalers/launchOwnership";
import { ENV_COMMAND, envToken, parse, serialize, tokenize } from "./compose";

const COMMAND = "%command%";
const ASSIGNMENT = /^([A-Za-z_]\w*)=(.*)$/s;
/** An option that may take the next word as its value. */
const OPEN_OPTION = /^[-+][^=]*[^=-]$/;
const startsProgram = (word: string) => !/^[-+]/.test(word) && looksRunnable(word);

/** Each program with its own options: `taskset -c 0,1` goes or stays whole. */
function programs(words: string[]): string[][] {
  const groups: string[][] = [];
  for (const [at, word] of words.entries()) {
    const previous = words[at - 1];
    if (at === 0 || previous === "--" || (startsProgram(word) && !OPEN_OPTION.test(previous))) groups.push([word]);
    else groups[groups.length - 1].push(word);
  }
  return groups;
}

/** Launch options with %command% written more than once, put together around a single one; null when it isn't clear how.
 *  What follows a %command% is the game's until a program or a variable starts. With `known`, for a repair nobody
 *  asked for, only launchers it recognizes are moved: a path may as well be a file the game opens. */
export function repairCommands(launch: string, appid?: string, known?: (word: string) => boolean): string | null {
  const pieces = launch.split(COMMAND);
  const written = tokenize(launch).tokens;
  // Which side of an `env` a variable is on decides whether the game gets it.
  if (pieces.length < 3 || /[\r\n]/.test(launch) || written.some((word) => ENV_COMMAND.test(word))) return null;
  const envs = new Map<string, string>();
  const wrappers: string[][] = [];
  const args: string[] = [];
  for (const [at, piece] of pieces.entries()) {
    const last = at === pieces.length - 1;
    const { tokens, unbalanced } = tokenize(piece);
    if (unbalanced || (at > 0 && /^\S/.test(piece)) || (!last && /\S$/.test(piece))) return null;
    const program = at === 0 ? 0 : last ? -1 : tokens.findIndex(startsProgram);
    const own = program < 0 ? tokens.length : program;
    // The value of one of the game's options, or a program?
    if (own > 0 && own < tokens.length && OPEN_OPTION.test(tokens[own - 1])) return null;
    args.push(...tokens.slice(0, own));
    const words: string[] = [];
    for (const word of tokens.slice(own)) {
      const [, name, value] = ASSIGNMENT.exec(word) ?? [];
      if (!name) words.push(word);
      else if (!(name === "WINEDLLOVERRIDES" && /^[~/]/.test(value) && written.includes(value))) {
        // The shell keeps the last one too, but another variable may have taken the earlier value.
        const uses = new RegExp(`\\$\\{?${name}\\b`);
        if (envs.has(name) && [...envs.values(), value].some((other) => uses.test(other))) return null;
        envs.delete(name);
        envs.set(name, value);
      }
    }
    if (known && at > 0 && !words.every((word, index) => /^[-+]/.test(word) || (!startsProgram(word) && OPEN_OPTION.test(words[index - 1] ?? ""))
      || [...KNOWN_WRAPPERS, "mako"].includes(wrapperFamily(word, appid)) || known(word) || wrappers.some(([name]) => name === word))) return null;
    for (const group of programs(words)) {
      const same = wrappers.find(([name]) => name === group[0]);
      if (!same) wrappers.push(group);
      else if (same.join(" ") !== group.join(" ")) return null;
    }
  }
  const joined = parse([...[...envs].map(([name, value]) => envToken(name, value)), ...wrappers.flat(), COMMAND, ...args].join(" "), appid);
  return joined.malformed ? null : serialize(joined);
}
