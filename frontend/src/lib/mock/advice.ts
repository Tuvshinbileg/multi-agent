// Rule-based stand-in for the model's advice on fetched data. The real backend sends the same
// AdviceRequest to the LLM and asks for this Advice shape back.
import {
  formatMNT,
  type Advice,
  type AdviceRequest,
  type InfoFetchResult,
  type StatementAnalysis,
} from "@/lib/los/domain";

type Draft = Omit<Advice, "generated_at">;
type InfoData = Pick<InfoFetchResult, "summary" | "sections">;

const num = (v: string | undefined) => Number((v ?? "").replace(/\D/g, "")) || 0;
const summaryValue = (d: InfoData, label: string) => d.summary.find((s) => s.label === label)?.value;

function zmsAdvice(d: InfoData): Draft {
  const active = num(summaryValue(d, "Идэвхтэй зээл"));
  const overdue = num(summaryValue(d, "Хугацаа хэтэрсэн"));
  const balance = summaryValue(d, "Нийт үлдэгдэл") ?? "—";
  const closed = d.sections.find((s) => s.title === "Хаагдсан зээлүүд")?.rows.length ?? 0;
  const points: Draft["points"] = [
    overdue > 0
      ? { label: "Хугацаа хэтрэлт", detail: `${overdue} зээл хугацаа хэтэрсэн ангилалд байна.`, tone: "danger" }
      : { label: "Хугацаа хэтрэлт", detail: "Идэвхтэй зээлүүд бүгд хэвийн ангилалтай.", tone: "success" },
    active >= 2
      ? { label: "Зээлийн ачаалал", detail: `${active} идэвхтэй зээл, нийт үлдэгдэл ${balance}.`, tone: "warning" }
      : { label: "Зээлийн ачаалал", detail: `${active} идэвхтэй зээл, нийт үлдэгдэл ${balance}.`, tone: "success" },
  ];
  if (closed > 0) {
    points.push({ label: "Зээлийн түүх", detail: `${closed} зээлээ хугацаанд нь хаасан түүхтэй.`, tone: "success" });
  }
  if (overdue > 0) {
    return {
      verdict: "negative",
      headline: "Хугацаа хэтэрсэн зээлтэй — шинэ зээл олгох эрсдэл өндөр",
      summary:
        "ЗМС-д хугацаа хэтэрсэн зээл бүртгэлтэй байна. Энэ зээлийг барагдуулах хүртэл шинэ зээл олгохыг зөвлөхгүй, эсвэл нэмэлт барьцаа шаардана.",
      points,
      recommendations: [
        "Хугацаа хэтэрсэн шалтгааны тайлбар, төлөлтийн төлөвлөгөө авах",
        "Хэтэрсэн зээлийг барагдуулсны дараа дахин хянах",
        "Шаардлагатай бол нэмэлт барьцаа, батлан даагч шаардах",
      ],
    };
  }
  return {
    verdict: active >= 2 ? "caution" : "positive",
    headline: active >= 2 ? "Зээлийн түүх цэвэр, гэхдээ ачаалал анхаарах түвшинд" : "Зээлийн түүх цэвэр",
    summary:
      active >= 2
        ? "Хугацаа хэтрэлтгүй ч хэд хэдэн идэвхтэй зээлтэй тул шинэ зээлийн сарын төлөлтийг одоогийн төлөлтүүдтэй нийлүүлж DTI-г шалгана уу."
        : "ЗМС-ийн мэдээллээр зээлийн сахилга бат сайн. Орлогоо баталгаажуулсны дараа үнэлгээг үргэлжлүүлж болно.",
    points,
    recommendations: [
      "ХУР-аас НДШ-ийн мэдээлэл татаж орлогыг баталгаажуулах",
      "Нийт сарын төлөлтийг тооцож DTI шалгах",
    ],
  };
}

