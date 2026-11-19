export type IdentityFailure = (reason: "401" | "503") => void;

export type User = {
  id: string;
  username: string;
  role: "admin" | "user";
  expires_at: string;
};
export async function request<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const response = await fetch(path, {
    ...options,
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", ...options.headers },
    cache: "no-store",
  });
  if (!response.ok) throw new Error(String(response.status));
  return (await response.json()) as T;
}
