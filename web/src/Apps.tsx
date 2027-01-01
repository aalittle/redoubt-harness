import { useCallback, useEffect, useLayoutEffect, useRef, useState, type MouseEvent } from "react";
import { appOf, enter, getQuietly, quiet } from "./api";
import type { Bar } from "./bar";
import { BRAND, short } from "./brand";
import { Mark } from "./Mark";
import { Count, counted, useAllNeeds } from "./Needs";
import { Button, List } from "./parts";
import { CHAT } from "./places";
import { Search } from "./Search";
import { useKeep } from "./useKeep";
import { useMenu } from "./useMenu";

/** `chat`: it can be asked about there. `changes`: a change can be proposed there too. */
export type App = { name: string; called: string; theme: string; chat: boolean; changes: boolean };

const placeOf = (path: string) => (path === CHAT || `${path}/` === CHAT ? CHAT : (appOf(path) ?? ""));

/** Which app the page is in, and the way to another. The page is not loaded again for that, so what
 * is typed in the chat stays. `app` is "" for the first one, CHAT for the chat alone, and null until
 * the address was read and between two of them. `from` is the last app that was open. A picture of the
 * last page stands on `stage` until the next one can be seen, and `waits` is true until then. */
export function useApps() {
  const [apps, setApps] = useState<App[]>([]);
  const [app, setApp] = useState<string | null>(null);
  const [next, setNext] = useState<string | null>(null);
  const [first, setFirst] = useState("");
  const [seen, setSeen] = useState<string | null>(null); // the one whose page is seen
  const goal = useRef("");
  const { stage, keep } = useKeep(app, () => {
    wear(goal.current || first); // now, or the next page would have the last one's colors for a frame
    setSeen(goal.current);
  });
  const at = useRef<string | null>(null);
  const follow = useCallback((pointer = false) => {
    const now = placeOf(window.location.pathname);
    if (at.current !== null && at.current !== now) keep(pointer);
    at.current = now;
    setNext(now);
    setApp((was) => (was === now ? was : null));
  }, [keep]);
  // The last app's page is gone by now, and has sent what it still had to save. That goes to its own
  // app, and only then the page is the next one's.
  useEffect(() => {
    if (app !== null || next === null) return;
    let gone = false;
    void quiet().then(() => {
      if (gone) return;
      enter(next && next !== CHAT ? `/apps/${next}/` : "/");
      setApp(next);
    });
    return () => {
      gone = true;
    };
  }, [app, next]);
  useEffect(() => {
    follow();
    const back = () => follow();
    window.addEventListener("popstate", back);
    // With no answer the bar has the brand alone, and the page says what is wrong with the server.
    const gone = new AbortController();
    getQuietly("/api/apps", gone.signal)
      .then((reply) => {
        const { apps: all } = reply as { apps: App[] };
        setApps(all);
        setFirst(all[0]?.name ?? ""); // what "/" opens, also when the page was loaded at another
      })
      .catch(() => undefined);
    return () => {
      gone.abort();
      window.removeEventListener("popstate", back);
    };
  }, [follow]);
  const here = next || first;
  const last = useRef("");
  if (here !== CHAT) last.current = here;
  const from = last.current || first;
  goal.current = next ?? "";
  const shown = (seen ?? next) || first;
  const wear = (name: string) => {
    const theme = name === CHAT ? "harbor" : apps.find((one) => one.name === name)?.theme;
    if (theme) document.documentElement.dataset.theme = theme;
  };
  useLayoutEffect(() => wear(shown), [apps, shown]);
  /** `place` is one in that app, as `address` in places.ts writes it. `pointer`: a mouse or
   * a finger asked for it. A keyboard gets no fade. */
  const open = useCallback((name: string, place = "", pointer = false) => {
    const was = placeOf(window.location.pathname);
    const same = (was || first) === name; // "/" is the first one's too
    if (same && place === "" && window.location.hash === "") return window.scrollTo(0, 0);
    // The browser's own, as in places.ts: Next.js would look for a page of its own there.
    History.prototype.pushState.call(window.history, null, "", same ? `${window.location.pathname}${place}` : name === CHAT ? CHAT : `/apps/${name}/${place}`);
    // The app stays as it is, so its page has to be told that it is at its start again.
    if (same) window.dispatchEvent(new HashChangeEvent("hashchange"));
    follow(pointer);
    window.scrollTo(0, 0);
  }, [first, follow]);
  return { apps, app, here, from, open, stage, waits: shown !== here };
}

