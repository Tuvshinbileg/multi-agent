"use client";

import { BuiltinActionType, Renderer, type ActionEvent, type OpenUIError } from "@openuidev/react-lang";
import { useState } from "react";
import {
  CheckIcon,
  ChevronDownIcon,
  CircleCheckIcon,
  Loader2Icon,
  RefreshCwIcon,
  TriangleAlertIcon,
} from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { library } from "@/lib/openui/library";

const TOOL_LABELS: Record<string, string> = {
  search_applications: "Хүсэлт хайж байна",
  get_application: "Хүсэлтийн мэдээлэл авч байна",
  get_applicant_history: "Зээлийн түүх шалгаж байна",
  calculate_score: "Скор тооцоолж байна",
  get_portfolio_stats: "Портфелийн статистик татаж байна",
  record_decision: "Шийдвэр бүртгэж байна",
};

export interface AssistantMessageProps {
  content: string;
  tools: string[];
  isStreaming: boolean;
  error?: string;
  onAction: (event: ActionEvent) => void;
}

/**
 * The tool calls behind a reply. Open while the assistant is still working (last step spinning);
 * once the answer arrives it folds into one "N алхам хийсэн" line the user can reopen.
 */
function ToolSteps({ tools, working }: { tools: string[]; working: boolean }) {
  const [toggled, setToggled] = useState<boolean | null>(null);
  const open = toggled ?? working;
  const label = (name: string) => TOOL_LABELS[name] ?? name;
  return (
    <div className="flex flex-col gap-1 self-start rounded-lg border bg-background/60 px-2.5 py-1.5 text-xs text-muted-foreground">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setToggled(!open)}
        className="flex items-center gap-1.5 font-medium hover:text-foreground"
      >
        {working ? (
          <Loader2Icon className="size-3.5 animate-spin text-blue-600 dark:text-blue-400" />
        ) : (
          <CircleCheckIcon className="size-3.5 text-emerald-600 dark:text-emerald-400" />
        )}
        {working ? `${label(tools[tools.length - 1])}…` : `${tools.length} алхам хийсэн`}
        <ChevronDownIcon className={cn("size-3.5 transition-transform", open && "rotate-180")} />
      </button>
      {open && (
        <ol className="flex flex-col gap-1 border-t pt-1.5 pl-0.5">
          {tools.map((name, i) => {
            const active = working && i === tools.length - 1;
            return (
              <li key={i} className={cn("flex items-center gap-1.5", active && "text-foreground")}>
                {active ? (
                  <Loader2Icon className="size-3 animate-spin" />
                ) : (
                  <CheckIcon className="size-3 text-emerald-600 dark:text-emerald-400" />
                )}
                {label(name)}
              </li>
            );
          })}
        </ol>
      )}
    </div>
  );
}

/**
 * Shown when the finished reply has parts the renderer could not draw. "Дахин үүсгэх" sends the
 * structured errors back to the model (they are written to be fixable by regenerating the program).
 */
function RenderErrors({ errors, onAction }: { errors: OpenUIError[]; onAction: (event: ActionEvent) => void }) {
  const [sent, setSent] = useState(false);
  const parts = [...new Set(errors.map((e) => e.component ?? e.statementId).filter(Boolean))];
  return (
    <Alert>
      <TriangleAlertIcon className="text-amber-600 dark:text-amber-400" />
      <AlertTitle>Харагдацын зарим хэсгийг харуулж чадсангүй</AlertTitle>
      <AlertDescription className="flex flex-col gap-2">
        {parts.length > 0 && <span className="text-xs">Алдаатай хэсэг: {parts.join(", ")}</span>}
        <Button
          type="button"
          size="sm"
          variant="outline"
          disabled={sent}
          className="self-start"
          onClick={() => {
            setSent(true);
            onAction({
              type: BuiltinActionType.ContinueConversation,
              humanFriendlyMessage: "Харагдацыг засаж дахин үүсгэ",
              params: {
                context: {
                  render_errors: errors.map(({ code, message, statementId, component, path, hint }) => ({
                    code,
                    message,
                    statementId,
                    component,
                    path,
                    hint,
                  })),
                },
              },
            });
          }}
        >
          <RefreshCwIcon data-icon="inline-start" />
          {sent ? "Дахин үүсгэж байна…" : "Дахин үүсгэх"}
        </Button>
      </AlertDescription>
    </Alert>
  );
}

export function AssistantMessage({ content, tools, isStreaming, error, onAction }: AssistantMessageProps) {
  // Parser/render errors of the program; warnings still render, so only hard errors surface.
  const [renderErrors, setRenderErrors] = useState<OpenUIError[]>([]);
  return (
    <div className="flex flex-col gap-2">
      {tools.length > 0 && <ToolSteps tools={tools} working={isStreaming && !content} />}
      {isStreaming && !content && tools.length === 0 && (
        <div className="text-sm text-muted-foreground animate-pulse">Бодож байна…</div>
      )}
      {content && (
        <Renderer
          response={content}
          library={library}
          isStreaming={isStreaming}
          onAction={onAction}
          onError={(errors) => {
            if (errors.length) console.warn("[OpenUI]", errors);
            setRenderErrors(errors.filter((e) => e.severity !== "warning"));
          }}
        />
      )}
      {!isStreaming && renderErrors.length > 0 && <RenderErrors errors={renderErrors} onAction={onAction} />}
      {error && (
        <Alert variant="destructive">
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}
    </div>
  );
}
