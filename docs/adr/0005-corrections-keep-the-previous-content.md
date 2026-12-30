# 5. Corrections keep the previous content

**Status:** accepted.

## Context

R05 asks that a saved encounter is not overwritten without a trace. Every measure, however, needs the corrected content.

## Decision

The encounter holds the content in force. Each correction first copies the content it replaces to an `EncounterRevision`, with author, date and reason, in the same transaction. The identifier, author, times and `content_hash` of the encounter never change, so the phone can still send the original again.

## Consequences

- Measures read one table and need no rule about versions.
- The original is the content of the first revision. Nothing is lost, and the history page shows every step.
