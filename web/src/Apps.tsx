import { useCallback, useEffect, useRef, useState, type MouseEvent } from "react";
import { appOf, enter, getQuietly, quiet } from "./api";
import { BRAND, short } from "./brand";
import { Mark } from "./Mark";
import { Button } from "./parts";
import { CHAT } from "./places";
import { useMenu } from "./useMenu";

/** `chat`: it can be asked about there. `changes`: a change can be proposed there too. */
export type App = { name: string; called: string; theme: string; chat: boolean; changes: boolean };

const placeOf = (path: string) => (path === CHAT || `${path}/` === CHAT ? CHAT : (appOf(path) ?? ""));

/** Which app the page is in, and the way to another. The page is not loaded again for that, so what
 * is typed in the chat stays. `app` is "" for the first one, CHAT for the chat alone, and null until
 * the address was read and between two of them. `from` is the last app that was open. */
export function useApps() {
  const [apps, setApps] = useState<App[]>([]);
  const [app, setApp] = useState<string | null>(null);
  const [next, setNext] = useState<string | null>(null);
  const [first, setFirst] = useState("");
  const follow = useCallback(() => {
    const now = placeOf(window.location.pathname);
    setNext(now);
    setApp((was) => (was === now ? was : null));
  }, []);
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
    window.addEventListener("popstate", follow);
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
      window.removeEventListener("popstate", follow);
    };
  }, [follow]);
  const here = next || first;
  const last = useRef("");
  if (here !== CHAT) last.current = here;
  const from = last.current || first;
  const theme = here === CHAT ? "harbor" : apps.find(({ name }) => name === here)?.theme;
  useEffect(() => {
    if (theme) document.documentElement.dataset.theme = theme;
  }, [theme]);
  /** `place` is one in that app, as `address` in places.ts writes it. */
  const open = useCallback((name: string, place = "") => {
    const was = placeOf(window.location.pathname);
    const same = (was || first) === name; // "/" is the first one's too
    if (same && place === "" && window.location.hash === "") return window.scrollTo(0, 0);
    // The browser's own, as in places.ts: Next.js would look for a page of its own there.
    History.prototype.pushState.call(window.history, null, "", same ? `${window.location.pathname}${place}` : name === CHAT ? CHAT : `/apps/${name}/${place}`);
    // The app stays as it is, so its page has to be told that it is at its start again.
    if (same) window.dispatchEvent(new HashChangeEvent("hashchange"));
    follow();
    window.scrollTo(0, 0);
  }, [first, follow]);
  return { apps, app, here, from, open };
}

/** Along the top: the brand with the name of what is open, and the way to the chat and each app. On a
 * narrow screen the brand is a button, and the names are a list under it. */
export function Apps({
  apps,
  here,
  under,
  onOpen,
}: {
  apps: App[];
  here: string;
  under: boolean; // the chat lies over it
  onOpen: (name: string) => void;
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
  const press = (event: MouseEvent, id: string) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return; // a new tab or window
    event.preventDefault();
    setOpen(false);
    if (id !== CHAT || here !== CHAT) onOpen(id); // the chat's own address says which one is open
  };
  const brand = (
    <>
      <Mark />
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
      {all.length > 1 && (
        <>
          <Button className="brand" aria-expanded={open} aria-controls="apps" onClick={() => setOpen(!open)}>
            {brand}
          </Button>
          <ul id="apps">
            {all.map(({ id, to, name }) => (
              <li key={id}>
                <a href={to} aria-current={id === here ? (id === CHAT ? "page" : "true") : undefined} onClick={(event) => press(event, id)}>
                  <span data-t={name}>{name}</span>
                </a>
              </li>
            ))}
          </ul>
        </>
      )}
    </nav>
  );
}
