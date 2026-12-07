export function makoName(engine: 4 | 5, version?: string | null): string {
  const match = /^(\d+)\.(\d+)\.\d+$/.exec(version ?? "");
  return match && Number(match[1]) === engine ? `Mako ${match[1]}.${match[2]}` : `Mako ${engine}`;
}
