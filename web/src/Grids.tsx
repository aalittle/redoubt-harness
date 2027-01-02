// Rows that a person puts in groups and in order, and edits in place. A change shows at once, and is
// sent after the one before it. What the rows are about, and every word of theirs, comes from the pack.

import {
  useCallback, useContext, useEffect, useLayoutEffect, useRef, useState,
  type KeyboardEvent, type PointerEvent, type ReactNode, type RefObject,
} from "react";
import type { Grid, GridCell, GridGroup, GridRow, Opens } from "./api";
import { useAsk } from "./AtOnce";
import { Empty, Message, type Note } from "./messages";
import { changed, has, nextOf, stays, stepped, type Change, type Place } from "./ordering";
import { Box, Button, Field, List, Tick } from "./parts";
import { Fields, filled, plural, useAction } from "./shared";
import { AsksAbout } from "./subject";

const PAUSE = 700; // ms after the last arrow key, so that five of them are one change
const NARROW = 860; // px. Under this, each row is a card
const FEW = { columns: 5, px: 680 }; // so many columns, and no order to change, fit in less. Ticks and a last button count too
const ALL = "Tick all rows that are shown";
const EDGE = 80; // px from the top or the bottom of the window, where a row that is dragged scrolls it

/** The columns beside the app's own: one for the order and the ticks, and one for the last button. */
const leads = (grid: Grid) => grid.places !== "" || grid.together !== null;
const trails = (grid: Grid) => grid.ends !== "";
const across = (grid: Grid) => grid.columns.length + Number(leads(grid)) + Number(trails(grid));
/** Whether it has little enough in a row to stay a table in less room. */
const small = (grid: Grid) => !grid.places && across(grid) <= FEW.columns;

/** What is wrong, in words for a person. */
const why = (error: unknown) => (error instanceof Error ? error.message : String(error));

/** The grids of one screen, each a tab, and the ways to add something, which the first has. */
export function Grids({ grids, owner, onGo }: { grids: Grid[]; owner: boolean; onGo?: (to: Opens, question: string) => void }) {
  const [tab, setTab] = useState(0);
  const [offers, setOffers] = useState<Record<string, InRows>>({}); // by the grid's label
  const [lost, setLost] = useState<Note>(null); // a refusal that came when its rows were gone
  const [adding, setAdding] = useState<string | null>(null); // the form that is open
  const known = useRef<Known | null>(null);
  const opener = useRef<HTMLDivElement>(null);
  const first = grids[0];
  const adds = [...(first?.adding ? [first.adding] : []), ...(first?.also ?? [])];
  const now = adds.find(({ form }) => form === adding);
  const grid = grids[tab] ?? grids[0];
  if (!grid) return null;
  const keep: Kept["setOffers"] = (to) => setOffers((now) => ({ ...now, [grid.label]: to(now[grid.label] ?? {}) }));
  /** The keyboard goes back to the button of the form that was open. */
  const back = (form: string) => window.setTimeout(() => opener.current?.querySelectorAll("button")[adds.findIndex((one) => one.form === form)]?.focus());
  return (
    <div className="grids">
      <div className="grid-top">
        {grids.length > 1 && (
          <div className="grid-tabs" role="group" aria-label="Lists">
            {grids.map(({ label, rows }, at) => (
              <Button key={label} className="grid-tab" aria-pressed={at === tab} onClick={() => (setTab(at), setLost(null))}>
                {label} {rows.filter(({ later }) => !later).length}
              </Button>
            ))}
          </div>
        )}
        {owner && adds.length > 0 && !now && (
          <div ref={opener} className="row">
            {adds.map(({ form, label }) => (
              <Button
                key={form}
                className={form === first?.adding?.form ? "main" : undefined}
                onClick={() => {
                  setTab(0);
                  setAdding(form);
                }}
              >
                {label}
              </Button>
            ))}
          </div>
        )}
      </div>
      {owner && now && (
        <Adder
          adding={now}
          onClose={() => {
            setAdding(null);
            back(now.form);
          }}
          onSend={(sent) => (known.current = sent ? { rows: new Set(first?.rows.map(({ id }) => id)), none: null } : null)}
          onAdded={() => {
            if (known.current) known.current.none = () => back(now.form);
            setAdding(null);
          }}
        />
      )}
      <Message note={lost} />
      <Rows key={grid.label} grid={grid} owner={owner} known={known} kept={{ offers: offers[grid.label] ?? {}, setOffers: keep, onLost: setLost }} onGo={onGo && ((to) => onGo(to, grid.questions[0] ?? ""))} />
    </div>
  );
}

