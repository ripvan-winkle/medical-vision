// Minimal Node declarations for the local-only Vite middleware; the web app
// does not otherwise depend on Node's type package.
declare module "node:fs/promises" {
  export function readFile(path: string, encoding: "utf8"): Promise<string>;
}
declare module "node:path" {
  export function resolve(...paths: string[]): string;
}
