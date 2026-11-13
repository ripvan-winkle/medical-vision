export type ApiFailure = 'network' | 'http' | 'invalid';
export class ApiError extends Error {
  constructor(public kind: ApiFailure, public status?: number) { super(kind); }
}
export async function getStatus(path: '/api/health' | '/api/ready', signal?: AbortSignal): Promise<string> {
  let response: Response;
  try { response = await fetch(path, {signal}); } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError('network');
  }
  if (!response.ok) throw new ApiError('http', response.status);
  try {
    const data: unknown = await response.json();
    if (typeof data !== 'object' || data === null || !('status' in data) || typeof data.status !== 'string' || !['ok','ready'].includes(data.status)) throw new Error();
    return data.status;
  } catch { throw new ApiError('invalid'); }
}