function Adder({
  adding,
  onClose,
  onSend,
  onAdded,
  row,
  offer,
  onType,
  inLine = (work) => work(),
}: {
  adding: NonNullable<Grid["adding"]>;
  onClose: () => void;
  onSend: (sent: boolean, error?: unknown) => void; // false: it was refused
  onAdded: () => void;
  row?: string; // the one that it is about, if it stands in one
  offer?: Offer; // what was typed and said until now, which is kept outside of it
  onType?: (values: Record<string, string>) => void;
  inLine?: InLine; // with the row's other changes
}) {
  const ask = useAsk();
  const action = useAction();
  const { act } = action;
  const busy = action.busy || offer?.sending === true;
  const note = action.note ?? (offer?.wrong ? { text: offer.wrong, bad: true } : null);
  const [own, setOwn] = useState<Record<string, string>>({});
  const values = offer?.values ?? own;
  const form = useRef<HTMLFormElement>(null);
  const stands = row !== undefined; // in a row, which can be drawn anew while the keyboard is elsewhere
  useEffect(() => {
    if (!stands) form.current?.querySelector<HTMLElement>("input, .list button")?.focus();
  }, [stands]);
  return (
    <form
      ref={form}
      className="grid-add"
      data-spot={row && `${row} form`}
      aria-label={adding.label}
      onKeyDown={(event) => event.key === "Escape" && !busy && onClose()}
      onSubmit={(event) => {
        event.preventDefault();
        if (busy) return;
        onSend(true);
        void act(async () => {
          try {
            await inLine(() => ask(adding.form, { ...filled(adding.fields, values), ...(row !== undefined && { row }) }, true));
          } catch (error) {
            onSend(false, error);
            throw error;
          }
          onAdded();
        });
      }}
    >
      <div className="grid-fields">
        <Fields fields={adding.fields} values={values} onChange={onType ?? setOwn} />
      </div>
      <div className="row">
        <Button className="main" busy={busy}>
          {adding.does}
        </Button>
        <Button type="button" busy={busy} onClick={onClose}>
          Cancel
        </Button>
        {adding.note && <span className="quiet">{adding.note}</span>}
      </div>
      <Message note={note} />
    </form>
  );
}

/** The form that is open in a row. The rows keep it, because a row that goes to another group, or that
 * becomes a card, is drawn anew. */
type Offer = { form: string; values: Record<string, string>; sending: boolean; wrong: string };
type InRows = Record<string, Offer | undefined>; // by the row's id
/** What outlives the rows, which go when another tab is pressed. */
type Kept = { offers: InRows; setOffers: (to: (now: InRows) => InRows) => void; onLost: (note: Note) => void };

type Pending = { change: Change; saved: boolean };
type InLine = (work: () => Promise<unknown>) => Promise<unknown>;
type Save = (change: Change, form: string, values: Record<string, string>, stay?: boolean) => Promise<void>;

/** The rows as they will be once what was changed is saved. Each change is sent after the one before
 * it, because where a row goes depends on where the others are. One that is refused is taken away. */
function useSaving(rows: GridRow[]) {
  const ask = useAsk();
  const asks = useRef(ask);
  asks.current = ask;
  const [pending, setPending] = useState<Pending[]>([]);
  const line = useRef<Promise<unknown>>(Promise.resolve());
  useLayoutEffect(() => {
    setPending((all) => (all.some(({ saved }) => saved) ? all.filter(({ saved }) => !saved) : all)); // the rows have them now
  }, [rows]);
  const show = useCallback((change: Change) => {
    const one: Pending = { change, saved: false };
    setPending((all) => [...all, one]);
    return one;
  }, []);
  const drop = useCallback((one: Pending) => setPending((all) => all.filter((other) => other !== one)), []);
  const send = useCallback(
    (one: Pending, form: string, values: Record<string, string>, stay = true) => {
      const sent = line.current.then(async () => {
        try {
          await asks.current(form, values, stay);
          one.saved = true; // the rows are being read again now, and will have it
        } catch (error) {
          drop(one);
          throw error;
        }
      });
      line.current = sent.catch(() => undefined);
      return sent;
    },
    [drop],
  );
  const save: Save = useCallback((change, form, values, stay) => send(show(change), form, values, stay), [send, show]);
  const without = (one?: Pending) => changed(rows, pending.filter((other) => other !== one).map(({ change }) => change));
  /** Anything else that is saved, after what was sent before it, and before what is sent later. */
  const inLine: InLine = useCallback((work) => {
    const done = line.current.then(work);
    line.current = done.catch(() => undefined);
    return done;
  }, []);
  return { without, show, drop, send, save, inLine };
}

const notSaved = (name: string, reason: string): Note => ({ text: `${name}: that was not saved. ${reason}`, bad: true });
const NOTHING_ASKED: Offer = { form: "", values: {}, sending: false, wrong: "" };
type Offers = {
  now?: Offer;
  open: (form: string) => void;
  close: () => void;
  type: (values: Record<string, string>) => void;
  onSend: (sending: boolean, error?: unknown) => void;
  onSaved: () => void;
};

type Typed = { text: string | null; wrong: string; was: string | null }; // was: what stood there before
const AS_IT_WAS: Typed = { text: null, wrong: "", was: null };

/** What was typed and isn't saved, by row and field. It is kept here, because a row that goes to
 * another group or is closed is drawn anew. */
function useTyped() {
  const [all, setAll] = useState<Record<string, Typed>>({});
  const sent = useRef(new Map<string, string>());
  const put = (at: string, to: (now: Typed) => Typed) => setAll((now) => ({ ...now, [at]: to(now[at] ?? AS_IT_WAS) }));
  return { of: (at: string) => all[at] ?? AS_IT_WAS, put, sent: sent.current };
}

/** The rows there were before something was added, and what to do once it is saved if it is no row. */
type Known = { rows: Set<string>; none: (() => void) | null };

