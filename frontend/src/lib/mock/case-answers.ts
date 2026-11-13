// Mock answers to the questions in lib/los/case-questions.ts. Like the real agent should, they read the
// case's saved data server-side (nothing but "#id" and the topic comes in the message), compute the figures
// in code, and name where each figure came from.
import { QUESTION_PHRASES, incomeChecks } from "@/lib/los/case-questions";
import { BANKS, DTI_LIMIT, INFO_SOURCES, formatMNT, type InfoFetchResult, type InfoSource } from "@/lib/los/domain";
import { getAssessment, mockAssessment } from "./assessments";
import { getCaseInfo } from "./case-info";
import { getStatements } from "./case-records";
import { findApplication, type MockApplication } from "./data";
import type { MockReply } from "./scenarios";

const s = (value: string) => JSON.stringify(value);
const pct = (v: number) => `${Math.round(v * 10) / 10}%`;

/** The scoring model's monthly payment for the requested loan (same rule as mockScore). */
const payment = (a: MockApplication) => Math.round(((a.amount / a.termMonths) * 1.12) / 1000) * 1000;

const sourceLine = (parts: string[]) => `Эх сурвалж: ${parts.join(" · ")}`;
const infoSource = (r: InfoFetchResult) => `${INFO_SOURCES[r.source].label} (${r.fetched_at} татсан)`;

/** The data isn't on the case yet: say so and offer the pull instead of guessing. */
function notPulled(source: InfoSource): MockReply {
  return {
    tools: ["get_case_info"],
    program: `root = Stack([c, fetcher])
c = Callout("info", ${s(`${INFO_SOURCES[source].label} татаагүй байна`)}, "Энэ кейс дээр хадгалсан мэдээлэл алга тул дүгнэлт хийх боломжгүй. Эхлээд мэдээллээ татна уу.")
fetcher = InfoFetch(null, ${s(source)})`,
  };
}

function income(a: MockApplication): MockReply {
  const statements = getStatements(a.id);
  const info = getCaseInfo(a.id);
  const checks = incomeChecks(a.monthlyIncome, statements, info).filter((c) => c.value != null);
  const short = checks.filter((c) => c.short);
  const sources = [
    statements[0] && `Дансны хуулга (${BANKS[statements[0].bank]}, ${statements[0].period_from} – ${statements[0].period_to})`,
    info.khur && infoSource(info.khur),
  ].filter((x): x is string => !!x);
  if (short.length === 0)
    return {
      tools: ["get_case_statements", "get_case_info"],
      program: `root = Stack([c, src])
c = Callout("success", "Орлогын зөрүү алга", ${s(`Баталгаажсан орлого мэдүүлсэн ${formatMNT(a.monthlyIncome)}-тэй ±10%-д таарч байна.`)})
src = TextContent(${s(sourceLine(sources.length ? sources : ["кейс дээр баталгаажуулах эх сурвалж алга"]))}, "small")`,
    };
  const lowest = Math.min(...short.map((c) => c.value!));
  const gap = 1 - lowest / a.monthlyIncome;
  const pay = payment(a);
  const dtiDeclared = (pay / a.monthlyIncome) * 100;
  const dtiVerified = (pay / lowest) * 100;
  const lines = short.map((c) => `${c.label}: ${formatMNT(c.value!)}`).join(", ");
  return {
    tools: ["get_case_statements", "get_case_info", "calculate_dti"],
    program: `root = Stack([c, calc, why, next, src])
c = Callout("warning", ${s(`Баталгаажсан орлого мэдүүлснээс ${pct(gap * 100)} бага`)}, ${s(`Мэдүүлсэн ${formatMNT(a.monthlyIncome)}; ${lines}.`)})
calc = TextContent(${s(
      `Сарын төлбөр ≈ ${formatMNT(pay)}. Мэдүүлсэн орлогоор DTI ${pct(dtiDeclared)}, баталгаажсан ${formatMNT(lowest)}-өөр тооцвол ${pct(dtiVerified)} (хязгаар ${DTI_LIMIT}%).` +
        (dtiVerified >= DTI_LIMIT && dtiDeclared < DTI_LIMIT ? " Баталгаажсан орлогоор хязгаараас давж байна." : ""),
    )})
why = TextContent("Түгээмэл шалтгаан: урамшуулал, илүү цаг зэрэг НДШ-д бүртгэгдээгүй орлого, эсвэл өөр дансанд орж буй цалин. Аль нь болохыг баримтаар батлах шаардлагатай.")
next = TextContent("Шалгах: ажил олгогчийн цалингийн тодорхойлолт, нэмэлт орлогын баримт, өөр банкны дансны хуулга. Баталгаажихгүй бол баталгаажсан орлогоор шийдвэрлэхийг санал болгоно.")
src = TextContent(${s(sourceLine(sources))}, "small")`,
  };
}

