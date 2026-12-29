const LONG = 280; // milliseconds

/** Fades these out and closes the room they took, all together. Done when they are closed, and the
 * caller then takes them away. At once for a person who asked for less motion. */
export async function collapse(elements: HTMLElement[]): Promise<void> {
  if (elements.length === 0 || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const none = "0px";
  for (const element of elements) {
    const { height, marginBottom, paddingTop, paddingBottom, borderTopWidth, borderBottomWidth } =
      window.getComputedStyle(element);
    element.animate(
      [
        { height, marginBottom, paddingTop, paddingBottom, borderTopWidth, borderBottomWidth, opacity: 1, overflow: "clip" },
        { opacity: 0, offset: 0.6 },
        { height: none, marginBottom: none, paddingTop: none, paddingBottom: none, borderTopWidth: none, borderBottomWidth: none, opacity: 0, overflow: "clip" },
      ],
      { duration: LONG, easing: "cubic-bezier(0.3, 0, 0.2, 1)", fill: "forwards" },
    );
  }
  // Not the animations' own end: that never comes in a tab nobody looks at.
  await new Promise((resolve) => window.setTimeout(resolve, LONG));
}
