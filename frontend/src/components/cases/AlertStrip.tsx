"use client";

import { useState } from "react";
import {
  AlertTriangleIcon,
  CheckIcon,
  ChevronDownIcon,
  DatabaseIcon,
  InfoIcon,
  MessageSquareIcon,
  XCircleIcon,
} from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ALERT_SEVERITY_ORDER, type AlertResolution, type AlertSeverity } from "@/lib/los/domain";
import { cn } from "@/lib/utils";
import { APPLICANT_TABS } from "@/lib/los/domain";
import { openApplicantTab } from "./ApplicantSection";
import { useCaseContext, type TrackedAlert } from "./case-context";

const SEVERITY: Record<AlertSeverity, { icon: React.ReactNode; className: string; label: string }> = {
  danger: {
    icon: <XCircleIcon className="text-red-600" />,
    className: "border-l-4 border-l-red-500",
    label: "Эрсдэлтэй",
  },
  warning: {
    icon: <AlertTriangleIcon className="text-amber-600" />,
    className: "border-l-4 border-l-amber-500",
    label: "Анхаарах",
  },
  info: { icon: <InfoIcon className="text-sky-600" />, className: "border-l-4 border-l-sky-500", label: "Мэдээлэл" },
};

const SOURCE: Record<TrackedAlert["source"], string> = { rule: "Дүрэм", statement: "Хуулга", agent: "AI" };
const ACTION: Record<AlertResolution["action"], string> = { acknowledged: "Хүлээн зөвшөөрсөн", dismissed: "Хэрэгсэхгүй" };

const bySeverity = (a: TrackedAlert, b: TrackedAlert) =>
  ALERT_SEVERITY_ORDER[a.severity] - ALERT_SEVERITY_ORDER[b.severity];

function AlertItem({ alert }: { alert: TrackedAlert }) {
  const ctx = useCaseContext()!;
  const [why, setWhy] = useState(false);
  const [action, setAction] = useState<AlertResolution["action"] | null>(null);
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const s = SEVERITY[alert.severity];

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!action || !reason.trim()) return;
    setSaving(true);
    setError(null);
    const ok = await ctx.resolve(alert.id, action, reason.trim());
    setSaving(false);
    if (!ok) setError("Хадгалж чадсангүй. Дахин оролдоно уу.");
  };

  const askChat = () => {
    const facts = [alert.detail, ...(alert.evidence ?? [])].filter(Boolean).join("; ");
    ctx.ask({
      display: `"${alert.title}" анхааруулгыг тайлбарлана уу`,
      content: `Анхааруулга: "${alert.title}" (${facts}). Үүний шалтгаан, эрсдэлийг тайлбарлаж, юуг шалгахыг зөвлөнө үү.`,
    });
  };

  return (
    <Alert className={s.className}>
      {s.icon}
      <AlertTitle className="flex flex-wrap items-center gap-2">
        {alert.title}
        <Badge variant="secondary" className="font-normal">
          {SOURCE[alert.source]}
        </Badge>
      </AlertTitle>
      <AlertDescription className="flex flex-col gap-2">
        {alert.detail && <p>{alert.detail}</p>}
        {why && alert.evidence?.length ? (
          <ul className="list-disc pl-4 tabular-nums">
            {alert.evidence.map((e) => (
              <li key={e}>{e}</li>
            ))}
          </ul>
        ) : null}

        {action ? (
          <form onSubmit={submit} className="flex flex-col gap-2 sm:flex-row">
            <Input
              autoFocus
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder={action === "acknowledged" ? "Яагаад хүлээн зөвшөөрч байгаа вэ?" : "Яагаад хэрэгсэхгүй вэ?"}
              aria-label="Шалтгаан"
              className="h-8 flex-1"
            />
            <div className="flex gap-2">
              <Button type="submit" size="sm" disabled={saving || !reason.trim()}>
                {ACTION[action]}
              </Button>
              <Button type="button" size="sm" variant="ghost" onClick={() => setAction(null)}>
                Болих
              </Button>
            </div>
          </form>
        ) : (
          <div className="flex flex-wrap gap-1">
            {alert.evidence?.length || alert.focus ? (
              <Button
                size="xs"
                variant="ghost"
                onClick={() => {
                  // Also points the document viewer at the lines behind the alert.
                  if (!why && alert.focus) ctx.setFocus(alert.focus);
                  setWhy((v) => !v);
                }}
                aria-expanded={why}
              >
                <ChevronDownIcon data-icon="inline-start" className={cn("transition-transform", why && "rotate-180")} />
                Яагаад?
              </Button>
            ) : null}
            {alert.applicant_tab && (
              <Button size="xs" variant="ghost" onClick={() => openApplicantTab(alert.applicant_tab!)}>
                <DatabaseIcon data-icon="inline-start" />
                {APPLICANT_TABS[alert.applicant_tab]} харах
              </Button>
            )}
            <Button size="xs" variant="ghost" onClick={askChat}>
              <MessageSquareIcon data-icon="inline-start" />
              Чатаар асуух
            </Button>
            <Button size="xs" variant="ghost" onClick={() => setAction("acknowledged")}>
              <CheckIcon data-icon="inline-start" />
              Хүлээн зөвшөөрөх
            </Button>
            <Button size="xs" variant="ghost" onClick={() => setAction("dismissed")}>
              Хэрэгсэхгүй
            </Button>
          </div>
        )}
        {error && <p className="text-destructive">{error}</p>}
      </AlertDescription>
    </Alert>
  );
}

