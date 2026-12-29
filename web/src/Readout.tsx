import { useState, type ReactNode } from "react";
import { inside, moved, nearest } from "./pointed";

/** Lies over a chart and shows the point that a mouse, a finger or the arrow keys are on. Nothing is
 * only here: each chart has the same numbers in its table. */
export function Readout({
  count,
  cells = false,
  slider,
  left,
  tops,
  children,
}: {
  count: number;
  cells?: boolean; // each point has a column, and is not a place on a line
  /** What it is called, and each point in words. Without it no key reaches this, so the chart needs
   * another way to do the same. */
  slider?: { label: string; said: (at: number) => string };
  left: (at: number) => number; // from 0 to 100, as are the tops
  tops: (at: number) => number[]; // one for each line that has something at this point
  children: (at: number) => ReactNode;
}) {
  const [on, setOn] = useState<number | null>(null);
  if (count === 0) return null;
  const last = count - 1;
  const at = on === null ? null : Math.min(on, last); // new figures can have fewer points
  const stands = at ?? last;
  const follow = (event: React.PointerEvent<HTMLElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    setOn((cells ? inside : nearest)((event.clientX - box.left) / box.width, count));
  };
  return (
    <>
      <div
        className="reach"
        {...(slider
          ? {
              role: "slider",
              tabIndex: 0,
              "aria-label": slider.label,
              "aria-valuemin": 0,
              "aria-valuemax": last,
              "aria-valuenow": stands,
              "aria-valuetext": slider.said(stands),
            }
          : { tabIndex: -1, "aria-hidden": true })}
        onPointerMove={follow}
        onPointerDown={(event) => {
          follow(event);
          // A finger leaves as soon as it is lifted. With the focus here, what it found stays.
          event.currentTarget.focus({ preventScroll: true });
        }}
        onPointerLeave={(event) => {
          if (document.activeElement !== event.currentTarget) setOn(null);
        }}
        onFocus={() => setOn((was) => was ?? last)}
        onBlur={() => setOn(null)}
        onKeyDown={(event) => {
          if (event.key === "Escape") return setOn(null);
          if (!slider || event.ctrlKey || event.metaKey || event.altKey) return;
          const to = moved(event.key, stands, count);
          if (to === null) return;
          event.preventDefault(); // or the page scrolls too
          setOn(to);
        }}
      />
      {at !== null && (
        <div className="found-at" aria-hidden="true">
          <span className="hair" style={{ left: `${left(at)}%` }} />
          {tops(at).map((top, index) => (
            <span key={index} className="dot" style={{ left: `${left(at)}%`, top: `${top}%` }} />
          ))}
          {/* Moved back by as much of its own width, so that it stays within the chart. */}
          <div className="tip" style={{ left: `${left(at)}%`, transform: `translateX(-${left(at)}%)` }}>
            {children(at)}
          </div>
        </div>
      )}
    </>
  );
}
