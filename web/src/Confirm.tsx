import { useEffect, useRef } from "react";
import type { Proposal } from "./api";
import { Button } from "./parts";

/** What the server says a change would do, before it is saved. It takes the keyboard when it opens. */
export function Confirm({
  title,
  proposal,
  action = "Confirm",
  busy,
  onDecide,
}: {
  title: string;
  proposal: Proposal;
  action?: string;
  busy: boolean;
  onDecide: (action: "approve" | "reject") => void;
}) {
  const card = useRef<HTMLElement>(null);
  useEffect(() => {
    card.current?.focus();
  }, []);
  return (
    <section ref={card} tabIndex={-1} className="card confirm" aria-label="Check this before it is saved">
      <h3>{title}</h3>
      <dl>
        {proposal.summary.map(([name, value], index) => (
          <div key={index}>
            <dt>{name}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <div className="row">
        <Button className="main" busy={busy} onClick={() => onDecide("approve")}>
          {action}
        </Button>
        <Button busy={busy} onClick={() => onDecide("reject")}>
          Cancel
        </Button>
      </div>
    </section>
  );
}
