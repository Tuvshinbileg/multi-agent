"use client";

import { defineComponent, useTriggerAction } from "@openuidev/react-lang";
import { FileSearchIcon } from "lucide-react";
import { z } from "zod/v4";
import { useCaseContext } from "@/components/cases/case-context";
import { FOCUS_DOCUMENT, type FocusDocumentParams } from "@/lib/los/actions";
import { matchesFocus } from "@/lib/los/domain";
import { cn } from "@/lib/utils";

/**
 * Citation chip. Shows how many statement lines it points at (when the case has a statement),
 * and clicking it highlights exactly those lines in the case's document viewer.
 */
function DocRefView({ label, direction, categories }: FocusDocumentParams) {
  const trigger = useTriggerAction();
  const ctx = useCaseContext();
  const params: FocusDocumentParams = { label, direction, categories };
  const statements = ctx?.statements ?? [];
  const count = statements.reduce((n, s) => n + s.transactions.filter((t) => matchesFocus(t, params)).length, 0);
  const noDoc = ctx == null || statements.length === 0;

  return (
    <button
      type="button"
      disabled={noDoc}
      title={noDoc ? "Энэ кейст дансны хуулга оруулаагүй байна" : "Баримт дээр тодруулах"}
      onClick={() => trigger(label, undefined, { type: FOCUS_DOCUMENT, params })}
      className={cn(
        "inline-flex max-w-full items-center gap-1.5 self-start rounded-full border bg-background py-0.5 pr-1 pl-2 text-xs transition-colors",
        noDoc
          ? "cursor-not-allowed opacity-60"
          : "hover:border-blue-500/40 hover:bg-blue-500/5 hover:text-blue-700 dark:hover:text-blue-300",
      )}
    >
      <FileSearchIcon className="size-3.5 shrink-0 text-blue-600 dark:text-blue-400" />
      <span className="truncate">{label}</span>
      {!noDoc && (
        <span className="rounded-full bg-muted px-1.5 py-px text-[11px] text-muted-foreground tabular-nums">
          {count} гүйлгээ
        </span>
      )}
    </button>
  );
}

/** Citation chip: clicking it highlights the matching statement lines in the case's document viewer. */
export const DocRef = defineComponent({
  name: "DocRef",
  description:
    'Citation to the bank statement in the case\'s document viewer. Clicking it highlights the matching transactions. label names what is cited (Mongolian). direction: in (credits) | out (debits). categories: statement categories, e.g. ["Цалин"], ["Бэлэн мөнгө"], ["Зээлийн төлөлт"]. Use after any claim based on statement lines.',
  props: z.object({
    label: z.string(),
    direction: z.enum(["in", "out"]).optional(),
    categories: z.array(z.string()).optional(),
  }),
  component: ({ props }) => (
    <DocRefView label={props.label} direction={props.direction} categories={props.categories} />
  ),
});
