// The one function of react-dom that the page calls itself, so that its types need no package.
declare module "react-dom" {
  export function createPortal(children: import("react").ReactNode, into: Element): import("react").ReactPortal;
}
