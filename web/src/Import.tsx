import { useEffect, useRef, useState, type ReactNode, type Ref } from "react";
import { Added } from "./Added";
import type { Adding } from "./adding";
import { blank } from "./answers";
import type { FileQuestion, Pack } from "./api";
import { Failure, Message } from "./messages";
import { Button, Field } from "./parts";
import { NewRows } from "./Folder";
import { Fields, Info, sentence } from "./shared";

const counted = (rows: number) => rows.toLocaleString("en-US");

/** Which question this is, and the question. */
function Top({
  step,
  about,
  title,
  heading,
  children,
}: {
  step: string;
  about: string;
  title: string;
  heading: Ref<HTMLHeadingElement>;
  children?: ReactNode;
}) {
  return (
    <div className="asks">
      <div className="heading">
        <p className="quiet">{step}</p>
        <Info about={about} />
      </div>
      <h2 ref={heading} tabIndex={-1}>
        {title}
      </h2>
      {children && <p>{children}</p>}
    </div>
  );
}

/** The first rows, so that a person can tell the file by them and see that it reads right. */
function FirstRows({ first }: { first: NonNullable<FileQuestion["first"]> }) {
  const parts = ([0, 1, 2] as const).filter((at) => first.heads[at] !== "");
  return (
    <>
      <h3>The first rows</h3>
      {parts.length > 0 && (
        <table aria-label="The first rows, as Redoubt reads them so far">
          <thead>
            <tr>
              {parts.map((at) => (
                <th key={at} scope="col" className={at === 2 ? "amount" : undefined}>
                  {first.heads[at]}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {first.rows.map((row, index) => (
              <tr key={index}>
                {parts.map((at) => (
                  <td key={at} className={["what", "when", "amount"][at]}>
                    {row[at]}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}

/** One question about the file. Its button goes to the next one, or adds the rows. */
function Asks({ question, adding }: { question: FileQuestion; adding: Adding }) {
  const { answers, busy } = adding;
  const { fields, reads, problem, saves, preview } = question;
  const none = preview !== null && !preview.new;
  // One in the folder is offered until it was added, even if that adds no row.
  const listed = none && adding.file !== null && !(adding.file instanceof File);
  const button = listed ? "Take it off the list" : preview ? "Add what is new" : question.button;
  const off = blank(fields, answers)
    ? "Answer this first."
    : saves && (reads.length === 0 || problem !== "")
      ? "Answer the questions above first."
      : none && !listed && "There is nothing new in this file to add.";
  return (
    <div className="asking">
      <form
        onSubmit={(event) => {
          event.preventDefault();
          adding.next();
        }}
      >
        {question.row.length > 0 && (
          <dl>
            {question.row.map(([name, value], index) => (
              <div key={index}>
                <dt>{name}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        )}
        <Fields fields={fields} values={answers} onChange={adding.answer} />
        {question.note && <p>{question.note}</p>}
        <div role="status">
          {problem && <p className="note bad">{problem}</p>}
          {saves && reads.length === 0 && !problem && <p>Answer the ones that say “{fields[0]?.options[0]}”.</p>}
          {reads.length > 0 && <p>With these answers, Redoubt reads:</p>}
          {reads.map((line, index) => (
            <p key={index} className="read-back">
              {line}
            </p>
          ))}
        </div>
        <Message note={adding.wrong === "" ? null : { text: adding.wrong, bad: true }} />
        <div className="row">
          <Button className="main" busy={busy} off={off}>
            {button}
          </Button>
          <Button type="button" busy={busy} onClick={adding.back}>
            Back
          </Button>
          <Button type="button" onClick={adding.stop}>
            Stop, and add nothing
          </Button>
        </div>
      </form>
      {(preview || question.first) && (
        <aside className="first-rows">
          {preview ? <NewRows preview={preview} /> : question.first && <FirstRows first={question.first} />}
          <p className="quiet">
            {saves && (!none || listed) ? `Nothing is saved until you press “${button}”.` : "Nothing is saved yet."} The file stays on this
            computer.
          </p>
        </aside>
      )}
    </div>
  );
}

/** Adding a file: which one, a few numbered questions about it, its rows going in, and what that did. */
export function Import({
  pack,
  importer,
  first,
  owner,
  adding,
  folder,
  mended,
  changes,
  onChanged,
  onReview,
}: {
  pack: Pack;
  importer: NonNullable<Pack["importer"]>;
  first: boolean;
  owner: boolean;
  adding: Adding;
  folder: ReactNode; // the files that wait in the person's folder, where there can be one
  mended: number; // times everything was read again after trouble
  changes: number; // times something may have changed what is stored
  onChanged: () => void;
  onReview: () => void;
}) {
  const { file, question, reading, added, busy } = adding;
  const heading = useRef<HTMLHeadingElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [here, setHere] = useState(false); // whether the browser's own field says which file it is
  const stands = reading ? "reading" : added ? "in" : `${question?.number ?? 1}`;
  const stood = useRef(stands);
  // The button that was pressed has gone, so the keyboard goes to what stands there now.
  useEffect(() => {
    if (stood.current !== stands) heading.current?.focus();
    stood.current = stands;
  }, [stands]);

  if (!owner) {
    return (
      <section className="band files">
        <Top step={importer.title} about="import" title="Only an owner can add one" heading={heading}>
          You can still ask questions, and keep notes of your own.
        </Top>
      </section>
    );
  }
  if (reading) {
    const { name, of, done } = reading;
    return (
      <section className="band files">
        <Top step={importer.title} about="import" title={of > 0 ? `Reading ${counted(of)} rows` : `Reading ${name}`} heading={heading}>
          {/* Not read out: it changes many times a second. */}
          <span aria-hidden="true">{of > 0 ? `${counted(done)} so far.` : "Counting its rows."}</span>
        </Top>
        <p className="quiet">You can leave this page, and it carries on.</p>
      </section>
    );
  }
  if (added) {
    return (
      <section className="band files">
        <Added
          pack={pack}
          added={added}
          known={!first}
          mended={mended}
          changes={changes}
          heading={heading}
          onChanged={onChanged}
          onReview={onReview}
          onAnother={() => adding.another()}
          onOut={(rows) => adding.another(`${sentence(rows)} out again. The same file can be added again.`)}
        />
      </section>
    );
  }
  const step = `${importer.title}. Question ${question?.number ?? 1} of ${question?.of ?? importer.questions}`;
  const refused = adding.refused !== "" && (
    <div role="status">
      <Failure
        title={`${file?.name ?? "This file"} can’t be added`}
        why={`${sentence(adding.refused).replace(/\.$/, "")}.`}
        safe="Nothing was added."
        again="Choose another"
        onAgain={() => (question ? adding.choose(null) : input.current?.click())}
      />
    </div>
  );
  if (question) {
    return (
      <section className="band files">
        <Top step={step} about="file_layout" title={question.title} heading={heading}>
          {question.intro}
        </Top>
        {refused}
        <Asks question={question} adding={adding} />
      </section>
    );
  }
  return (
    <section className="band files">
      <Top step={step} about="import" title="Which file is it?" heading={heading}>
        {importer.intro}
      </Top>
      {first && <p>Nothing is stored yet. Your first file makes the household, with you as its owner.</p>}
      {refused}
      {folder}
      <form
        onSubmit={(event) => {
          event.preventDefault();
          adding.next();
        }}
      >
        <Field name="File" help={file && !here ? `${file.name} is chosen. You can choose another.` : undefined}>
          <input
            ref={input}
            type="file"
            onChange={(event) => {
              setHere(true);
              adding.choose(event.target.files?.[0] ?? null);
            }}
          />
        </Field>
        <Message
          note={
            adding.wrong !== ""
              ? { text: sentence(adding.wrong), bad: true }
              : adding.said !== ""
                ? { text: adding.said, bad: false }
                : null
          }
        />
        <Button className="main" busy={busy} off={!file && "Choose a file first."}>
          Next
        </Button>
        <p className="quiet">Nothing is saved yet. The file stays on this computer.</p>
      </form>
    </section>
  );
}
