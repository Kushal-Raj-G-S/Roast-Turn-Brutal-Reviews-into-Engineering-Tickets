/**
 * Where to go after signing in. Only plain paths on this site are accepted, so
 * a crafted link such as /login?redirect=//evil.example can't send people away.
 */
export function safeNext(path: string | null | undefined): string {
  return path && /^(\/[a-z0-9-]+)+$/i.test(path) ? path : "/dashboard";
}