function Rows({ grid, owner, known, kept, onGo }: { grid: Grid; owner: boolean; known: RefObject<Known | null>; kept: Kept; onGo?: (to: Opens) => void }) {
  const { offers, setOffers, onLost } = kept;
  const { without, show, drop, send, save, inLine } = useSaving(grid.rows);
  const all = without();
  const typed = useTyped();
  const [find, setFind] = useState("");
  const [kind, setKind] = useState("");
  const [later, setLater] = useState(false);
  const [means, setMeans] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const [ticks, setTicks] = useState<Set<string>>(new Set());
  const [note, setNote] = useState<Note>(null);
  const [heard, setHeard] = useState("");
  const [narrow, setNarrow] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const want = useRef(""); // the spot that gets the keyboard once it is drawn

  const least = small(grid) ? FEW.px : NARROW;
  useLayoutEffect(() => {
    const element = box.current;
    if (!element) return;
    const measure = () => setNarrow(element.clientWidth < least);
    measure();
    const watch = new ResizeObserver(measure);
    watch.observe(element);
    return () => watch.disconnect();
  }, [least]);
  useLayoutEffect(() => {
    if (known.current) {
      const { rows, none } = known.current;
      const added = grid.rows.find(({ id }) => !rows.has(id));
      if (!added) {
        if (none) known.current = null;
        none?.();
        return;
      }
      known.current = null;
      setFind("");
      setKind("");
      if (added.later) setLater(true); // or it would seem to be lost
      want.current = `${added.id} title`;
    }
  }, [grid.rows, known]);
  useLayoutEffect(() => {
    if (!want.current) return;
    const spot = [...(box.current?.querySelectorAll<HTMLElement>("[data-spot]") ?? [])].find((one) => one.dataset.spot === want.current);
    if (!spot) return;
    want.current = "";
    spot.querySelector<HTMLElement>("button, input, textarea")?.focus();
  });

  const finding = find.trim() !== "" || kind !== "";
  const seen = (row: GridRow) => (later || !row.later) && (kind === "" || row.kind === kind) && has(row, find.trim());
  const shown = all.filter(seen);
  const left = all.filter((row) => row.later).length;

  // Moving with the arrow keys: the place shows at once, and is sent once they rest.
  const resting = useRef<{ one: Pending & { change: { group: string } }; timer: number } | null>(null);
  const failed = (error: unknown) => setNote({ text: why(error), bad: true });
  const place = (row: string, to: Place) => ({ row, group: to.group, before: to.before });
  const flush = () => {
    const now = resting.current;
    if (!now) return;
    resting.current = null;
    window.clearTimeout(now.timer);
    const change = now.one.change as { row: string } & Place;
    if (stays(without(now.one).filter(seen), change.row, change)) return drop(now.one); // it went, and came back
    void send(now.one, grid.places, { ...change }).catch(failed);
  };
  const flushing = useRef(flush);
  flushing.current = flush;
  useEffect(() => {
    return () => flushing.current();
  }, []);
  const move = (row: string, to: Place | null, spot: string, rests = false) => {
    if (!to || stays(shown, row, to)) return;
    setNote(null);
    want.current = spot;
    const next = changed(shown, [place(row, to)]).filter(({ group }) => group === to.group);
    const name = next.find(({ id }) => id === row)?.name;
    setHeard(`${name}: ${next.findIndex(({ id }) => id === row) + 1} of ${next.length}, ${to.group}`);
    if (rests && resting.current?.one.change.row === row) {
      const { one, timer } = resting.current;
      window.clearTimeout(timer);
      drop(one);
      resting.current = null;
    } else flush();
    const one = show(place(row, to)) as Pending & { change: { group: string } };
    if (rests) resting.current = { one, timer: window.setTimeout(() => flushing.current(), PAUSE) };
    else void send(one, grid.places, place(row, to)).catch(failed);
  };
  const edit = (row: string, field: string, value: string, was: string) => {
    flush();
    setNote(null);
    const spot = () => [...(box.current?.querySelectorAll<HTMLElement>("[data-spot]") ?? [])].find((one) => one.dataset.spot === `${row} ${field}`);
    const before = spot();
    const name = all.find(({ id }) => id === row)?.name;
    return save({ row, field, value }, grid.edits, { row, field, value, was }).catch((error: unknown) => {
      // The press that took the keyboard out of the field can also have moved or closed its row.
      if (spot() !== before) setNote({ text: `${name}: “${value}” was not saved. ${why(error)}`, bad: true });
      throw error;
    });
  };
  const soon: InLine = (work) => {
    flush();
    return inLine(work);
  };
  const leave = (row: string, form: string) => {
    flush();
    setNote(null);
    setOpen(null);
    void save({ row, gone: true }, form, { row }, false).catch(failed);
  };
  const drag = useDrag(shown, (row, to) => move(row, to, `${row} grip`));

  // A tick counts only while its row is shown, so that nobody changes a row that they don't see.
  const ticked = shown.filter(({ id }) => ticks.has(id));
  const tick = (ids: string[], on: boolean) =>
    setTicks((now) => new Set(on ? [...now, ...ids] : [...now].filter((id) => !ids.includes(id))));

  const whole = shown.length > 0 && ticked.length === shown.length;
  const tickAll = (on: boolean) => tick(shown.map(({ id }) => id), on);

  const offered = useRef(""); // the row whose form was just saved
  const seenNow = useRef(shown);
  seenNow.current = shown;
  useLayoutEffect(() => {
    const row = offered.current;
    offered.current = "";
    if (!row || document.activeElement !== document.body) return;
    // The rows that were read again have no place for the keyboard where it was.
    const title = [...(box.current?.querySelectorAll<HTMLElement>("[data-spot]") ?? [])].find((one) => one.dataset.spot === `${row} title`);
    const to = seenNow.current.some(({ id }) => id === row) ? title?.querySelector<HTMLElement>("button") : null;
    (to ?? document.querySelector<HTMLElement>(".saves"))?.focus({ preventScroll: true });
  }, [grid.rows]);
  const put = (row: string, to: Partial<Offer>) => setOffers((now) => ({ ...now, [row]: { ...(now[row] ?? NOTHING_ASKED), ...to } }));
  const formOf = (row: string) => [...(box.current?.querySelectorAll<HTMLElement>("form[data-spot]") ?? [])].find((one) => one.dataset.spot === `${row} form`);
  useLayoutEffect(() => {
    // The rows that were read again can leave out a form that was refused, and its reason with it.
    const gone = Object.entries(offers).filter(([id, offer]) => offer?.wrong && !grid.rows.find((row) => row.id === id)?.forms.includes(offer.form));
    const [first] = gone;
    if (!first) return;
    setNote(notSaved(grid.rows.find(({ id }) => id === first[0])?.name ?? "A row that is gone", first[1]?.wrong ?? ""));
    setOffers((now) => Object.fromEntries(Object.entries(now).filter(([id]) => !gone.some(([one]) => one === id))));
  }, [grid.rows, offers, setOffers]);
  const offerOf = (row: GridRow): Offers => ({
    now: offers[row.id],
    open: (form) => {
      want.current = `${row.id} form`;
      put(row.id, { ...NOTHING_ASKED, form });
    },
    close: () => {
      want.current = `${row.id} form ${offers[row.id]?.form}`;
      setOffers((now) => ({ ...now, [row.id]: undefined }));
    },
    type: (values) => put(row.id, { values }),
    onSend: (sending, error) => {
      put(row.id, { sending, wrong: error === undefined ? "" : why(error) });
      if (error !== undefined && !formOf(row.id)) (box.current ? setNote : onLost)(notSaved(row.name, why(error)));
    },
    onSaved: () => {
      if (formOf(row.id)?.contains(document.activeElement)) want.current = `${row.id} title`;
      offered.current = row.id;
      setOffers((now) => ({ ...now, [row.id]: undefined }));
    },
  });

  const groups = grid.groups.length > 0 ? grid.groups : [null];
  const parts = groups
    .map((group) => ({ group, rows: shown.filter((row) => group === null || row.group === group.label) }))
    .filter(({ group, rows }) => rows.length > 0 || (group !== null && !group.waits && !finding && all.length > 0));
  const about = (row: GridRow): About => ({
    row,
    grid,
    owner,
    onGo,
    inLine: soon,
    offers: offerOf(row),
    ticked: ticks.has(row.id),
    onTick: (on) => tick([row.id], on),
    open: open === row.id && opens(row, owner),
    onOpen: () => {
      want.current = `${row.id} title`;
      setOpen(open === row.id ? null : row.id);
    },
    typed,
    onEdit: (field, value, was) => edit(row.id, field, value, was),
    onEnd: () => leave(row.id, grid.ends),
    onRemove: () => leave(row.id, grid.removes),
    onGroup: (group) => {
      const waits = grid.groups.find(({ label }) => label === row.group)?.waits;
      const next = waits ? nextOf(shown, row.id) : null;
      move(row.id, { group, before: "" }, !waits ? `${row.id} group` : next ? `${next} group` : `${row.id} title`);
    },
    onStep: (by, spot) => move(row.id, stepped(shown, grid.groups, row.id, by), `${row.id} ${spot}`, true),
    isLast: shown.filter(({ group }) => group === row.group).at(-1)?.id === row.id,
    onTop: () => move(row.id, { group: row.group, before: shown.find(({ group }) => group === row.group)?.id ?? "" }, `${row.id} top`),
    isTop: shown.find(({ group }) => group === row.group)?.id === row.id,
    drag,
  });
  return (
    <div ref={box} className={narrow ? "grid-rows narrow" : "grid-rows"}>
      <Message note={note} />
      <p role="status" className="heard">{heard}</p>
      {(grid.find || grid.columns.some((column) => column.means)) && (
        <div className="grid-tools">
          {grid.find && all.length > 0 && (
            <Field name={grid.find}>
              <input value={find} autoComplete="off" onChange={(event) => setFind(event.target.value)} />
            </Field>
          )}
          {grid.kinds.length > 0 && all.length > 0 && (
            <Field name="Show">
              <List
                name="Show"
                value={kind}
                options={[{ value: "", label: grid.every_kind }, ...grid.kinds.map(([value, label]) => ({ value, label }))]}
                onChoose={setKind}
              />
            </Field>
          )}
          {grid.columns.some((column) => column.means) && (
            <Button className="link" aria-expanded={means} onClick={() => setMeans(!means)}>
              What the columns mean
            </Button>
          )}
        </div>
      )}
      {means && (
        <dl className="grid-means">
          {grid.columns.filter((column) => column.means).map((column) => (
            <div key={column.name}>
              <dt>{column.label}</dt>
              <dd>{column.means}</dd>
            </div>
          ))}
        </dl>
      )}
      {all.length === 0 && <Empty title={grid.none} />}
      {finding && shown.length === 0 && all.length > 0 && (
        <Empty title="Nothing here has that in it.">
          <Button
            onClick={() => {
              setFind("");
              setKind("");
              box.current?.querySelector("input")?.focus();
            }}
          >
            Show everything again
          </Button>
        </Empty>
      )}
      {narrow && owner && grid.together && shown.length > 0 && <Tick label={ALL} on={whole} onTick={tickAll} />}
      {parts.length > 0 &&
        (narrow ? (
          parts.map(({ group, rows }) => (
            <section key={group?.label ?? ""}>
              {group && <div className={group.waits ? "grid-group waits" : "grid-group"}><Group group={group} rows={rows} finding={finding} later={later} /></div>}
              <ul className="grid-cards">{rows.map((row) => <Card key={row.id} {...about(row)} />)}</ul>
            </section>
          ))
        ) : (
          <table className={!small(grid) ? undefined : across(grid) === FEW.columns ? "few" : "fewer"}>
            <Heads grid={grid} owner={owner} all={whole} onAll={tickAll} />
            {parts.map(({ group, rows }) => (
              <tbody key={group?.label ?? ""}>
                {group && (
                  <tr data-group={group.label} className={drag.over?.group === group.label && rows.length === 0 ? "over" : ""}>
                    <th colSpan={across(grid)} scope="rowgroup" className={group.waits ? "grid-group waits" : "grid-group"}>
                      <Group group={group} rows={rows} finding={finding} later={later} />
                    </th>
                  </tr>
                )}
                {rows.map((row, at) => (
                  <Line key={row.id} {...about(row)} last={at === rows.length - 1} />
                ))}
              </tbody>
            ))}
          </table>
        ))}
      {left > 0 && !finding && (
        <p className="grid-later">
          {left} {left === 1 ? grid.later[0] : grid.later[1]}{" "}
          <Button className="link" aria-expanded={later} onClick={() => setLater(!later)}>
            {later ? "Hide" : "Show"}
          </Button>
        </p>
      )}
      {owner && grid.together && ticked.length > 0 && (
        <Several
          together={grid.together}
          rows={ticked}
          inLine={soon}
          onDone={(ids) => tick(ids, false)}
          onUntick={() => {
            want.current = `${ticked[0]?.id} tick`; // the bar goes, with the button that had the keyboard
            setTicks(new Set());
          }}
        />
      )}
    </div>
  );
}

