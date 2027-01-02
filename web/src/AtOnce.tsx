// One way for every button that asks for a change and has nothing to fill in. What has a way back is
// saved on the press, with Undo. The rest waits in Review. The pack says which is which.

import { createContext, useContext, useEffect, useRef, type ReactNode } from "react";
import { post, type Asked, type Outcome } from "./api";
import { Said, useSaid } from "./messages";
import { useAction } from "./shared";

/** What a button sends. The answer is what to say beside it, if it now waits. A refusal throws.
 * `stay`: whoever asks moves the keyboard. */
export type Ask = (form: string, values: Record<string, string>, stay?: boolean) => Promise<string | void>;
/** What takes a change back: a form of the pack and what goes into it, or a way of the harness's own.
 * `of` is what it is about, so that a later change to the same thing takes its place. `mendable`: it can
 * also be changed back on a page, so what says it may hide by itself. */
type Back = ({ form: string; values: Record<string, string> } | { path: string; body: Record<string, string>; of: string }) & { mendable?: boolean };
/** Says what was saved, and how to take it back. */
export type Tell = (saved: string, back: Back | null, stand?: boolean) => void; // `stand`: with the keyboard beside Undo

/** The same press, wherever it stands. */
export const pressed = (form: string | undefined, values: Record<string, string>) => JSON.stringify([form, values]);

const Asks = createContext<Ask>(async () => {
  throw new Error("This can’t be changed here.");
});
export const useAsk = () => useContext(Asks);
const Tells = createContext<Tell>(() => undefined);
export const useTell = () => useContext(Tells);

/** Holds what was saved here, because the rows and figures it was pressed on are read again. */
export function AtOnce({
  view,
  onAsked,
  onChanged,
  children,
}: {
  view: string | null; // what is open
  onAsked: (key: string, proposal: string) => void;
  onChanged: () => void;
  children: ReactNode;
}) {
  const { busy, act } = useAction();
  const bar = useRef<HTMLDivElement>(null);
  const { all, say, drop, leave } = useSaid(bar);
  useEffect(() => {
    leave();
  }, [view, leave]);

  const send = async (form: string, values: Record<string, string>) => post<Asked>(`/api/forms/${form}`, { values });
  const approve = (proposal: string) => post<Outcome>(`/api/proposals/${proposal}/approve`); // a refusal throws
  const back = (way: Back) =>
    void act(async () => {
      try {
        const asked = "path" in way ? await post<{ proposal?: string }>(way.path, way.body) : await send(way.form, way.values);
        if (asked.proposal) await approve(asked.proposal); // the model's way back has none: it is done
        say({ text: "Undone. It is as it was before." });
      } catch (error) {
        say({ text: error instanceof Error ? error.message : String(error), bad: true });
      } finally {
        bar.current?.focus({ preventScroll: true }); // Undo was in it, and is gone
        onChanged();
      }
    });
  const tell: Tell = (saved, way, stand = false) => {
    say({ text: `Saved. ${saved}`, of: way ? ("of" in way ? way.of : way.values.change) : undefined, undo: way ? () => back(way) : undefined, stands: way ? !way.mendable : false });
    if (stand) bar.current?.focus({ preventScroll: true });
  };
  const ask: Ask = async (form, values, stay = false) => {
    const from = document.activeElement;
    const { proposal, said, undo, mendable } = await send(form, values);
    if (!undo) {
      onAsked(pressed(form, values), proposal);
      return "Nothing has changed yet. Approve it in Review.";
    }
    try {
      await approve(proposal);
      tell(said ?? "", { form: undo, values: { change: proposal }, mendable });
      if (stay) return;
      // The button goes with the rows that are read again. Not if the person has moved on since.
      const now = document.activeElement;
      if (now === from || now === document.body) bar.current?.focus({ preventScroll: true });
    } finally {
      onChanged(); // also after a refusal: something is not as it was shown
    }
  };
  return (
    <Asks.Provider value={ask}>
      <Tells.Provider value={tell}>{children}</Tells.Provider>
      <div ref={bar} tabIndex={-1} role="status" className="saves">
        <Said
          all={all}
          busy={busy}
          onDrop={drop}
          onClose={(one) => {
            drop(one);
            bar.current?.focus({ preventScroll: true }); // Close was in it, and is gone
          }}
        />
      </div>
    </Asks.Provider>
  );
}
