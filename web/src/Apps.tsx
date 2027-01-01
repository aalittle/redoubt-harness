import { useCallback, useEffect, useRef, useState, type MouseEvent } from "react";
import { appOf, enter, getQuietly, quiet } from "./api";
import { CHAT } from "./places";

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
    // With no answer there is no bar, and the page says what is wrong with the server.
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
    // The browser's own, as in places.ts: Next.js would look for a page of its own there.
    History.prototype.pushState.call(window.history, null, "", name === CHAT ? CHAT : `/apps/${name}/${place}`);
    follow();
    window.scrollTo(0, 0);
  }, [follow]);
  return { apps, app, here, from, open };
}

/** Whether there is more than one place to choose from along the top. */
export const hasBar = (apps: App[]) => apps.length > 1 || apps.some(({ chat }) => chat);

/** The chat and the installed apps, along the top. */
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
  if (!hasBar(apps)) return null;
  const press = (event: MouseEvent, name: string) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return; // a new tab or window
    event.preventDefault();
    if (name !== here) onOpen(name);
  };
  return (
    <nav className="apps" aria-label="Chat and apps" inert={under}>
      <ul>
        {apps.some(({ chat }) => chat) && (
          <li>
            <a href={CHAT} aria-current={here === CHAT ? "page" : undefined} onClick={(event) => press(event, CHAT)}>
              Chat
            </a>
          </li>
        )}
        {apps.map(({ name, called }) => (
          <li key={name}>
            <a href={`/apps/${name}/`} aria-current={name === here ? "true" : undefined} onClick={(event) => press(event, name)}>
              {called}
            </a>
          </li>
        ))}
      </ul>
    </nav>
  );
}
