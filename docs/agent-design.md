# LOS — AI agent-уудын бүтэц

> Төлөв: санал (2026-11-05). Backend-ийн төлөвлөгөө: `docs/backend-plan.md`.
> **Хэрэгжүүлэлт: LangGraph** (§5). Agent бүр нь LangGraph граф, мэргэжлийн agent-ууд subgraph.

## 1. Зарчим

1. **Тооцоолол бол agent биш.** Скор, DTI, орлогын шалгалт, PDF parse, alert-ийн дүрэм, progress-ийн төлөв, шийдвэр бичих зэрэг детерминист ажлыг код хийнэ (`domain/modules/scoring` г.м.). Agent тэдгээрийг tool-оор дуудаж үр дүнг нь тайлбарлана.
2. **Хэрэглэгчтэй ганц agent ярина.** Зээлийн ажилтантай зөвхөн Orchestrator харилцаж, OpenUI render хийнэ. Мэргэжлийн agent-ууд UI үүсгэхгүй, зөвхөн бүтэцтэй JSON (Pydantic) буцаана.
3. **Мэргэжлийн agent-ыг tool хэлбэрээр дуудна (agent-as-tool).** Orchestrator тэдгээрийг `run_credit_analysis` гэх мэт tool-оор дуудна. Tool нь тухайн agent-ийн LangGraph subgraph-ийг ажиллуулна. Agent хооронд чөлөөтэй харилцахгүй, ингэснээр урсгал хянагдахуйц, аудит хийхэд хялбар байна.
4. **Хамгийн бага эрх.** Agent бүр зөвхөн өөрт хэрэгтэй унших tool-уудтай. Шийдвэр бичих (`record_decision`) нь ямар ч agent-ийн шийдэл биш: ажилтан `DecisionPanel`-ийг дарах үед л дуудагдана.
5. **Регистр загвар руу хэзээ ч явахгүй.** Бүх tool `application_id` авна, үр дүнд регистр зөвхөн далдлагдсан хэлбэрээр байна.
6. **Хариулт эх сурвалжаа заана.** Мэргэжлийн agent-ийн дүгнэлт бүр `evidence` (эх сурвалж, `fetched_at`, хуулгын мөрийн шүүлтүүр) агуулна.

## 2. Agent-ууд

| # | Agent | Үүрэг | Дуудагдах үе | Tool-ууд | Гаралт | Загвар |
|---|---|---|---|---|---|---|
| 1 | **Orchestrator** (Зээлийн ажилтны туслах) | Чатын ганц agent: хүсэлтийг ойлгох, мэргэжлийн agent руу дамжуулах, OpenUI-ээр хариулах | Чат дахь мессеж бүр | Унших tool-ууд (`get_application`, `search_applications`, `get_case_info`, `get_case_statements`, `get_statement_transactions`, `get_assessment`, `get_portfolio_stats`), мэргэжлийн agent-ууд, `record_decision` (зөвхөн UI context-тэй) | OpenUI Lang + SSE event-үүд | `claude-opus-5-5` |
| 2 | **Credit Analyst** (Зээлийн шинжээч) | Кейсийн бүх нотолгоог нэгтгэн шийдвэрийн санал гаргах | «Үнэлэх», «Шийдвэр гаргах», Orchestrator-ийн дуудлага | `get_application`, `get_applicant_history`, `get_case_info`, `get_case_statements`, `calculate_score`, `calculate_dti`, `check_income`, `list_case_alerts` | `CaseAssessment` (recommendation, factors, summary, evidence) + agent alert-ууд | `claude-opus-5-5` |
| 3 | **Evidence Analyst** (Нотолгооны шинжээч) | Нэг эх сурвалжийг (ЗМС, ХУР, хуулга) тайлбарлах: эрсдэлийн дохио, дүгнэлт, шалгах зүйлс | Мэдээлэл татах эсвэл хуулга шинжлэгдэх бүрд (background), AdvicePanel | Тухайн эх сурвалжийн уншигч tool, `get_statement_transactions` | `Advice` + `SmartAlert[]` + `DocFocus` | `claude-sonnet-5-5` |
| 4 | **Clarification Drafter** (Тодруулга бэлтгэгч) | Зөрүү ба эрсдэлээс зээлдэгчээс асуух асуулт, «Нэмэлт мэдээлэл хүсэх» шийдвэрийн тайлбарыг бэлтгэх | `request_info` санал гарсан эсвэл ажилтан хүсэх үед | `get_assessment`, `list_case_alerts`, `check_income` | Асуултын жагсаалт + хүсэлтийн текстийн ноорог (ажилтан засна) | `claude-sonnet-5-5` |
| 5 | **Policy Guard** (Бодлого ба нийцэл) | Санал, шийдвэрийг бодлоготой тулгах; хариултад PII, хамгаалагдсан шинж байгаа эсэхийг шалгах | Credit Analyst-ийн дараа, `record_decision`-ийн өмнө | Бодлогын дүрэм (код), дараа нь бодлогын баримт бичгийн RAG | `PolicyCheck` (pass/warn/fail + шалтгаан) | Эхэндээ зөвхөн код, дараа нь `claude-sonnet-5-5` |
| 6 | **Portfolio Analyst** (Портфелийн шинжээч) | Олголт, NPL, чиг хандлагын асуултад хариулах | Портфолио, dashboard-ийн асуулт | Унших эрхтэй аналитик view (зөвшөөрөгдсөн query-гээр) | Тоо + тайлбар | `claude-sonnet-5-5` |

