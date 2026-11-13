// Canned OpenUI Lang responses for the mock backend, chosen by keyword.
// They show what the real agent should produce after its tool calls.
import {
  DECISIONS,
  LOAN_TYPES,
  formatMNT,
  type CaseAssessment,
  type CaseProgress,
  type Decision,
  type DocFocus,
  type SmartAlert,
} from "@/lib/los/domain";
import { QUESTION_PHRASES, factorQuestion, incomeQuestion, sourceQuestions } from "@/lib/los/case-questions";
import { mockAssessment } from "./assessments";
import { caseQuestionReply } from "./case-answers";
import { buildProgress, getProgress, positionAfterDecision } from "./progress";
import { APPLICATIONS, PORTFOLIO, WEEK_START, findApplication } from "./data";

export interface MockReply {
  tools: string[];
  program: string;
  /** Risk signals the agent raises alongside its reply (streamed as {"type":"alert"} events). */
  alerts?: SmartAlert[];
  /** Statement lines the agent highlights in the document viewer ({"type":"focus"} event). */
  focus?: DocFocus;
  /** The case's review step, shown on the case page ({"type":"progress"} event). */
  progress?: CaseProgress;
  /** A fresh evaluation, pinned to the case ({"type":"assessment"} event). */
  assessment?: CaseAssessment;
  /** A decision record_decision stored; the route attaches it to the case's assessment. */
  recorded?: { application_id: number; decision: Decision; comment?: string };
}

const s = (value: string) => JSON.stringify(value);

/** LoanProgress statement plus its event rows, from a case's progress record. */
function progressProgram(name: string, applicant: string | null, p: CaseProgress) {
  const events = p.events.map((e, i) => {
    const fields = [`step: ${s(e.step)}`, e.date && `date: ${s(e.date)}`, e.note && `note: ${s(e.note)}`];
    return `${name}e${i} = {${fields.filter(Boolean).join(", ")}}`;
  });
  const refs = events.map((_, i) => `${name}e${i}`).join(", ");
  return [
    `${name} = LoanProgress(${p.application_id}, ${s(p.current_step)}, ${s(p.state)}, ${applicant ? s(applicant) : "null"}, [${refs}])`,
    ...events,
  ].join("\n");
}

function welcome(): MockReply {
  return {
    tools: [],
    program: `root = Stack([intro, actions])
intro = Card([CardHeader("Сайн байна уу! Би LOS туслах.", "Зээлийн хүсэлт бөглөх, хянах, шийдвэр гаргахад тусална."), hint])
hint = TextContent("Доорх товчоор эхлэх эсвэл асуултаа бичнэ үү. (Mock горим — бүх дата зохиомол.)", "small")
actions = Buttons([b1, b2, b3, b4, b5, b6, b7, b8], "column")
b1 = Button("Шинэ зээлийн хүсэлт бөглөх", @ToAssistant("Шинэ зээлийн хүсэлт бөглөх"), "secondary")
b2 = Button("Энэ долоо хоногийн хянагдаагүй хүсэлтүүд", @ToAssistant("Энэ долоо хоногийн хянагдаагүй хүсэлтүүд"), "secondary")
b3 = Button("#1023 хүсэлтийг үнэл", @ToAssistant("#1023 хүсэлтийг үнэл"), "secondary")
b4 = Button("Сүүлийн 6 сарын олголт ба NPL", @ToAssistant("Сүүлийн 6 сарын олголт ба NPL"), "secondary")
b5 = Button("Регистрээр зээл хайх", @ToAssistant("Регистрээр зээл хайх"), "secondary")
b6 = Button("Мэдээлэл татах (ЗМС, ХУР)", @ToAssistant("Мэдээлэл татах"), "secondary")
b7 = Button("#1040 хүсэлтийн явц", @ToAssistant("#1040 хүсэлтийн явц"), "secondary")
b8 = Button("Дансны хуулга оруулж шинжлэх", @ToAssistant("Дансны хуулга шинжлэх"), "secondary")`,
  };
}

