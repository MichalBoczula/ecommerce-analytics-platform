# Specification-driven development

A feature spec should let a business reviewer predict the outcome, a developer locate each responsibility and a tester prove the behavior. Start with the example that distinguishes a correct implementation from a plausible mistake.

## Files to use

| File | When to use it |
|---|---|
| [Master template](templates/master.md) | Copy once per product. Record stable architecture, technology, conventions and ownership. |
| [Product master](master.md) | Product outcomes, HLD, feature index and shared decisions for the platform, web and infrastructure repositories. |
| [Feature template](templates/feature.md) | Copy for one observable capability. Keep requirements, object design, tests and tasks together while they fit comfortably. |
| [Feature F-01](features/publish-order-items/feature.md) | Review recoverable publication of order items for the Azure MVP. |
| [Feature F-02](features/order-value-by-brand/feature.md) | Review one query from React to Gold, with a manually computed result and failure scenarios. |
| [Feature F-03](features/interpret-business-question/feature.md) | Review PL/EN question interpretation, clarification and confirmation through F-02. |
| [Feature F-04](features/order-cohort-settlement/feature.md) | Review payment and invoice counts for an order cohort. |
| [Infrastructure TF-01](https://github.com/MichalBoczula/ecommerce-analytics-platform-terraform/blob/272c027fc9edc73462be228b9549e1d79f6f6e16/docs/sdd/features/azure-dev-foundation/feature.md) | Review the Azure DEV foundation in the owning Terraform repository. |

## Workflow

1. Open a feature folder under `docs/sdd/features/<slug>/` in the owning repository. Start with `feature.md` from the feature template. Link the Jira card and master.md. Keep the feature ID in the title and add it to the master index. Pin the reviewed spec revision in consumer PRs when multiple repositories participate.
2. Write the actor, business decision, example inputs and expected output before selecting classes. Record scope, rules, negative outcomes and testable acceptance criteria. Resolve questions that change the expected result before implementing the affected slice.
3. Trace the call sequence through the actual objects. Label proposed names. Name the owner of each validation and side effect. Separate background preparation from request execution. Agree on the producer and consumer contract.
4. Derive tests and small tasks from the criteria. For a larger feature, move design and tasks to sibling `design.md` and `tasks.md` files and link them from the spec. A small change can stay in one file.
5. Review the specification as a PR or as the first commit of the feature PR. Mark it accepted when the team agrees on the behavior. Implement one slice at a time. Start with the failing test when practical. Keep Jira focused on ownership and progress.
6. Link actual test identifiers, commit and CI run to the criteria. Mark the feature verified only for the scope covered by evidence. Track deployment verification separately if applicable. A passing documentation PR validates the repository baseline only.
7. When behavior changes, revise the spec, contract and examples together. Preserve stable IDs and record superseded rules. A consumer references the updated revision after compatibility checks. Correct implementation defects against the agreed example.

## Keep the process proportional

For a small change use the goal, a rule, the affected flow, a criterion, a scenario and a task with verification. Link existing contracts. Remove unused prompts. For cross-repository changes keep one canonical feature spec and separate tasks for each repository. An agent can work from a task ID, a pinned spec and contract, allowed files and a verification command. Ask it to report unresolved decisions and evidence.

Use an ADR for a durable architectural decision with alternatives. Keep endpoint schemas in OpenAPI, data schemas in the versioned contract and executable behavior in tests. The feature spec explains their intent and links to them. LiveDocs can later expose verified flows and scenarios.

## Optional sections by feature

| Area | Questions worth answering |
|---|---|
| API or .NET service | Who is authorized? Which DTO, policy, repository and transaction are involved? Which errors and retry semantics are observable? |
| React or Angular | Who owns draft and server state? What happens on loading, empty, failure and stale response? Can the task be completed by keyboard? |
| Data pipeline | What is one row? Which keys, clock, currency, deduplication and late-data rules apply? How do retry, rollback and backfill affect the published version? |
| AI | What structured output is allowed? When should the model clarify or abstain? Which versioned PL/EN examples and evaluation thresholds determine acceptance? |
| Terraform | What changes by environment? Who owns state and identities? What should the plan show, what costs persist and how is the change reversed? |
