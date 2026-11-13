"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import {
  fetchCaseAlerts,
  fetchCaseApplicant,
  fetchCaseAssessment,
  fetchCaseProgress,
  fetchCaseStatements,
  resolveAlert,
} from "@/lib/los/api";
import type {
  AlertResolution,
  CaseApplicant,
  CaseAssessment,
  CaseProgress,
  DocFocus,
  InfoFetchResult,
  SmartAlert,
  StatementAnalysis,
  TrackedAlert,
} from "@/lib/los/domain";

export type { TrackedAlert };

interface CaseContextValue {
  caseId: number;
  /** Monthly income the applicant declared, for the income cross-check and the questions it raises. */
  declaredIncome: number;
  /** False on a first visit until the case's stored records have loaded (the page shows its skeleton). */
  ready: boolean;
  alerts: TrackedAlert[];
  /** Adds new signals; an id already on the case is kept as is (with its resolution). */
  addAlerts: (alerts: SmartAlert[]) => void;
  resolve: (id: string, action: AlertResolution["action"], reason: string) => Promise<boolean>;
  /** Queues a question for the sidecar chat ({display} in the thread, {content} to the model). */
  ask: (q: { display: string; content: string }) => void;
  question: { display: string; content: string } | null;
  clearQuestion: () => void;
  /** Documents open in the viewer, newest first. */
  statements: StatementAnalysis[];
  attachStatement: (analysis: StatementAnalysis) => void;
  /** What the viewer highlights; set by the agent, a DocRef citation or an alert's "Яагаад?". */
  focus: DocFocus | null;
  setFocus: (focus: DocFocus | null) => void;
  /** The AI's latest evaluation; undefined while it loads, null when the case was never evaluated. */
  assessment: CaseAssessment | null | undefined;
  /** Pins an assessment from the chat stream; ignores one for another application. */
  setAssessment: (assessment: CaseAssessment) => void;
  /** Where the case is in the review flow; undefined while it loads, null if unknown. */
  progress: CaseProgress | null | undefined;
  /** Moves the case to a new step (chat stream); ignores one for another application. */
  setProgress: (progress: CaseProgress) => void;
  /** Other applications and saved ЗМС / ХУР data; undefined while it loads, null if it failed. */
  applicant: CaseApplicant | null | undefined;
  /** Keeps a fresh ЗМС / ХУР pull on the case (from the Зээлдэгч card or the chat's InfoFetch). */
  setInfo: (result: InfoFetchResult) => void;
}

const CaseContext = createContext<CaseContextValue | null>(null);

/** Null outside a case workspace (e.g. the standalone /ai chat). */
export const useCaseContext = () => useContext(CaseContext);

/** Alerts and documents survive switching between cases (client-side navigation only). */
const caseCache = new Map<
  number,
  {
    alerts: TrackedAlert[];
    statements: StatementAnalysis[];
    assessment: CaseAssessment | null | undefined;
    progress: CaseProgress | null | undefined;
    applicant: CaseApplicant | null | undefined;
  }
>();

