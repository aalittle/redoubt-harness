import { useCallback, useEffect, useState } from "react";
import { get, post, type ModelShown, type ModelsShown } from "./api";
import { useTell } from "./AtOnce";
import { lands } from "./handback";
import { Loading, Message } from "./messages";
import { Button } from "./parts";
import { useAction } from "./shared";

const PATH = "/api/models";

/** Which model on this computer answers, and the way to another one. Only an owner changes it. */
export function Models({
  owner,
  looks,
  changes,
  onChanged,
}: {
  owner: boolean;
  looks: number; // goes up when the person comes back to the window, such as from a terminal
  changes: number;
  onChanged: () => void;
}) {
  const [shown, setShown] = useState<ModelsShown | null>(null);
  const reading = useAction(); // apart from the change, so that reading again leaves a refusal there
  const { busy, note, act } = useAction();
  const tell = useTell();
  const read = reading.act;
  const load = useCallback(async () => setShown(await get<ModelsShown>(PATH)), []);
  useEffect(() => {
    void read(load);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load, looks, changes]); // an Undo is pressed outside this page

  if (!shown) {
    return (
      <div className="setting">
        <Message note={reading.note} />
        {reading.busy && <Loading what="Getting the models." />}
      </div>
    );
  }
  const { chosen, problem, models } = shown;
  const name = models.find(({ id }) => id === chosen)?.label;
  const change = (to: string) =>
    act(async () => {
      try {
        const { label } = await post<{ label: string }>(PATH, { was: chosen, to });
        const said = `${label} answers from the next question on. Its first answer takes longer, because it has to load.`;
        tell(said, { path: PATH, body: { was: to, to: chosen }, of: "model", mendable: true }, true);
      } finally {
        await load();
        onChanged(); // also after a refusal: something is not as it was shown
      }
    });
  return (
    <div className="setting">
      <h2>{problem ? `${name} is chosen, but it can’t answer.` : `${name} answers now.`}</h2>
      <p>
        {problem || "It is the AI model on this computer. Redoubt asks it for suggestions, and to read questions that its own rules can’t."}
      </p>
      <Message note={reading.note} />
      <Message note={note} />
      <ul className="lines models">
        {models.map((model) => (
          <li key={model.id} {...lands(model.id)}>
            <div>
              <p className="label">{model.label}</p>
              {model.lines.map((line) => (
                <p key={line} className="quiet">
                  {line}
                </p>
              ))}
              {model.size && model.ready && <p className="quiet">On this computer ({model.size}).</p>}
              {!model.ready && <p>Not on this computer yet. It is a download of {model.size}.</p>}
              {!model.ready && owner && model.get && <Get model={model} />}
            </div>
            {model.id === chosen && <p className="label">{problem ? "Chosen" : "Answers now"}</p>}
            {owner && model.id !== chosen && model.ready && (
              <Button busy={busy} onClick={() => void change(model.id)}>
                Use {model.label}
              </Button>
            )}
          </li>
        ))}
      </ul>
      <p className="quiet">
        An answer that has begun is finished by the model that began it.
        {!owner && " Only an owner can change the model."}
      </p>
    </div>
  );
}

/** The command that downloads it. The page doesn't: ADR 0153 says why. */
function Get({ model }: { model: ModelShown }) {
  const { note, act } = useAction();
  const copy = () =>
    act(async () => {
      try {
        await navigator.clipboard.writeText(model.get);
      } catch {
        throw new Error("The browser didn’t allow it. Select the command and copy it.");
      }
      return "Copied.";
    });
  return (
    <div>
      <p>To get it, run this in a terminal. When it is done, come back here and press Use.</p>
      <p className="mono">{model.get}</p>
      <Button onClick={() => void copy()}>
        Copy the command<span className="heard"> for {model.label}</span>
      </Button>
      <Message note={note} />
    </div>
  );
}
