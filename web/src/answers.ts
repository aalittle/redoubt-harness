// What the fields of a form hold, and which of them are shown. No React here, so
// tests/test_answers.py can run it.

import type { Field } from "./api";

type Answers = Record<string, string>;

/** Of choices that all stand in view, none is chosen for the person. */
export const startValue = (field: Field) =>
  field.default || (field.details.length > 0 ? "" : (field.options[0] ?? ""));

export function shown(field: Field, fields: Field[], values: Answers): boolean {
  if (!field.only_if) return true;
  const [name, wanted] = field.only_if;
  const other = fields.find((f) => f.name === name);
  return other !== undefined && (values[name] ?? startValue(other)) === wanted;
}

/** What each field holds. One that isn't shown is sent as it starts, whatever was typed before. */
export function filled(fields: Field[], values: Answers): Answers {
  const value = (f: Field) => (shown(f, fields, values) ? values[f.name] : undefined) ?? startValue(f);
  return Object.fromEntries(fields.map((f) => [f.name, value(f)]));
}

/** Whether one that is shown has nothing in it yet. */
export const blank = (fields: Field[], values: Answers) =>
  fields.some((f) => f.required && shown(f, fields, values) && (values[f.name] ?? startValue(f)).trim() === "");

/** The answers so far, once these fields came back for them. An answer stays, also one that was typed
 * meanwhile, unless it is no longer one of the choices. Then the field says what holds. */
export function kept(fields: Field[], answers: Answers): Answers {
  const still = fields.filter(({ name, options }) => {
    const said = answers[name];
    return said !== undefined && (options.length === 0 || options.includes(said));
  });
  return { ...answers, ...filled(fields, Object.fromEntries(still.map(({ name }) => [name, answers[name] ?? ""]))) };
}