### Agent биш, код (service)

| Service | Хэрэглэх agent |
|---|---|
| `calculate_score`, `calculate_dti`, `check_income` (`incomeChecks`) | Credit Analyst, Orchestrator |
| Хуулгын PDF parser, гүйлгээний ангилал (дүрмээр) | Evidence Analyst ангилагдаагүй гүйлгээг л харна |
| Alert-ийн дүрэм (DTI хязгаар, хугацаа хэтрэлт, мөрийтэй тоглоом г.м.) | Бүгд (`list_case_alerts`) |
| Progress-ийн төлөвийн машин, `record_decision` | Orchestrator (UI context-ээр) |
| Кейсийн асуулт сонгох (`case-questions.ts`) | Frontend, дүрмээр |

## 3. Урсгалууд

**Чат (ажилтан асуух):**
```
Ажилтан ─▶ Orchestrator ─┬─ унших tool ───────────────▶ service/DB
                         ├─ run_credit_analysis ──▶ Credit Analyst ─▶ score/dti/... ─▶ CaseAssessment
                         │                                └─▶ Policy Guard (pass/warn)
                         ├─ run_evidence_analysis ─▶ Evidence Analyst ─▶ Advice + alerts
                         └─ draft_clarification ──▶ Clarification Drafter
                     ◀── SSE: tool → alert → assessment → progress → focus → text → done
```

**Background (чатгүй):**
- `POST /cases/{id}/info`, `/statements/analyze` → Evidence Analyst → alert-уудыг кейс дээр хадгална. Ажилтан кейсийг нээхэд харагдана.
- Шинэ нотолгоо ирэхэд үнэлгээг автоматаар дахин хийхгүй (зардал), зөвхөн хуучирсан гэж тэмдэглэнэ. Frontend-ийн `changesSince` аль хэдийн харуулдаг.

**Шийдвэр:**
`DecisionPanel` → `{action: "record_decision"}` context → Orchestrator → Policy Guard → `record_decision` service → аудит + progress + `assessment.decision`.
Policy Guard `fail` өгвөл шийдвэрийг хаахгүй, анхааруулга харуулна. Эцсийн шийдвэр хүнийх.

## 4. Гаралтын гэрээ (Pydantic)

```python
class Evidence(BaseModel):
    source: Literal["application", "zms", "khur", "statement", "score_model"]
    ref: str            # "ЗМС 2026-11-05 14:15", "Хаан банк 2026-05-01–10-31", "DTI дүрэм"
    focus: DocFocus | None = None

class CreditAnalysis(BaseModel):          # → CaseAssessment
    recommendation: Literal["approve", "reject", "request_info"]
    factors: list[ScoreFactor]           # calculate_score-оос, agent нэмж зохиохгүй
    summary: str                         # монголоор, ≤ 3 өгүүлбэр
    evidence: list[Evidence]
    alerts: list[SmartAlert]

class EvidenceFindings(BaseModel):       # → Advice + alerts
    kind: Literal["zms", "khur", "statement"]
    findings: list[str]
    alerts: list[SmartAlert]
    checks: list[str]                    # ажилтны шалгах зүйлс
    evidence: list[Evidence]

class ClarificationDraft(BaseModel):
    questions: list[str]
    message_draft: str

class PolicyCheck(BaseModel):
    status: Literal["pass", "warn", "fail"]
    reasons: list[str]
```

