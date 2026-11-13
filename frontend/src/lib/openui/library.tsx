import { openuiLibrary } from "@openuidev/react-ui/genui-lib";
import { ApplicantCard } from "./components/ApplicantCard";
import { ApplicationTable } from "./components/ApplicationTable";
import { BankStatementUpload } from "./components/BankStatementUpload";
import { DecisionPanel } from "./components/DecisionPanel";
import { DocRef } from "./components/DocRef";
import { InfoFetch } from "./components/InfoFetch";
import { LoanApplicationForm } from "./components/LoanApplicationForm";
import { LoanLookup } from "./components/LoanLookup";
import { LoanProgress } from "./components/LoanProgress";
import { PortfolioChartBlock } from "./components/PortfolioChartBlock";
import { ScoreCard } from "./components/ScoreCard";

// Built-in OpenUI components (Stack, Card, Table, BarChart, ...) plus the LOS domain components.
// They go in Stack (children: any[]), so no extra slots are needed.
// `library` + `promptOptions` are what `npm run prompt:gen` reads to write the backend system prompt.
export const library = openuiLibrary.extend({
  components: {
    add: [LoanApplicationForm, LoanLookup, InfoFetch, LoanProgress, BankStatementUpload, ApplicantCard, ScoreCard, ApplicationTable, DecisionPanel, DocRef, PortfolioChartBlock],
  },
});

export { promptOptions } from "./prompt-options";