/** Along the top: the brand with the name of what is open, the way to the chat and each app with how
 * many things wait there, the button for the chat beside the page, and who uses it. On a narrow screen
 * the brand is a button, the names are a list under it, and the last two stand in the page's own header. */
export function Apps({
  apps,
  here,
  between,
  under,
  bar,
  onOpen,
}: {
  apps: App[];
  here: string;
  between: boolean; // the last app is left, and the next one is not there yet
  under: boolean; // the chat lies over it
  bar: Bar; // what the open page says
  onOpen: (name: string, place: string, pointer: boolean) => void;
}) {
  const { open, setOpen, box, onKeyDown } = useMenu<HTMLElement>();
  const all = [
    ...(apps.some(({ chat }) => chat) ? [{ id: CHAT, to: CHAT, name: "Chat" }] : []),
    ...apps.map(({ name, called }) => ({ id: name, to: `/apps/${name}/`, name: short(called) })),
  ];
  // With more names than there is room for, the open one is always in sight.
  useEffect(() => {
    box.current?.querySelector("#apps [aria-current]")?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [apps, here, box]);
  const now = all.find(({ id }) => id === here);
  const { session, chat } = bar;
  const member = session?.member ?? null;
  const changing = bar.of !== here; // it is the last page's, and nobody is there to do what is pressed
  // The number is for who can settle it.
  const needs = useAllNeeds(apps.map(({ name }) => name), here, member?.role === "owner" ? member.id : null, changing ? null : bar.waits, bar.again);
  const elsewhere = all.filter(({ id }) => id !== here && counted(needs[id] ?? null));
  const press = (event: MouseEvent, id: string) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return; // a new tab or window
    event.preventDefault();
    setOpen(false);
    if (id !== CHAT || here !== CHAT) onOpen(id, "", event.detail > 0); // the chat's own address says which one is open
  };
  const search = useRef<() => void>(() => undefined);
  const brand = (
    <>
      <span className={elsewhere.length > 0 ? "brand-sign waits" : "brand-sign"}>
        <Mark />
      </span>
      <span className="brand-name">
        <span>{BRAND}</span> {now && <b>{now.name}</b>}
      </span>
    </>
  );
  return (
    <nav className={open ? "apps open" : "apps"} aria-label="Chat and apps" inert={under} ref={box} onKeyDown={onKeyDown}>
      <a className="brand" href={now?.to ?? "/"} onClick={(event) => now && press(event, now.id)}>
        {brand}
      </a>
      {(all.length > 1 || member) && (
        <>
          <Button className="brand" aria-expanded={open} aria-controls="apps" onClick={() => setOpen(!open)}>
            {brand}
            {elsewhere.length > 0 && <span className="heard">. Something waits in {elsewhere.map(({ name }) => name).join(" and ")}</span>}
          </Button>
          <ul id="apps" className={all.length > 1 ? undefined : "one"}>
            {all.map(({ id, to, name }) => (
              <li key={id}>
                <a href={to} aria-current={id === here ? (id === CHAT ? "page" : "true") : undefined} onClick={(event) => press(event, id)}>
                  <span data-t={name}>{name}</span>
                  <Count waits={needs[id]} />
                </a>
              </li>
            ))}
            {member && (
              <li className="to-find">
                <Button
                  onClick={() => {
                    setOpen(false);
                    box.current?.querySelector<HTMLElement>("button.brand")?.focus(); // where closing it goes back to
                    search.current();
                  }}
                >
                  Search
                </Button>
              </li>
            )}
          </ul>
        </>
      )}
      <Search apps={apps} here={here} between={between} bar={bar} changing={changing} way={search} onOpen={onOpen} />
      {session && member && (
        <div className="bar-end">
          {(chat || here === CHAT) && (
            <Button
              className={chat ? "bar-chat" : "bar-chat none"} // its room stays, so that the rest keeps its place
              aria-label="Chat panel"
              aria-expanded={chat?.open ?? false}
              aria-controls="chat"
              busy={changing}
              onClick={() => chat?.show(!chat.open)}
            >
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path d="M3 5h18v14H3zM15 5v14" />
              </svg>
              <span className="word">Chat panel</span>
            </Button>
          )}
          <List
            name="Who uses this page. It is not a login"
            value={member.id}
            busy={bar.busy || changing}
            options={session.members.map((one) => ({ value: one.id, label: `${one.name}, ${one.role}` }))}
            onChoose={bar.become}
          />
        </div>
      )}
    </nav>
  );
}