/** What can be done with the rows that are ticked. It stands at the bottom of the window, so that it
 * moves no row when the first one is ticked. */
function Several({
  together,
  rows,
  inLine,
  onDone,
  onUntick,
}: {
  together: NonNullable<Grid["together"]>;
  rows: GridRow[];
  inLine: InLine;
  onDone: (ids: string[]) => void; // the rows that were changed
  onUntick: () => void;
}) {
  const ask = useAsk();
  const { busy, note, act } = useAction();
  const [field, setField] = useState(together.fields[0]?.name ?? "");
  const [value, setValue] = useState("");
  const one = together.fields.find(({ name }) => name === field);
  if (!one) return null;
  const many = plural(rows.length, "row");
  const none = one.options.length > 0 ? value === "" && !one.options.includes("") : one.required && value.trim() === "";
  return (
    <form
      className="grid-several"
      aria-label={`Change ${many}`}
      onSubmit={(event) => {
        event.preventDefault();
        if (busy || none) return;
        const ids = rows.map(({ id }) => id);
        void act(async () => {
          await inLine(() => ask(together.form, { rows: ids.join("\n"), field, value }));
          onDone(ids);
        });
      }}
    >
      <p role="status">{many} ticked</p>
      {together.fields.length > 1 && (
        <Field name="Change">
          <List
            name="Change"
            value={field}
            options={together.fields.map(({ name, label }) => ({ value: name, label }))}
            onChoose={(name) => {
              setField(name);
              setValue("");
            }}
          />
        </Field>
      )}
      <Field name={together.fields.length > 1 ? "To" : one.label}>
        {one.options.length > 0 ? (
          <List
            name={together.fields.length > 1 ? `To: ${one.label}` : one.label}
            value={value}
            options={[...(one.options.includes("") ? [] : [{ value: "", label: "Choose one" }]), ...one.options.map((option) => ({ value: option, label: option || "None" }))]}
            onChoose={setValue}
          />
        ) : (
          <input value={value} placeholder={one.example || undefined} autoComplete="off" onChange={(event) => setValue(event.target.value)} />
        )}
      </Field>
      <div className="row">
        <Button busy={busy} off={none && ""}>
          Change {many}
        </Button>
        <Button type="button" busy={busy} onClick={onUntick}>
          Untick
        </Button>
      </div>
      <Message note={note} />
    </form>
  );
}

