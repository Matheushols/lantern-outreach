# 4. The link between encounter and client is its own record

**Status:** accepted.

## Context

Many people are helped before they agree to have a profile, if they ever do. The usual design, a client field in the encounter, forgets who made the connection, when, and what was known before.

## Decision

An encounter never refers to a client. An `EncounterLink` does, with its origin, author and date. A link is undone, never deleted, and a partial unique index allows only one active link per encounter.

## Consequences

- The anonymous encounter is complete by itself.
- Every query about people passes through the links. A measure can change after a link is made, so reports that were sent are frozen.
