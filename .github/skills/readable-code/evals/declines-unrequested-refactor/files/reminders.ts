// Reminder rules for commitments (FS-COM-03).

/** A promise made to or by a stakeholder. */
export interface Commitment {
  title: string;
  dueDate: Date;
  status: "open" | "inProgress" | "done";
}
