import { useEffect, useState } from "react";

// The one thing the page keeps in the browser is one of two words of its own, never data. The rest
// is refused by tests/test_web_source.py.
// Below this the chat has no room beside a page, and lies over it. The styles have the same number.
const NARROW = "(max-width: 1279px)";
const KEPT = "redoubt.chat";

const kept = () => {
  try {
    return window.localStorage.getItem(KEPT) !== "hidden";
  } catch {
    return true; // the browser keeps nothing for this page
  }
};

/** Whether the chat is open, and whether it lies over the page. Beside a page, what the person chose
 * is kept in the browser. Over it, it is closed until they open it, or it would hide the page. */
export function useBeside() {
  const [over, setOver] = useState<boolean | null>(null); // null: not looked yet
  const [beside, setBeside] = useState(true);
  const [sheet, setSheet] = useState(false);
  useEffect(() => {
    setBeside(kept());
    const narrow = window.matchMedia(NARROW);
    const look = () => {
      setOver(narrow.matches);
      setSheet(false);
    };
    look();
    narrow.addEventListener("change", look);
    return () => narrow.removeEventListener("change", look);
  }, []);
  const show = (open: boolean) => {
    if (over) return setSheet(open);
    setBeside(open);
    try {
      window.localStorage.setItem(KEPT, open ? "shown" : "hidden");
    } catch {
      // It is as they chose until the page is loaded again.
    }
  };
  return { open: over === null ? false : over ? sheet : beside, over: over === true, show };
}