function Heads({ grid, owner, all, onAll }: { grid: Grid; owner: boolean; all: boolean; onAll: (on: boolean) => void }) {
  return (
    <thead>
      <tr>
        {leads(grid) && (
          <th scope="col" className="grid-grip">
            {owner && grid.together && <label className="grid-tick"><Box name={ALL} on={all} onTick={onAll} /></label>}
            {grid.places && <span className="heard">Order</span>}
          </th>
        )}
        {grid.columns.map((column, at) => (
          <th key={column.name} scope="col" className={at === 0 ? "" : column.name === "group" ? "grid-choose" : column.amount ? "grid-amount" : "grid-cell"}>
            {column.label}
            {column.about && <small>{column.about}</small>}
          </th>
        ))}
        {trails(grid) && <th scope="col" className="grid-end">{owner && <span className="heard">{grid.ends_label}</span>}</th>}
      </tr>
    </thead>
  );
}

/** The heading of a group: how many, what belongs in it, and what it comes to. A sum is of all its
 * rows, so it isn't there while only some of them are shown. */
function Group({ group, rows, finding, later }: { group: GridGroup; rows: GridRow[]; finding: boolean; later: boolean }) {
  const [one, many] = group.counted;
  const sum = later ? group.note_later : group.note;
  return (
    <div className="grid-heading">
      <h3>{many ? `${rows.length} ${rows.length === 1 ? one : many}` : `${group.label} ${rows.length}`}</h3>
      <span className="quiet">{group.about}</span>
      {!finding && sum && <span className="grid-sum">{sum}</span>}
    </div>
  );
}

