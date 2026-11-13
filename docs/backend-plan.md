# LOS Backend — хэрэгжүүлэх төлөвлөгөө

> Төлөв: төлөвлөгөө (2026-11-05). Frontend болон mock бэлэн. `backend/` дотор зөвхөн үүсгэсэн system prompt байна.
> Хөгжүүлэлтийг олон agent зэрэг (multi-agent) хийх байдлаар хуваасан.
> Архитектур: `.claude/skills/fastapi-clean-architecture` skill (API → Domain ← Infrastructure).

## 1. Зорилго

Frontend-ийн `src/app/api/mock/*` route-уудыг жинхэнэ FastAPI backend-ээр солих.
`NEXT_PUBLIC_API_BASE_URL` тохируулахад UI ямар ч өөрчлөлтгүйгээр backend рүү шилжих ёстой.
**Mock бол гэрээ (contract):** response-ийн хэлбэр, статус код, SSE event-ийн дараалал нь mock-тэй яг ижил байна.

Хамрах хүрээнд орохгүй (дараагийн шат): нэвтрэлт/SSO, олон салбар, гэрээ байгуулах, олголтын модуль.

## 2. Одоогийн байдал

| Хэсэг | Байршил | Тайлбар |
|---|---|---|
| API гэрээ (TS) | `frontend/src/lib/los/api.ts`, `domain.ts` | Endpoint, төрөл, `ChatEvent` |
| Mock backend | `frontend/src/app/api/mock/**/route.ts` | 12 route, in-memory store (`globalThis`) |
| Mock агентын хариу | `frontend/src/lib/mock/scenarios.ts`, `case-answers.ts` | Агент ямар tool дуудаж, юу render хийхийг харуулна |
| Fixture | `frontend/src/lib/mock/data.ts` | 9 хүсэлт, портфолио, скорын дүрэм (`mockScore`) |
| System prompt | `backend/app/prompts/system_prompt.txt` (+ `.spec.json`) | `npm run prompt:gen`-ээр OpenUI library-аас үүсдэг, ~46KB |
| Шууд fixture уншдаг хуудсууд | `app/(app)/dashboard`, `cases/*`, `CaseQueue`, `CaseWorkspace` | API-гүй, `lib/mock/data`-г import хийдэг. Backend-д list/get endpoint хэрэгтэй |

## 3. Архитектур

`.claude/skills/fastapi-clean-architecture` skill-ийг дагана: **API → Domain ← Infrastructure**.
Domain нь FastAPI, SQLAlchemy, Anthropic SDK-ийн алийг нь ч import хийхгүй. Хамаарлыг `dependency-injector` container-оор холбоно.

```
backend/
├── src/
│   ├── api/
│   │   ├── path/            # router: chat, applications, applicants, cases, info, statements, advice, portfolio
│   │   ├── schemas/         # Request/Response DTO — frontend domain.ts-тэй 1:1
│   │   └── middlewares/     # error_handler (domain exception → 404 / 422 {errors})
│   ├── domain/
│   │   ├── modules/
│   │   │   ├── application/ # хүсэлт, статус
│   │   │   ├── applicant/   # зээлдэгч, регистр (value object: шифрлэгдсэн + далдлагдсан)
│   │   │   ├── case/        # progress, alert + resolution, assessment, decision
│   │   │   ├── scoring/     # скор, DTI, орлогын шалгалт, alert дүрэм (цэвэр логик)
│   │   │   ├── statement/   # хуулгын нэгтгэл, гүйлгээний ангилал
│   │   │   ├── external_info/ # IZmsAdapter, IKhurAdapter interface
│   │   │   ├── chat/        # IChatAgent, ChatEvent
│   │   │   └── agents/      # ICreditAnalyst, IEvidenceAnalyst, гаралтын entity-ууд
│   │   └── shared/          # base entity, exceptions
│   ├── infra/
│   │   ├── database/
│   │   │   ├── alchemist/   # models.py, session.py, modules/<module>/repository.py
│   │   │   └── migrations/  # Alembic
│   │   ├── adapters/
│   │   │   ├── zms/ khur/   # MockAdapter + HttpAdapter
│   │   │   ├── statement_parsers/ # банк бүрийн PDF parser
│   │   │   └── llm/         # ChatAnthropic-ийн тохиргоо (model, prompt caching)
│   │   ├── agent/           # LangGraph: graphs/, nodes/, tools/, state, streaming→SSE, checkpointer
│   │   └── services/        # I<Name>Service-ийн хэрэгжилт
│   ├── config/              # settings.py, dependency.py (Container), database.py
│   └── main.py
├── app/prompts/             # system_prompt.txt (frontend-ээс үүсдэг; байршил хэвээр)
└── tests/                   # domain/ infra/ api/ contract/
```

