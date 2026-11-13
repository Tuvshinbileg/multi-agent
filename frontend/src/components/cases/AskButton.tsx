"use client";

import { MessageCircleQuestionIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { CaseQuestion } from "@/lib/los/case-questions";
import { cn } from "@/lib/utils";
import { useCaseContext } from "./case-context";

/** Sends a prepared question about the data next to it to the sidecar chat. */
export function AskButton({
  question,
  children,
  className,
}: {
  question: CaseQuestion;
  /** Defaults to the question's chip label. */
  children?: React.ReactNode;
  className?: string;
}) {
  const ctx = useCaseContext();
  if (!ctx) return null;
  return (
    <Button
      size="xs"
      variant="ghost"
      title={question.text}
      className={cn("text-violet-700 hover:text-violet-800 dark:text-violet-300", className)}
      onClick={() => ctx.ask({ display: question.text, content: question.text })}
    >
      <MessageCircleQuestionIcon data-icon="inline-start" />
      {children ?? question.label}
    </Button>
  );
}

/** A row of AskButtons, for a panel with more than one thing worth asking. */
export function AskRow({ questions, className }: { questions: CaseQuestion[]; className?: string }) {
  if (questions.length === 0) return null;
  return (
    <div className={cn("flex flex-wrap items-center gap-1", className)}>
      <span className="text-xs text-muted-foreground">AI-аас асуух:</span>
      {questions.map((q) => (
        <AskButton key={q.text} question={q} />
      ))}
    </div>
  );
}
