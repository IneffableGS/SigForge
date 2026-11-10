// Type plumbing for the translation catalogs. The Simplified Chinese catalog is
// the source of truth for the key set; every other locale must provide exactly
// the same keys (missing or extra keys are compile errors).

/** Same tree shape as T, every leaf widened to `string`. */
export type MessageTree<T> = {
  [K in keyof T]: T[K] extends string ? string : MessageTree<T[K]>;
};

/** Dotted leaf paths of a message tree: `{a: {b: ''}}` -> `'a.b'`. */
export type LeafPaths<T, P extends string = ''> = {
  [K in keyof T & string]: T[K] extends string ? `${P}${K}` : LeafPaths<T[K], `${P}${K}.`>;
}[keyof T & string];

/**
 * Declare one namespace of UI text in both languages side by side.
 * `en` must mirror the shape of `zh` exactly.
 */
export function defineMessages<T extends object>(zh: T, en: NoInfer<MessageTree<T>>): { zh: T; en: MessageTree<T> } {
  return { zh, en };
}
