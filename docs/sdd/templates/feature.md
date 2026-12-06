# <Feature ID> | <Outcome in the user's words>

Status <draft / accepted / implemented / verified> · Owner <team> · Jira <link> · Product master <link to ../../master.md> · Revision <commit or date>

## 1. Feature description and scope

As <actor>, I want <capability> so I can <decision or outcome>. Describe the trigger, preconditions, successful output and explicit exclusions. Include a small input with an independently computed result.

| Master rule | Feature rule | Product criterion | Contribution |
|---|---|---|---|
| MR-01 | BR-01 | MAC-01 | <which part this feature proves> |

## 2. Business rules and decisions

| Rule | Meaning | Source or decision owner |
|---|---|---|
| BR-01 | <precise inclusion, exclusion or invariant> | <source or proposed decision> |

Record open questions with owner and impact. Separate proposed assumptions from confirmed behavior.

## 3. Architecture and technology

Link the product master. Identify affected repositories, existing objects to reuse, new objects and any deviation with rationale. Specify technology only where it changes implementation or verification.

## 4. Contracts

| Boundary | Producer → consumer | Version and source | Inputs and outputs | Failure or compatibility behavior |
|---|---|---|---|---|
| <HTTP, event, data, port or UI> | <owners> | <schema link or proposed contract> | <types, required fields, units, nullability> | <error and consumer behavior> |

## 5. Feature flow through layers and objects

| Step | Layer and object.method | Input → output | Rule, state change or side effect | Failure path |
|---|---|---|---|---|
| F-01 | <entry point> | <input → next call> | <validation owner> | <observable outcome> |
| F-02 | <service or facade> | <call → result> | <rule ID> | <stop, retry or recover> |
| F-03 | <port → adapter> | <request → data> | <read/write and transaction boundary> | <error mapping> |

Describe the return path to the actor. Separate async or batch flows when they have a different trigger. Use a sequence diagram when branching or concurrency needs explanation.

## 6. Acceptance criteria

| ID | Observable outcome | Rule |
|---|---|---|
| AC-01 | <given an input, specify the output, units and tolerance> | BR-01 |
| AC-02 | <state what happens for an invalid or unavailable input> | <rule ID> |

## 7. Test scenarios

| ID | Criterion | Given | When | Then | Test level and fixture |
|---|---|---|---|---|---|
| TS-01 | AC-01 | <initial state> | <action> | <expected result> | <unit, integration, contract, BDD, E2E or AI eval> |
| TS-02 | AC-02 | <failure condition> | <action> | <error and absence of side effects> | <level and fixture> |

Use one row per distinct scenario. Include relevant boundary values. Reuse scenario IDs in executable tests or record their paths in the evidence table. Add performance, privacy, authorization, cost or accessibility criteria when the feature depends on them.

## 8. Implementation tasks and dependencies

| Task | Repository and scope | Depends on | Criteria and scenarios | Verification |
|---|---|---|---|---|
| T-01 | <small reviewable change> | <contract or task> | AC-01 / TS-01 | <command or measurable check> |

## 9. Evidence and completion

| Criterion | Executable test or manual procedure | PR, commit and run | Result |
|---|---|---|---|
| AC-01 | <path and test ID> | <links> | <planned / passed / failed> |

Before implementation, agree on the example, contracts and observable failures. At completion, account for every criterion and link evidence. Record outstanding risks, deployment status and recovery steps when relevant. Keep design-only examples marked planned.
