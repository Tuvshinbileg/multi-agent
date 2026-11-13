"use client";

import { BuiltinActionType, type ActionEvent } from "@openuidev/react-lang";
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import {
  ActivityIcon,
  ArrowUpIcon,
  BarChart3Icon,
  CalendarSearchIcon,
  DatabaseIcon,
  FilePlus2Icon,
  FileSpreadsheetIcon,
  GaugeIcon,
  MessageCircleQuestionIcon,
  SearchIcon,
  SparklesIcon,
  SquarePenIcon,
  TrendingUpIcon,
  type LucideIcon,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { StatusPill } from "@/components/ui/status-pill";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { cn } from "@/lib/utils";
import { TopBar } from "@/components/layout/TopBar";
import { useCaseContext } from "@/components/cases/case-context";
import {
  ATTACH_STATEMENT,
  FOCUS_DOCUMENT,
  RAISE_ALERTS,
  REQUEST_ADVICE,
  SUBMIT_APPLICATION,
  type AttachStatementParams,
  type FocusDocumentParams,
  type RaiseAlertsParams,
  type RequestAdviceParams,
  type SubmitApplicationParams,
} from "@/lib/los/actions";
import { USE_MOCK, requestAdvice, streamChat, submitApplication } from "@/lib/los/api";
import { caseQuestions } from "@/lib/los/case-questions";
import { INFO_SOURCES, LOAN_TYPES, formatMNT } from "@/lib/los/domain";
import { AdvicePanel, type AdviceItem } from "./AdvicePanel";
import { AssistantMessage } from "./AssistantMessage";

type Message =
  | { id: string; role: "user"; display: string }
  | { id: string; role: "assistant"; content: string; tools: string[]; isStreaming: boolean; error?: string };

interface Suggestion {
  /** Chip text. */
  text: string;
  /** What is sent, when it differs from the chip. */
  question?: string;
  icon: LucideIcon;
  /** Icon tint only; the chip text stays in the text colour. */
  tint: string;
}

const SUGGESTIONS: Suggestion[] = [
  { text: "Шинэ зээлийн хүсэлт бөглөх", icon: FilePlus2Icon, tint: "text-blue-600" },
  { text: "Энэ долоо хоногийн хянагдаагүй хүсэлтүүд", icon: CalendarSearchIcon, tint: "text-amber-600" },
  { text: "#1023 хүсэлтийг үнэл", icon: GaugeIcon, tint: "text-violet-600" },
  { text: "Сүүлийн 6 сарын олголт ба NPL", icon: BarChart3Icon, tint: "text-emerald-600" },
  { text: "Регистрээр зээл хайх", icon: SearchIcon, tint: "text-sky-600" },
  { text: "Мэдээлэл татах (ЗМС, ХУР)", icon: DatabaseIcon, tint: "text-teal-600" },
  { text: "#1040 хүсэлтийн явц", icon: ActivityIcon, tint: "text-rose-600" },
  { text: "Дансны хуулга оруулж шинжлэх", icon: FileSpreadsheetIcon, tint: "text-orange-600" },
];

/**
 * Starters for a case thread: questions the case's own data raises first (an income gap, an overdue
 * ЗМС loan, a weak score factor), then the next steps it is missing.
 */
function caseSuggestions(id: number, ctx: ReturnType<typeof useCaseContext>): Suggestion[] {
  const fromData: Suggestion[] = ctx
    ? caseQuestions({
        caseId: id,
        declaredIncome: ctx.declaredIncome,
        statements: ctx.statements,
        info: ctx.applicant?.info ?? {},
        assessment: ctx.assessment,
      })
        .slice(0, 3)
        .map((q) => ({
          text: q.label,
          question: q.text,
          icon: MessageCircleQuestionIcon,
          tint: q.urgent ? "text-amber-600" : "text-violet-600",
        }))
    : [];
  const info = ctx?.applicant?.info ?? {};
  const missing = (["zms", "khur"] as const).filter((src) => !info[src]);
  const steps: (Suggestion | false)[] = [
    !ctx?.assessment && { text: `#${id} хүсэлтийг үнэл`, icon: GaugeIcon, tint: "text-violet-600" },
    missing.length > 0 && {
      text: `Мэдээлэл татах (${missing.map((src) => INFO_SOURCES[src].label).join(", ")})`,
      icon: DatabaseIcon,
      tint: "text-teal-600",
    },
    !ctx?.statements.length && {
      text: `#${id} дансны хуулга оруулж шинжлэх`,
      icon: FileSpreadsheetIcon,
      tint: "text-orange-600",
    },
    !!ctx?.statements.length && { text: "Орлого орж ирсэн хэсгийг харуул", icon: TrendingUpIcon, tint: "text-emerald-600" },
    { text: `#${id} хүсэлтийн явц`, icon: ActivityIcon, tint: "text-rose-600" },
  ];
  return [...fromData, ...steps.filter((x): x is Suggestion => !!x)].slice(0, 6);
}

const noopSubscribe = () => () => {};
/** Time-of-day greeting. Client-only (the server has no idea of the viewer's clock). */
function useGreeting() {
  return useSyncExternalStore(
    noopSubscribe,
    () => {
      const h = new Date().getHours();
      return h >= 5 && h < 12 ? "Өглөөний мэнд" : h >= 12 && h < 18 ? "Өдрийн мэнд" : "Оройн мэнд";
    },
    () => "Сайн байна уу",
  );
}

/** Case threads survive switching between cases (client-side navigation only). */
const caseThreads = new Map<number, { threadId: string; messages: Message[]; advice: AdviceItem[] }>();

/** What the model sees for a click: the label plus any form values and hidden context. */
function toModelMessage(event: ActionEvent): string {
  const lines = [`User clicked: ${event.humanFriendlyMessage}`];
  if (event.formState && Object.keys(event.formState).length > 0)
    lines.push(`Form values: ${JSON.stringify(event.formState)}`);
  const context = (event.params as { context?: unknown } | undefined)?.context;
  if (context !== undefined) lines.push(`Context: ${JSON.stringify(context)}`);
  return lines.join("\n");
}

export interface ChatProps {
  /** Scopes the thread to one loan application: stable thread_id and case context for the model. */
  caseId?: number;
  /** "sidecar" is the narrow right-hand panel of a case workspace. */
  variant?: "page" | "sidecar";
}

export function Chat({ caseId, variant = "page" }: ChatProps) {
  const sidecar = variant === "sidecar";
  const caseCtx = useCaseContext();
  const addAlerts = caseCtx?.addAlerts;
  const setFocus = caseCtx?.setFocus;
  const setAssessment = caseCtx?.setAssessment;
  const setProgress = caseCtx?.setProgress;
  const attachStatement = caseCtx?.attachStatement;
  const cached = caseId != null ? caseThreads.get(caseId) : undefined;
  const threadId = useRef<string | null>(cached?.threadId ?? (caseId != null ? `case-${caseId}` : null));
  // A reply that was still streaming when the user left the case can't resume; close it off.
  const [messages, setMessages] = useState<Message[]>(() =>
    (cached?.messages ?? []).map((m) =>
      m.role === "assistant" && m.isStreaming ? { ...m, isStreaming: false, error: "Хариу тасалдсан." } : m,
    ),
  );
  const [input, setInput] = useState("");
  const [advice, setAdvice] = useState<AdviceItem[]>(cached?.advice ?? []);
  // Small screens (and the sidecar) show the advice panel as an overlay; large pages show it beside the chat.
  const [adviceOpen, setAdviceOpen] = useState(false);
  const busy = messages.some((m) => m.role === "assistant" && m.isStreaming);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length]);

  useEffect(() => {
    if (caseId != null) caseThreads.set(caseId, { threadId: threadId.current!, messages, advice });
  }, [caseId, messages, advice]);

  const send = useCallback(
    async ({ display, content: text }: { display: string; content: string }) => {
      // Appended (not prepended) so an id the user types explicitly is still the first one the model sees.
      const content = caseId != null ? `${text}\n\n(Идэвхтэй кейс: #${caseId})` : text;
      threadId.current ??= crypto.randomUUID();
      const thread_id = threadId.current;
      const assistantId = crypto.randomUUID();
      setMessages((prev) => [
        ...prev,
        { id: crypto.randomUUID(), role: "user", display },
        { id: assistantId, role: "assistant", content: "", tools: [], isStreaming: true },
      ]);
      const update = (fn: (m: Extract<Message, { role: "assistant" }>) => Partial<Message>) =>
        setMessages((prev) =>
          prev.map((m) => (m.id === assistantId && m.role === "assistant" ? ({ ...m, ...fn(m) } as Message) : m)),
        );

      try {
        for await (const event of streamChat({ thread_id, message: content })) {
          if (event.type === "text") update((m) => ({ content: m.content + event.delta }));
          else if (event.type === "tool") update((m) => ({ tools: [...m.tools, event.name] }));
          else if (event.type === "alert") addAlerts?.([event.alert]);
          else if (event.type === "focus") setFocus?.(event.focus);
          else if (event.type === "assessment") setAssessment?.(event.assessment);
          else if (event.type === "progress") setProgress?.(event.progress);
          else if (event.type === "error") update(() => ({ error: event.message }));
        }
      } catch {
        update(() => ({ error: "Сервертэй холбогдож чадсангүй." }));
      } finally {
        update(() => ({ isStreaming: false }));
      }
    },
    [caseId, addAlerts, setFocus, setAssessment, setProgress],
  );

  /** Advice on fetched data goes to the side panel, not into the chat thread. */
  const getAdvice = useCallback(async ({ title, request }: RequestAdviceParams) => {
    const id = crypto.randomUUID();
    setAdvice((prev) => [{ id, title, status: "loading" }, ...prev]);
    // Wide pages already show the panel docked beside the chat.
    if (sidecar || !window.matchMedia("(min-width: 1024px)").matches) setAdviceOpen(true);
    const res = await requestAdvice(request);
    setAdvice((prev) =>
      prev.map((a) =>
        a.id !== id ? a : res.ok ? { ...a, status: "done", advice: res.data } : { ...a, status: "error", error: res.error },
      ),
    );
  }, [sidecar]);

  const onAction = useCallback(
    async (event: ActionEvent) => {
      if ((event.type as string) === ATTACH_STATEMENT) {
        attachStatement?.((event.params as unknown as AttachStatementParams).analysis);
        return;
      }
      if ((event.type as string) === FOCUS_DOCUMENT) {
        setFocus?.(event.params as unknown as FocusDocumentParams);
        return;
      }
      if ((event.type as string) === RAISE_ALERTS) {
        addAlerts?.((event.params as unknown as RaiseAlertsParams).alerts);
        return;
      }
      if ((event.type as string) === REQUEST_ADVICE) {
        getAdvice(event.params as unknown as RequestAdviceParams);
        return;
      }
      // Loan application form: values go straight to the API; the model only gets a summary.
      if ((event.type as string) === SUBMIT_APPLICATION) {
        const { values, onResult } = event.params as unknown as SubmitApplicationParams;
        const result = await submitApplication(values);
        onResult(result);
        if (result.ok) {
          const a = result.application;
          const summary = `Хүсэлт #${a.id} хүлээн авлаа, төрөл: ${LOAN_TYPES[a.loan_type]?.label ?? a.loan_type}, дүн: ${formatMNT(a.amount)}, хугацаа: ${a.term_months} сар`;
          send({ display: summary, content: summary });
        }
        return;
      }
      if (event.type === BuiltinActionType.ContinueConversation) {
        send({ display: event.humanFriendlyMessage, content: toModelMessage(event) });
      } else if (event.type === BuiltinActionType.OpenUrl) {
        window.open(String(event.params?.url), "_blank", "noopener,noreferrer");
      }
    },
    [send, getAdvice, addAlerts, attachStatement, setFocus],
  );

  // Questions queued from the workspace (e.g. an alert's "Чатаар асуух") go out once the chat is idle.
  const question = caseCtx?.question;
  const clearQuestion = caseCtx?.clearQuestion;
  useEffect(() => {
    if (!question || busy) return;
    // Deferred so a StrictMode re-run (cleanup + effect) still sends exactly once.
    const t = setTimeout(() => {
      clearQuestion?.();
      send(question);
    });
    return () => clearTimeout(t);
  }, [question, busy, clearQuestion, send]);

  const submitInput = (e?: React.FormEvent) => {
    e?.preventDefault();
    const text = input.trim();
    if (!text || busy) return;
    setInput("");
    send({ display: text, content: text });
  };

  /** Fresh thread: a new thread_id so the backend starts without the old history. */
  const newChat = () => {
    threadId.current = caseId != null ? `case-${caseId}-${crypto.randomUUID().slice(0, 8)}` : null;
    setMessages([]);
    setAdvice([]);
    setAdviceOpen(false);
  };

  const greeting = useGreeting();

  const headerActions = (
    <>
      {USE_MOCK && (
        <StatusPill tone="warning" dot={false}>
          Mock горим
        </StatusPill>
      )}
      {advice.length > 0 && (
        <Button
          variant="outline"
          size="sm"
          className={sidecar ? undefined : "lg:hidden"}
          onClick={() => setAdviceOpen(true)}
        >
          <SparklesIcon data-icon="inline-start" />
          {sidecar ? advice.length : `AI зөвлөгөө (${advice.length})`}
        </Button>
      )}
      <Button
        variant="ghost"
        size="icon-sm"
        title="Шинэ чат"
        aria-label="Шинэ чат"
        disabled={busy || (messages.length === 0 && advice.length === 0)}
        onClick={newChat}
      >
        <SquarePenIcon />
      </Button>
    </>
  );

  return (
    <div className="flex h-full flex-col bg-surface">
      {sidecar ? (
        <header className="flex h-14 shrink-0 items-center justify-between gap-2 border-b bg-background px-4">
          <div className="flex items-center gap-2">
            <SparklesIcon className="size-4 text-blue-600" />
            <h2 className="text-sm font-semibold">AI туслах</h2>
            {caseId != null && (
              <Badge variant="secondary" className="tabular-nums">
                #{caseId}
              </Badge>
            )}
          </div>
          <div className="flex items-center gap-2">{headerActions}</div>
        </header>
      ) : (
        <TopBar crumbs={[{ label: "AI туслах" }]} actions={headerActions} />
      )}

      <div className="flex min-h-0 flex-1">
        <div className="flex min-w-0 flex-1 flex-col">
          <main className="flex-1 overflow-y-auto">
            <div className="mx-auto flex min-h-full max-w-3xl flex-col gap-6 px-4 py-6">
              {messages.length === 0 && (
                <div className="my-auto flex flex-col items-center gap-5 py-8 text-center">
                  <div className="flex flex-col items-center gap-3">
                    <span className="flex size-11 items-center justify-center rounded-full border bg-background shadow-xs">
                      <SparklesIcon className="size-5 text-amber-500" />
                    </span>
                    <div className="flex flex-col gap-1">
                      <h2 className={sidecar ? "text-lg font-semibold" : "text-2xl font-semibold tracking-tight"}>
                        {greeting}!
                      </h2>
                      <p className="text-sm text-muted-foreground">
                        {caseId != null
                          ? `#${caseId} кейсийн талаар юу ч асууж болно.`
                          : "Зээлийн хүсэлт бөглөх, хянах, шийдвэр гаргахад туслана."}
                      </p>
                    </div>
                  </div>
                  <div className={cn("flex flex-wrap justify-center gap-2", sidecar ? "max-w-sm" : "max-w-2xl")}>
                    {(caseId != null ? caseSuggestions(caseId, caseCtx) : SUGGESTIONS).map(({ text, question, icon: Icon, tint }) => (
                      <button
                        key={text}
                        type="button"
                        title={question}
                        onClick={() => send({ display: question ?? text, content: question ?? text })}
                        className="inline-flex min-h-8 items-center gap-1.5 rounded-lg border bg-background px-3 py-1.5 text-left text-xs font-medium shadow-xs transition-colors hover:bg-muted"
                      >
                        <Icon className={cn("size-3.5 shrink-0", tint)} />
                        {text}
                      </button>
                    ))}
                  </div>
                  <p className="text-[11px] text-muted-foreground">Бүх дата зохиомол (synthetic) demo дата.</p>
                </div>
              )}
              {messages.map((m) =>
                m.role === "user" ? (
                  <div key={m.id} className="flex justify-end">
                    <div className="max-w-[80%] whitespace-pre-wrap rounded-2xl rounded-br-sm border bg-background px-4 py-2 text-sm shadow-xs">
                      {m.display}
                    </div>
                  </div>
                ) : (
                  <AssistantMessage
                    key={m.id}
                    content={m.content}
                    tools={m.tools}
                    isStreaming={m.isStreaming}
                    error={m.error}
                    onAction={onAction}
                  />
                ),
              )}
              <div ref={bottomRef} />
            </div>
          </main>

          <form onSubmit={submitInput} className="px-4 pt-1 pb-4">
            <div className="mx-auto flex max-w-3xl flex-col rounded-xl border bg-background shadow-xs transition-colors focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/30">
              <textarea
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                    e.preventDefault();
                    submitInput();
                  }
                }}
                rows={1}
                aria-label="Асуулт"
                placeholder={caseId != null ? `#${caseId} кейсийн талаар асуух…` : "Юугаар туслах вэ?"}
                className="field-sizing-content max-h-40 min-h-12 resize-none bg-transparent px-3.5 pt-3 text-sm outline-none placeholder:text-muted-foreground"
              />
              <div className="flex items-center justify-between gap-2 px-2.5 pb-2.5">
                <span className="hidden text-[11px] text-muted-foreground sm:inline">
                  <kbd className="font-sans font-medium">Enter</kbd> илгээх · <kbd className="font-sans font-medium">Shift+Enter</kbd> шинэ мөр
                </span>
                <Button
                  type="submit"
                  size="icon-sm"
                  aria-label="Илгээх"
                  disabled={busy || !input.trim()}
                  className="ml-auto bg-blue-600 text-white hover:bg-blue-700"
                >
                  <ArrowUpIcon />
                </Button>
              </div>
            </div>
          </form>
        </div>

        {advice.length > 0 && !sidecar && (
          <aside className="hidden w-[380px] shrink-0 border-l bg-background lg:block">
            <AdvicePanel items={advice} onRemove={(id) => setAdvice((prev) => prev.filter((a) => a.id !== id))} />
          </aside>
        )}
      </div>

      <Sheet open={advice.length > 0 && adviceOpen} onOpenChange={setAdviceOpen}>
        <SheetContent className="w-full gap-0 p-0 sm:max-w-sm" showCloseButton={false}>
          <SheetTitle className="sr-only">AI зөвлөгөө</SheetTitle>
          <AdvicePanel
            items={advice}
            onRemove={(id) => setAdvice((prev) => prev.filter((a) => a.id !== id))}
            onClose={() => setAdviceOpen(false)}
          />
        </SheetContent>
      </Sheet>
    </div>
  );
}
