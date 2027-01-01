import { useCallback, useEffect, useState, type MouseEvent } from "react";
import { appOf, enter, getQuietly, quiet } from "./api";

type App = { name: string; called: string; theme: string };

/** Which app the page is in, and the way to another. The page is not loaded again for that, so what
 * is typed in the chat stays. `app` is "" for the first one, and null until the address was read and
 * between two apps. */
export function useApps() {
  const [apps, setApps] = useState<App[]>([]);
  const [app, setApp] = useState<string | null>(null);
  const [next, setNext] = useState<string | null>(null);
  const [first, setFirst] = useState("");
  const follow = useCallback(() => {
    const now = appOf(window.location.pathname) ?? "";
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
      enter(next ? `/apps/${next}/` : "/");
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
  const theme = apps.find(({ name }) => name === here)?.theme;
  useEffect(() => {
    if (theme) document.documentElement.dataset.theme = theme;
  }, [theme]);
  /** `place` is one in that app, as `address` in places.ts writes it. */
  const open = useCallback((name: string, place = "") => {
    // The browser's own, as in places.ts: Next.js would look for a page of its own there.
    History.prototype.pushState.call(window.history, null, "", `/apps/${name}/${place}`);
    follow();
    window.scrollTo(0, 0);
  }, [follow]);
  return { apps, app, here, open };
}

/** The installed apps, along the top. With one there is nothing to choose, so there is no bar. */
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
  if (apps.length < 2) return null;
  const press = (event: MouseEvent, name: string) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return; // a new tab or window
    event.preventDefault();
    if (name !== here) onOpen(name);
  };
  return (
    <nav className="apps" aria-label="Apps" inert={under}>
      <ul>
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
