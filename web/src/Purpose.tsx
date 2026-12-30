import type { Purpose } from "./api";
import { Button } from "./parts";

/** What can be asked, in groups. Each says what its answers rest on, and what it needs. */
export function Answers({
  purpose,
  noModel,
  busy,
  onAsk,
}: {
  purpose: Purpose;
  noModel: boolean;
  busy: boolean;
  onAsk: (question: string) => void;
}) {
  return (
    <div className="kinds">
      {purpose.answers.map(({ title, rests_on, model, examples }) => (
        <section key={title}>
          <h3>{title}</h3>
          <p className="quiet">
            {rests_on}
            {model && noModel && " No model is on now, so these say less."}
          </p>
          <ul className="lines">
            {examples.map((example) => (
              <li key={example}>
                <Button className="link" busy={busy} onClick={() => onAsk(example)}>
                  {example}
                </Button>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

/** What the app says it won't answer, and why. */
export function Limits({ limits }: { limits: Purpose["limits"] }) {
  if (limits.length === 0) return null;
  return (
    <details>
      <summary>What it can’t answer</summary>
      <dl className="limits">
        {limits.map(({ question, why }) => (
          <div key={question}>
            <dt>{question}</dt>
            <dd>{why}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
}