export function CaseProvider({
  caseId,
  declaredIncome,
  onAsk,
  children,
}: {
  caseId: number;
  declaredIncome: number;
  /** Called when something asks the chat a question, so a hidden chat can be opened. */
  onAsk?: () => void;
  children: React.ReactNode;
}) {
  // First visit to a case this session: hold the page skeleton until every stored record has answered.
  // A revisit renders from the cache at once and refreshes in place.
  const [ready, setReady] = useState(() => caseCache.has(caseId));

  const [alerts, setAlerts] = useState<TrackedAlert[]>(() => caseCache.get(caseId)?.alerts ?? []);
  const [statements, setStatements] = useState<StatementAnalysis[]>(() => caseCache.get(caseId)?.statements ?? []);
  const [question, setQuestion] = useState<CaseContextValue["question"]>(null);
  const [focus, setFocus] = useState<DocFocus | null>(null);
  const [assessment, setAssessmentState] = useState<CaseAssessment | null | undefined>(
    () => caseCache.get(caseId)?.assessment,
  );

  const [progress, setProgressState] = useState<CaseProgress | null | undefined>(() => caseCache.get(caseId)?.progress);
  const setProgress = useCallback(
    (next: CaseProgress) => {
      if (next.application_id === caseId) setProgressState(next);
    },
    [caseId],
  );

  const [applicant, setApplicant] = useState<CaseApplicant | null | undefined>(() => caseCache.get(caseId)?.applicant);
  const setInfo = useCallback(
    (result: InfoFetchResult) => {
      if (result.application_id !== caseId) return;
      setApplicant((prev) =>
        prev
          ? { ...prev, info: { ...prev.info, [result.source]: result } }
          : { application_id: caseId, history: [], info: { [result.source]: result } },
      );
    },
    [caseId],
  );

  // Statements the evaluation saw, when the backend doesn't say: whatever is on the case right now.
  const setAssessment = useCallback(
    (next: CaseAssessment) => {
      if (next.application_id !== caseId) return;
      setAssessmentState((prev) => {
        const sameRun = prev?.generated_at === next.generated_at;
        const statement_ids =
          next.statement_ids ?? (sameRun ? prev?.statement_ids : undefined) ?? statements.map((d) => d.id);
        return { ...next, statement_ids };
      });
    },
    [caseId, statements],
  );

  // A statement saved on another application (the chat can upload for any #id) stays off this case.
  const attachStatement = useCallback(
    (analysis: StatementAnalysis) => {
      if (analysis.application_id != null && analysis.application_id !== caseId) return;
      setStatements((prev) => (prev.some((d) => d.id === analysis.id) ? prev : [analysis, ...prev]));
    },
    [caseId],
  );

  const addAlerts = useCallback((incoming: SmartAlert[]) => {
    setAlerts((prev) => {
      const known = new Set(prev.map((a) => a.id));
      const fresh = incoming.filter((a) => !known.has(a.id));
      return fresh.length ? [...prev, ...fresh] : prev;
    });
  }, []);

  // Cached only once loaded, so leaving a case mid-load doesn't make the next visit skip the skeleton with half the data.
  useEffect(() => {
    if (ready) caseCache.set(caseId, { alerts, statements, assessment, progress, applicant });
  }, [ready, caseId, alerts, statements, assessment, progress, applicant]);

  // Everything stored on the case, merged with what this session already has.
  useEffect(() => {
    let cancelled = false;
    const guard =
      <T,>(apply: (v: T) => void) =>
      (v: T) => {
        if (!cancelled) apply(v);
      };
    Promise.allSettled([
      // A pull that landed while this was in flight is kept over the stored copy.
      fetchCaseApplicant(caseId).then(
        guard((stored) =>
          setApplicant((prev) => (stored ? { ...stored, info: { ...stored.info, ...prev?.info } } : (prev ?? null))),
        ),
      ),
      // The server is the source of truth (the chat stream saves before it emits); a cached step only fills a failed fetch.
      fetchCaseProgress(caseId).then(guard((stored) => setProgressState((prev) => stored ?? prev ?? null))),
      // An older assessment than what the chat already pinned is ignored.
      fetchCaseAssessment(caseId).then(
        guard((stored) => {
          if (!stored) return setAssessmentState((prev) => prev ?? null);
          setAssessmentState((prev) => {
            if (prev && prev.generated_at > stored.generated_at) return prev;
            const sameRun = prev?.generated_at === stored.generated_at;
            return { ...stored, statement_ids: stored.statement_ids ?? (sameRun ? prev?.statement_ids : undefined) };
          });
        }),
      ),
      // New ids are added; a resolution the server has (e.g. made before a reload) fills a local unresolved copy.
      fetchCaseAlerts(caseId).then(
        guard((stored) =>
          setAlerts((prev) => {
            const byId = new Map(stored.map((a) => [a.id, a]));
            const known = new Set(prev.map((a) => a.id));
            const merged = prev.map((a) => (!a.resolution && byId.get(a.id)?.resolution ? byId.get(a.id)! : a));
            return [...merged, ...stored.filter((a) => !known.has(a.id))];
          }),
        ),
      ),
      // Server order (newest first), then anything attached locally that it doesn't know yet.
      fetchCaseStatements(caseId).then(
        guard((stored) => {
          if (stored) setStatements((prev) => [...stored, ...prev.filter((d) => !stored.some((x) => x.id === d.id))]);
        }),
      ),
    ]).then(() => !cancelled && setReady(true));
    return () => {
      cancelled = true;
    };
  }, [caseId]);

  const resolve = useCallback<CaseContextValue["resolve"]>(
    async (id, action, reason) => {
      const alert = alerts.find((a) => a.id === id);
      if (!alert) return false;
      const resolution = { action, reason, at: new Date().toISOString() };
      const ok = await resolveAlert(caseId, alert, resolution);
      if (ok) setAlerts((prev) => prev.map((a) => (a.id === id ? { ...a, resolution } : a)));
      return ok;
    },
    [alerts, caseId],
  );

  const ask = useCallback<CaseContextValue["ask"]>(
    (q) => {
      setQuestion(q);
      onAsk?.();
    },
    [onAsk],
  );
  const clearQuestion = useCallback(() => setQuestion(null), []);

  const value = useMemo(
    () => ({
      caseId,
      declaredIncome,
      ready,
      alerts,
      addAlerts,
      resolve,
      ask,
      question,
      clearQuestion,
      statements,
      attachStatement,
      focus,
      setFocus,
      assessment,
      setAssessment,
      progress,
      setProgress,
      applicant,
      setInfo,
    }),
    [
      caseId,
      declaredIncome,
      ready,
      alerts,
      addAlerts,
      resolve,
      ask,
      question,
      clearQuestion,
      statements,
      attachStatement,
      focus,
      assessment,
      setAssessment,
      progress,
      setProgress,
      applicant,
      setInfo,
    ],
  );
  return <CaseContext.Provider value={value}>{children}</CaseContext.Provider>;
}