/** Rows of a pull's section by title. */
const section = (r: InfoFetchResult, title: string) => r.sections.find((x) => x.title === title)?.rows ?? [];
const money = (cell: string) => Number(cell.replace(/\D/g, ""));

function zms(a: MockApplication, overdueFocus: boolean): MockReply {
  const r = getCaseInfo(a.id).zms;
  if (!r) return notPulled("zms");
  const active = section(r, "Идэвхтэй зээлүүд");
  const overdue = active.filter((row) => row[4] === "Хугацаа хэтэрсэн");
  const balance = active.reduce((t, row) => t + money(row[3]), 0);
  const existing = getStatements(a.id)[0]?.loan_payments;
  const pay = payment(a);
  const burden =
    existing != null
      ? `Хуулгаар одоогийн зээлийн төлөлт ${formatMNT(existing)}/сар. Шинэ зээлийн ≈${formatMNT(pay)}-тэй нийлбэл нийт өрийн дарамт ${pct(((existing + pay) / a.monthlyIncome) * 100)} (хязгаар ${DTI_LIMIT}%).`
      : `Одоогийн зээлийн сарын төлөлтийг хуулгаас тодорхойлох боломжгүй (хуулга алга). Шинэ зээлийн төлбөр ≈${formatMNT(pay)}/сар.`;
  const head =
    overdue.length > 0
      ? `Callout("error", ${s(`${overdue.length} зээл хугацаа хэтэрсэн`)}, ${s(overdue.map((row) => `${row[0]} — ${row[1]}, үлдэгдэл ${row[3]}`).join("; "))})`
      : `Callout("success", "Хугацаа хэтэрсэн зээлгүй", ${s(`${active.length} идэвхтэй зээл, нийт үлдэгдэл ${formatMNT(balance)}.`)})`;
  const impact =
    overdue.length > 0
      ? `Скорын загварт хугацаа хэтэрсэн зээл бүр −90 оноо (энэ кейст −${90 * overdue.length}). Энэ нь ${overdueFocus ? "шийдвэрт хамгийн их нөлөөлж буй хүчин зүйл" : "гол эрсдэл"}.`
      : "Төлөлтийн түүх скорт эерэгээр (+60) нөлөөлж байна.";
  const next =
    overdue.length > 0
      ? "Шалгах: хэтрэлтийн хоног ба одоо төлөгдсөн эсэх (тухайн банкны тодорхойлолт), зээлдэгчийн тайлбар. Төлөгдөөгүй бол нэмэлт мэдээлэл хүсэх эсвэл татгалзахыг санал болгоно."
      : "Нэмэлт шалгах зүйл алга.";
  return {
    tools: ["get_case_info", "get_case_statements"],
    program: `root = Stack([c, summary, burden, impact, next, src])
c = ${head}
summary = TextContent(${s(`Идэвхтэй ${active.length} зээл, нийт үлдэгдэл ${formatMNT(balance)}; хаагдсан ${section(r, "Хаагдсан зээлүүд").length}.`)})
burden = TextContent(${s(burden)})
impact = TextContent(${s(impact)})
next = TextContent(${s(next)})
src = TextContent(${s(sourceLine([infoSource(r), "скорын загварын дүрэм"]))}, "small")`,
  };
}

function khur(a: MockApplication): MockReply {
  const r = getCaseInfo(a.id).khur;
  if (!r) return notPulled("khur");
  const vehicles = section(r, "Тээврийн хэрэгсэл").length;
  const property = section(r, "Үл хөдлөх хөрөнгө").length;
  const assets =
    vehicles + property > 0
      ? `Бүртгэлтэй хөрөнгө: ${[property && `${property} үл хөдлөх`, vehicles && `${vehicles} тээврийн хэрэгсэл`].filter(Boolean).join(", ")}. Барьцаанд тооцох бол үнэлгээ шаардлагатай.`
      : "Бүртгэлтэй үл хөдлөх хөрөнгө, тээврийн хэрэгсэлгүй — барьцаагүй зээл гэж үзнэ.";
  const head =
    r.income != null
      ? `Callout(${r.income < a.monthlyIncome * 0.9 ? '"warning"' : '"success"'}, ${s(`НДШ-ээр баталгаажсан орлого ${formatMNT(r.income)}`)}, ${s(`Сүүлийн 6 сар тогтмол. Мэдүүлсэн ${formatMNT(a.monthlyIncome)}.`)})`
      : `Callout("warning", "НДШ-ийн мэдээлэлгүй", "Сүүлийн 6 сард шимтгэл төлөгдөөгүй тул ХУР орлогыг баталгаажуулахгүй.")`;
  const verify =
    r.income != null
      ? "Орлогын тогтвортой байдал хангалттай."
      : "Орлогыг баталгаажуулах: сүүлийн 6–12 сарын дансны хуулга (бизнесийн орлого орж буй данс), татварын тайлан эсвэл гэрээ, бизнесийн бүртгэлийн гэрчилгээ.";
  return {
    tools: ["get_case_info"],
    program: `root = Stack([c, verify, assets, fair, src])
c = ${head}
verify = TextContent(${s(verify)})
assets = TextContent(${s(assets)})
fair = TextContent("Төрсөн огноо, хүйс зэрэг мэдээллийг үнэлгээнд ашиглаагүй.", "small")
src = TextContent(${s(sourceLine([infoSource(r)]))}, "small")`,
  };
}

