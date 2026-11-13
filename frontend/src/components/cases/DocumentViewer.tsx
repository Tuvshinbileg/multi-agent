"use client";

import { useEffect, useRef, useState } from "react";
import { FileSearchIcon, FileTextIcon, XIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { BANKS, formatMNT, matchesFocus, type DocFocus, type StatementAnalysis } from "@/lib/los/domain";
import { cn } from "@/lib/utils";
import { useCaseContext } from "./case-context";

function StatementView({ doc, focus }: { doc: StatementAnalysis; focus: DocFocus | null }) {
  const ctx = useCaseContext()!;
  const [onlyFocused, setOnlyFocused] = useState(false);
  const firstHit = useRef<HTMLTableRowElement>(null);

  const rows = [...doc.transactions].reverse(); // newest first
  const hits = new Set(focus ? rows.filter((t) => matchesFocus(t, focus)).map((t) => t.id) : []);
  const visible = focus && onlyFocused ? rows.filter((t) => hits.has(t.id)) : rows;
  const firstHitId = visible.find((t) => hits.has(t.id))?.id;

  // Bring the highlighted lines on screen whenever the focus changes (agent, citation or alert).
  useEffect(() => {
    firstHit.current?.scrollIntoView({ behavior: "smooth", block: "center" });
  }, [focus]);

  return (
    <div className="flex flex-col gap-3">
      <p className="text-xs text-muted-foreground">
        {doc.file_name} · {doc.period_from} – {doc.period_to} · {doc.transactions.length} гүйлгээ
      </p>

      {focus && (
        <div className="flex flex-wrap items-center gap-2 rounded-lg bg-amber-500/10 px-3 py-2 text-sm text-amber-900 ring-1 ring-amber-500/25 dark:text-amber-200">
          <FileSearchIcon className="size-4 shrink-0" />
          <span className="min-w-0 flex-1">
            Тодруулсан: <b>{focus.label}</b> · {hits.size ? `${hits.size} гүйлгээ` : "тохирох гүйлгээ олдсонгүй"}
          </span>
          {hits.size > 0 && (
            <Button size="xs" variant="outline" onClick={() => setOnlyFocused((v) => !v)} aria-pressed={onlyFocused}>
              {onlyFocused ? "Бүгдийг харуулах" : "Зөвхөн тодруулсныг"}
            </Button>
          )}
          <Button size="icon-xs" variant="ghost" onClick={() => ctx.setFocus(null)} aria-label="Тодруулга арилгах">
            <XIcon />
          </Button>
        </div>
      )}

      <div className="max-h-[28rem] overflow-y-auto rounded-lg ring-1 ring-foreground/10">
        <Table>
          <TableHeader className="sticky top-0 z-10 bg-card">
            <TableRow>
              <TableHead>Огноо</TableHead>
              <TableHead>Гүйлгээний утга</TableHead>
              <TableHead className="text-right">Дүн</TableHead>
              <TableHead className="hidden text-right sm:table-cell">Үлдэгдэл</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {visible.map((t) => {
              const hit = hits.has(t.id);
              return (
                <TableRow
                  key={t.id}
                  ref={t.id === firstHitId ? firstHit : undefined}
                  data-state={hit ? "selected" : undefined}
                  className={cn(hit && "bg-amber-500/12 hover:bg-amber-500/18 data-[state=selected]:bg-amber-500/12")}
                >
                  <TableCell className="tabular-nums">{t.date}</TableCell>
                  <TableCell>
                    <div className="flex flex-col">
                      <span>{t.description}</span>
                      <span className="text-xs text-muted-foreground">{t.category}</span>
                    </div>
                  </TableCell>
                  <TableCell
                    className={cn("text-right tabular-nums", t.amount > 0 ? "text-emerald-700 dark:text-emerald-400" : "text-foreground")}
                  >
                    {t.amount > 0 ? "+" : "−"}
                    {formatMNT(Math.abs(t.amount))}
                  </TableCell>
                  <TableCell className="hidden text-right text-muted-foreground tabular-nums sm:table-cell">
                    {formatMNT(t.balance)}
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}

/** The case's documents (bank statements for now). The agent and alerts point into them via focus. */
export function DocumentViewer() {
  const ctx = useCaseContext();
  const [tab, setTab] = useState<string | undefined>();
  const [seenFocus, setSeenFocus] = useState(ctx?.focus ?? null);
  // A focus aimed at a specific statement switches to its tab (state adjusted during render, no effect).
  if (ctx && ctx.focus !== seenFocus) {
    setSeenFocus(ctx.focus);
    if (ctx.focus?.doc) setTab(ctx.focus.doc);
  }
  if (!ctx) return null;

  const { statements, focus } = ctx;
  const active = statements.find((d) => d.id === tab)?.id ?? statements[0]?.id;
  // A focus without a doc id means the latest statement.
  const focusFor = (id: string) => (focus && (focus.doc ?? statements[0]?.id) === id ? focus : null);

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <FileTextIcon className="size-4" />
          Баримт бичиг
        </CardTitle>
        <CardDescription>Дансны хуулга. AI болон анхааруулга холбогдох гүйлгээг энд тодруулна.</CardDescription>
      </CardHeader>
      <CardContent>
        {statements.length === 0 ? (
          <div className="flex flex-col items-start gap-3 text-sm text-muted-foreground">
            <p>
              {focus
                ? `"${focus.label}"-г харуулах гэсэн ч энэ кейст дансны хуулга оруулаагүй байна.`
                : "Дансны хуулга оруулаагүй байна."}
            </p>
            <Button
              size="sm"
              variant="outline"
              onClick={() => ctx.ask({ display: "Дансны хуулга оруулж шинжлэх", content: "Дансны хуулга оруулж шинжлэх" })}
            >
              Хуулга оруулах
            </Button>
          </div>
        ) : (
          <Tabs value={active} onValueChange={setTab}>
            {statements.length > 1 && (
              <TabsList>
                {statements.map((d) => (
                  <TabsTrigger key={d.id} value={d.id}>
                    {BANKS[d.bank]} · {d.period_to.slice(0, 7)}
                  </TabsTrigger>
                ))}
              </TabsList>
            )}
            {statements.map((d) => (
              <TabsContent key={d.id} value={d.id}>
                <StatementView doc={d} focus={focusFor(d.id)} />
              </TabsContent>
            ))}
          </Tabs>
        )}
      </CardContent>
    </Card>
  );
}
