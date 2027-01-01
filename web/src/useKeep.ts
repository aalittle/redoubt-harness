import { useCallback, useEffect, useRef } from "react";

// What stands on the page while an app changes: a picture of the last one, made of its own elements.
// It can't be pressed or read aloud, and it asks for nothing, so the last app is as gone as before.

const LONGEST = 1500; // after that the next page is shown as it is, with its own sign that it waits
// What the page has for itself, and changes with the next one. The picture stays as it was.
const LOOK = [
  ...["ground", "ink", "quiet", "line", "act", "on-act", "need", "need-bar", "count", "on-count"],
  ...["tick", "band", "field", "error", "on-error", "side", "side-ink", "side-quiet", "side-open", "name"],
  ...["beside", "under", "chat", "top"],
].map((name) => `--${name}`);

/** Whether the next page has its places and something to read, and waits for nothing. */
const ready = (desk: Element | null) => {
  if (!desk) return false;
  if (desk.querySelector(".trouble")) return true;
  const main = desk.querySelector<HTMLElement>("#main");
  if (!main || main.innerText.trim() === "") return false;
  if (main.querySelector(".loading:not(.going), .adding.here, .unsettled")) return false;
  return desk.querySelector(".side a, .side button, #main .row button") !== null;
};

/** `keep` is called before the last page goes, and is told whether a pointer asked for it. `app` is
 * the one whose page is drawn, or null between two. `onShown` is called when the next page shows. */
export function useKeep(app: string | null, onShown: () => void) {
  const stage = useRef<HTMLDivElement>(null);
  const fades = useRef(false);
  const shown = useRef(onShown);
  shown.current = onShown;
  const keep = useCallback((pointer: boolean) => {
    const [box, desk] = [stage.current, document.querySelector("body > .desk")];
    fades.current = pointer;
    if (!box || !desk || (box.firstChild && !box.classList.contains("fades"))) return; // the one before is still there
    const drawn = getComputedStyle(document.documentElement);
    for (const name of LOOK) box.style.setProperty(name, drawn.getPropertyValue(name));
    const copy = desk.cloneNode(true) as Element;
    box.replaceChildren(copy);
    box.className = window.scrollY > 0 ? "last moved" : "last";
    box.scrollTop = window.scrollY;
    const copies = copy.querySelectorAll("*");
    desk.querySelectorAll("*").forEach((one, at) => {
      const [to, top] = [copies[at], one.scrollTop];
      if (to && top > 0) to.scrollTop = top;
    });
  }, []);
  useEffect(() => {
    const box = stage.current;
    if (app === null || !box) return;
    const clear = (event?: AnimationEvent) => {
      if (event && event.target !== box) return; // something inside it
      box.replaceChildren();
      box.removeAttribute("style");
      box.className = "last";
    };
    const show = () => {
      watch.disconnect();
      window.clearTimeout(late);
      // What stood in for the figures was never seen, so it has nothing to fade from.
      const desk = box.firstChild && document.querySelector("body > .desk");
      desk?.setAttribute("data-kept", "");
      window.setTimeout(() => desk?.removeAttribute("data-kept"), LONGEST);
      // Nor does the page itself: it would start at nothing, just as the picture goes.
      for (const one of desk?.getAnimations({ subtree: true }) ?? []) {
        if (one.effect?.getComputedTiming().endTime !== Infinity) one.finish();
      }
      shown.current();
      if (fades.current && box.firstChild && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) box.classList.add("fades");
      else clear();
    };
    let gone = false;
    const look = () => !gone && ready(document.querySelector("body > .desk")) && show();
    const watch = new MutationObserver(look);
    const late = window.setTimeout(show, box.firstChild ? LONGEST : 0);
    watch.observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ["class"] });
    box.addEventListener("animationend", clear);
    queueMicrotask(look); // not now, while React is still drawing
    return () => {
      gone = true;
      watch.disconnect();
      window.clearTimeout(late);
      box.removeEventListener("animationend", clear);
    };
  }, [app]);
  return { stage, keep };
}