Мэргэжлийн agent-ийн гаралтыг schema-аар шалгана. Буруу бол нэг удаа засуулж дахин дуудна. Factors-ийг `calculate_score`-ийн үр дүнтэй тулгаж, зохиосон хүчин зүйлийг хаяна.

## 5. LangGraph-аар хэрэгжүүлэх

**Сангууд:** `langgraph`, `langchain-anthropic` (`ChatAnthropic`), `langgraph-checkpoint-postgres`.
Хувилбарыг Phase 0-д түгжинэ. API хурдан өөрчлөгддөг тул хэрэгжүүлэхээс өмнө тухайн хувилбарын баримт бичгийг уншина.

### 5.1 Графууд

| Граф | Бүтэц | Checkpointer |
|---|---|---|
| `orchestrator_graph` | `StateGraph`: `agent` (ChatAnthropic + bind_tools) ⇄ `tools` (ToolNode), `tools_condition`-оор эргэлдэнэ. `max_tool_rounds`-ийг `recursion_limit`-ээр хязгаарлана | `AsyncPostgresSaver`, `thread_id` = frontend-ийн `thread_id` (`case-{id}`…) |
| `credit_analyst_graph` | `gather` (унших tool-ууд зэрэг) → `score` (код: score/DTI/income) → `analyze` (`with_structured_output(CreditAnalysis)`) → `validate` (factors-ийг score-той тулгах, буруу бол `analyze` руу 1 удаа буцна) → `policy_guard` → END | Хэрэггүй (нэг удаагийн) |
| `evidence_analyst_graph` | `load` (эх сурвалж) → `analyze` (`with_structured_output(EvidenceFindings)`) → `validate` → END | Хэрэггүй |
| `clarification_graph` | `load` → `draft` (`with_structured_output(ClarificationDraft)`) → END | Хэрэггүй |
| `policy_guard` | Эхэндээ цэвэр функц node (`domain/modules/scoring`-ийн дүрэм), Phase 3-д RAG + LLM node | — |

Мэргэжлийн графуудыг Orchestrator-ийн tool дотроос `await graph.ainvoke(...)`-ээр дуудна. Background ажилд (мэдээлэл татсан, хуулга шинжилсэн) мөн адил service-ээс шууд дуудна.

### 5.2 Streaming → SSE

Frontend-ийн SSE гэрээ (`tool → alert → assessment → progress → focus → text → done`) өөрчлөгдөхгүй.

- `orchestrator_graph.astream(..., stream_mode=["messages", "custom", "updates"], subgraphs=True)`.
- **`messages`:** зөвхөн `metadata["langgraph_node"] == "agent"` бөгөөд Orchestrator-ийн өөрийнх нь token-ийг `text` event болгоно. Мэргэжлийн agent-ийн token UI руу гоожихгүй.
- **`updates`:** AIMessage-ийн `tool_calls` бүрээр `tool` event илгээнэ.
- **`custom`:** tool болон subgraph дотор `get_stream_writer()`-ээр `alert`, `assessment`, `progress`, `focus` event бичнэ. SSE adapter эдгээрийг mock-ийн дарааллаар цэгцэлнэ: текст эхлэхээс өмнө буферлэж гаргана.
- Мэдээллийг хадгалах (alert, assessment, progress) ажлыг tool дотор service-ээр хийнэ, stream-ээс биш. Ингэснээр холболт тасарсан ч өгөгдөл үлдэнэ.

### 5.3 Service-ийг граф руу дамжуулах (DI)

- Граф нь startup үед нэг удаа compile хийгдэнэ. Request бүрийн хамаарлыг (service-ууд, `application_id` scope, ажилтны identity) LangGraph-ийн runtime context (`context_schema`)-ээр дамжуулна. Хувилбар нь үүнийг дэмжихгүй бол `config["configurable"]` ашиглана.
- Tool-ууд service-ийг зөвхөн context-оос авна: domain interface (`ICaseService` г.м.), `dependency-injector` Container-оос.
- Кейсийн scope-той thread-д tool-ууд зөвхөн тухайн `application_id`-д хандахыг context шалгана.

### 5.4 Төлөв (state)

```python
class OrchestratorState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    case_id: int | None          # "(Идэвхтэй кейс: #id)"-аас эсвэл thread_id-аас

class CreditState(TypedDict):
    application_id: int
    evidence: dict               # gather-ийн үр дүн (регистргүй)
    score: ScoreResult           # кодоор
    analysis: CreditAnalysis | None
    retries: int
    policy: PolicyCheck | None
```