function khurAdvice(d: InfoData): Draft {
  const insurance = d.sections[0];
  const pensioner = insurance?.title.startsWith("Тэтгэвр");
  const months = insurance?.rows.length ?? 0;
  const vehicles = d.sections.find((s) => s.title === "Тээврийн хэрэгсэл")?.rows.length ?? 0;
  const property = d.sections.find((s) => s.title === "Үл хөдлөх хөрөнгө")?.rows.length ?? 0;
  const income = summaryValue(d, pensioner ? "Сарын тэтгэвэр" : "НДШ-ээр тооцсон цалин");
  const points: Draft["points"] = [
    months >= 6
      ? {
          label: pensioner ? "Тэтгэвэр" : "Тогтмол орлого",
          detail: `Сүүлийн ${months} сар тасралтгүй ${pensioner ? "тэтгэвэр авсан" : "НДШ төлөгдсөн"}, сард ${income}.`,
          tone: "success",
        }
      : { label: "Тогтмол орлого", detail: "Сүүлийн 6 сард НДШ төлөгдөөгүй — орлого баталгаажаагүй.", tone: "warning" },
    property + vehicles > 0
      ? {
          label: "Хөрөнгө",
          detail: [property && `${property} үл хөдлөх`, vehicles && `${vehicles} тээврийн хэрэгсэл`].filter(Boolean).join(", ") + " бүртгэлтэй.",
          tone: "success",
        }
      : { label: "Хөрөнгө", detail: "Бүртгэлтэй үл хөдлөх хөрөнгө, тээврийн хэрэгсэлгүй.", tone: "warning" },
  ];
  if (months < 6) {
    return {
      verdict: "caution",
      headline: "Албан орлого ХУР-аар баталгаажаагүй",
      summary:
        "НДШ-ийн бүртгэл байхгүй тул орлогыг өөр эх сурвалжаас баталгаажуулах шаардлагатай. Хувиараа болон бизнес эрхлэгчдэд дансны хуулга хамгийн найдвартай.",
      points,
      recommendations: [
        "Сүүлийн 6 сарын дансны хуулга авч шинжлэх",
        "Бизнесийн үйл ажиллагааны баримт (татварын тайлан, гэрээ) авах",
        property + vehicles > 0 ? "Бүртгэлтэй хөрөнгийг барьцаанд авах боломжийг судлах" : "Барьцаа эсвэл батлан даагч шаардах",
      ],
    };
  }
  return {
    verdict: "positive",
    headline: pensioner ? "Тэтгэврийн орлого тогтвортой" : "Албан орлого баталгаажсан",
    summary: pensioner
      ? "Тэтгэврийн орлого тогтмол тул эргэн төлөлтийн эх үүсвэр тодорхой. Зээлийн хугацааг насны хязгаартай уялдуулна уу."
      : "ХУР-ын НДШ-ийн бүртгэл маягтад заасан орлоготой нийцэж байна. Орлогын баталгааны нэмэлт баримт шаардлагагүй.",
    points,
    recommendations: [
      "ЗМС-ээс зээлийн түүх шалгах",
      pensioner ? "Зээлийн хугацааг тэтгэвэр авагчийн бодлоготой тулгах" : "НДШ-ийн цалинг ашиглан DTI тооцох",
    ],
  };
}

