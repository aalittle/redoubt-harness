import { useState, type RefObject } from "react";
import { get, post, type Outcome, type Proposal } from "./api";
import { useAction } from "./shared";

/** Saving what a form on the page asks for: the server says what it
 * would save, and it is saved when the person confirms that. */
export function useSaving(
  form: string,
  top: RefObject<HTMLElement | null>, // gets the keyboard when the card is gone
  onSaved: () => void,
  onRead: () => void, // what it was typed on may have changed
  said: { kept: string; saved: string },
) {
  const [asked, setAsked] = useState<Proposal | null>(null);
  const { busy, note, act } = useAction();
  const save = (values: Record<string, string>) =>
    void act(async () => {
      const { proposal: id } = await post<{ proposal: string }>(`/api/forms/${form}`, { values });
      // From here it waits in Review as well, if the page is closed now.
      const { proposals } = await get<{ proposals: Proposal[] }>("/api/proposals");
      const proposal = proposals.find((one) => one.id === id);
      if (!proposal) throw new Error("What it would save can’t be shown. Look for it in Review.");
      setAsked(proposal);
    });
  const decide = (action: "approve" | "reject") =>
    void act(async () => {
      if (!asked) return;
      try {
        await post<Outcome>(`/api/proposals/${asked.id}/${action}`); // a refusal throws
        if (action === "reject") return said.kept;
        onSaved();
        return said.saved;
      } catch (error) {
        onRead(); // the newer one is shown beside this
        throw error;
      } finally {
        setAsked(null);
        top.current?.focus();
      }
    });
  return { asked, busy, note, save, decide };
}