**Skill-ээс хазайх хэсгүүд (зориуд):**
- Skill-ийн жишээ дэх CPF-ийн оронд Монгол регистр ашиглана. Регистр DTO, лог, LLM payload-д хэзээ ч бүтнээрээ гарахгүй, зөвхөн `register_masked` хэлбэрээр явна.
- Redis, JWT-г Phase 3 хүртэл хойшлуулна. `settings.py`-д тэдгээрийг заавал шаардахгүй.
- Алдааны хариу skill-ийн `detail`-ийн оронд frontend-ийн гэрээг (`{errors: {field}}`, `{error}`) дагана.
- Skill-ийн жишээ кодонд дутуу import байгаа (`HTTPException`, `datetime`, exception class-ууд), тиймээс хуулахдаа засна. Session-ийг skill-ийн `Depends(get_session)` + `asynccontextmanager` хольцын оронд Container-ийн `providers.Resource`-оор удирдана.
- Transaction-ыг service түвшинд удирдана, repository commit хийхгүй (skill-ийн дүрэм).

**Технологи:** Python 3.12, FastAPI, Pydantic v2 + `pydantic-settings`, `dependency-injector`, SQLAlchemy 2 (async) + Alembic, Postgres 16, `langgraph` + `langchain-anthropic` + `langgraph-checkpoint-postgres` (agent-ууд, `docs/agent-design.md` §5), `pdfplumber`, `pytest` + `pytest-asyncio` + `httpx`, `uv`.