function factor(a: MockApplication, label: string): MockReply {
  const assessment = getAssessment(a.id) ?? mockAssessment(a);
  const f = assessment.factors.find((x) => x.label === label);
  if (!f)
    return {
      tools: ["get_assessment"],
      program: `root = Stack([c])
c = Callout("info", ${s(`"${label}" хүчин зүйл одоогийн үнэлгээнд алга`)}, "Үнэлгээ шинэчлэгдсэн байж магадгүй. Дахин үнэлж хамгийн сүүлийн хүчин зүйлсийг харна уу.")`,
    };
  if (f.impact === "positive")
    return {
      tools: ["get_assessment"],
      program: `root = Stack([c, src])
c = Callout("success", ${s(f.label)}, ${s(`${f.detail ?? ""} — скорт эерэг нөлөөтэй, анхаарах зүйлгүй.`)})
src = TextContent(${s(sourceLine(["скорын загварын хүчин зүйл"]))}, "small")`,
    };
  const pay = payment(a);
  const explain: Record<string, { why: string; check: string }> = {
    "Өр/орлогын харьцаа": {
      why: `Сарын төлбөр ≈ ${formatMNT(pay)} (${formatMNT(a.amount)} / ${a.termMonths} сар × 1.12), мэдүүлсэн орлого ${formatMNT(a.monthlyIncome)} → DTI ${assessment.dti}%. Хязгаар ${DTI_LIMIT}% тул скорт −120.`,
      check: `Хугацааг уртасгах эсвэл дүнг бууруулах боломж: DTI ${DTI_LIMIT}%-д багтах дээд дүн ≈ ${formatMNT(Math.floor(((a.monthlyIncome * DTI_LIMIT) / 100 / 1.12) * a.termMonths / 100_000) * 100_000)}.`,
    },
    "Төлөлтийн түүх": {
      why: `${a.overdueLoans} зээл хугацаа хэтэрсэн; хэтэрсэн зээл бүр скорт −90.`,
      check: "ЗМС-ийн дэлгэрэнгүй (хэтрэлтийн хоног, төлөгдсөн эсэх), зээлдэгчийн тайлбар.",
    },
    Орлого: {
      why: `Мэдүүлсэн орлого ${formatMNT(a.monthlyIncome)} нь загварын 2.5 сая₮-ийн босгоос бага тул эерэг оноо (+30) авсангүй.`,
      check: "Нэмэлт орлого (хамтран зээлдэгч, түрээс, бизнес) байгаа эсэх, баримтаар.",
    },
  };
  const e = explain[f.label] ?? { why: f.detail ?? "", check: "Холбогдох баримтыг шалгана уу." };
  return {
    tools: ["get_assessment", "get_application"],
    program: `root = Stack([c, why, check, src])
c = Callout("warning", ${s(f.label)}, ${s(f.detail ?? "")})
why = TextContent(${s(e.why)})
check = TextContent(${s(`Шалгах: ${e.check}`)})
src = TextContent(${s(sourceLine(["скорын загварын хүчин зүйл", "зээлийн хүсэлтийн мэдээлэл"]))}, "small")`,
  };
}

/** A prepared case question, answered from the case's saved data; null for any other message. */
export function caseQuestionReply(message: string): MockReply | null {
  const id = Number(message.match(/#(\d+)/)?.[1]);
  if (!id) return null;
  const a = { ...findApplication(id), id };
  if (message.includes(QUESTION_PHRASES.income)) return income(a);
  if (message.includes(QUESTION_PHRASES.zmsOverdue)) return zms(a, true);
  if (message.includes(QUESTION_PHRASES.zms)) return zms(a, false);
  if (message.includes(QUESTION_PHRASES.khurNoIncome) || message.includes(QUESTION_PHRASES.khur)) return khur(a);
  const label = message.match(new RegExp(`${QUESTION_PHRASES.factor}: "([^"]+)"`))?.[1];
  if (label) return factor(a, label);
  return null;
}
