import { useEffect, useRef, useState, type ReactNode } from "react";
import { getQuietly } from "./api";
import { plural } from "./shared";
import { ROUNDS, timeLeft, type Mark } from "./timeleft";

const EVERY = 1000; // milliseconds between looks at whether the model has loaded

/** Whether the model is in memory. Null until the server has said. */
function useLoaded(asked: number): boolean | null {
  const [loaded, setLoaded] = useState<boolean | null>(null);
  useEffect(() => {
    if (loaded) return;
    const gone = new AbortController();
    const look = () =>
      void getQuietly("/api/model", gone.signal)
        .then((reply) => setLoaded((reply as { loaded: boolean }).loaded))
        .catch(() => undefined); // the work itself says what is wrong
    look();
    const timer = window.setInterval(look, EVERY);
    return () => {
      gone.abort();
      window.clearInterval(timer);
    };
  }, [loaded, asked]);
  return loaded;
}

/** How long this has been on the page, in whole seconds. */
function Seconds() {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const start = performance.now();
    const timer = window.setInterval(() => setSeconds(Math.floor((performance.now() - start) / 1000)), 1000);
    return () => window.clearInterval(timer);
  }, []);
  return <>{seconds} s</>;
}

/** The model at work on this computer: first it loads, then it does what was asked. Shown by
 * whatever waits for it, for as long as it waits.
 *
 * With `of`, the bar fills as parts are done. Without it, nobody knows how far it is, so the bar
 * only moves. `children` go below it, such as a button to stop. */
export function ModelProgress({
  step,
  doing,
  at = 0,
  asked = 0,
  of = 0,
  thing = "",
  stopping = null,
  children,
}: {
  step: string; // the name of the second step
  doing: string; // said while nothing has been counted yet
  at?: number; // which of its own steps it is at, where it has any
  asked?: number;
  of?: number;
  thing?: string; // what is counted, as one of them
  stopping?: string | null; // said in place of the rest, once the person pressed stop
  children?: ReactNode;
}) {
  const loaded = useLoaded(asked);
  const loading = loaded === null ? asked === 0 : !loaded;
  const counted = !loading && asked > 0 && of > 0;

  const marks = useRef<Mark[]>([]);
  const [left, setLeft] = useState("");
  const [round, setRound] = useState(0);
  useEffect(() => {
    if (asked === 0) return;
    const last = marks.current.at(-1);
    if (last?.asked === asked) return;
    setRound(asked - (last?.asked ?? 0));
    marks.current = [...marks.current, { asked, at: performance.now() }].slice(-ROUNDS);
    setLeft(timeLeft(marks.current, of));
  }, [asked, of]);

  const share = (n: number) => `${(100 * Math.min(n, of)) / of}%`;
  const all = plural(of, thing);
  const says =
    stopping ??
    (loading
      ? "Loading the model. Only the first time is slow."
      : counted
        ? `The model has read ${asked} of ${all}.`
        : doing);

  return (
    <div className="progress">
      <ol>
        <li className={loading ? "now" : "done"} aria-current={loading ? "step" : undefined}>
          Load the model <span className="quiet">{loading ? "Now" : "Done"}</span>
        </li>
        <li className={loading ? "" : "now"} aria-current={loading ? undefined : "step"}>
          {step} {!loading && <span className="quiet">{at > 0 ? `Now, step ${at}` : "Now"}</span>}
        </li>
      </ol>
      <div
        className={counted ? "track" : "track unknown"}
        role="progressbar"
        aria-label={loading ? "Loading the model" : step}
        aria-valuemin={0}
        aria-valuemax={counted ? of : undefined}
        aria-valuenow={counted ? asked : undefined}
        aria-valuetext={counted ? `${asked} of ${all}` : undefined}
      >
        {/* The part that is being read now is behind the part that is done, and sticks out. */}
        <span className="next" style={counted ? { width: share(asked + round) } : undefined} />
        {counted && <span style={{ width: share(asked) }} />}
      </div>
      <div className="says">
        <p role="status">{says}</p>
        {/* Not read out: it changes every second. */}
        <p className="quiet" aria-hidden={loading || undefined}>
          {stopping !== null ? "" : loading ? <Seconds /> : counted ? left : ""}
        </p>
      </div>
      {children}
    </div>
  );
}
