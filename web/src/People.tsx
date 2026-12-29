import { useState } from "react";
import { post, type Member, type Outcome } from "./api";
import { useTell } from "./AtOnce";
import { lands } from "./handback";
import { Message } from "./messages";
import { Button, Field, OneOf } from "./parts";
import { Heading, useAction } from "./shared";

const MAY = {
  viewer: "Can look and ask, and keep notes of their own.",
  owner: "Owner. Can approve changes, add files and add people.",
};

const ROLES = [
  { value: "viewer", label: "Can look and ask", detail: "And keep notes of their own" },
  { value: "owner", label: "Owner", detail: "Can also approve changes, add files and add people" },
];
const LEGEND = "What they may do";

/** Who uses this household. An owner can change what someone else may do. Not their own: it could
 * not be taken back by the one who pressed it. */
export function People({ members, me, owner, onChanged }: { members: Member[]; me: string; owner: boolean; onChanged: () => void }) {
  const [open, setOpen] = useState("");
  return (
    <section>
      <Heading>People</Heading>
      <ul className="lines people">
        {members.map((member) => (
          <li key={member.id} {...lands(member.id)}>
            <div>
              <p className="label">{member.name}</p>
              <p className="quiet">{MAY[member.role as keyof typeof MAY]}</p>
            </div>
            {owner && member.id !== me && (
              <Button aria-expanded={open === member.id} onClick={() => setOpen(open === member.id ? "" : member.id)}>
                {open === member.id ? "Close" : "Change"}
                <span className="heard"> what {member.name} may do</span>
              </Button>
            )}
            {owner && open === member.id && <May member={member} onSaved={() => setOpen("")} onChanged={onChanged} />}
          </li>
        ))}
      </ul>
    </section>
  );
}

const PATH = "/api/people/role";

/** What one person may do. The button says all that it does, so it asks for the change and approves
 * it, as below, and there is a way back. */
function May({ member, onSaved, onChanged }: { member: Member; onSaved: () => void; onChanged: () => void }) {
  const [role, setRole] = useState(member.role);
  const { busy, note, act } = useAction();
  const tell = useTell();
  const save = () =>
    act(async () => {
      const body = { person: member.id, was: member.role, role };
      try {
        const { proposal } = await post<{ proposal: string }>(PATH, body);
        await post<Outcome>(`/api/proposals/${proposal}/approve`); // a refusal throws, with its reason
        tell(role === "owner" ? `${member.name} is an owner now.` : `${member.name} can look and ask now, and can’t approve changes.`, {
          path: PATH,
          body: { ...body, was: role, role: member.role },
          of: `person ${member.id}`,
        });
        onSaved();
      } finally {
        onChanged(); // also after a refusal: something is not as it was shown
      }
    });
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void save();
      }}
    >
      <Message note={note} />
      <OneOf legend={LEGEND} value={role} options={ROLES} onChoose={setRole} />
      {role === "owner" && <p className="quiet">An owner can also change what you may do.</p>}
      <Button busy={busy} off={role === member.role && "Nothing is changed yet."}>
        Save
      </Button>
    </form>
  );
}

/** An owner can add someone. Pressing the button says all that it does, so it asks for the change
 * and approves it, and both are in the record. */
export function AddPerson({ onAdded }: { onAdded: () => void }) {
  const [name, setName] = useState("");
  const [role, setRole] = useState("viewer");
  const { busy, note, act } = useAction();
  const add = () =>
    act(async () => {
      const { proposal } = await post<{ proposal: string }>("/api/people", { name, role });
      await post<Outcome>(`/api/proposals/${proposal}/approve`); // a refusal throws, with its reason
      const added = name.trim();
      setName("");
      setRole("viewer");
      onAdded();
      return `${added} is added. They can pick their name below Settings.`;
    });
  return (
    <section className="adds">
      <h3>Add a person</h3>
      <Message note={note} />
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void add();
        }}
      >
        <Field name="Name">
          <input value={name} required maxLength={60} autoComplete="off" onChange={(e) => setName(e.target.value)} />
        </Field>
        <OneOf
          legend={LEGEND}
          value={role}
          options={ROLES}
          onChoose={setRole}
        />
        <Button className="main" busy={busy} off={name.trim() === "" && "Type a name first."}>
          Add this person
        </Button>
      </form>
      <p className="quiet">This is not a sign-in. Anyone at this computer can pick any name.</p>
    </section>
  );
}