type About = {
  row: GridRow;
  grid: Grid;
  owner: boolean;
  onGo?: (to: Opens) => void; // another screen about it
  inLine: InLine;
  offers: Offers;
  ticked: boolean;
  onTick: (on: boolean) => void;
  open: boolean;
  onOpen: () => void;
  typed: ReturnType<typeof useTyped>;
  onEdit: (field: string, value: string, was: string) => Promise<void>;
  onEnd: () => void;
  onRemove: () => void;
  onGroup: (group: string) => void;
  onStep: (by: 1 | -1, spot: string) => void;
  isLast: boolean;
  onTop: () => void;
  isTop: boolean;
  drag: Drag;
};

/** One row of the table, and under it what opening it shows. */
function Line({ last, ...about }: About & { last: boolean }) {
  const { row, grid, owner, open, drag } = about;
  const { over } = drag;
  const marks = [
    drag.held === row.id && "held",
    over && over.before === row.id && "over",
    over && last && over.before === "" && over.group === row.group && "under",
  ].filter(Boolean);
  return (
    <>
      <tr data-row={row.id} className={marks.join(" ")}>
        {leads(grid) && (
          <td className="grid-grip">
            <TickRow {...about} />
            {owner && grid.places && <Grip {...about} />}
          </td>
        )}
        {grid.columns.map((column, at) =>
          at === 0 ? (
            <th key={column.name} scope="row">
              <Name {...about} />
            </th>
          ) : (
            <td key={column.name} className={column.amount ? "grid-amount" : ""}>
              <Value {...about} name={column.name} label={`${column.label}, ${row.name}`} />
            </td>
          ),
        )}
        {trails(grid) && (
          <td className="grid-end">
            <End {...about} />
          </td>
        )}
      </tr>
      {open && (
        <tr data-row={row.id} data-panel>
          <td colSpan={across(grid)} className="grid-opened">
            <Opened {...about} />
          </td>
        </tr>
      )}
    </>
  );
}

/** The same on a narrow screen. */
function Card(about: About) {
  const { row, grid, owner, open } = about;
  const group = grid.columns.find(({ name }) => name === "group");
  return (
    <li>
      <div className="grid-head">
        <TickRow {...about} />
        <Name {...about} />
      </div>
      {row.line && <p className="quiet">{row.line}</p>}
      <div className="grid-press">
        {group && <Value {...about} name="group" label={`${group.label}, ${row.name}`} />}
        {grid.columns.slice(1).filter((column) => column !== group && (column.on_card || !opens(row, owner))).map((column) => (
          <Labeled key={column.name} label={column.label}>
            <Value {...about} name={column.name} label={`${column.label}, ${row.name}`} />
          </Labeled>
        ))}
        <End {...about} />
      </div>
      {open && (
        <div className="grid-opened">
          <Opened {...about} narrow />
        </div>
      )}
    </li>
  );
}

const Spot = ({ at, children }: { at: string; children: ReactNode }) => (
  <div data-spot={at} className="grid-spot">
    {children}
  </div>
);

const Labeled = ({ label, children }: { label: string; children: ReactNode }) => (
  <div className="grid-labeled">
    <span aria-hidden="true">{label}</span>
    {children}
  </div>
);

/** Whether opening it shows anything. */
const opens = (row: GridRow, owner: boolean) => row.more.length > 0 || row.ways.length > 0 || (owner && row.forms.length > 0);

function Name({ row, owner, open, onOpen }: About) {
  return (
    <Spot at={`${row.id} title`}>
      {opens(row, owner) ? (
        <Button className="grid-name" aria-expanded={open} onClick={onOpen}>
          {row.name}
        </Button>
      ) : (
        <span className="grid-name">{row.name}</span>
      )}
      {row.note && <small>{row.note}</small>}
    </Spot>
  );
}

function TickRow({ row, grid, owner, ticked, onTick }: About) {
  if (!owner || !grid.together) return null;
  return (
    <Spot at={`${row.id} tick`}>
      <label className="grid-tick">
        <Box name={`Tick ${row.name}`} on={ticked} onTick={onTick} />
      </label>
    </Spot>
  );
}

function End({ row, grid, owner, onEnd }: About) {
  if (!owner || !grid.ends) return null;
  return (
    <Button className="small" aria-label={`${grid.ends_label}: ${row.name}`} onClick={(event) => once(event) && onEnd()}>
      {grid.ends_label}
    </Button>
  );
}

function Grip({ row, drag, onStep }: About) {
  return (
    <Spot at={`${row.id} grip`}>
      <Button
        className="grip"
        aria-label={`Move ${row.name}`}
        title="Drag it, or press the up and down arrow keys"
        onPointerDown={(event) => drag.grab(row.id, event)}
        onKeyDown={(event) => {
          if (event.key !== "ArrowUp" && event.key !== "ArrowDown") return;
          event.preventDefault();
          onStep(event.key === "ArrowUp" ? -1 : 1, "grip");
        }}
      >
        <svg width="10" height="16" viewBox="0 0 10 16" fill="currentColor" aria-hidden="true">
          {[2, 8, 14].flatMap((y) => [2, 8].map((x) => <circle key={`${x} ${y}`} cx={x} cy={y} r="1.6" />))}
        </svg>
      </Button>
    </Spot>
  );
}

