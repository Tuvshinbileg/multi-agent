import type {
  AdviceRequest,
  ApplicationInput,
  CreatedApplication,
  DocFocus,
  FieldErrors,
  SmartAlert,
  StatementAnalysis,
} from "./domain";

/**
 * Custom action type fired by LoanApplicationForm through useTriggerAction's
 * `{ type, params }` form. The renderer passes it straight to the chat's onAction,
 * which POSTs the values to the API. The values never go to the model.
 */
export const SUBMIT_APPLICATION = "submit_application";

export type SubmitResult =
  | { ok: true; application: CreatedApplication }
  | { ok: false; errors: FieldErrors };

export interface SubmitApplicationParams {
  values: ApplicationInput;
  onResult: (result: SubmitResult) => void;
}

/**
 * Custom action fired by the "AI зөвлөгөө авах" buttons on fetched data (InfoFetch, BankStatementUpload).
 * The chat sends the request to the advice API and shows the answer in the side panel, not in the thread.
 */
export const REQUEST_ADVICE = "request_advice";

export interface RequestAdviceParams {
  /** Card title in the advice panel, e.g. "ЗМС · СХ****63". */
  title: string;
  request: AdviceRequest;
}

/**
 * Custom action fired by components that find risk signals client-side (e.g. BankStatementUpload flags).
 * The chat adds them to the case's alert strip; nothing goes to the model.
 */
export const RAISE_ALERTS = "raise_alerts";

export interface RaiseAlertsParams {
  alerts: SmartAlert[];
}

/** Fired by BankStatementUpload when an analysis finishes: the statement opens in the case's document viewer. */
export const ATTACH_STATEMENT = "attach_statement";

export interface AttachStatementParams {
  analysis: StatementAnalysis;
}

/** Fired by DocRef citations in chat answers: highlights the matching lines in the document viewer. */
export const FOCUS_DOCUMENT = "focus_document";

export type FocusDocumentParams = DocFocus;
