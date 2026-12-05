# <Product> | Project baseline

Owner <team> · Revision <date or commit> · Status <draft or accepted>

## Product and boundaries

Describe users, the decisions they make and the systems that own the source data. Link repositories and ADRs. Record what is already running and what is planned.

| Component and repository | Responsibility | Technology and reason | Version source | Current status |
|---|---|---|---|---|
| <component> | <boundary> | <stack and rationale> | <manifest or lockfile> | <implemented or proposed> |

## Architecture pattern

| Layer | Objects and responsibilities | Allowed dependencies | Reference implementation |
|---|---|---|---|
| <layer> | <endpoint, facade, service, policy, port or adapter> | <direction> | <link> |

Identify the composition root, who owns state, where validation occurs and which operations change persisted data. Include one representative flow. Describe how a feature can document an exception.

## Shared contracts and engineering conventions

- Link canonical schemas, generated consumers, contract version policy and error format.
- Record identity and authorization boundaries, data sensitivity, logging rules and relevant cost or performance budgets.
- Link local setup, test commands, CI workflows, delivery environments and rollback guidance.
- Define what evidence earns verified status. Name the owner of unresolved architectural decisions.