/** What stands in one column of a row. */
function Value({ name, label, ...about }: About & { name: string; label: string }) {
  const { row, grid, owner, onGroup, onEdit, typed } = about;
  if (name !== "group") {
    const cell = row.cells.find((one) => one.name === name);
    return cell ? <Cell row={row.id} cell={cell} label={label} owner={owner} typed={typed} onEdit={onEdit} /> : null;
  }
  if (!owner) return <span className="grid-fixed">{row.group}</span>;
  const waits = grid.groups.find((group) => group.label === row.group)?.waits;
  return (
    <Spot at={`${row.id} group`}>
      {waits ? (
        <div role="group" aria-label={label} className="grid-choices">
          {grid.groups.filter((group) => !group.waits).map((group) => (
            <Button key={group.label} className="small" onClick={(event) => once(event) && onGroup(group.label)}>
              {group.label}
            </Button>
          ))}
        </div>
      ) : (
        <List name={label} value={row.group} options={grid.groups.map((group) => ({ value: group.label, label: group.label }))} onChoose={onGroup} />
      )}
    </Spot>
  );
}

/** One value. What was typed stays until it is saved, also when it is refused, and Escape gives back
 * what was there. */
function Cell({
  row,
  cell,
  label,
  owner,
  typed,
  onEdit,
}: {
  row: string;
  cell: GridCell;
  label: string;
  owner: boolean;
  typed: ReturnType<typeof useTyped>;
  onEdit: (field: string, value: string, was: string) => Promise<void>;
}) {
  const at = `${row} ${cell.name}`;
  const { text, wrong, was } = typed.of(at);
  // The screen can be read again while someone types. They saw what stood there when they began.
  const type = (to: string) => typed.put(at, (now) => ({ ...now, text: to, was: now.was ?? cell.value }));
  const clear = () => typed.put(at, () => AS_IT_WAS);
  const id = `wrong-${row}-${cell.name}`;
  const under = cell.note && <small>{cell.note}</small>;
  if (!owner || !cell.edits) {
    return (
      <div className="grid-fixed">
        {cell.value || cell.example || "–"}
        {under}
      </div>
    );
  }
  const send = async (value: string) => {
    if (typed.sent.get(at) === value) return; // Enter sends it, and then leaving the field would again
    typed.sent.set(at, value);
    typed.put(at, (now) => ({ ...now, wrong: "" }));
    try {
      await onEdit(cell.name, value, was ?? cell.value);
      typed.put(at, (now) => (now.text === value ? AS_IT_WAS : { ...now, was: null })); // typed on: over what was just saved
    } catch (error) {
      typed.put(at, (now) => ({ ...now, wrong: why(error) }));
    } finally {
      typed.sent.delete(at);
    }
  };
  const leave = () => {
    if (text === null || text === typed.sent.get(at)) return; // it is on its way, and may be refused
    if (text.trim() !== cell.value) return void send(text);
    clear();
  };
  const typing = {
    value: text ?? cell.value,
    "aria-label": label,
    "aria-invalid": wrong !== "" || undefined,
    "aria-describedby": wrong ? id : undefined,
    placeholder: cell.example || undefined,
    autoComplete: "off",
    onBlur: leave,
    onKeyDown: (event: KeyboardEvent) => {
      if (event.key === "Enter") {
        event.preventDefault();
        leave();
      }
      if (event.key === "Escape" && text !== null) clear();
    },
  };
  return (
    <Spot at={`${row} ${cell.name}`}>
      {cell.options.length > 0 ? (
        <List
          name={label}
          value={cell.value}
          options={cell.options.map((value) => ({ value, label: value }))}
          onChoose={(value) => void send(value)}
        />
      ) : cell.long ? (
        <textarea {...typing} rows={4} onChange={(event) => type(event.target.value)} />
      ) : (
        <input {...typing} onChange={(event) => type(event.target.value)} />
      )}
      {under}
      <p id={id} role="alert" className="wrong">
        {wrong && `Not saved. ${wrong}`}
      </p>
    </Spot>
  );
}

/** All there is about a row. The first fields, up to the one with room for more than a line, stand
 * beside the others. */
