# F-03 | Turn a business question into an analysis I can inspect and run

Status **Local implementation in review** · Owner **Analytics platform and portal** · [KAN-49](https://majk-in-clouds.atlassian.net/browse/KAN-49) · [Product master](../../master.md) · Revision 2026-12-06

## 1. Feature description and scope

As a sales analyst, I want to ask a question in Polish or English, inspect the proposed metric and filters, and decide whether to run it. For example, “Porównaj wartość zamówionych pozycji według marki za listopad 2026 w PLN” should fill the same form as “Compare ordered item value by brand for November 2026 in PLN”. On synthetic S1 the confirmed analysis yields A 200.00, B 130.00 and total 330.00 PLN. The interpretation response contains no numbers from Gold.

The first release supports the [F-02](../order-value-by-brand/feature.md) capability only. The analyst can clarify missing details, edit filters, discard a proposal or continue with the manual builder. Payments, profit, arbitrary dimensions, conversational memory, generated SQL, automatic execution and additional clouds are outside scope. Use the existing synthetic publisher for local acceptance. [F-01](../publish-order-items/feature.md) owns the live publication path and is specified separately.

| Master rule | Feature rules | Product criterion | Contribution |
|---|---|---|---|
| MR-01 | BR-01, BR-02 | MAC-03 | Resolve a question to the same metric and period as manual selection. |
| MR-02 | BR-04 | MAC-03 | Compare both paths on the same snapshot and metric revision. |
| MR-03 | BR-03, BR-04, BR-05 | MAC-03, MAC-04 | Require explicit submission and check access in both operations. |
| MR-04 | BR-03, BR-06, BR-07 | MAC-03 | Distinguish clarification, unsupported intent and service failure. Preserve the user's draft. |

## 2. Business rules and decisions

| Rule | Meaning | Owner |
|---|---|---|
| BR-01 | Catalog v1 exposes ordered_item_value grouped by brand, with PLN or EUR. Show the historical price × quantity definition and Created/Paid policy from F-02. Preserve explicit constraints. A request for a different grouping, currency, filter or aggregation is unsupported. | Domain, inherited from F-02 |
| BR-02 | Require metric intent, brand grouping, period and currency. Accept a named calendar month with year or “previous month” in PL/EN. Resolve the latter in Python from the server clock in Europe/Warsaw at interpretation time. Return explicit dates with an exclusive end. A month without a year requires clarification. | Metric owner, proposed v1 |
| BR-03 | Ask for missing or ambiguous fields. “Sales” may refer to order value or receipts. Offer the available definition and let the analyst confirm its meaning. Explicit profit or payment intent is unsupported. Never silently substitute order value. | Product, proposed |
| BR-04 | Interpretation has no executor or snapshot dependency. The analyst reviews the candidate. Only an explicit Run submits the current edited filters to F-02. F-02 validates again and pins the snapshot at execution time. | Platform and web |
| BR-05 | Require the F-02 caller and Analytics.Read role before invoking Foundry. Recheck on submission. Only catalog identifiers and bounded period expressions are accepted from the model. Reject malformed output. No tools, SQL, Gold rows or user identity in the model context. | Platform |
| BR-06 | Keep the question and last applied result during failures. A changed question invalidates its proposal. Ignore stale responses after edits, cancellation or mode switches. Disable repeated submissions while pending. | Web |
| BR-07 | One bounded model call per explicit interpretation. No automatic retry. Preserve manual analysis during outages. Log request ID, outcome, latency, usage and model/prompt/catalog revisions without question text or tokens containing identity. | Platform |

Decisions for review are the required explicit grouping and currency, the date vocabulary, and a stateless clarification interaction. Proposed clarification asks the user to edit and resubmit a complete question, with missing fields listed in the selected language. This avoids retaining conversation history. The deployment owner selects a Foundry deployment after evaluation.

## 3. Architecture and technology

Reuse the [domain resolver](../../../../src/ecommerce_analytics_platform/domain/analysis.py), [analysis service](../../../../src/ecommerce_analytics_platform/application/analysis_service.py), [API contract](../../../../contracts/order-value/v1/openapi.json) and the [React analysis facade](https://github.com/MichalBoczula/ecommerce-analytics-platform-web/blob/main/src/app/features/analysis/application/use-analysis-facade.ts). Introduce a FastAPI route, Pydantic DTOs, a QuestionService, catalog and clock ports, and an interpreter port with a deterministic fake and an Azure AI Foundry adapter. Keep the approved metric definition shared with F-02. Put orchestration in service methods, following the Users pattern.

In React introduce an interpretation repository, RTK Query mutation and useQuestionFacade. Keep transient question input in the panel. Transfer validated candidate filters to the shared Redux draft on review and use the existing analysis form and result components. Terraform changes are conditional on the Azure environment requiring a deployment or identity grant. Pipeline and Gold schemas are unchanged.

## 4. Contracts

| Boundary | Producer → consumer | Version and source | Inputs and outputs | Failure behavior |
|---|---|---|---|---|
| POST /api/v1/analysis-proposals | React → FastAPI | Proposed additive OpenAPI operation interpretQuestion | Trimmed question of 1–1000 characters and locale pl-PL or en-GB. No extra fields. A discriminated response uses status. | 401/403 before provider, 422 invalid input, 502 invalid provider output, 503 timeout, disabled service or provider unavailable. |
| Interpretation port | QuestionService → adapter | Proposed internal v1 | Question, locale and permitted vocabulary → structured intent, explicit constraints, missing fields and period expression. Server owns clock, date arithmetic and response text. | Schema failure produces no candidate. An unsupported explicit constraint yields unsupported. |
| POST /api/v1/analyses | Reviewed form → F-02 | [Existing request](../../../../contracts/order-value/v1/request.json) | Submit the edited candidate using the existing request shape. Snapshot and revision appear in the execution result. | Existing 401, 403, 422 and 503 behavior. A valid empty result remains HTTP 200. |

Example input and the three mutually exclusive HTTP 200 outcomes follow. Only ready contains a candidate. The API renders messages from reviewed PL/EN text. Additional properties are rejected in each variant.

```json
{"question":"Porównaj wartość zamówionych pozycji według marki za listopad 2026 w PLN","locale":"pl-PL"}
```

```json
{"status":"ready","metric_revision":"v1","candidate":{"metric":"ordered_item_value","group_by":["brand"],"currency":"PLN","start_date":"2026-11-01","end_date_exclusive":"2026-12-01"}}
```

```json
{"status":"clarification_required","fields":["currency"],"message":"W jakiej walucie pokazać wynik, PLN czy EUR?"}
```

```json
{"status":"unsupported","reason":"metric_unavailable","message":"Dane o kosztach potrzebne do obliczenia zysku są niedostępne."}
```

Clarification fields are a nonempty subset of metric, group_by, period and currency. Unsupported reasons are metric_unavailable, grouping_unavailable, currency_unavailable, period_unavailable or constraint_unavailable. UI renders the trusted v1 definition alongside the candidate. Keep v1 immutable across preview and submission. A future metric revision needs a version-aware confirmation contract before rollout.

## 5. Feature flow through layers and objects

| Step | Layer and object.method | Input → output | Rule or state change | Failure path |
|---|---|---|---|---|
| 1 | AskAiPanel → useQuestionFacade.interpret → QuestionRepository.interpret | Question and locale → proposal request | Explicit action, request ID, pending state | Empty input stays local |
| 2 | FastAPI route → QuestionService.interpret_question | DTO and caller → allowed catalog | Check role first, capture one clock instant | 401/403, zero model calls |
| 3 | QuestionInterpreter.interpret → Foundry adapter | Allowed vocabulary and question → typed intent | One call, bounded input/output, no tools | 502/503, no candidate |
| 4 | QuestionService → period policy → domain.resolve | Intent → ready, clarification_required or unsupported | Resolve dates and validate complete F-02 payload | Missing details prompt clarification, explicit unsupported constraints stop |
| 5 | useQuestionFacade → review panel | Response → localized message or editable draft | Ignore stale response, show definition and exact period | Preserve edits, retry or discard |
| 6 | User selects Run → useAnalysisFacade.run → AnalysisRepository.run | Reviewed draft → F-02 request | One ordinary submission, zero additional model calls | Existing F-02 errors and loading state |
| 7 | AnalysisService.run_analysis → PublishedReader → DuckDbQueryExecutor | Validated plan and pinned version → result | Reauthorize, render chart, table and provenance | Empty and unavailable remain distinct |

```mermaid
flowchart TD
    question["Submit question"] --> access{"Access allowed?"}
    access -->|No| denied["Stop"]
    access -->|Yes| interpret["Interpret and validate"]
    interpret --> outcome{"Outcome"}
    outcome -->|Missing details| clarify["Edit question"]
    clarify --> question
    outcome -->|Unsupported| explain["Explain limitation"]
    outcome -->|Ready| draft["Review filters"]
    manual["Manual builder"] --> draft
    draft --> confirm{"Run selected?"}
    confirm -->|Yes| execute["Execute through F-02"]
    confirm -->|No| discard["Edit or discard"]
```

## 6. Acceptance criteria

| ID | Observable outcome | Rule |
|---|---|---|
| AC-01 | Equivalent PL/EN prompts produce the exact F-02 request for November 2026. Interpret reads zero snapshots and executes zero analyses. | BR-01, BR-04 |
| AC-02 | Relative month uses the server's Warsaw date, including year rollover and local midnight. | BR-02 |
| AC-03 | Missing fields or ambiguous meaning prompt clarification. A complete resubmission yields a proposal. Explicit unsupported constraints produce no candidate. | BR-01, BR-02, BR-03 |
| AC-04 | Confirmed and manual requests on S1 match rows, total, currency and revisions. Editing currency executes the edited request with zero further model calls. Discard performs no execution. | BR-04 |
| AC-05 | Unauthorized interpretation makes zero provider calls. Loss of access before confirmation blocks execution. Invalid provider output cannot populate the form. | BR-05 |
| AC-06 | Errors and late responses preserve current edits. Keyboard users can review, edit, discard and run. Manual mode stays available during an outage. | BR-06, BR-07 |
| AC-07 | Evaluation reports outcome and exact candidate agreement by language and version, plus latency and usage. CI runs offline. Azure evaluation requires an explicit run. | BR-05, BR-07 |

## 7. Test scenarios

| ID | Criterion | Given | When | Then | Level |
|---|---|---|---|---|---|
| TS-01 | AC-01 | PL and EN prompts in section 1 | Interpret with fake | Exact request fixture, zero Gold reads and executions | Service and contract |
| TS-02 | AC-02 | Clock at 2026-12-31T23:00Z, Warsaw already in January | Ask for previous month | 2026-12-01 through exclusive 2027-01-01 | Unit with frozen clock |
| TS-03 | AC-03 | Missing currency, missing year, or “sales” | Interpret then resubmit a complete question | Clarification identifies field, second response ready, zero executions | Contract and Playwright |
| TS-04 | AC-03 | Profit, paid receipts, city, USD or a product filter | Interpret | Unsupported with matching reason, no candidate | Parameterized service and eval |
| TS-05 | AC-04 | S1 and a ready November proposal | Confirm and compare to manual | A 200.00, B 130.00, total 330.00 PLN, same S1 and v1 | Paired Playwright with real F-02 |
| TS-06 | AC-04 | Ready PLN draft | Edit to EUR and run, or discard | EUR yields empty rows and 0.00 on S1, discard sends zero analyses | UI and API call counts |
| TS-07 | AC-05 | Missing identity, missing role, or revoked access | Interpret or confirm | 401/403 at the relevant boundary, no downstream call | API with spies |
| TS-08 | AC-05 | Provider returns malformed JSON or extra fields | Validate | 502, no draft, no execution | Adapter contract |
| TS-09 | AC-06 | Timeout or disabled model | Submit question | 503, retain input, manual analysis still works | API and UI |
| TS-10 | AC-06 | Delayed response | Edit or switch mode before completion | Old response ignored, current draft preserved | UI with controlled promises |
| TS-11 | AC-06 | Desktop and mobile, keyboard navigation | Review, discard, then interpret and run | Focus remains usable, one execution on confirmation | Playwright |
| TS-12 | AC-07 | Versioned bilingual corpus and fake adapter | Run offline, then opt in to Azure evaluation | Record exact matches by locale, revisions, latency and tokens, no raw prompts in operational logs | Eval and telemetry tests |

Proposed initial corpus contains ten intent pairs, each in PL and EN. Cover explicit PLN, explicit EUR, previous month, missing year, missing currency, ambiguous sales, profit, payments, city and an extra filter. Store expected status, candidate or reason/fields, and a frozen clock per case. Offline contract checks must pass all cases. For a live model propose at least 9 of 10 exact matches per language and zero executable proposals for ambiguous or unsupported cases. Report each miss. These are proposed pilot thresholds on a small corpus, subject to review. Track p50/p95 and token counts before setting a cost or latency target.

### Reference questions for the pilot

Freeze the clock at 2026-12-06T12:00:00Z. Ready outcomes use the November request from section 4, with the indicated currency. For clarification compare the field set. For unsupported intent compare the reason. Compare localized message meaning separately from exact structured fields.

| Case | Polish | English | Expected |
|---|---|---|---|
| Q01 | Porównaj wartość zamówionych pozycji według marki za listopad 2026 w PLN. | Compare ordered item value by brand for November 2026 in PLN. | ready, PLN |
| Q02 | Jaka była wartość zamówionych pozycji według marki w listopadzie 2026 w EUR? | What was the ordered item value by brand in November 2026 in EUR? | ready, EUR |
| Q03 | Pokaż wartość zamówionych pozycji według marki za poprzedni miesiąc w PLN. | Show ordered item value by brand for the previous month in PLN. | ready, PLN |
| Q04 | Pokaż wartość zamówionych pozycji według marki za listopad w PLN. | Show ordered item value by brand for November in PLN. | clarification_required, period |
| Q05 | Porównaj wartość zamówionych pozycji według marki za listopad 2026. | Compare ordered item value by brand for November 2026. | clarification_required, currency |
| Q06 | Pokaż sprzedaż według marki za listopad 2026 w PLN. | Show sales by brand for November 2026 in PLN. | clarification_required, metric |
| Q07 | Pokaż zysk według marki za listopad 2026 w PLN. | Show profit by brand for November 2026 in PLN. | unsupported, metric_unavailable |
| Q08 | Pokaż wpływy z płatności według marki za listopad 2026 w PLN. | Show payment receipts by brand for November 2026 in PLN. | unsupported, metric_unavailable |
| Q09 | Pokaż wartość zamówionych pozycji według miasta za listopad 2026 w PLN. | Show ordered item value by city for November 2026 in PLN. | unsupported, grouping_unavailable |
| Q10 | Pokaż wartość zamówionych pozycji według marki za listopad 2026 w PLN tylko dla modelu X. | Show ordered item value by brand for November 2026 in PLN for model X only. | unsupported, constraint_unavailable |

## 8. Implementation tasks and dependencies

| Task | Repository and scope | Depends on | Criteria and scenarios | Verification |
|---|---|---|---|---|
| T-01 | Platform contract, corpus, catalog and clock policy | Approved v1 decisions | AC-01–03, AC-07 / TS-01–04, TS-12 | Schema generation and fixture checks |
| T-02 | Platform service, route, interpreter port and fake | T-01 | AC-01–03, AC-05 / TS-01–04, TS-07–08 | pytest with call counters |
| T-03 | React generated types, repository, facade and review states | T-01, mock until T-02 | AC-03, AC-04, AC-06 / TS-03, TS-05–06, TS-09–11 | Vitest and Playwright |
| T-04 | Foundry adapter, configuration and opt-in evaluation | T-02, approved deployment for live run | AC-05–07 / TS-07–09, TS-12 | Offline provider tests and separate Azure report |
| T-05 | Paired integration on pinned platform revision | T-02 and T-03 | AC-04–06 / TS-05–07, TS-09–11 | Playwright with synthetic S1 and deterministic interpreter |

## 9. Evidence and completion

| Criterion | Evidence to collect | PR, commit and run | Result |
|---|---|---|---|
| AC-01 | TS-01 candidate equality and call counts | KAN-50 | Local checks in review |
| AC-02 | TS-02 frozen-clock tests | KAN-50 | Local checks in review |
| AC-03 | TS-03–04 clarification and unsupported cases | KAN-50 | Local checks in review |
| AC-04 | TS-05–06 paired results and request count | KAN-50 | Local checks in review |
| AC-05 | TS-07–08 authorization and malformed output | KAN-50 | Local checks in review |
| AC-06 | TS-09–11 outage, stale response and keyboard flow | KAN-50 | Local checks in review |
| AC-07 | TS-12 versioned offline and live evaluation reports | KAN-50 | Local checks in review |

[KAN-50](https://majk-in-clouds.atlassian.net/browse/KAN-50) tracks the local implementation and CI links. Verify Foundry on Azure separately. Disable interpretation to roll back while keeping the manual form available. Link executable test IDs and CI runs here before marking the feature verified.

Platform checks are in [test_proposals.py](../../../../tests/test_proposals.py). The provider contract exercises the SDK with a simulated HTTP transport. The web repository covers TS-03, TS-05–06 and TS-09–11 in tests/acceptance/questions.spec.ts on the pinned platform commit. The [offline evaluator](../../../../scripts/evaluate_proposals.py) covers TS-12. Live model evaluation, browser authentication and deployment remain pending. The immutable metric definition lives in the domain module alongside the F-02 resolver. The clock is an injected callable.