function newApplicationForm(): MockReply {
  return {
    tools: [],
    program: `root = Stack([intro, form])
intro = TextContent("Харилцагчийн мэдээллийг доорх маягтад бөглөнө үү. Регистрийн дугаар зөвхөн системд хадгалагдах бөгөөд надад дамжихгүй.")
form = LoanApplicationForm()`,
  };
}

function loanLookup(): MockReply {
  return {
    tools: [],
    program: `root = Stack([intro, lookup])
intro = TextContent("Харилцагчийн регистрийн дугаарыг доор оруулж зээлийн мэдээллийг харна уу. Регистр надад дамжихгүй.")
lookup = LoanLookup()`,
  };
}

function infoFetch(source?: "zms" | "khur"): MockReply {
  return {
    tools: [],
    program: `root = Stack([intro, fetcher])
intro = TextContent("Эх сурвалжаа сонгоод харилцагчийн регистрийн дугаарыг оруулна уу. Регистр болон татсан мэдээлэл надад дамжихгүй.")
fetcher = InfoFetch(${source ? `null, ${s(source)}` : ""})`,
  };
}

function statementUpload(id?: number): MockReply {
  return {
    tools: [],
    program: `root = Stack([intro, upload])
intro = TextContent("Харилцагчийн банкыг сонгоод сүүлийн 6 сарын дансны хуулгын PDF-ийг оруулж шинжилгээг эхлүүлнэ үү.")
upload = BankStatementUpload(${id ? id : ""})`,
  };
}

