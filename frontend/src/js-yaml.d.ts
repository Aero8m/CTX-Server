declare module 'js-yaml' {
  export const JSON_SCHEMA: unknown
  export function load(input: string, options?: { schema?: unknown }): unknown
  export function dump(input: unknown, options?: { noRefs?: boolean; lineWidth?: number }): string
}
