# 1. Buy, extend or build

**Status:** accepted, for a study project only.

## Context

The organisation records its work in forms and spreadsheets, and one program uses Salesforce. It asked for whatever solves the problem: extending that CRM, adopting an established product or building something.

## Options

| | Licences, 25 users, one year | Main strength | Main weakness |
|---|---|---|---|
| Extend Salesforce | $12,600 | Already in use, any consultant can maintain it | Offline work depends on the licence |
| Casebook, Team | $29,700 | Cases ready to use | Price, offline work unknown |
| CharityTracker, Plus | $12,000 | Simple | Offline work unknown |
| CiviCRM | $0 | Free software, a community | Needs a partner to install and maintain |
| Build | $0 | Fits offline and anonymous work exactly | Depends on whoever wrote it |

The figures are public list prices seen in December 2026, with sources in the [specification](../specification.md#24-references). They leave out setup, training, support and hosting, which usually cost more than the licence.

## Decision

**A real organisation should start by extending the Salesforce it has**, after a two-week trial with real shifts that answers two questions:

1. Does it work for a whole shift without signal?
2. Can an anonymous encounter be recorded in under a minute?

Building is justified only if the current CRM and an established product both fail that trial, and there is money for maintenance every year.

Lantern is built because its purpose is to study the two hardest needs.

## Consequences

- The scope stays on what the products do worst: offline and anonymous recording.
- Nothing here should be read as a claim that building was the cheapest option.
- The scenarios of section 16 can be used as a checklist when evaluating a product.
