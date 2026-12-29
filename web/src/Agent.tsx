import { useCallback, useEffect, useState, type ReactNode } from "react";
import { get, type AgentShown, type Member, type Pack, type Session } from "./api";
import { By, Loading, Message } from "./messages";
import { AddPerson, People } from "./People";
import { Ending, Heading, NoModel, plural, useAction, when } from "./shared";

const FEW = ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten"];

/** Who uses this, what each may do, and how the agent has done. The same page for any pack. */
export function Agent({
  pack,
  owner,
  changes,
  proofs,
  onChanged,
}: {
  pack: Pack;
  owner: boolean;
  changes: number;
  proofs: ReactNode; // the three promises
  onChanged: () => void;
}) {
  const [shown, setShown] = useState<AgentShown | null>(null);
  const [members, setMembers] = useState<Member[]>([]);
  const [me, setMe] = useState("");
  const { busy, note, act } = useAction();

  const load = useCallback(async () => {
    const [agent, session] = await Promise.all([get<AgentShown>("/api/agent"), get<Session>("/api/session")]);
    setMembers(session.members);
    setMe(session.member?.id ?? "");
    setShown(agent);
  }, []);
  useEffect(() => {
    void act(load);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load, changes]); // an Undo is pressed outside this page

  if (!shown) {
    return (
      <div className="setting">
        <Message note={note} />
        {busy && <Loading what="Getting who uses this." />}
      </div>
    );
  }
  const latest = shown.tests.latest;
  const many = members.length;
  return (
    <div className="setting">
      <h2>
        {FEW[many] ?? many} {many === 1 ? "person uses" : "people use"} Redoubt.
      </h2>
      <Message note={note} />
      <div className="beside-adding">
        <div className="column">
          <People members={members} me={me} owner={owner} onChanged={onChanged} />
          <section>
            <Heading>What it may do</Heading>
            <dl className="limits">
              {shown.limits.map((limit) => (
                <div key={limit.what}>
                  <dt>{limit.what}</dt>
                  <dd>{limit.allowed}</dd>
                </div>
              ))}
            </dl>
          </section>
          {proofs}
          {pack.no_model !== null && <NoModel why={pack.no_model} fix={pack.model_fix} />}
          <section>
            <Heading>How its guesses turned out</Heading>
            {shown.sources.length === 0 && (
              <p className="label">Redoubt can’t tell yet, because nobody has answered a guess on this computer.</p>
            )}
            {shown.sources.map((source) => (
              <Turned key={source.label} source={source} />
            ))}
            <p className="quiet">
              A guess counts as right if you confirmed it and never changed it since. One that was confirmed without a
              close look counts as right too, so read this as the best case.
            </p>
          </section>
          <details>
            <summary>How it was tested</summary>
            {shown.inquirer && (
              <section className="inquirer">
                <By agent />
                <Heading>{shown.inquirer.title}</Heading>
                <p>
                  {shown.inquirer.about} It picks which of these to look for, reads each result, and picks the findings
                  that answer the question. Code runs the checks and works out every amount.
                </p>
                <dl>
                  {shown.inquirer.checks.map((check) => (
                    <div key={check.name}>
                      <dt>{check.name}</dt>
                      <dd>{check.finds}</dd>
                    </div>
                  ))}
                </dl>
                <h3>How often it finds the cause</h3>
                {shown.inquirer.tests ? (
                  <Scores tests={shown.inquirer.tests} />
                ) : (
                  <p>
                    Not measured yet on this computer. Run “redoubt evals --suite {shown.inquirer.suite}” in the
                    terminal. It uses made-up months where the cause is known, and runs the same checks in a fixed order
                    with no agent, to show whether the agent helps.
                  </p>
                )}
              </section>
            )}
            <section>
              <Heading>Its test scores</Heading>
              {shown.tests.unread > 0 && (
                <p className="note bad">
                  {plural(shown.tests.unread, "saved result")} could not be read, so a newer one may be missing here.
                </p>
              )}
              {!latest && <p>No test was run on this computer. Run “redoubt evals” in the terminal.</p>}
              {latest && <Scores tests={latest} />}
            </section>
          </details>
        </div>
        {owner && (
          <div className="column">
            <AddPerson onAdded={onChanged} />
          </div>
        )}
      </div>
      <Ending about={["people", "profile", "agent_limits", "agent_record", ...(shown.inquirer ? ["inquiry"] : []), "agent_tests"]} />
    </div>
  );
}

/** How often one source was right, in all and by month. */
function Turned({ source }: { source: AgentShown["sources"][number] }) {
  return (
    <>
      <h3>{source.label}</h3>
      <p>
        <strong>
          {source.kept} of {source.decided} right ({percent(source.kept, source.decided)})
        </strong>
        . You chose something else for {source.changed} and rejected {source.dropped}.
      </p>
      <ol className="bars">
        {source.months.map((month) => (
          <li key={month.month}>
            <span>{month.month}</span>
            <span className="bar" aria-hidden="true">
              <span style={{ width: `${(100 * month.kept) / month.decided}%` }} />
            </span>
            <span className="amount">
              {month.kept} of {month.decided}
            </span>
          </li>
        ))}
      </ol>
    </>
  );
}

function Scores({ tests }: { tests: NonNullable<AgentShown["tests"]["latest"]> }) {
  return (
    <>
      <p>
        From {when(tests.started)}, on made-up data and not on yours. Machine: {tests.machine}. Model:{" "}
        {tests.model ?? "none"}.
      </p>
      <div className="scroll" tabIndex={0} role="group" aria-label="Test scores">
        <table>
          <thead>
            <tr>
              <th>Test</th>
              <th>Result</th>
              <th>Goal</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {tests.scores.map((score, index) => (
              <tr key={index}>
                <td>
                  {score.suite}: {score.measures}
                </td>
                <td>{score.result}</td>
                <td>{score.goal}</td>
                <td>{score.passed === null ? "" : score.passed ? "Met" : "Missed"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

/** Rounded down, so that one wrong is never shown as 100%. */
const percent = (part: number, whole: number) => `${Math.floor((100 * part) / whole)}%`;