function statementAnalyzed(message: string): MockReply {
  const text = message.replace(/^User clicked: /, "").split("\n")[0];
  const id = text.match(/#(\d+)/)?.[1];
  const money = (re: RegExp) => Number(text.match(re)?.[1]?.replace(/\D/g, "") ?? 0);
  const inflow = money(/дундаж орлого ([\d,\s]+)/);
  const outflow = money(/дундаж зарлага ([\d,\s]+)/);
  const loans = money(/зээлийн төлөлт ([\d,\s]+)/);
  const free = inflow - outflow;
  const ok = inflow > 0 && free > 0 && loans / inflow < 0.3;
  const note = ok
    ? `Сарын дундаж орлого ${formatMNT(inflow)}, зарлага ${formatMNT(outflow)} — сард ${formatMNT(free)} чөлөөт мөнгө үлддэг. Бусад зээлийн төлөлт орлогын ${Math.round((loans / inflow) * 100)}% тул эргэн төлөх чадвар хангалттай харагдаж байна.`
    : `Орлого ${formatMNT(inflow)}, зарлага ${formatMNT(outflow)}, бусад зээлийн төлөлт ${formatMNT(loans)}/сар — чөлөөт мөнгөн урсгал бага тул эргэн төлөх чадварыг анхааралтай үнэлэх шаардлагатай.`;
  const alerts: SmartAlert[] = ok
    ? []
    : [
        {
          id: `agent-cashflow-${id ?? "statement"}`,
          severity: "warning",
          title: "Дансны хуулгаар мөнгөн урсгал сул",
          detail: "Эргэн төлөх чадварыг нэмэлт баримтаар баталгаажуулна уу.",
          evidence: [
            `Сарын дундаж орлого: ${formatMNT(inflow)}`,
            `Сарын дундаж зарлага: ${formatMNT(outflow)}`,
            `Бусад зээлийн төлөлт: ${formatMNT(loans)}/сар`,
          ],
          source: "agent",
        },
      ];
  return {
    alerts,
    tools: ["get_statement_analysis"],
    program: `root = Stack([ok, note${id ? ", next" : ""}])
ok = Callout(${s(ok ? "success" : "warning")}, "Дансны хуулгын шинжилгээ", ${s(ok ? "Мөнгөн урсгал тогтвортой" : "Мөнгөн урсгал сул")})
note = TextContent(${s(note)})${
      id
        ? `\nnext = Buttons([evalBtn, progBtn])
evalBtn = Button("Хүсэлтийг үнэлэх", @ToAssistant(${s(`#${id} хүсэлтийг үнэл`)}), "primary")
progBtn = Button("Явцыг харах", @ToAssistant(${s(`#${id} хүсэлтийн явц`)}), "secondary")`
        : ""
    }`,
  };
}

function submitted(message: string): MockReply {
  const id = Number(message.match(/#(\d+)/)?.[1] ?? 0);
  const today = new Date().toISOString().slice(0, 10);
  return {
    tools: [],
    program: `root = Stack([ok, progress, next])
ok = Callout("success", "Хүсэлт бүртгэгдлээ", ${s(message.replace(/^User clicked: /, ""))})
${progressProgram("progress", null, buildProgress(id, { step: "data_fetch", state: "active" }, today))}
next = Buttons([fetchBtn, evalBtn])
fetchBtn = Button("Мэдээлэл татах (ЗМС, ХУР)", @ToAssistant("Мэдээлэл татах"), "primary")
evalBtn = Button("Энэ хүсэлтийг үнэлэх", @ToAssistant(${s(`#${id} хүсэлтийг үнэл`)}), "secondary")`,
  };
}

function progress(id: number): MockReply {
  const a = { ...findApplication(id), id };
  const p = getProgress(id) ?? buildProgress(id, { step: "data_fetch", state: "active" }, a.submittedAt);
  const next =
    p.current_step === "data_fetch"
      ? `next = Buttons([nb])\nnb = Button("Мэдээлэл татах (ЗМС, ХУР)", @ToAssistant("Мэдээлэл татах"), "primary")`
      : p.current_step === "analysis"
        ? `next = Buttons([nb, sb])\nnb = Button("Хүсэлтийг үнэлэх", @ToAssistant(${s(`#${id} хүсэлтийг үнэл`)}), "primary")\nsb = Button("Дансны хуулга оруулах", @ToAssistant(${s(`#${id} хүсэлтийн дансны хуулга шинжлэх`)}), "secondary")`
        : null;
  return {
    progress: p,
    tools: ["get_application"],
    program: `root = Stack([progress${next ? ", next" : ""}])
${progressProgram("progress", a.applicant, p)}${next ? `\n${next}` : ""}`,
  };
}

function pendingTable(): MockReply {
  const rows = APPLICATIONS.filter(
    (a) => (a.status === "new" || a.status === "in_review") && a.submittedAt >= WEEK_START,
  ).sort((a, b) => b.submittedAt.localeCompare(a.submittedAt));
  const rowLines = rows
    .map(
      (a, i) =>
        `r${i} = {id: ${a.id}, applicant: ${s(a.applicant)}, loanType: ${s(a.loanType)}, amount: ${a.amount}, status: ${s(a.status)}, submittedAt: ${s(a.submittedAt)}}`,
    )
    .join("\n");
  return {
    tools: ["search_applications"],
    program: `root = Stack([table, summary])
table = ApplicationTable("Энэ долоо хоногийн хянагдаагүй хүсэлтүүд", [${rows.map((_, i) => `r${i}`).join(", ")}], ${s(`${WEEK_START} – өнөөдөр · ${rows.length} хүсэлт · дугаар дээр дарж кейсийг нээнэ`)})
summary = TextContent(${s(`Нийт ${rows.length} хүсэлт хянагдаагүй байна. Нийт дүн ${formatMNT(rows.reduce((t, a) => t + a.amount, 0))}.`)}, "small")
${rowLines}`,
  };
}

function evaluate(id: number): MockReply {
  const a = { ...findApplication(id), id };
  const assessment = mockAssessment(a);
  const sc = { ...assessment, riskLevel: assessment.risk_level };
  const factorLines = sc.factors
    .map((f, i) => `f${i} = {label: ${s(f.label)}, impact: ${s(f.impact)}, detail: ${s(f.detail ?? "")}}`)
    .join("\n");
  const alerts: SmartAlert[] =
    sc.riskLevel !== "low"
      ? [
          {
            id: `agent-score-${id}`,
            severity: sc.riskLevel === "high" ? "danger" : "warning",
            title:
              sc.riskLevel === "high"
                ? `Скор өндөр эрсдэлтэй: ${sc.score}`
                : `Скор дунд эрсдэлтэй: ${sc.score}, нэмэлт баримт хэрэгтэй`,
            detail: `AI "${DECISIONS[sc.recommendation]}" гэж санал болгож байна. Эцсийн шийдвэрийг та гаргана.`,
            evidence: sc.factors.filter((f) => f.impact === "negative").map((f) => `${f.label}: ${f.detail}`),
            source: "agent",
          },
        ]
      : [];
  return {
    alerts,
    assessment,
    tools: ["get_application", "get_applicant_history", "calculate_score"],
    program: `root = Stack([header, row, note, decision])
header = CardHeader(${s(`Хүсэлт #${id} — ${LOAN_TYPES[a.loanType].label} зээл`)}, ${s(`${formatMNT(a.amount)} · ${a.termMonths} сар · ${a.submittedAt}`)})
row = Stack([applicant, score], "row", "m", "stretch", "start", true)
applicant = ApplicantCard(${s(a.applicant)}, ${s(a.registerMasked)}, ${s(a.phone)}, ${s(a.employmentType)}, ${a.monthlyIncome}, ${s(a.customerSince)}, ${a.activeLoans}, ${a.overdueLoans})
score = ScoreCard(${id}, ${sc.score}, ${s(sc.riskLevel)}, [${sc.factors.map((_, i) => `f${i}`).join(", ")}], ${sc.dti})
note = TextContent(${s(assessment.summary)})
decision = DecisionPanel(${id}, ${s(sc.recommendation)})
${factorLines}`,
  };
}

function decisionRecorded(ctx: { application_id: number; decision: Decision; comment?: string }): MockReply {
  const tone = ctx.decision === "approve" ? "success" : ctx.decision === "reject" ? "error" : "info";
  const a = findApplication(ctx.application_id);
  const p = buildProgress(ctx.application_id, positionAfterDecision(ctx.decision, ctx.comment), a.submittedAt);
  return {
    recorded: ctx,
    progress: p,
    tools: ["record_decision"],
    program: `root = Stack([ok, details, progress])
${progressProgram("progress", a.applicant, p)}
ok = Callout(${s(tone)}, "Шийдвэр бүртгэгдлээ", ${s(`Хүсэлт #${ctx.application_id}: ${DECISIONS[ctx.decision]}`)})
details = EntityList([d1, d2, d3, d4], "default")
d1 = {left: "Хүсэлт", right: ${s(`#${ctx.application_id}`)}}
d2 = {left: "Шийдвэр", right: ${s(DECISIONS[ctx.decision])}}
d3 = {left: "Тайлбар", right: ${s(ctx.comment || "—")}}
d4 = {left: "Бүртгэсэн", right: ${s(new Date().toISOString().slice(0, 16).replace("T", " "))}}`,
  };
}

function portfolio(): MockReply {
  const p = PORTFOLIO;
  const total = p.disbursedMln.reduce((t, v) => t + v, 0);
  const count = p.counts.reduce((t, v) => t + v, 0);
  const npl = p.nplPct[p.nplPct.length - 1];
  const nplDelta = Math.round((npl - p.nplPct[0]) * 10) / 10;
  return {
    tools: ["get_portfolio_stats"],
    program: `root = Stack([kpiHeader, kpis, chart])
kpiHeader = InlineHeader("Сүүлийн 6 сар", ${s(`${p.months[0]} – ${p.months[p.months.length - 1]}`)})
kpis = SnippetCardBlock([k1, k2, k3])
k1 = SnippetCardItem("disbursed", k1l, BoldText("number", ${s(`${total.toLocaleString("en-US")} сая₮`)}))
k1l = IconText(Icon("banknote", "finance"), "neutral", "m", "Нийт олголт", "6 сар", false, "horizontal")
k2 = SnippetCardItem("count", k2l, BoldText("number", ${s(count.toLocaleString("en-US"))}))
k2l = IconText(Icon("file-check", "documents"), "neutral", "m", "Олгосон зээл", "тоо", false, "horizontal")
k3 = SnippetCardItem("npl", k3l, BoldText("number", ${s(`${npl}%`)}, ${s(`${nplDelta}%`)}, "metric"))
k3l = IconText(Icon("triangle-alert", "status"), "neutral", "m", "NPL хувь", "сүүлийн сар", false, "horizontal")
chart = PortfolioChart(${JSON.stringify(p.months)}, ${JSON.stringify(p.disbursedMln)}, ${JSON.stringify(p.counts)}, ${JSON.stringify(p.nplPct)})`,
  };
}

/** "Орлого орж ирсэн хэсгийг харуул" and the like: highlight statement lines, cite them in the answer. */
const FOCUS_TOPICS: { re: RegExp; focus: DocFocus }[] = [
  { re: /бэлэн|atm/, focus: { label: "Бэлэн мөнгөний таталт", categories: ["Бэлэн мөнгө"] } },
  { re: /зээлийн төлөлт/, focus: { label: "Бусад зээлийн төлөлт", categories: ["Зээлийн төлөлт"] } },
  { re: /мөрийтэй|бооцоо/, focus: { label: "Мөрийтэй тоглоомын гүйлгээ", categories: ["Мөрийтэй тоглоом"] } },
  { re: /цалин/, focus: { label: "Цалингийн орлого", categories: ["Цалин"] } },
  { re: /орлого/, focus: { label: "Орлогын гүйлгээ", direction: "in" } },
  { re: /зарлага/, focus: { label: "Зарлагын гүйлгээ", direction: "out" } },
];

function focusStatement(m: string): MockReply | null {
  if (!/харуул|тодруул/.test(m)) return null;
  const topic = FOCUS_TOPICS.find((t) => t.re.test(m));
  if (!topic) return null;
  const f = topic.focus;
  const args = [s(f.label), f.direction ? s(f.direction) : "null", f.categories ? JSON.stringify(f.categories) : "null"];
  return {
    tools: ["get_statement_transactions"],
    focus: f,
    program: `root = Stack([note, ref])
note = TextContent(${s(`Дансны хуулгаас "${f.label}"-г баримт бичгийн хэсэгт тодруулж харууллаа. Дахин харах бол доорх холбоос дээр дарна уу.`)})
ref = DocRef(${args.join(", ")})`,
  };
}

function alertExplain(message: string): MockReply {
  const title = message.match(/Анхааруулга: "([^"]+)"/)?.[1] ?? "Анхааруулга";
  const facts = message.match(/\(([^)]*)\)/)?.[1] ?? "";
  return {
    tools: ["get_application", "get_applicant_history"],
    program: `root = Stack([c, why, next])
c = Callout("warning", ${s(title)}, "Энэ дохио зээлийн эргэн төлөлтөд нөлөөлж болзошгүй.")
why = TextContent(${s(`Үндэслэл: ${facts || "дэлгэрэнгүй мэдээлэл алга"}.`)})
next = TextContent("Шалгах зүйл: ЗМС-ийн дэлгэрэнгүй тайлан, сүүлийн 6 сарын орлогын тодорхойлолт, харилцагчийн тайлбар. Үндэслэлтэй бол анхааруулгыг шалтгаантай нь хүлээн зөвшөөрнө үү.")`,
  };
}

export function pickReply(message: string): MockReply {
  const ctxMatch = message.match(/Context: (\{.*\})/);
  if (ctxMatch) {
    try {
      const ctx = JSON.parse(ctxMatch[1]);
      if (ctx.action === "record_decision") return decisionRecorded(ctx);
    } catch {
      // fall through to keyword matching
    }
  }
  const m = message.toLowerCase();
  if (message.startsWith("Анхааруулга:")) return alertExplain(message);
  // Prepared questions about the case's own data (case page "AI-аас асуух" buttons, chat starters).
  const answered = caseQuestionReply(message);
  if (answered) return answered;
  const focused = focusStatement(m);
  if (focused) return focused;
  if (m.includes("хүлээн авлаа")) return submitted(message);
  if (m.includes("хуулгын шинжилгээ дууссан")) return statementAnalyzed(message);
  if (/хуулга/.test(m)) {
    const statementFor = message.match(/#(\d{3,})/)?.[1];
    return statementUpload(statementFor ? Number(statementFor) : undefined);
  }
  const id = message.match(/#?(\d{4})/)?.[1];
  if (id && /явц|алхам|шат|хаана/.test(m)) return progress(Number(id));
  if (id && /үнэл|дэлгэрэнгүй|харуул/.test(m)) return evaluate(Number(id));
  if (/мэдээлэл тат|змс|(^|\s)хур/.test(m)) {
    // Preselect a source only when exactly one is named ("Мэдээлэл татах (ЗМС, ХУР)" names both).
    const zms = /змс/.test(m);
    const khur = /(^|[\s(,])хур/.test(m);
    return infoFetch(zms !== khur ? (zms ? "zms" : "khur") : undefined);
  }
  if (/регистр/.test(m)) return loanLookup();
  if (/шинэ.*хүсэлт|бөглө/.test(m)) return newApplicationForm();
  if (/хянагдаагүй|долоо хоног|хүсэлтүүд|жагсаалт/.test(m)) return pendingTable();
  if (/олголт|npl|портфел/.test(m)) return portfolio();
  return welcome();
}

/** Every reply, for the parse check script. */
export function allReplies(): Record<string, MockReply> {
  return {
    welcome: welcome(),
    form: newApplicationForm(),
    lookup: loanLookup(),
    infoFetch: infoFetch(),
    infoFetchZms: infoFetch("zms"),
    submitted: submitted("Хүсэлт #1121 хүлээн авлаа, төрөл: Хэрэглээний, дүн: 5,000,000₮"),
    statement: statementUpload(),
    statementFor: statementUpload(1040),
    statementDone: statementAnalyzed(
      "User clicked: Дансны хуулгын шинжилгээ дууссан (хүсэлт #1040), Хаан банк, 2026-05-01 – 2026-10-31, дундаж орлого 3,120,000₮, дундаж зарлага 2,480,000₮, цалин 2,700,000₮, бусад зээлийн төлөлт 350,000₮/сар",
    ),
    table: pendingTable(),
    progressNew: progress(1023),
    progressWaiting: progress(1040),
    progressRejected: progress(1012),
    progressDone: progress(958),
    decisionReject: decisionRecorded({ application_id: 1040, decision: "reject", comment: "DTI өндөр" }),
    evaluate: evaluate(1023),
    evaluateRisky: evaluate(1040),
    decision: decisionRecorded({ application_id: 1023, decision: "approve", comment: "Бүх шалгуур хангасан" }),
    portfolio: portfolio(),
    focusIncome: focusStatement("орлого орж ирсэн хэсгийг харуул")!,
    focusCash: focusStatement("бэлэн мөнгөний таталтыг тодруул")!,
    askIncome: caseQuestionReply(incomeQuestion(1044).text)!,
    askZmsOverdue: caseQuestionReply(sourceQuestions(1040, "zms", { source: "zms", fetched_at: "", subject: { full_name: "", register_masked: "" }, summary: [{ label: "", value: "", tone: "danger" }], sections: [] })[0].text)!,
    askKhur: caseQuestionReply(`#1040: ${QUESTION_PHRASES.khurNoIncome}`)!,
    askFactorDti: caseQuestionReply(factorQuestion(1040, { label: "Өр/орлогын харьцаа", impact: "negative" }).text)!,
    askFactorIncome: caseQuestionReply(factorQuestion(1036, { label: "Орлого", impact: "negative" }).text)!,
    alertExplain: alertExplain('Анхааруулга: "DTI өндөр" (Сарын орлого: 2,200,000₮). Тайлбарлана уу.'),
  };
}