function Opened({ narrow = false, ...about }: About & { narrow?: boolean }) {
  const { row, grid, owner, onGo, inLine, offers, onEdit, typed, onOpen, onStep, onTop, isTop, isLast, onRemove } = about;
  const fields = (cells: GridCell[]) =>
    cells.map((cell) => (
      <Labeled key={cell.name} label={cell.label}>
        <Cell row={row.id} cell={cell} label={cell.label} owner={owner} typed={typed} onEdit={onEdit} />
      </Labeled>
    ));
  const ask = useContext(AsksAbout);
  const asks = offers.now?.form;
  const form = grid.forms.find((one) => one.form === asks && row.forms.includes(one.form));
  const cut = row.more.findIndex(({ long }) => long) + 1;
  const heads = [...new Set(row.said.map(([head]) => head))];
  return (
    <div role="group" aria-label={row.name}>
      <div className="grid-all">
        {narrow && (
          <div className="grid-side">
            {fields(
              grid.columns.filter((column) => !column.on_card).flatMap(({ name, label }) =>
                row.cells.filter((cell) => cell.name === name).map((cell) => ({ ...cell, label })),
              ),
            )}
          </div>
        )}
        <div className="grid-side">{fields(row.more.slice(0, cut))}</div>
        <div className="grid-side">
          {fields(row.more.slice(cut))}
          {heads.map((head) => (
            <div key={head} className="grid-said">
              <strong>{head}</strong>
              <ul>{row.said.filter(([one]) => one === head).map(([, line], at) => <li key={at}>{line}</li>)}</ul>
            </div>
          ))}
          {owner && grid.places && (
            <div>
              <strong>Order in {grid.groups.find(({ label }) => label === row.group)?.waits ? "this group" : row.group}</strong>
              <div className="grid-order">
                <Spot at={`${row.id} top`}>
                  <Button className="small" off={isTop && ""} onClick={onTop}>Move to top</Button>
                </Spot>
                <Spot at={`${row.id} up`}>
                  <Button className="small" off={isTop && ""} onClick={() => onStep(-1, "up")}>Move up</Button>
                </Spot>
                <Spot at={`${row.id} down`}>
                  <Button className="small" off={isLast && ""} onClick={() => onStep(1, "down")}>Move down</Button>
                </Spot>
              </div>
            </div>
          )}
        </div>
      </div>
      {owner && form && (
        <Adder key={form.form} adding={form} row={row.id} offer={offers.now} inLine={inLine} onType={offers.type} onClose={offers.close} onSend={offers.onSend} onAdded={offers.onSaved} />
      )}
      <div className="row">
        <Button className="small" onClick={onOpen}>Close</Button>
        {owner && grid.forms.filter((one) => row.forms.includes(one.form)).map((one) => (
          <Spot key={one.form} at={`${row.id} form ${one.form}`}>
            <Button
              className="small"
              busy={offers.now?.sending}
              aria-label={`${one.label}: ${row.name}`}
              aria-expanded={asks === one.form}
              onClick={() => (asks === one.form ? offers.close() : offers.open(one.form))}
            >
              {one.label}
            </Button>
          </Spot>
        ))}
        {onGo && row.ways.map(([label, to]) => (
          <Button key={label} className="small" aria-label={`${label}: ${row.name}`} onClick={() => onGo(to)}>
            {label}
          </Button>
        ))}
        {ask && (
          <Button className="small" aria-label={`Ask about this: ${row.name}`} onClick={() => ask(row)}>
            Ask about this
          </Button>
        )}
        {owner && <span className="quiet">Each change is saved when you leave the field.</span>}
        {owner && grid.removes && row.removable && (
          <Button className="link grid-remove" aria-label={`${grid.removes_label}: ${row.name}`} onClick={(event) => once(event) && onRemove()}>
            {grid.removes_label}
          </Button>
        )}
      </div>
    </div>
  );
}

/** The row that was pressed leaves, and the next one slides under the pointer. So the second press of
 * a double click would be about a row that nobody chose. */
const once = (event: { detail: number }) => event.detail < 2;

type Drag = {
  held: string | null;
  over: Place | null; // where it would go
  grab: (row: string, event: PointerEvent<HTMLElement>) => void;
};

/** Dragging a row by its grip. Escape, or letting go outside the rows, leaves it where it was. */
function useDrag(shown: GridRow[], onDrop: (row: string, to: Place) => void): Drag {
  const [held, setHeld] = useState<string | null>(null);
  const [over, setOver] = useState<Place | null>(null);
  const now = useRef({ shown, onDrop });
  now.current = { shown, onDrop };
  const stop = useRef<() => void>(() => undefined);
  useEffect(() => {
    return () => stop.current();
  }, []);

  const under = (x: number, y: number): Place | null => {
    const element = document.elementFromPoint(x, y);
    const line = element?.closest<HTMLElement>("[data-row]");
    const rows = now.current.shown;
    if (line) {
      const row = rows.find(({ id }) => id === line.dataset.row);
      if (!row) return null;
      const { top, height } = line.getBoundingClientRect();
      if (line.dataset.panel === undefined && y < top + height / 2) return { group: row.group, before: row.id };
      const mates = rows.filter(({ group }) => group === row.group);
      return { group: row.group, before: mates[mates.indexOf(row) + 1]?.id ?? "" };
    }
    const group = element?.closest<HTMLElement>("[data-group]")?.dataset.group;
    if (group === undefined) return null;
    return { group, before: rows.find((row) => row.group === group)?.id ?? "" };
  };

  const grab = (row: string, event: PointerEvent<HTMLElement>) => {
    if (event.button !== 0) return;
    event.preventDefault(); // no text is selected on the way
    event.currentTarget.focus();
    stop.current();
    let at = { x: event.clientX, y: event.clientY };
    const from = at;
    let to: Place | null = null;
    let moving = false;
    let frame = 0;
    const look = () => {
      to = under(at.x, at.y);
      setOver((was) => (was?.group === to?.group && was?.before === to?.before ? was : to));
    };
    const scroll = () => {
      const by = at.y < EDGE ? at.y - EDGE : Math.max(0, at.y - (window.innerHeight - EDGE));
      if (moving && by !== 0) {
        window.scrollBy(0, by / 4);
        look();
      }
      frame = requestAnimationFrame(scroll);
    };
    const go = (next: globalThis.PointerEvent) => {
      at = { x: next.clientX, y: next.clientY };
      if (!moving && Math.hypot(at.x - from.x, at.y - from.y) < 4) return; // a press is no drag
      moving = true;
      setHeld(row);
      look();
    };
    const end = () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("pointermove", go);
      window.removeEventListener("pointerup", drop);
      window.removeEventListener("pointercancel", end);
      window.removeEventListener("keydown", key, true);
      stop.current = () => undefined;
      setHeld(null);
      setOver(null);
    };
    const drop = () => {
      const place = moving ? to : null;
      end();
      if (place && place.before !== row) now.current.onDrop(row, place);
    };
    const key = (pressed: globalThis.KeyboardEvent) => {
      if (pressed.key !== "Escape") return;
      pressed.stopPropagation();
      end();
    };
    stop.current = end;
    window.addEventListener("pointermove", go);
    window.addEventListener("pointerup", drop);
    window.addEventListener("pointercancel", end);
    window.addEventListener("keydown", key, true);
    frame = requestAnimationFrame(scroll);
  };
  return { held, over, grab };
}
