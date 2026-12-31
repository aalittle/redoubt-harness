import { useEffect, useRef, useState, type ReactNode } from "react";
import { Button } from "./parts";
import type { Spot, View } from "./views";

/** The way to every place: down the side, and on a narrow screen five along the bottom, with the
 * rest behind Menu at the top. They are links, so Back, a bookmark and a new tab work. */
export function Nav({
  spots,
  here,
  waiting,
  to,
  chat,
  children,
}: {
  spots: Spot[];
  here: string; // the id of the open one, or "" for none of them
  waiting: number | null; // changes that wait for a person. null: can't tell
  to: (view: View) => string; // its address
  chat: ReactNode; // the way to open it, where it is closed
  children: ReactNode; // who uses the page
}) {
  const [open, setOpen] = useState(false); // the menu of a narrow screen
  const menu = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const outside = (event: Event) => {
      if (!menu.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("focusin", outside);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("focusin", outside);
    };
  }, [open]);

  const link = ({ id, title, views }: Spot) => (
    <li key={id}>
      <a href={to(views[0] as View)} aria-current={id === here ? "page" : undefined} onClick={() => setOpen(false)}>
        <span>{title}</span>
        {id === "todo" && waiting !== null && waiting > 0 && (
          <span className="count">
            {waiting}
            <span className="heard"> waiting</span>
          </span>
        )}
      </a>
    </li>
  );
  const others = spots.filter(({ five }) => !five);
  return (
    <>
      <nav className="five" aria-label="Places">
        <ul>{spots.filter(({ five }) => five).map(link)}</ul>
      </nav>
      <div
        ref={menu}
        className={open ? "rest open" : "rest"}
        onKeyDown={(event) => {
          if (event.key !== "Escape" || !open) return;
          setOpen(false);
          menu.current?.querySelector<HTMLElement>(".menu")?.focus();
        }}
      >
        <nav aria-label="More places">
          <ul>{others.filter(({ id }) => id === "ask").map(link)}</ul>
          {chat}
          <Button className="menu link" aria-expanded={open} aria-controls="menu" onClick={() => setOpen(!open)}>
            Menu
          </Button>
          <div id="menu">
            <ul>{others.filter(({ id }) => id !== "ask").map(link)}</ul>
            {children}
          </div>
        </nav>
      </div>
    </>
  );
}

/** What can be opened in one place, above all of it. A place with one thing in it has none. */
export function Tabs({ spot, open, to }: { spot: Spot; open: View; to: (view: View) => string }) {
  const tabs = spot.views.filter(({ within }) => within === null);
  if (tabs.length < 2) return null;
  const same = (one: View) => one.name === (open.within ?? open.name) && one.parts.join() === open.parts.join();
  return (
    <nav className="tabs" aria-label={spot.title}>
      <ul>
        {tabs.map((one) => (
          <li key={one.title}>
            <a href={to(one)} aria-current={same(one) ? "page" : undefined}>
              {one.title}
            </a>
          </li>
        ))}
      </ul>
    </nav>
  );
}