function statementAdvice(d: StatementAnalysis): Draft {
  const free = d.avg_inflow - d.avg_outflow;
  const loanShare = d.avg_inflow ? d.loan_payments / d.avg_inflow : 0;
  // Demo guideline: total repayments up to 45% of income, but never more than the cash actually left over.
  const round = (v: number) => Math.max(0, Math.round(v / 10_000) * 10_000);
  const dtiCap = round(d.avg_inflow * 0.45 - d.loan_payments);
  const capacity = Math.min(dtiCap, round(free));
  const minBalance = Math.min(...d.balance_trend.map((b) => b.balance));
  const gambling = d.outflow_by_category.find((c) => c.category === "Мөрийтэй тоглоом");
  const points: Draft["points"] = [
    d.salary
      ? { label: "Цалин", detail: `${d.salary.employer}-аас сар бүр ${formatMNT(d.salary.amount)} орж байна.`, tone: "success" }
      : { label: "Цалин", detail: "Тогтмол цалингийн орлого илрээгүй — орлого тогтворгүй байж болзошгүй.", tone: "warning" },
    free > d.avg_inflow * 0.1
      ? { label: "Мөнгөн урсгал", detail: `Сард дунджаар ${formatMNT(free)} хуримтлагддаг.`, tone: "success" }
      : { label: "Мөнгөн урсгал", detail: `Сарын чөлөөт мөнгө ${formatMNT(free)} — нөөц бага.`, tone: "warning" },
    loanShare > 0.3
      ? { label: "Бусад зээл", detail: `Орлогын ${Math.round(loanShare * 100)}% бусад зээлийн төлөлтөд явдаг.`, tone: "danger" }
      : { label: "Бусад зээл", detail: `Бусад зээлийн төлөлт ${formatMNT(d.loan_payments)}/сар (орлогын ${Math.round(loanShare * 100)}%).`, tone: "success" },
    { label: "Хамгийн бага үлдэгдэл", detail: `${formatMNT(minBalance)} — цалингийн өмнөх үед данс ${minBalance < free ? "бараг хоосордог" : "нөөцтэй үлддэг"}.`, tone: minBalance < free ? "warning" : "success" },
  ];
  if (gambling) {
    points.push({ label: "Мөрийтэй тоглоом", detail: `Сард дунджаар ${formatMNT(gambling.amount)} зарцуулдаг.`, tone: "danger" });
  }
  const negative = Boolean(gambling) || loanShare > 0.3;
  const caution = !d.salary || free <= d.avg_inflow * 0.1;
  return {
    verdict: negative ? "negative" : caution ? "caution" : "positive",
    headline: negative
      ? "Эрсдэлтэй зарлагын хэв маяг илэрсэн"
      : caution
        ? "Эргэн төлөх чадвар хязгаартай"
        : `Сард ${formatMNT(capacity)} хүртэлх төлөлт даах боломжтой`,
    summary: `${d.period_from} – ${d.period_to} хугацааны ${d.transaction_count} гүйлгээнд үндэслэв. Сарын дундаж орлого ${formatMNT(d.avg_inflow)}, зарлага ${formatMNT(d.avg_outflow)}. ${
      capacity < dtiCap
        ? `DTI 45%-иар ${formatMNT(dtiCap)} хүртэл болох ч бодит чөлөөт мөнгө ${formatMNT(round(free))} тул шинэ зээлийн сарын төлөлт ${formatMNT(capacity)}-өөс хэтрэхгүй байх нь зүйтэй.`
        : `Нийт төлөлтийг орлогын 45%-д барихад шинэ зээлийн сарын төлөлт ${formatMNT(capacity)}-өөс хэтрэхгүй байх нь зүйтэй.`
    }`,
    points,
    recommendations: [
      `Хүсэж буй зээлийн сарын төлөлтийг ${formatMNT(capacity)}-тэй тулгах`,
      ...(d.salary ? [] : ["Орлогын эх үүсвэрийг тодруулах (гэрээ, НДШ, татварын тайлан)"]),
      ...(gambling ? ["Мөрийтэй тоглоомын гүйлгээний талаар тайлбар авах"] : []),
      ...(loanShare > 0.3 ? ["Бусад зээлээ нэгтгэх эсвэл бууруулах санал тавих"] : []),
      "ЗМС-ийн мэдээлэлтэй зээлийн төлөлтийг тулгаж шалгах",
    ],
  };
}

export function mockAdvice(req: AdviceRequest): Advice {
  const draft =
    req.kind === "statement"
      ? statementAdvice(req.data as StatementAnalysis)
      : req.kind === "zms"
        ? zmsAdvice(req.data as InfoData)
        : khurAdvice(req.data as InfoData);
  return { ...draft, generated_at: new Date().toISOString().slice(0, 16).replace("T", " ") };
}