**LLM:** ai& (https://docs.aiand.com) OpenAI-compatible API (`langchain-openai`, `LLM_BASE_URL=https://api.aiand.com/v1`), загвар `deepseek-ai/deepseek-v4.1-flash-1017` (chat, analyst, light гурвуулаа; reasoning effort chat=`low`, analyst=`high`). `LLM_PROVIDER=anthropic` болгоход Claude руу шилжинэ. Provider-ийн ялгаа (cache breakpoint, `tool_choice`, structured output-ийн арга) зөвхөн `infra/adapters/llm/factory.py`-д. System prompt том учраас статик хэсэг нь эхэндээ, эргэлтийн тэмдэглэл ард нь — ai& prefix-ийг өөрөө cache хийдэг (cached input $0.02/1M).

**Үндсэн зарчим (frontend-д аль хэдийн мөрдөж буй):**
1. Регистрийн дугаар загвар руу, URL руу хэзээ ч явахгүй. Tool-ууд `application_id` авна, регистрийг сервер өөрөө олно. Tool-ийн үр дүнд регистр зөвхөн далдлагдсан (`УБ****12`) хэлбэрээр байна.
2. Тоог код тооцоолно: скор, DTI, орлогын зөрүүг `domain/modules/scoring` тооцоод, агент зөвхөн тайлбарлана.
3. Шийдвэрийг хүн гаргана: `record_decision` зөвхөн UI-ийн `DecisionPanel`-ийн context-тэй мессежээр дуудагдана.
4. Бүх бичилт аудит лог үлдээнэ: шийдвэр, alert-ийн шийдвэрлэлт, мэдээлэл татсан.
5. Хариулт эх сурвалжаа заана: ЗМС/ХУР-ын `fetched_at`, хуулгын банк ба хугацаа.
6. Нас, хүйс зэрэг хамгаалагдсан шинжийг скор болон тайлбарт ашиглахгүй.

## 4. API гэрээ

Бүх алдаа: `422 {errors: {field: message}}`, `404 {error}`. Mock файл бүр өөрийн гэрээгээ толгой хэсгийн comment-д бичсэн.

| Method | Path | Request → Response | Mock |
|---|---|---|---|
| POST | `/api/chat` | `{thread_id, message}` → SSE `ChatEvent` | `chat/route.ts` |
| POST | `/api/applications` | `ApplicationInput` → `201 CreatedApplication` | `applications/route.ts` |
| GET | `/api/applications` **(шинэ)** | `?status&loan_type&q&week` → жагсаалт | одоо `data.ts`-ээс шууд |
| GET | `/api/applications/{id}` **(шинэ)** | → хүсэлтийн дэлгэрэнгүй (регистр далдлагдсан) | одоо `data.ts`-ээс шууд |
| GET | `/api/portfolio` **(шинэ)** | → `PORTFOLIO` хэлбэр | одоо `data.ts`-ээс шууд |
| POST | `/api/applicants/lookup` | `{register_no}` → `ApplicantLookup` | `applicants/lookup` |
| POST | `/api/info/fetch` | `{source, register_no, application_id?}` → `InfoFetchResult` | `info/fetch` |
| POST | `/api/statements/analyze` | multipart `bank, file, application_id?` → `StatementAnalysis` | `statements/analyze` |
| POST | `/api/advice` | `AdviceRequest` → `Advice` | `advice` |
| GET/POST | `/api/cases/{id}/alerts` | → `TrackedAlert[]` / resolution бичих | `cases/[id]/alerts` |
| GET | `/api/cases/{id}/assessment` | → `CaseAssessment` эсвэл 404 | `cases/[id]/assessment` |
| GET | `/api/cases/{id}/progress` | → `CaseProgress` | `cases/[id]/progress` |
| GET | `/api/cases/{id}/statements` | → `StatementAnalysis[]` (шинэ нь эхэнд) | `cases/[id]/statements` |
| GET | `/api/cases/{id}/applicant` | → `CaseApplicant` (бусад хүсэлт + хадгалсан ЗМС/ХУР) | `cases/[id]/applicant` |
| POST | `/api/cases/{id}/info` | `{source}` → `InfoFetchResult` (регистрийг кейсээс авна) | `cases/[id]/info` |

### SSE `/api/chat`

Event-ийн дараалал mock-тэй ижил: `tool*` → `alert*` → `assessment?` → `progress?` → `focus?` → `text*` → `done` (эсвэл `error`).
Gateway buffer хийхгүйн тулд `Cache-Control: no-cache`, `X-Accel-Buffering: no` header тавина.
`message` дотор `(Идэвхтэй кейс: #id)` гэсэн мөр ирвэл кейсийн scope гэж үзнэ.
Хариу дуусахаас өмнө сервер хадгалалтаа хийнэ: alert, assessment (`statement_ids`, `alert_ids`, `info_fetched` суурьтай нь), progress.

## 5. Агентын tool-ууд

Agent-уудын бүтэц (Orchestrator + мэргэжлийн agent-ууд): `docs/agent-design.md`.

Нэрс нь mock-ийн `tools: [...]`-тэй ижил, UI tool-ийн нэрийг харуулдаг.

| Tool | Оролт | Хийх зүйл | Дагалдах event |
|---|---|---|---|
| `search_applications` | шүүлтүүр | Хүсэлтийн жагсаалт | — |
| `get_application` | `application_id` | Хүсэлт, progress (регистр далдлагдсан) | — |
| `get_applicant_history` | `application_id` | Тухайн зээлдэгчийн бусад хүсэлт | — |
| `calculate_score` | `application_id` | Детерминист скор, DTI, хүчин зүйл, санал | `assessment`, эрсдэлтэй бол `alert` |
| `calculate_dti` | `application_id`, `income?` | DTI-г өгсөн орлогоор тооцно | — |
| `get_case_info` | `application_id`, `source?` | Хадгалсан ЗМС/ХУР (`fetched_at`-тай) | — |
| `get_case_statements` | `application_id` | Хуулгын нэгтгэл | — |
| `get_statement_transactions` | `application_id`, ангилал/чиглэл | Гүйлгээний мөр (чатад жагсаахгүй) | `focus` |
| `get_assessment` | `application_id` | Сүүлийн үнэлгээ ба хүчин зүйлс | — |
| `get_portfolio_stats` | — | Олголт, тоо, NPL | — |
| `run_credit_analysis` | `application_id` | Credit Analyst (+ Policy Guard): кодын скор + тайлбар, assessment хадгална. Үнэлгээний үндсэн зам | `alert*`, `assessment` |
| `run_evidence_analysis` | `kind`, `application_id` | Evidence Analyst: ЗМС/ХУР/хуулгын дүгнэлт, alert | `alert*` |
| `draft_clarification` | `application_id` | Зээлдэгчээс асуух асуулт, мессежийн ноорог | — |
| `record_decision` | `application_id, decision, comment` | Policy Guard шалгана (блоклохгүй, `policy.must_mention`), дараа нь шийдвэр, аудит, progress | `alert?`, `assessment`, `progress` |

**Агентын loop:** LangGraph `orchestrator_graph` (agent ⇄ ToolNode), дэлгэрэнгүй нь `docs/agent-design.md` §5. Tool-ийн дуудлага бүрд `tool` event илгээнэ. Tool-ийн гаж нөлөөг (alert/assessment/progress/focus) `get_stream_writer()`-ээр цуглуулаад текст эхлэхээс өмнө event болгоно. `recursion_limit`-ээр tool-ийн 6 эргэлтээр хязгаарлана.

**Render алдаа:** `{render_errors: [...]}` context-тэй мессеж ирвэл prompt-ийн дүрмээр дахин үүсгэнэ. Frontend аль хэдийн илгээдэг.

**Thread:** LangGraph-ийн `AsyncPostgresSaver` checkpointer, `thread_id`-аар хадгална. Кейсийн thread нь `case-{id}` эсвэл `case-{id}-{suffix}`. Ихээр урт болбол хуучин мессежийг хураангуйлна.

**Prompt:** `system_prompt.txt`-г ачаална. Нэмэлт дүрмийг frontend-ийн `src/lib/openui/prompt-options.ts`-д нэмж, `npm run prompt:gen`-ээр дахин үүсгэнэ. Нэг эх сурвалжтай байлгах үүднээс backend дотор prompt-ийг гараар засахгүй.
Нэмэх дүрмүүд: эх сурвалж заах, тоог tool-оор авах, хамгаалагдсан шинж ашиглахгүй, кейсийн асуултад (`case-questions.ts`) хариулах.

## 6. Өгөгдлийн загвар (Postgres)

`applicants` (register_no шифрлэгдсэн, register_masked), `applications`, `case_progress_events`, `case_info_pulls` (source, payload jsonb, fetched_at), `statements` (+ `statement_transactions`), `alerts` (source: rule/statement/agent) + `alert_resolutions`, `assessments` (basis: statement_ids, alert_ids, info_fetched), `decisions`, `audit_log`. Чатын түүхийг LangGraph checkpointer-ийн хүснэгтүүд хадгална (тусдаа `chat_*` хүснэгт хэрэггүй).
Seed: `frontend/src/lib/mock/data.ts`-ийн fixture-ийг шилжүүлнэ, ингэснээр demo ижил харагдана.

## 7. Multi-agent хөгжүүлэлтийн арга

### 7.1 Зарчим

- **Эхлээд гэрээ, дараа нь зэрэг ажиллах.** Phase 0-ийг нэг agent (lead) дангаараа хийнэ: schema, DB model, skeleton. Үүний дараа бусад agent-ууд зэрэг ажиллана.
- **Хавтас бүр нэг эзэнтэй.** Agent бүр зөвхөн өөрийн хавтсанд бичнэ. Domain interface, DTO (`api/schemas/`), ORM model-ийг зөвхөн lead өөрчилнө. Өөр agent өөрчлөлт хэрэгтэй бол lead-д хүсэлт тавина.
- **Agent бүр тусдаа git worktree дээр ажиллаж**, ажлаа дуусгаад lead-д merge хийлгэнэ.
- **Хамаарлыг interface-ээр салгана.** Agent бүр бусдын ажлыг domain-ийн `I<Name>Service` / `I<Name>Repository` abstract class-аар дуудна, хэрэгжилт бэлэн болтол `AsyncMock` хэрэглэнэ. Холболтыг `config/dependency.py`-ийн Container-д lead хийнэ.
- **Нэгдсэн гэрээний тест.** Mock-ийн response-ийг golden fixture болгон бичээд, backend-ийн response-ийг тэдгээрийн JSON schema-аар шалгана.

### 7.2 Agent-ууд ба эзэмших хүрээ

Domain interface-ууд (`entity.py`, `repository.py`, `service.py`), DTO болон ORM model нь гэрээ тул зөвхөн lead өөрчилнө. Бусад agent тэдгээрийг хэрэгжүүлнэ.
Бүх зам `backend/src/`-ээс эхэлнэ.

| Agent | Эзэмших | Даалгавар | Хамаарал |
|---|---|---|---|
| **L — Lead / Contract** | `domain/modules/*/{entity,repository,service,exceptions}.py`, `domain/shared/`, `api/schemas/`, `api/middlewares/`, `infra/database/alchemist/{models,session}.py`, `infra/database/migrations/`, `config/`, `main.py`, `tests/contract/` | Phase 0, Container-д бүртгэх, merge, гэрээний тест, review | — |
| **A1 — Data & REST** | `infra/database/alchemist/modules/*/repository.py`, `infra/services/{application,case,portfolio}_service.py`, `api/path/{applications,cases,portfolio}.py`, seed скрипт | Repository-ууд, CRUD, cases/*, alert resolution, progress, portfolio, seed | Phase 0, A5 |
| **A2 — Integrations** | `infra/adapters/{zms,khur}/`, `infra/services/{info,advice}_service.py`, `api/path/{applicants,info,advice}.py` | ЗМС/ХУР adapter (`MockAdapter` + `HttpAdapter`), lookup, info fetch, advice (LLM) | Phase 0 |
| **A3 — Statements** | `infra/adapters/statement_parsers/`, `domain/modules/statement/rules.py`, `infra/services/statement_service.py`, `api/path/statements.py` | Банк бүрийн PDF parser, ангилал, нэгтгэл, хуулгын alert | Phase 0, банкны жишээ PDF |
| **A4 — Agent & Chat** | `infra/agent/`, `infra/adapters/llm/`, `infra/services/chat_service.py`, `api/path/chat.py` | LangGraph `orchestrator_graph`, tool-ууд, astream → SSE adapter, checkpointer, render retry | Phase 0. Service interface-ийг `AsyncMock`-оор эхэлнэ |
| **A5 — Scoring & Rules** | `domain/modules/scoring/` (entity-ийн зан төлөвөөс бусад цэвэр логик), `tests/domain/scoring/` | Скор, DTI, rule engine alert, орлогын шалгалт (`incomeChecks`-ийн Python хувилбар). Skill-ийн дагуу domain coverage 100% | Phase 0 |
| **A7 — Specialist agents** | `domain/modules/agents/` хэрэгжилт, `infra/agent/specialists/`, `infra/agent/policy_guard.py` | Credit Analyst, Evidence Analyst (MVP), дараа нь Clarification Drafter. Дэлгэрэнгүй: `docs/agent-design.md` | Phase 0, A5 |
| **A6 — Frontend integration** | `frontend/` | Шууд `lib/mock/data` уншдаг хуудсуудыг API руу шилжүүлэх, e2e smoke | A1-ийн list/get endpoint |

```
Phase 0 (L) ──┬─▶ A1 ─────────────┐
              ├─▶ A2 ─────────────┤
              ├─▶ A3 ─────────────┼─▶ Phase 2: нэгтгэл (L + A4) ─▶ Phase 3: hardening
              ├─▶ A5 ─────────────┤
              ├─▶ A4 (fake services) ┘
              └─▶ A6 (A1-ийн endpoint гарсны дараа)
```

### 7.3 Agent-д өгөх даалгаврын загвар

```
Зорилго: <нэг өгүүлбэр>
Эхлээд: /fastapi-clean-architecture skill-ийг ачаал. Давхаргын дүрмийг мөрдөнө.
Эзэмших хавтас: <жагсаалт> — эндээс гадна бичихгүй.
Гэрээ: src/domain/modules/<module>/ interface-ууд, src/api/schemas/<...>.py, frontend mock: <route файл>. Response нь mock-тэй яг ижил хэлбэртэй.
Уншиж эхлэх: docs/backend-plan.md §3–5, <холбогдох файл>.
Хийхгүй: interface, DTO, ORM model өөрчлөх (хэрэгтэй бол lead-д тайлбартай нь мэдэгдэнэ); domain-д infra/api import хийх;
         repository дотор commit хийх; регистрийг лог/LLM руу явуулах.
Дууссаны шалгуур: pytest (tests/domain, tests/infra — AsyncMock repository, tests/api, tests/contract/<...>) ногоон,
         ruff, mypy; import-linter (domain ↛ infra/api); хийсэн/хийгээгүй зүйлийн товч тайлан.
```

### 7.4 Нэгтгэх дараалал

1. A5 → A1 (progress, assessment нь скорыг ашиглана).
2. A2, A3 (кейсийн info/statements хадгалалт A1-ийн хүснэгтүүдийг ашиглана).
3. A4: fake-ийг жинхэнэ services-ээр солих. Mock `scenarios.ts`-ийн хариу бүрийг сценари болгож e2e шалгана.
4. A6: frontend-ийг `NEXT_PUBLIC_API_BASE_URL`-тэй ажиллуулж бүх хуудсыг шалгана.

## 8. Үе шатууд

| Шат | Агуулга | Дууссаны шалгуур |
|---|---|---|
| **0. Гэрээ** (L) | `uv` төсөл, §3-ын хавтасны бүтэц, module бүрийн domain entity + `I<Name>Repository` + `I<Name>Service` + exception, DTO (`domain.ts`-тэй 1:1), ORM model + анхны migration, `config/settings.py` + `Container` (хэрэгжилтгүй provider-ууд), global error handler, `docker-compose` (Postgres), mock response-уудаас golden fixture, гэрээний тестийн каркас, CI (ruff, mypy, import-linter, pytest) | `pytest tests/contract` ажиллана (эхэндээ xfail). Domain-оос infra/api руу import байхгүй |
| **1. Зэрэг хэрэгжүүлэлт** | §7.2-ын A1–A5 | Agent бүрийн unit ба гэрээний тест ногоон |
| **2. Нэгтгэл** | Merge, A4 жинхэнэ services-тэй, A6 frontend шилжилт | UI бүх хуудас backend-тэй ажиллана. Chat-ийн бүх сценари (үнэлэх, явц, шийдвэр, ЗМС/ХУР, хуулга, кейсийн асуулт) ажиллана |
| **3. Hardening** | Аудит лог, rate limit, timeout/retry (ЗМС/ХУР), PII шалгалт (лог болон LLM payload-д регистр байхгүй гэдгийг тестээр шалгах), prompt caching, хэмжүүр | Security review, ачааллын энгийн тест |

## 8.1 Phase 0-ийн үр дүн (2026-11-05)

Дууссан, `backend/README.md`-д ажиллуулах заавартай.

- **DB сонголт:** `.env`-ийн `DB_BACKEND=sqlite|postgres` (`DATABASE_URL` хоёуланг нь дарна). Нэг migration хоёр engine дээр ажиллана (SQLite-д batch mode). Postgres нь `docker compose up -d db`, порт `127.0.0.1:55432`, учир нь 5432/5433 өөр төсөлд эзлэгдсэн. LangGraph checkpointer мөн ижил DB-г ашиглана (`settings.checkpointer_conn`).
- **Domain:** 8 module-ийн entity, `I*Repository`, `I*Service`, exception; `IUnitOfWork` (transaction service түвшинд); `RegisterNo` value object + `IRegisterCipher` (Fernet шифрлэлт + HMAC хайлт).
- **Infra:** ORM model (11 хүснэгт), анхны migration, `Database` (SQLite pragma: foreign_keys, WAL), `FernetRegisterCipher`.
- **API:** DTO-ууд (`domain.ts`-тэй 1:1, `extra="forbid"`), алдааны handler (404/409/422/502, хэрэгжээгүй service → 501), `GET /api/health`.
- **DI:** `Container` — infra бүртгэгдсэн. Service бүр `providers.Dependency(instance_of=I...)` placeholder; Phase 1-ийн agent хэрэгжилтээ энд бүртгэнэ.
- **Гэрээ:** `scripts/capture_contract_fixtures.py` mock-оос 23 fixture бичсэн. `tests/contract/test_contract.py`: DTO ↔ mock ногоон; backend ↔ mock бүгд `PENDING` (strict xfail). Endpoint хэрэгжвэл нэрийг `PENDING`-ээс хасна.
- **Шалгалт:** pytest 43 passed + Postgres migration тест, ruff, mypy, import-linter (3 гэрээ) — бүгд ногоон.
- **Гэрээний засвар:** mock-ын lookup, info/fetch 404 нь `{detail}` буцаадаг байсныг бусадтай адил `{error}` болгосон (frontend зөвхөн статус уншдаг).

**Phase 1-д анхаарах:**
- Frontend-ийн `/api/advice` руу явдаг ХУР өгөгдөлд «Нас» байна (`InfoFetch.tsx` `adviceData`). Энэ нь «хамгаалагдсан шинж ашиглахгүй» зарчимтай зөрчилдөнө. A2/A7 эхлэхээс өмнө шийдэх.
- Mock-ын form validation хугацааны алдаанд `3–360` (бүх төрлийн дээд) гэж бичдэг. Domain нь зээлийн төрлөөр (`max_term`) шалгана. Төрөл сонгоогүй үед ижил мессеж гаргах эсэхийг A1 шийднэ.

## 8.2 Phase 1-ийн үр дүн (2026-11-06)

A1–A5, A7 зэрэг ажиллаж дууссан, lead нэгтгэсэн (Container, router, гэрээний тест). Git байхгүй тул worktree-гүй, хавтасны эзэмшлээр салгасан.

- **Шалгалт:** pytest 377 passed (3 xfail = чатын гэрээ), ruff, mypy, import-linter ногоон. JSON гэрээний 20 fixture backend дээр seed-тэй DB-ээр давна (`tests/contract` нь `scripts/seed.py`-аар demo өгөгдөл үүсгэдэг).
- **A5 Scoring:** `domain/modules/scoring/{rules,scoring_service}.py`. `mockScore`, `ruleAlerts`, `incomeChecks`-тэй 9 fixture дээр яг ижил (TS-ийг `npx tsx`-ээр ажиллуулж pin хийсэн). `IScoringService.rule_alerts` нэмсэн; `Application.dti()` JS `Math.round`-тай ижил болсон.
- **A1 Data & REST:** бүх repository, `SqlAlchemyUnitOfWork` (давхар `async with` хийхгүй), applications/cases/portfolio, `scripts/seed.py` (idempotent).
- **A2 Integrations:** ЗМС/ХУР `MockAdapter` (mock-тэй byte-for-byte) + `HttpAdapter` placeholder (timeout/retry), lookup, info, advice (түлхүүргүй үед `advice.ts`-ийн дүрэм).
- **A3 Statements:** pdfplumber хүснэгтийн ерөнхий parser + 7 банкны subclass (жинхэнэ layout хүлээгдэж байна), ангилал/нэгтгэл/flag `domain/modules/statement/rules.py`. Нэгтгэлийг мөрөөс бодитоор тооцно (mock файлын хэмжээнээс зохиодог байсан тул тоо нь mock-оос өөр).
- **A4 Chat:** `orchestrator_graph`, 11 tool, SSE дараалал, prompt caching, SQLite/Postgres checkpointer, `record_decision` зөвхөн DecisionPanel-ийн context-оор, кейсийн scope-оос гадуурх id-г tool татгалзана.
- **A7 Specialists:** Credit Analyst, Evidence Analyst, Clarification Drafter, Policy Guard (дүрэм нь кодоор). Container-д бүртгэгдсэн боловч Orchestrator-ийн tool хараахан дууддаггүй.
- **PII:** `domain/shared/protected.py` (`sanitize`) — нас/төрсөн огноо/хүйс, бүтэн регистрийг LLM руу явах бүх payload-оос хасна (advice, chat tool-ууд, specialists). Тестээр загварт очсон мессежийг шалгасан.

**Phase 2-т үлдсэн (2026-11-06-ны байдлаар 1–6 хийгдсэн, §8.3):**
1. A4 ⇄ A7: `run_credit_analysis`, `run_evidence_analysis`, `draft_clarification` tool, `record_decision`-ийн өмнө `policy_guard.check` (блоклохгүй, анхааруулна).
2. Чатын гэрээний 3 тест: `chat_model`-ийг `tests/infra/agent/fakes.py`-ийн скрипттэй загвараар override хийх, эсвэл `-m live`.
3. Портфолио: одоо `applications.disbursed_at`-аас тооцдог тул demo-д 0. `portfolio_monthly` хүснэгт (seed + дараа нь core banking) нэмэх — A1-ийн санал.
4. `ANTHROPIC_API_KEY` хоосон үед чат 500-ийн оронд «тохируулаагүй» гэсэн тодорхой алдаа өгөх; `make_advice_chat_model`-ийг `infra/adapters/llm`-ийн factory руу нэгтгэх.
5. Domain-ий жижиг зөрүү: `Alert.resolve`-ийн мессеж mock-оос өөр; `Assessment.record_decision` нь `request_info`-ийн дараа жинхэнэ шийдвэрийг entity түвшинд зөвшөөрөх.
6. A6: frontend-ийг `NEXT_PUBLIC_API_BASE_URL`-тэй ажиллуулж, `lib/mock/data`-г шууд уншдаг хуудсуудыг API руу шилжүүлэх.
7. Postgres дээрх repository тест, seed-ийн sequence reset шалгаагүй.

## 8.3 Phase 2-ийн үр дүн (2026-11-06)

- **Orchestrator ⇄ specialists:** 14 tool. Үнэлгээ: `get_application` → `get_applicant_history` → `run_credit_analysis` (скор/DTI/хүчин зүйл кодоос, тайлбар загвараас, Policy Guard-ийн дүгнэлт `policy.must_mention`). `record_decision`-ийн өмнө Policy Guard (блоклохгүй). Prompt-ийн дүрэм `prompt-options.ts`-д шинэчлэгдэж дахин үүсгэгдсэн.
- **Алдаа засвар:** нэг эргэлтийн зэрэгцээ tool дуудлага нэг UoW-г зэрэг ашиглаж унадаг байсныг tool-уудыг ээлжилж ажиллуулдаг болгосон.
- **API key-гүй:** чат «тохируулагдаагүй» гэсэн тодорхой `error` event өгнө; advice болон specialists кодын текст рүү буцна. LLM factory нэг (`infra/adapters/llm`).
- **Гэрээ:** `PENDING` хоосон. Чатын 3 сценари скрипттэй загвар + seed-тэй DB дээр `done` хүртэл давна. pytest 399 passed.
- **Портфолио:** `portfolio_monthly` хүснэгт (migration `8610445bcb49`), seed mock-ийн тоог бичнэ.
- **Domain:** alert шалтгааны мессеж mock-той ижил; `request_info` эцсийн шийдвэр биш (entity).
- **Frontend (A6):** `lib/mock/data`-г шууд уншдаг хуудас үлдээгүй; `GET /api/applications`, `/applications/{id}`, `/portfolio`-ийн mock route нэмэгдсэн, хоёр горимд бүх хуудас ачаална (curl + tsc + lint; браузерээр шалгаагүй).
- **SQLite:** кирилл нэрийн хайлт case-insensitive (`lower()` override). `DEMO_TODAY` тохиргоо — «энэ долоо хоног» demo-д seed-ийн долоо хоногийг харуулна.

**LLM → ai& DeepSeek (2026-11-06):** `deepseek-ai/deepseek-v4.1-flash-1017` live-аар шалгагдсан (явц, үнэлгээ, кейсийн асуулт, шийдвэр, портфолио — бүгд `done`, OpenUI хариутай). Олдсон зан төлөв ба засвар: (1) нэг эргэлтэд бүтэн хариу бичээд дараа нь tool дууддаг → Claude биш provider дээр эргэлтийн текстийг эргэлт дуусахад бүтнээр нь илгээнэ (token streaming байхгүй); (2) урт tool run-ий эцэст хоосон хариу → tool-гүйгээр нэг удаа дахин асууна. Reasoning-тэй олон алхамт tool дуудлага асуудалгүй.

**Prompt cache (ai&):** ажиллаж байна — 46KB prompt-ийн ~14,400 оролтын токены 14,336 нь cache-ээс (дулаан үед), оролтын зардал ~93% бага. Статик prompt эхэнд, эргэлтийн тэмдэглэл ард байх зохион байгуулалт үүнийг хангадаг.

**Үлдсэн:**
0. ~~Хэт олон tool~~ — шийдсэн: prompt-д «tool economy» ба кейсийн асуултын дүрэм, нэг хариуны давхар дуудлагыг хасах, эргэлт доторх унших tool-ын cache. Кейсийн асуулт 30–50 → 22 сек, портфолио 17 → 6 сек, үнэлгээ 14 сек.
0b. ~~Хэрэглэгчийн Chrome дээр `/cases/*` гацах~~ — 2026-11-10: Chrome 150 (headless, localhost/127.0.0.1/LAN IP) дээр давтагдаагүй, backend чатын үед ч блоклогдохгүй. Илэрсэн шалтгаан: backend руу явдаг fetch-д timeout байгаагүй тул backend хариу өгөхгүй бол server component үүрд suspend болж skeleton дээр үлддэг байсан. `api.ts`-д `timedFetch` (унших 15s, бичих 90s, чатын SSE-д хамаарахгүй) нэмсэн. Backend-ийг SIGSTOP хийж шалгахад 15s-д алдааны UI гарна. LAN IP / 127.0.0.1-ээр нээвэл Next dev нь HMR-ийг хааж hydration болохгүй (`allowedDevOrigins`), backend-ийн CORS нь зөвхөн `localhost:3100` — UI-г `http://localhost:3100`-аар нээнэ.
1. ~~Background Evidence Analyst~~ — хийсэн: `/cases/{id}/info`, `/info/fetch` (кейс дээр хадгалагдсан үед), `/statements/analyze`-ийн дараа `BackgroundTasks`-аар `EvidenceFollowUp` ажиллаж alert үүсгэнэ (response өөрчлөгдөөгүй, алдаа зөвхөн лог).
2. ~~Alert шинэчлэх~~ — хийсэн: `raise_alerts` ижил id-тай alert-ийн агуулгыг шинэчилнэ, шийдвэрлэлт хадгалагдана; severity өсвөл дахин нээхгүй, `alert.updated` аудит бичнэ.
3. ~~`ICreditAnalyst.run()`~~ — хийсэн: `(CreditAnalysis, PolicyCheck)` буцаана.
4. ~~Браузерээр e2e, `error.tsx`~~ — хийсэн (2026-11-10): `(app)/error.tsx`, `cases/[id]/error.tsx` (queue хэвээр), `cases/[id]/not-found.tsx`; Next 16-ийн `retry` prop. `npm run e2e` (`scripts/e2e-browser.mjs`, системийн Chrome): dashboard, `/cases` redirect + hydration (console.error-гүй), 5 кейсээр шилжих, back/forward, command menu (Ctrl+K → хайлт → Enter, хуудас), 404, `BACKEND_PID=<uvicorn pid>`-тэй үед гацсан backend → алдааны UI → retry. 10/10.
5. ~~Postgres~~ — хийсэн: DB-тэй бүх тест SQLite болон Postgres дээр (тест бүр шинэ database), checkpointer хоёр эргэлт. 510 passed. Олдсон ганц алдаа: тодорхой id-тай insert Postgres-ийн sequence-ийг хөдөлгөдөггүй — засагдсан. Production DB-ийн locale UTF-8 (non-C) байх ёстой (README).
6. Phase 3: аудит дахь ажилтны identity (auth), rate limit, ЗМС/ХУР-ын жинхэнэ API, банкны жишээ PDF.

## 9. Тест

- **Гэрээ:** mock route-ийн response → `tests/contract/fixtures/*.json`. Backend-ийн response нь ижил JSON schema-тай байна. SSE-д event-ийн дарааллыг шалгана.
- **Детерминист логик:** скор, DTI, орлогын зөрүүг mock-ийн дүрэмтэй ижил тоогоор шалгана (`mockScore`, `incomeChecks`).
- **Агент:** `ChatAnthropic`-ийг LangChain-ий fake chat model-оор орлуулж графын node, tool дуудлага, SSE event-ийн дарааллыг шалгана. Жинхэнэ загвартай цөөн smoke тест (`-m live`).
- **PII:** LLM руу явсан бүх payload-д регистрийн regex (`REGISTER_RE`) таарахгүй байх ёстой.

## 10. Нээлттэй асуултууд

1. ЗМС, ХУР-ын жинхэнэ API-д хандах эрх, sandbox орчин, гэрээ байгаа юу? Байхгүй бол `MockAdapter`-аар явна.
2. Банк бүрийн хуулгын жишээ PDF (7 банк). A3-ийн хурд үүнээс шууд хамаарна.
3. Нэвтрэлт ба зээлийн ажилтны identity (аудит лог-д хэн гэдгийг бичих).
4. Deploy орчин (on-prem эсэх) ба Claude API-д хандах арга (шууд эсвэл cloud provider-оор дамжуулах).
5. Скорын загвар: одоогийн дүрмийн загвар хэвээр үлдэх үү, эсвэл банкны бодит загвар орж ирэх үү?
6. Өгөгдөл хадгалах хугацаа (хуулга, ЗМС/ХУР-ын payload).