/** Smart alerts for the case: rule engine, statement flags and AI-raised signals, worst first. */
export function AlertStrip() {
  const ctx = useCaseContext();
  const [showResolved, setShowResolved] = useState(false);
  if (!ctx) return null;

  const open = ctx.alerts.filter((a) => !a.resolution).sort(bySeverity);
  const resolved = ctx.alerts.filter((a) => a.resolution);

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between gap-2">
        <CardTitle>Анхааруулга</CardTitle>
        <AlertCounts />
      </CardHeader>
      <CardContent className="flex flex-col gap-2">
        {open.length === 0 && <p className="text-sm text-muted-foreground">Нээлттэй анхааруулга алга.</p>}
        {open.map((a) => (
          <AlertItem key={a.id} alert={a} />
        ))}

        {resolved.length > 0 && (
          <div className="flex flex-col gap-1 pt-1">
            <Button
              size="sm"
              variant="ghost"
              className="self-start text-muted-foreground"
              onClick={() => setShowResolved((v) => !v)}
              aria-expanded={showResolved}
            >
              <ChevronDownIcon data-icon="inline-start" className={cn("transition-transform", showResolved && "rotate-180")} />
              Шийдвэрлэсэн ({resolved.length})
            </Button>
            {showResolved && (
              <ul className="flex flex-col gap-1 text-sm">
                {resolved.map((a) => (
                  <li key={a.id} className="flex flex-wrap items-baseline gap-x-2 rounded-md bg-muted/60 px-3 py-2">
                    <span className="font-medium">{a.title}</span>
                    <span className="text-muted-foreground">
                      · {ACTION[a.resolution!.action]}: {a.resolution!.reason} ·{" "}
                      {new Date(a.resolution!.at).toLocaleString("mn-MN", { dateStyle: "short", timeStyle: "short" })}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

/** Open alert counts by severity, for the case header and the strip title. */
export function AlertCounts() {
  const ctx = useCaseContext();
  if (!ctx) return null;
  const open = ctx.alerts.filter((a) => !a.resolution);
  return (
    <span className="flex gap-1">
      {(["danger", "warning", "info"] as const).map((sev) => {
        const n = open.filter((a) => a.severity === sev).length;
        return n ? (
          <Badge key={sev} variant="outline" className="gap-1 tabular-nums" title={SEVERITY[sev].label}>
            <span className="[&>svg]:size-3">{SEVERITY[sev].icon}</span>
            {n}
          </Badge>
        ) : null;
      })}
    </span>
  );
}
