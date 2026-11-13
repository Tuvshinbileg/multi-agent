"use client";

import { useIsStreaming, useTriggerAction } from "@openuidev/react-lang";
import { CheckIcon, SparklesIcon } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { REQUEST_ADVICE, type RequestAdviceParams } from "@/lib/los/actions";
import { cn } from "@/lib/utils";

/**
 * "AI зөвлөгөө авах" on already-fetched data. Fires REQUEST_ADVICE; the chat calls the advice API
 * and shows the answer in its side panel. Callers pass data with the name removed.
 */
export function AdviceButton({ params }: { params: RequestAdviceParams }) {
  const trigger = useTriggerAction();
  const isStreaming = useIsStreaming();
  const [requested, setRequested] = useState(false);

  return (
    <div className="flex flex-col gap-1">
      <Button
        type="button"
        size="lg"
        variant={requested ? "ghost" : "outline"}
        disabled={isStreaming || requested}
        onClick={() => {
          setRequested(true);
          trigger("AI зөвлөгөө авах", undefined, { type: REQUEST_ADVICE, params });
        }}
        // Secondary on purpose: it must not compete with a panel's main action (e.g. a decision).
        className={cn("self-start", !requested && "border-amber-500/30 hover:border-amber-500/50 hover:bg-amber-500/5")}
      >
        {requested ? (
          <CheckIcon data-icon="inline-start" className="text-emerald-600 dark:text-emerald-400" />
        ) : (
          <SparklesIcon data-icon="inline-start" className="text-amber-500" />
        )}
        {requested ? "Зөвлөгөө хажуугийн самбарт" : "AI зөвлөгөө авах"}
      </Button>
      {!requested && (
        <span className="text-xs text-muted-foreground">Нэр, регистрийг хасаад татсан мэдээллийг AI-д илгээнэ.</span>
      )}
    </div>
  );
}
