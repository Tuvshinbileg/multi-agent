"use client";

import { BuiltinActionType, defineComponent, useIsStreaming, useTriggerAction } from "@openuidev/react-lang";
import { useState } from "react";
import { AlertTriangleIcon, CheckCircle2Icon, CheckIcon, GavelIcon, MessageSquareMoreIcon, XIcon } from "lucide-react";
import { z } from "zod/v4";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";
import { DECISIONS, type Decision } from "@/lib/los/domain";
import { Badge, Panel, PanelHeader } from "./ui";

const OPTIONS: Record<
  Decision,
  { icon: React.ComponentType<{ className?: string }>; solid: string; outline: string; needsComment: boolean }
> = {
  approve: {
    icon: CheckIcon,
    solid: "bg-emerald-600 text-white hover:bg-emerald-700",
    outline: "text-emerald-700 dark:text-emerald-400",
    needsComment: false,
  },
  reject: {
    icon: XIcon,
    solid: "bg-red-600 text-white hover:bg-red-700",
    outline: "text-red-700 dark:text-red-400",
    needsComment: true,
  },
  request_info: { icon: MessageSquareMoreIcon, solid: "", outline: "", needsComment: true },
};
const ORDER: Decision[] = ["approve", "reject", "request_info"];

/**
 * Recording a decision cannot be undone, so: the recommended option is the one prominent button,
 * every choice goes through a confirm step, and after sending the panel collapses into a receipt.
 */
function DecisionPanelView({ applicationId, recommendation }: { applicationId: number; recommendation?: Decision }) {
  const trigger = useTriggerAction();
  const isStreaming = useIsStreaming();
  const [comment, setComment] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState<Decision | null>(null);
  const [sent, setSent] = useState<{ decision: Decision; comment: string; at: string } | null>(null);

  const choose = (decision: Decision) => {
    if (OPTIONS[decision].needsComment && comment.trim() === "") {
      setError(`"${DECISIONS[decision]}" сонгоход тайлбар заавал бичнэ.`);
      return;
    }
    setError(null);
    setPending(decision);
  };

  const confirm = () => {
    if (!pending) return;
    const text = comment.trim();
    setSent({
      decision: pending,
      comment: text,
      at: new Date().toLocaleTimeString("mn-MN", { hour: "2-digit", minute: "2-digit" }),
    });
    setPending(null);
    trigger(`#${applicationId} хүсэлт: ${DECISIONS[pending]}${text ? ` — ${text}` : ""}`, undefined, {
      type: BuiltinActionType.ContinueConversation,
      params: {
        context: { action: "record_decision", application_id: applicationId, decision: pending, comment: text },
      },
    });
  };

  const header = (
    <PanelHeader
      icon={GavelIcon}
      title="Шийдвэр"
      subtitle={`Хүсэлт #${applicationId}`}
      actions={recommendation && !sent && <Badge tone="info">Санал болгож буй: {DECISIONS[recommendation]}</Badge>}
    />
  );

  if (sent) {
    const Icon = OPTIONS[sent.decision].icon;
    return (
      <Panel>
        {header}
        <div className="flex gap-3 rounded-lg border bg-muted/40 p-3">
          <CheckCircle2Icon className="mt-0.5 size-5 shrink-0 text-emerald-600 dark:text-emerald-400" />
          <div className="flex min-w-0 flex-col gap-1 text-sm">
            <span className="font-medium">Шийдвэр илгээгдлээ</span>
            <span className="flex items-center gap-1.5">
              <Icon className="size-3.5" />
              {DECISIONS[sent.decision]}
              <span className="text-xs text-muted-foreground tabular-nums">· {sent.at}</span>
            </span>
            {sent.comment && <span className="text-muted-foreground">“{sent.comment}”</span>}
          </div>
        </div>
      </Panel>
    );
  }

  return (
    <Panel>
      {header}
      <div className="flex flex-col gap-1.5">
        <label htmlFor={`decision-comment-${applicationId}`} className="flex items-baseline justify-between gap-2">
          <span className="text-sm font-medium">Тайлбар</span>
          <span className="text-xs text-muted-foreground">Татгалзах, нэмэлт мэдээлэл хүсэхэд заавал</span>
        </label>
        <Textarea
          id={`decision-comment-${applicationId}`}
          className="min-h-20"
          placeholder="Шийдвэрийн үндэслэл…"
          value={comment}
          disabled={pending !== null}
          aria-invalid={error ? true : undefined}
          onChange={(e) => {
            setComment(e.target.value);
            if (error) setError(null);
          }}
        />
        {error && <p className="text-xs text-destructive">{error}</p>}
      </div>

      {pending ? (
        <div
          role="alertdialog"
          aria-label="Шийдвэр баталгаажуулах"
          className="flex flex-col gap-3 rounded-lg border bg-muted/40 p-3"
        >
          <div className="flex gap-2 text-sm">
            <AlertTriangleIcon className="mt-0.5 size-4 shrink-0 text-amber-600 dark:text-amber-400" />
            <span>
              Хүсэлт <b className="tabular-nums">#{applicationId}</b>-д <b>“{DECISIONS[pending]}”</b> шийдвэр бүртгэх
              гэж байна. Энэ үйлдлийг буцаах боломжгүй.
              {comment.trim() && <span className="mt-1 block text-muted-foreground">“{comment.trim()}”</span>}
            </span>
          </div>
          <div className="flex flex-wrap justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => setPending(null)}>
              Буцах
            </Button>
            <Button
              type="button"
              autoFocus
              disabled={isStreaming}
              onClick={confirm}
              className={OPTIONS[pending].solid || undefined}
            >
              Баталгаажуулах
            </Button>
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap gap-2">
          {ORDER.map((decision) => {
            const o = OPTIONS[decision];
            const primary = decision === recommendation;
            return (
              <Button
                key={decision}
                type="button"
                size="lg"
                variant={primary ? "default" : "outline"}
                disabled={isStreaming}
                onClick={() => choose(decision)}
                className={cn(primary ? o.solid : o.outline)}
              >
                <o.icon data-icon="inline-start" />
                {DECISIONS[decision]}
              </Button>
            );
          })}
        </div>
      )}
    </Panel>
  );
}

export const DecisionPanel = defineComponent({
  name: "DecisionPanel",
  description:
    'Approve / Reject / Request-more-info for one application, with a comment box and a confirm step. recommendation is your suggested decision based on the score; it is shown as the primary button. The user\'s confirmed choice comes back to you as a message with context {action: "record_decision", application_id, decision, comment}; then call record_decision.',
  props: z.object({
    applicationId: z.number(),
    recommendation: z.enum(["approve", "reject", "request_info"]).optional(),
  }),
  component: ({ props }) => (
    <DecisionPanelView applicationId={props.applicationId} recommendation={props.recommendation} />
  ),
});
