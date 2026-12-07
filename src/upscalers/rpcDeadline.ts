const RPC_DEADLINE_MS = 5000;

export function withUpscalerRpcDeadline<T>(result: Promise<T>): Promise<T> {
  let timer: ReturnType<typeof setTimeout>;
  const deadline = new Promise<never>((_, reject) => {
    timer = setTimeout(() => reject(new Error("job_status_unavailable")), RPC_DEADLINE_MS);
  });
  return Promise.race([result, deadline]).finally(() => clearTimeout(timer));
}