Урт thread-ийг `messages`-ийг хураангуйлах node-оор (эсвэл trim) хязгаарлана.

### 5.5 Шийдвэр ба human-in-the-loop

Одоогийн гэрээгээр `DecisionPanel` нь `{action: "record_decision"}` context-тэй шинэ мессеж илгээдэг тул `interrupt()` шаардлагагүй. Ирээдүйд хоёр шатлалт баталгаажуулалт (жишээ нь хязгаараас дээш дүнг ахлах ажилтан батлах) хэрэгтэй бол `interrupt()` + `Command(resume=...)`-ээр нэмнэ.

### 5.6 Нууцлал ба ажиглалт

- **LangSmith tracing-ийг анхдагчаар унтраана** (`LANGSMITH_TRACING=false`). Trace нь гадны сервер рүү prompt, tool-ийн үр дүнг илгээдэг. Шаардлагатай бол self-hosted хувилбар эсвэл OpenTelemetry-г дотоод сервер рүү ашиглана.
- Prompt caching: Orchestrator-ийн ~46KB system prompt-д `cache_control` тавина.
- Checkpointer-ийн хүснэгтэд мессежийн түүх хадгалагдах тул хадгалах хугацааны бодлогод хамруулна.

### 5.7 Clean Architecture-д байрлах нь

LangGraph нь infra-ийн хэсэг. Domain нь зөвхөн interface болон гаралтын entity-г мэднэ.

```
src/domain/modules/agents/        # ICreditAnalyst, IEvidenceAnalyst, IChatAgent; CreditAnalysis г.м. entity
src/infra/agent/
  ├── graphs/
  │   ├── orchestrator.py         # StateGraph + ToolNode
  │   ├── credit_analyst.py
  │   ├── evidence_analyst.py
  │   └── clarification.py
  ├── nodes/policy_guard.py
  ├── tools/                      # @tool-ууд: service-ийг runtime context-оос авна
  ├── state.py                    # TypedDict төлөвүүд
  ├── streaming.py                # astream → SSE ChatEvent adapter
  ├── checkpointer.py             # AsyncPostgresSaver
  └── prompts/                    # agent бүрийн prompt (Orchestrator-ийнх app/prompts/-оос)
src/infra/services/chat_service.py  # IChatAgent-ийн хэрэгжилт: граф ажиллуулж SSE буцаана
```

## 6. Үе шат

| Шат | Agent | Шалтгаан |
|---|---|---|
| **MVP** | Orchestrator, Credit Analyst, Evidence Analyst | Frontend-ийн одоогийн бүх боломж (чат, AI дүгнэлт, AdvicePanel, alert) үүнд тулгуурладаг |
| **2** | Clarification Drafter, Policy Guard (код) | `request_info` шийдвэрийн урсгал, аудит |
| **3** | Policy Guard (RAG), Portfolio Analyst | Бодлогын баримт бичиг, аналитик view шаардлагатай |

## 7. Хөгжүүлэлтийн agent-уудтай уялдах нь (`backend-plan.md` §7.2)

- **A4 — Agent & Chat:** Orchestrator, tool registry, SSE.
- **A7 — Specialists (шинэ):** Credit Analyst, Evidence Analyst, дараа нь Drafter. Domain interface-ийг lead Phase 0-д тодорхойлно.
- **A5 — Scoring & Rules:** Policy Guard-ийн кодын дүрэм.

## 8. Шалгах

- **Граф:** `ChatAnthropic`-ийн оронд `FakeMessagesListChatModel`-оор node-уудын дараалал, tool дуудлага, SSE event-ийн дарааллыг шалгана.
- **Eval:** fixture кейс бүрд (батлах, татгалзах, нэмэлт мэдээлэл хүсэх) хүлээгдэх recommendation болон заавал гарах хүчин зүйлийг шалгана. Prompt өөрчлөлт бүрд ажиллуулна.
- **PII:** LLM руу явсан бүх payload-д `REGISTER_RE` таарахгүй байх ёстой.
- **Нийцэл:** гаралтад нас, хүйсийг шалтгаан болгоогүй байх.
- **Зардал ба хугацаа:** agent бүрийн token, latency-г хэмжинэ. Credit Analyst ≤ 20 секунд байх зорилт.
