import { useEffect, useRef, useState } from "react";
import { get, post, type Block, type Heard } from "./api";
import { Message } from "./messages";
import { Button, Field } from "./parts";
import { ModelProgress } from "./Progress";
import { Info, useAction } from "./shared";

const EVERY = 700; // milliseconds between looks at whether the model has read it

/** Words typed somewhere else that belong here. `at` tells two of the same apart. */
export type Given = { screen: string; text: string; at: number };

/** The box at the top of a screen, for words to look for or a change to make. The server says which it
 * is, and nothing is changed here: a change opens as a check. What could be both is asked about. */
export function Typed({
  address,
  block,
  given,
  owner,
  busy,
  checking,
  yielding,
  onTaken,
  onFound,
  onClear,
  onElsewhere,
}: {
  address: string;
  block: Extract<Block, { type: "typing" }>;
  given: Given | null;
  owner: boolean; // for anyone else the words are only ever looked for
  busy: boolean; // something found earlier is on its way
  checking: boolean; // what was found stands under this, with a button to save it
  yielding: boolean; // what is open on the page has the main button
  onTaken: () => void; // so that words given once are not read again
  onFound: (pick: string) => void;
  onClear: (pick: string) => void; // back to all there is
  onElsewhere: ((screen: string, text: string) => void) | null;
}) {
  const [text, setText] = useState(block.text);
  const [stop, setStop] = useState<{ heard: Heard; text: string } | null>(null);
  const [waits, setWaits] = useState<string | null>(null); // what the model is reading
  const reading = useAction();
  const box = useRef<HTMLInputElement>(null);
  const why = useRef<HTMLDivElement>(null);
  const take = (heard: Heard, typed: string) => {
    if (heard.error) throw new Error(heard.error);
    if (!owner && heard.search !== null) return onFound(heard.search);
    if (heard.declined || heard.pick === null) setStop({ heard, text: typed });
    else onFound(heard.pick);
  };
  const read = (typed: string) => {
    setText(typed);
    setStop(null);
    void reading.act(async () => take(await post<Heard>(`${address}/typed`, { text: typed }, false), typed));
  };
  // The question that is waited for now. Another one, a stop or leaving the page ends the wait.
  const waited = useRef(0);
  useEffect(() => {
    return () => {
      waited.current++;
    };
  }, []);
  /** Have the model on this computer read it. The server answers at once, so the page asks after it. */
  const askModel = (typed: string) => {
    const offered = stop;
    const mine = ++waited.current;
    const over = () => mine !== waited.current;
    setStop(null);
    setWaits(typed);
    void reading.act(async () => {
      try {
        const { id } = await post<{ id: string }>(`${address}/read`, { text: typed }, false);
        while (!over()) {
          const now = await get<{ working: boolean; reply: Heard | null; message: string }>(`/api/read/${id}`);
          if (over()) return;
          if (now.reply) return take(now.reply, typed);
          if (!now.working) throw new Error(now.message || "The model stopped before it was done.");
          await new Promise((done) => window.setTimeout(done, EVERY));
        }
      } catch (error) {
        if (!over()) setStop(offered); // so that it can be asked again
        throw error;
      } finally {
        if (!over()) setWaits(null);
      }
    });
  };
  const stopModel = () => {
    waited.current++; // what it reads after this is dropped, here and on the server
    setWaits(null);
    void post("/api/read/stop", {}, false).catch(() => undefined);
    box.current?.focus();
  };
  useEffect(() => {
    if (!given) return;
    onTaken();
    read(given.text);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [given]);
  useEffect(() => {
    if (!checking && block.text) setText(block.text); // Back, or another name than the one typed
  }, [block.text, checking]);
  useEffect(() => {
    if (stop) why.current?.focus(); // what it says has the ways to go on
  }, [stop]);
  const go = (to: string) => {
    setStop(null);
    onFound(to);
  };
  const locked = busy || reading.busy || waits !== null;
  const heard = stop?.heard;
  const pick = heard?.pick ?? null;
  const search = heard?.search ?? null;
  const elsewhere = heard?.elsewhere ?? null;
  const { clear } = block;
  const label = owner ? block.label : block.viewer;
  return (
    <section className="typing" aria-label={label}>
      <form
        role="search"
        className="row"
        onSubmit={(event) => {
          event.preventDefault();
          read(text);
        }}
      >
        <Field name={label}>
          <input
            ref={box}
            value={text}
            required
            maxLength={500}
            autoComplete="off"
            enterKeyHint="search"
            placeholder={owner ? block.placeholder : undefined}
            onChange={(event) => setText(event.target.value)}
          />
        </Field>
        <Button className={checking || yielding ? undefined : "main"} busy={locked}>
          {block.action}
        </Button>
        <Info about="typing" />
      </form>
      {clear && !stop && waits === null && (
        <div className="row">
          <Button
            className="small"
            busy={locked}
            onClick={() => {
              setText("");
              onClear(clear.pick);
              box.current?.focus();
            }}
          >
            {clear.label}
          </Button>
          {block.instead.map((one) => (
            <Button key={one.pick} className="small" busy={locked} onClick={() => onFound(one.pick)}>
              {one.label}
            </Button>
          ))}
        </div>
      )}
      <Message note={reading.note} />
      {waits !== null && (
        <ModelProgress
          step="Read what you typed"
          doing="Reading what you typed."
        >
          <Button onClick={stopModel}>Stop</Button>
        </ModelProgress>
      )}
      {stop && heard && (
        <div ref={why} className="card confirm" role="group" aria-label="Not understood yet" tabIndex={-1}>
          <h3>{heard.title || "That can’t be read"}</h3>
          <p>{heard.note}</p>
          <div className="row">
            {heard.instead.map((one) => (
              <Button key={one.text} className="small" busy={locked} onClick={() => read(one.text)}>
                {one.label}
              </Button>
            ))}
            {elsewhere && onElsewhere && (
              <Button className="small" onClick={() => onElsewhere(elsewhere.screen, stop.text)}>
                {elsewhere.label}
              </Button>
            )}
            {heard.model && (
              <Button className="small" busy={locked} onClick={() => askModel(stop.text)}>
                Let the model on this computer read it
              </Button>
            )}
            {pick !== null && (
              <Button className="small" busy={locked} onClick={() => go(pick)}>
                {heard.opens}
              </Button>
            )}
            {search !== null && (
              <Button className="small" busy={locked} onClick={() => go(search)}>
                Find these words
              </Button>
            )}
            <Button
              onClick={() => {
                setStop(null);
                box.current?.focus();
              }}
            >
              Change the words
            </Button>
          </div>
        </div>
      )}
    </section>
  );
}
