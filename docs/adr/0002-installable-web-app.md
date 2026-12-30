# 2. The field app is an installable web app

**Status:** accepted.

## Context

Workers use different phones and are often without signal. There is no team to maintain two native apps.

## Decision

One web app, installed from the browser. A service worker keeps the app itself, and IndexedDB keeps the encounters that were not sent yet. The rest of the system is made of pages rendered by Django, with HTMX where a page should react without reloading.

## Consequences

- One codebase, no app stores, updates arrive by themselves.
- A shift has to be opened while there is a connection. After that, the app works alone.
- Some phones delete the data of web apps that are not used for days. Syncing at the end of each shift is part of the routine, and the app always shows how many records are waiting.
- Offline work requires HTTPS, or `localhost`.
