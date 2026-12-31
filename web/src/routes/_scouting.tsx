import { createFormHook, createFormHookContexts, formOptions } from "@tanstack/react-form";
import {
  type MutationStatus,
  queryOptions,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";
import { createFileRoute, Outlet } from "@tanstack/react-router";
import { openDB } from "idb";
import { type Dispatch, type SetStateAction, createContext, use, useMemo, useState } from "react";
import { z } from "zod";

export const Route = createFileRoute("/_scouting")({
  component: ScoutingPage,
});

/// Types and Interfaces

type SavedMatch = z.infer<typeof savedMatchSchema>;

export type Step = (typeof STEPS)[number]["value"];

interface ScoutingState {
  step: Step;
  setStep: Dispatch<SetStateAction<Step>>;
  confirmed: boolean;
  setConfirmed: Dispatch<SetStateAction<boolean>>;
  saveStatus: MutationStatus;
}

/// Constants - metadata

export const EVENT_CODES = [
  { value: "2026cacac", label: "Contra Costa" },
  { value: "2027casnf", label: "San Francisco" },
  { value: "2027caetb", label: "East Bay" },
  { value: "2027cancmp", label: "NorCal DCMP" },
] as const;

export const POSITIONS = [
  { value: "R1", label: "R1" },
  { value: "R2", label: "R2" },
  { value: "R3", label: "R3" },
  { value: "B1", label: "B1" },
  { value: "B2", label: "B2" },
  { value: "B3", label: "B3" },
] as const;

export const COMMENTS = [
  "Not on Field",
  "Stopped Moving",
  "Dead <45s",
  "Dead >45s",
  "Floor Pickup Algae",
  "Floor Pickup Coral",
  "Holds Both Game Pieces",
  "Slow Drive",
  "Fast Drive",
  "Bad Driving",
  "Good Driving",
  "Drops Game Pieces",
  "Lots of Fouls",
  "Tipped",
  "Didn't Move",
  "Broken",
  "Played Defense",
  "Received Defense",
  "Yellow Card",
];

export const STEPS = [
  { value: "start", label: "Start" },
  { value: "auto", label: "Auto" },
  { value: "tele", label: "Teleop" },
  { value: "qr", label: "QR" },
] as const;

const NOTES_MAX_BYTES = 500;

/// Constants - stable/empty data

type ScoutingFormValues = z.input<typeof scoutingFormSchema>;
const BLANK_SCOUTING_FORM: ScoutingFormValues = {
  start: {
    scouterName: "",
    eventCode: "2026cacac",
    // null is "no match number yet"; the number input shows it as empty.
    // oxlint-disable-next-line unicorn/no-null
    matchNumber: null,
    // Base UI's Select uses null for "no selection"; undefined would make it uncontrolled
    // oxlint-disable-next-line unicorn/no-null
    position: null,
    team: "",
  },
  autoCoral: { L4: 0, L3: 0, L2: 0, L1: 0 },
  teleCoral: { L4: 0, L3: 0, L2: 0, L1: 0 },
  endgame: "",
  comments: [],
  notes: "",
};

/// Zod schemas

export const startSchema = z.object({
  scouterName: z
    .string()
    .max(75, "Keep your name to 75 characters or fewer.")
    .trim()
    .min(1, "Enter your name."),
  eventCode: z.enum(EVENT_CODES.map((event) => event.value)),
  matchNumber: z
    .number()
    .nullable()
    .pipe(z.int("Enter a match number.").positive("Enter a match number.")),
  position: z
    .enum(POSITIONS.map((position) => position.value))
    .nullable()
    .refine((position) => position !== null, "Pick a position."),
  team: z.string(),
});

const scoutingFormSchema = z.object({
  start: startSchema,
  autoCoral: z.object({
    L4: z.number(),
    L3: z.number(),
    L2: z.number(),
    L1: z.number(),
  }),
  teleCoral: z.object({
    L4: z.number(),
    L3: z.number(),
    L2: z.number(),
    L1: z.number(),
  }),
  endgame: z.string().min(1, "Pick a climb."),
  comments: z.array(z.string()),
  notes: z
    .string()
    .refine((value) => getByteLength(value) <= NOTES_MAX_BYTES, "Too much characters for notes"),
});

const savedMatchSchema = scoutingFormSchema.extend({
  savedAt: z.number(),
});

/// Forms

const scoutingFormOptions = formOptions({
  defaultValues: BLANK_SCOUTING_FORM,
  validators: { onChange: scoutingFormSchema },
});

const { useAppForm, useTypedAppFormContext } = createFormHook({
  ...createFormHookContexts(),
  fieldComponents: {},
  formComponents: {},
});

/// Context

export const ScoutingContext = createContext<ScoutingState | undefined>(undefined);

/// Helper functions

export function savedMatchKey(start: SavedMatch["start"]) {
  return `${start.eventCode}_qm${String(start.matchNumber)}_${start.position}`;
}

export function toQrData(formValues: ScoutingFormValues) {
  // return [
  //   formValues.start.eventCode,
  //   formValues.start.matchNumber,
  //   formValues.start.position,
  //   formValues.start.team,
  //   formValues.start.scouterName,
  //   formValues.autoCoral.L1,
  //   formValues.autoCoral.L2,
  //   formValues.autoCoral.L3,
  //   formValues.autoCoral.L4,
  //   formValues.teleCoral.L1,
  //   formValues.teleCoral.L2,
  //   formValues.teleCoral.L3,
  //   formValues.teleCoral.L4,
  //   formValues.endgame,
  //   ...COMMENTS.map((c) => (formValues.comments.includes(c) ? 1 : 0)),
  //   formValues.notes.replaceAll(/[\t\n]/gu, " "),
  // ].join("\t");
  return JSON.stringify(formValues);
}

// Taken from: https://github.com/wikimedia/mediawiki/blob/f32c78ded45b6ee1d2c0ccdc8e00326c0a7448f9/resources/src/mediawiki.String.js#L2-L31
export function getByteLength(str: string): number {
  // Calculate the byte length of a string (accounting for UTF-8).
  // This basically figures out how many bytes a UTF-16 string (which is what js sees)
  // will take in UTF-8 by replacing a 2 byte character with 2 *'s, etc, and counting that.
  // Note, surrogate (\uD800-\uDFFF) characters are counted as 2 bytes, since there's two of them
  // and the actual character takes 4 bytes in UTF-8 (2*2=4). Might not work perfectly in
  // edge cases such as illegal sequences, but that should never happen.

  // https://en.wikipedia.org/wiki/UTF-8#Description
  // The mapping from UTF-16 code units to UTF-8 bytes is as follows:
  // > Range 0000-007F: codepoints that become 1 byte of UTF-8
  // > Range 0080-07FF: codepoints that become 2 bytes of UTF-8
  // > Range 0800-D7FF: codepoints that become 3 bytes of UTF-8
  // > Range D800-DFFF: Surrogates (each pair becomes 4 bytes of UTF-8)
  // > Range E000-FFFF: codepoints that become 3 bytes of UTF-8 (continued)

  // By complying with the unicode regexp, it breaks surrogate-pair counting.
  // Making 4 byte characters count as 2 instead
  /* oxlint-disable require-unicode-regexp */
  return str
    .replaceAll(/[\u0080-\u07FF\uD800-\uDFFF]/g, "**")
    .replaceAll(/[\u0800-\uD7FF\uE000-\uFFFF]/g, "***").length;
  /* oxlint-enable require-unicode-regexp */
}

/// Tanstack Query options

export const savedMatchesQueryOptions = queryOptions({
  queryKey: ["savedMatches"],
  queryFn: async () => {
    const db = await openDB("saved-matches", undefined, {
      upgrade: (database) => {
        database.createObjectStore("matches");
      },
    });
    const rows = await db.getAll("matches");
    db.close();
    return rows
      .flatMap((row) => {
        const result = savedMatchSchema.safeParse(row);
        if (!result.success) return [];
        return [result.data];
      })
      .toSorted((a, b) => b.savedAt - a.savedAt);
  },
  staleTime: Infinity,
  refetchOnWindowFocus: "always",
  retry: false,
  networkMode: "always",
});

/// Scouting hook

export function useScouting() {
  const form = useTypedAppFormContext(scoutingFormOptions);
  const scouting = use(ScoutingContext);
  if (!scouting) throw new Error("useScouting must be used inside the /_scouting layout");
  return { form, ...scouting };
}

/// Route

function ScoutingPage() {
  const [step, setStep] = useState<Step>("start");
  const [confirmed, setConfirmed] = useState(false);

  const queryClient = useQueryClient();

  const { mutate: saveMatch, status: saveStatus } = useMutation({
    mutationFn: async (formValues: ScoutingFormValues) => {
      const match = savedMatchSchema.parse({ ...formValues, savedAt: Date.now() });
      const db = await openDB("saved-matches", undefined, {
        upgrade: (database) => {
          database.createObjectStore("matches");
        },
      });
      await db.put("matches", match, savedMatchKey(match.start));
      db.close();

      return match;
    },
    onSuccess: ({ start }) => {
      form.reset(
        {
          ...BLANK_SCOUTING_FORM,
          start: { ...start, matchNumber: start.matchNumber + 1, team: "" },
        },
        { keepDefaultValues: true },
      );
      setConfirmed(false);
      setStep("start");
      return queryClient.invalidateQueries({ queryKey: savedMatchesQueryOptions.queryKey });
    },
    networkMode: "always",
  });

  const form = useAppForm({
    ...scoutingFormOptions,
    onSubmit: ({ value }) => {
      saveMatch(value);
    },
  });

  const scouting = useMemo(
    () => ({ step, setStep, confirmed, setConfirmed, saveStatus }),
    [step, confirmed, saveStatus],
  );

  return (
    <form.AppForm>
      <ScoutingContext value={scouting}>
        <Outlet />
      </ScoutingContext>
    </form.AppForm>
  );
}
