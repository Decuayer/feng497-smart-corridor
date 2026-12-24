/** Development build of jsx-runtime.ts. */
import * as R from "react/jsx-dev-runtime";
import { translateProps } from "./translate";

export type { JSX } from "react";
export const Fragment = R.Fragment;
export const jsxDEV = (
  type: never,
  props: Record<string, unknown>,
  key: string | undefined,
  many: boolean,
  source: never,
  self: never,
) =>
  (R as unknown as { jsxDEV: (...a: unknown[]) => unknown }).jsxDEV(
    type,
    translateProps(type, props),
    key,
    many,
    source,
    self,
  );
