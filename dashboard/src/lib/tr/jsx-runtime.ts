/** React's JSX runtime with the Turkish lookup in front (see translate.ts). */
import * as R from "react/jsx-runtime";
import { translateProps } from "./translate";

type Props = Record<string, unknown>;
export type { JSX } from "react";
export const Fragment = R.Fragment;
export const jsx = (type: never, props: Props, key?: string) =>
  R.jsx(type, translateProps(type, props), key);
export const jsxs = (type: never, props: Props, key?: string) =>
  R.jsxs(type, translateProps(type, props), key);
