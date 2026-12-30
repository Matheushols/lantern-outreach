# 3. Records on the phone are sealed with a public key

**Status:** accepted.

## Context

A phone may be lost with a whole night of records about people who sleep outside.

## Options

- **A key derived from a PIN.** Whoever holds the phone can try every PIN.
- **A key kept by the browser and marked as not extractable.** It cannot be copied, but whoever controls the browser can still use it.
- **A public key.** The phone can write and cannot read.

## Decision

Each encounter is encrypted with a new AES-256-GCM key, and that key is encrypted with the RSA public key of the server (RSA-OAEP, SHA-256). The identifier travels outside and is authenticated, so two records cannot be swapped.

## Consequences

- A saved record cannot be reopened on the phone. Corrections are made in the office.
- Sealing protects against reading, not against writing. Who sent a record is established by the session and by the device, not by the seal.
- Losing the private key means losing the records still on the phones. It needs its own backup, away from the database.
- Changing the key requires every phone to sync first.
