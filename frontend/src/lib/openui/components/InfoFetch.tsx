"use client";

import { defineComponent } from "@openuidev/react-lang";
import { DatabaseIcon, DownloadIcon } from "lucide-react";
import { useState } from "react";
import { z } from "zod/v4";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Separator } from "@/components/ui/separator";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { fetchInfo } from "@/lib/los/api";
import {
  INFO_SOURCES,
  INFO_SOURCE_CODES,
  REGISTER_HINT,
  REGISTER_RE,
  type InfoFetchResult,
  type InfoSource,
} from "@/lib/los/domain";
import { useCaseContext } from "@/components/cases/case-context";
import { cn } from "@/lib/utils";
import { AdviceButton } from "./AdviceButton";
import { Badge, KeyValue, Panel, PanelHeader } from "./ui";

function InfoFetchView({ title, source: initialSource }: { title?: string; source?: InfoSource }) {
  const caseCtx = useCaseContext();
  const [source, setSource] = useState<InfoSource | null>(initialSource ?? null);
  const [registerNo, setRegisterNo] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<InfoFetchResult | null>(null);

  // The register number and the fetched data go straight between the UI and the LOS API, never to the model.
  const search = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!source) return;
    const value = registerNo.trim();
    if (!REGISTER_RE.test(value)) {
      setError(REGISTER_HINT);
      return;
    }
    setLoading(true);
    setError(null);
    setResult(null);
    const res = await fetchInfo(source, value, caseCtx?.caseId);
    setLoading(false);
    if (res.ok) {
      setResult(res.data);
      // Same person as the open case: it also shows in the case's Зээлдэгч card.
      caseCtx?.setInfo(res.data);
    } else setError(res.error);
  };

  const choose = (code: InfoSource) => {
    setSource(code);
    setResult(null);
    setError(null);
  };

  return (
    <Panel>
      <PanelHeader
        icon={DatabaseIcon}
        title={title ?? "Мэдээлэл татах"}
        subtitle="Эх сурвалжаа сонгоод регистрийн дугаараар хайна. Регистр туслахад дамжихгүй."
      />
      <div role="radiogroup" aria-label="Эх сурвалж" className="grid grid-cols-1 gap-2 @md:grid-cols-2">
        {INFO_SOURCE_CODES.map((code) => {
          const selected = source === code;
          return (
            <button
              key={code}
              type="button"
              role="radio"
              aria-checked={selected}
              onClick={() => choose(code)}
              className={cn(
                "flex flex-col items-start gap-0.5 rounded-lg border px-3 py-2.5 text-left transition-colors",
                selected
                  ? "border-blue-500 bg-blue-500/10 ring-1 ring-blue-500"
                  : "bg-background hover:border-blue-500/50 hover:bg-blue-500/5",
              )}
            >
              <span className="text-sm font-semibold">{INFO_SOURCES[code].label}</span>
              <span className="text-xs text-muted-foreground">{INFO_SOURCES[code].description}</span>
            </button>
          );
        })}
      </div>
      {source && (
        <form onSubmit={search} className="flex gap-2">
          <Input
            aria-label="Регистрийн дугаар"
            aria-invalid={error ? true : undefined}
            placeholder="УБ12345678"
            autoComplete="off"
            className="h-9 flex-1"
            value={registerNo}
            onChange={(e) => {
              setRegisterNo(e.target.value.toUpperCase());
              setError(null);
            }}
          />
          <Button type="submit" size="lg" disabled={loading || !registerNo.trim()}>
            <DownloadIcon data-icon="inline-start" />
            {loading ? "Татаж байна…" : `${INFO_SOURCES[source].label}-ээс татах`}
          </Button>
        </form>
      )}
      {error && (
        <Alert variant="destructive">
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}
      {result && <InfoResult result={result} />}
    </Panel>
  );
}

// Fields that identify the person rather than describe their credit; kept out of the advice request.
const PRIVATE_SUMMARY = new Set(["Оршин суугаа хаяг"]);
const PRIVATE_COLUMNS = new Set(["Улсын дугаар", "Хаяг"]);

/** The fetched data minus the name and identifying fields; birth date becomes age. */
function adviceData(result: InfoFetchResult) {
  const summary = result.summary
    .filter((s) => !PRIVATE_SUMMARY.has(s.label))
    .map((s) =>
      s.label === "Төрсөн огноо"
        ? { label: "Нас", value: String(new Date().getFullYear() - Number(s.value.slice(0, 4))) }
        : s,
    );
  const sections = result.sections.map((section) => {
    const keep = section.columns.map((c) => !PRIVATE_COLUMNS.has(c));
    return {
      ...section,
      columns: section.columns.filter((_, i) => keep[i]),
      rows: section.rows.map((row) => row.filter((_, i) => keep[i])),
    };
  });
  return { summary, sections };
}

/** Summary figures and section tables of a pull; shared with the case's Зээлдэгч card. */
export function InfoResultBody({ result }: { result: InfoFetchResult }) {
  return (
    <>
      <dl className="grid grid-cols-2 gap-3 @xl:grid-cols-4">
        {result.summary.map((s) => (
          <KeyValue key={s.label} label={s.label} value={s.tone ? <Badge tone={s.tone}>{s.value}</Badge> : s.value} />
        ))}
      </dl>
      {result.sections.map((section) => (
        <div key={section.title} className="flex flex-col gap-1">
          <h4 className="text-sm font-semibold">{section.title}</h4>
          {section.rows.length === 0 ? (
            <p className="text-sm text-muted-foreground">{section.empty ?? "Мэдээлэл алга."}</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  {section.columns.map((c) => (
                    <TableHead key={c}>{c}</TableHead>
                  ))}
                </TableRow>
              </TableHeader>
              <TableBody>
                {section.rows.map((row, i) => (
                  <TableRow key={i}>
                    {row.map((cell, j) => (
                      <TableCell key={j} className="tabular-nums">
                        {cell}
                      </TableCell>
                    ))}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </div>
      ))}
    </>
  );
}

function InfoResult({ result }: { result: InfoFetchResult }) {
  return (
    <>
      <Separator />
      <div className="flex flex-wrap items-start justify-between gap-2">
        <PanelHeader title={result.subject.full_name} subtitle={`Регистр: ${result.subject.register_masked}`} />
        <span className="text-xs text-muted-foreground">
          {INFO_SOURCES[result.source]?.label ?? result.source} · {result.fetched_at}
        </span>
      </div>
      <InfoResultBody result={result} />
      <AdviceButton
        key={`${result.source}-${result.fetched_at}-${result.subject.register_masked}`}
        params={{
          title: `${INFO_SOURCES[result.source]?.label ?? result.source} · ${result.subject.register_masked}`,
          request: { kind: result.source, subject: result.subject.register_masked, data: adviceData(result) },
        }}
      />
    </>
  );
}

export const InfoFetch = defineComponent({
  name: "InfoFetch",
  description:
    "Pull a person's data from an external source by register number: zms = Зээлийн мэдээллийн сан (credit bureau), khur = ХУР (state data exchange: civil, social insurance, vehicle, property records). The officer picks the source and types the register number; the request and the result go directly to the LOS API, not to you. Pass source only if the user named one. Never pass or ask for a register number.",
  props: z.object({
    title: z.string().optional(),
    source: z.enum(INFO_SOURCE_CODES).optional(),
  }),
  component: ({ props }) => <InfoFetchView title={props.title} source={props.source} />,
});
