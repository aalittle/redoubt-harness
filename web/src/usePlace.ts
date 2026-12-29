import { useEffect, useState } from "react";
import { found, remark, sent, step, type Place } from "./places";

/** The place, or null for the start. `go` makes a step that Back can take back. `turns` counts the
 * times that a link, Back or the person changed the address. What it says then holds, also for a
 * view that is open and was set to something else since. */
export function usePlace(): [Place | null, (place: Place) => void, number, (place: Place) => void] {
  const [place, setPlace] = useState<Place | null>(null);
  const [turns, setTurns] = useState(0);
  useEffect(() => {
    const look = () => {
      const turned = sent(); // first, because `found` can change the address
      const now = found();
      // The start of the page has no "#" at all. Any other "#" leaves the place as it is.
      if (now !== null || window.location.hash === "") setPlace(now);
      if (turned) setTurns((n) => n + 1);
    };
    look();
    window.addEventListener("hashchange", look);
    return () => window.removeEventListener("hashchange", look);
  }, []);
  const go = (next: Place) => {
    setPlace(next); // now, and not only when the browser says so
    step(next);
  };
  /** The same place, said otherwise. Back doesn't lead to how it was. */
  const stay = (next: Place) => {
    setPlace(next);
    remark(next);
  };
  return [place, go, turns, stay];
}
