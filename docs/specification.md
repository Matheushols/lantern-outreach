# Specification

> What Lantern was built from. To install it, see the [README](../README.md). Where this text and a [decision record](adr/) disagree, the record is right. In particular, [ADR 6](adr/0006-hide-more-than-the-small-cells.md) replaces the algorithm of section 10.2.

Lantern helps a nonprofit that works with people experiencing homelessness. Outreach workers record encounters on a phone, with or without a connection. Case managers follow each person over time. Managers see how each program is doing against its contracts.

**Repository:** `lantern-outreach`

**Tech stack:** Python, Django, PostgreSQL, TypeScript, HTMX, Docker Compose, pytest, Playwright. Everything is free, open source and runs locally.

The organisation, the city, the people and the figures are fictional. The prices in [section 4](#4-buy-extend-or-build) are real, with sources and dates.

> This is a study project. It is not legal advice, and it must not hold data about real people without a review by a privacy lawyer and a security professional.

---

## Contents

1. [Quick start](#1-quick-start)
2. [The problem](#2-the-problem)
3. [Scope](#3-scope)
4. [Buy, extend or build](#4-buy-extend-or-build)
5. [Business rules](#5-business-rules)
6. [Architecture](#6-architecture)
7. [Data](#7-data)
8. [Recording in the field](#8-recording-in-the-field)
9. [Case management](#9-case-management)
10. [Measures and reports](#10-measures-and-reports)
11. [Migration from spreadsheets](#11-migration-from-spreadsheets)
12. [Security and privacy](#12-security-and-privacy)
13. [Quality attributes](#13-quality-attributes)
14. [Decisions](#14-decisions)
15. [Worked example](#15-worked-example)
16. [Tests](#16-tests)
17. [Repository structure](#17-repository-structure)
18. [Docker](#18-docker)
19. [Pilot and handover](#19-pilot-and-handover)
20. [Conventions](#20-conventions)
21. [Branches](#21-branches)
22. [Commits](#22-commits)
23. [Implementation plan](#23-implementation-plan)
24. [References](#24-references)

---

## 1. Quick start

Requires Docker.

```bash
cp .env.example .env                       # follow the comments in the file
docker compose up -d --build --wait
docker compose exec web python manage.py load_demo
```

| Address | What |
|---|---|
| `http://localhost:8000/field/` | Field app |
| `http://localhost:8000/` | Cases, reports and administration |

`load_demo` creates fictional people and one user for each role, and prints their passwords.

---

## 2. The problem

The organisation records its work in several online forms and spreadsheets. One program uses a separate CRM.

| Who | What goes wrong today |
|---|---|
| **Outreach worker** | Types with cold hands, often without signal. The form is long, so notes are written on paper and copied the next day |
| **Case manager** | Looks for one person in five places, sometimes under three spellings |
| **Program manager** | Spends days adding up spreadsheets for a funder, and two people reach different totals |
| **The person being helped** | Tells the same story again and again, and does not know who can read it |

The system has to respect one fact: **many people accept a blanket and a conversation, but not a file with their name on it.** Anonymous help must be a normal way of working, not an incomplete form.

---

## 3. Scope

### Included

- **Field app:** encounters, services, referrals and naloxone or supplies given, online or offline.
- **Cases:** profiles, consent, assignments, service plans, notes, tasks, referrals and outcomes.
- **Reports:** contract targets, filters, saved reports and exports.
- **Migration:** import of the old spreadsheets, with review before saving.
- **Administration:** users, roles, programs, areas, services and forms' options, without a developer.

### Left out

| Item | Reason |
|---|---|
| Submission to the regional homelessness system (HMIS) | Each region has its own vendor and agreement. Lantern uses compatible concepts, but is not a certified HMIS |
| Clinical records | Different rules and obligations |
| Tracking of workers by GPS | Nobody asked for it, and it would cost their trust |
| Automatic decisions or risk scores about people | Not acceptable without evidence and oversight |
| Hosting | The project runs locally |

---

## 4. Buy, extend or build

The request is open: extend the CRM already in use, adopt an established product or build something. The choice deserves an honest comparison before any code.

### 4.1 Cost of licences

Assuming **25 users**, at public list prices seen in December 2026:

| Option | Published price | 25 users, one year |
|---|---|---|
| **Salesforce Nonprofit Cloud Core** | $70 per user per month, with 10 free licences for eligible nonprofits | 15 × $840 = **$12,600** |
| **Casebook**, Team plan | $99 per user per month, billed annually | 25 × $99 × 12 = **$29,700** |
| **CharityTracker**, Plus plan | $40 per user per month | 25 × $40 × 12 = **$12,000** |
| **Bonterra Apricot** | On request | Unknown |
| **CiviCRM** (AGPL) | No licence fee | $0 |
| **Lantern** | No licence fee | $0 |

The plans are the cheapest that cover the need, not the cheapest advertised. Casebook's $29 plan is limited to three users, and audit logs start with the Team plan. CharityTracker's $20 plan does not list referrals or outcomes.

Nonprofits may obtain discounts beyond the free licences. No row includes setup, training or support, and hosting is extra for the last two. A zero in this table does not mean free.

### 4.2 Fit

| Need | Extend Salesforce | Established product | CiviCRM | Build |
|---|---|---|---|---|
| Cases, plans, tasks | Strong | Strong | Good | Must be built |
| Anonymous encounters linked later | Configurable | Varies, must be tested | Configurable | Designed for it |
| Offline recording | Must be verified for the licence chosen | Varies, must be tested | Through a separate app | Designed for it |
| Reports by the staff themselves | Strong | Good | Good | Limited to what is built |
| Vendor support | Yes | Yes | Community and partners | **None** |
| Who fixes it in three years | Any consultant | The vendor | A partner | Someone who has to be found and paid |

### 4.3 Recommendation

**For a real organisation, start by extending the Salesforce it already has.** One program knows it, the first licences may cost nothing, and it does not depend on one developer. Before paying for more licences, run a two-week trial with real shifts that answers two questions: does it work without signal, and does an anonymous encounter take under a minute?

Building is justified only if both the current CRM and an established product fail that trial, **and** the organisation can fund maintenance every year.

**Lantern is built because its purpose is to study the problem.** It takes the two hardest needs, offline and anonymous, and shows how they can be solved. It can also serve as a checklist for evaluating products.

---

## 5. Business rules

### Encounters

- **R01: anonymous by default.** An encounter needs only the shift, an area and what happened. A name is never required to receive help.
- **R02: under a minute.** The usual encounter is recorded with a few taps. Everything else is optional.
- **R03: recorded once.** The same encounter sent again does not count twice.
- **R04: the shift decides the date.** A shift from 22:00 to 04:00 counts entirely on the day it started. The real time is also kept.
- **R05: corrections leave a trace.** A saved encounter is not overwritten. A correction creates a revision, with author and reason.
- **R06: no exact location.** Only the area is stored.

### People

- **R07: consent before a profile.** A profile requires a recorded consent: what was agreed, how and when.
- **R08: linking needs consent and a person.** An anonymous encounter is linked to a client only when the client agrees. The link can be undone.
- **R09: withdrawal is respected.** After withdrawal, the profile leaves daily use and new links are blocked. What must be kept, and for how long, follows the organisation's legal policy.
- **R10: duplicates are suggested, never merged automatically.** A person decides, and a merge can be undone.

### Access

- **R11: need to know.** Staff see clients of the programs they belong to.
- **R12: restricted notes.** Sensitive notes are visible only to the assigned case manager and the program manager.
- **R13: leadership sees totals.** The executive role has no access to individual profiles.
- **R14: reading is recorded too.** Opening a profile or a restricted note leaves an audit entry.

### Reports

- **R15: one definition per measure.** Dashboards, reports and exports use the same calculation.
- **R16: encounters are not people.** Anonymous encounters count as encounters and never as distinct people.
- **R17: small groups are hidden.** For anyone without access to the profiles, and in every export for third parties, counts from 1 to 9 are not shown.

---

## 6. Architecture

### 6.1 Topology

```mermaid
flowchart LR
    worker([Outreach worker])
    office([Case and program managers])
    lead([Leadership])

    subgraph phone [Phone]
        pwa["field app<br/>installable web app"]
        queue[("sealed queue<br/>IndexedDB")]
    end

    subgraph server [Server]
        web["web<br/>Django"]
        db[("PostgreSQL")]
    end

    worker --> pwa
    pwa --> queue
    queue -->|"sync when there is a connection"| web
    office --> web
    lead --> web
    web --> db
```

One Django application and one database. The volume is small, and the difficult part is the field, not the server.

### 6.2 Modules

| Module | Responsibility | May use |
|---|---|---|
| `organization` | Users, roles, programs, areas, shifts, audit | — |
| `outreach` | Encounters, revisions, sync | `organization` |
| `clients` | Profiles, consent, links, duplicates | `organization`, `outreach` |
| `casework` | Assignments, plans, notes, tasks, referrals, outcomes | `organization`, `clients` |
| `reporting` | Measures, targets, reports, exports | all of the above, read only |
| `migration` | Spreadsheet import | `organization`, `outreach`, `clients` |

The allowed dependencies are checked on every build with `import-linter`.

### 6.3 Domain model

```mermaid
classDiagram
    direction LR
    class Shift {
        +Program program
        +date serviceDate
        +datetime startsAt
    }
    class Encounter {
        +UUID id
        +Area area
        +datetime recordedAt
        +string note
    }
    class ServiceGiven {
        +ServiceType type
        +int quantity
    }
    class EncounterLink {
        +LinkOrigin origin
        +User linkedBy
        +datetime undoneAt
    }
    class Client {
        +string displayName
        +ClientStatus status
        +Client mergedInto
    }
    class Consent {
        +ConsentScope scope
        +string method
        +datetime withdrawnAt
    }
    class Case {
        +Program program
        +User manager
        +CaseStatus status
    }
    class CaseNote {
        +string body
        +bool restricted
    }
    class Task {
        +date dueOn
        +bool done
    }
    class Measure {
        +MeasureKind kind
        +filters
    }
    class ContractTarget {
        +int target
        +date startsOn
        +date endsOn
    }

    Shift "1" --> "*" Encounter
    Encounter "1" *-- "*" ServiceGiven
    Encounter "1" --> "*" EncounterLink
    EncounterLink --> Client
    Client "1" *-- "1..*" Consent
    Client "1" --> "*" Case
    Case "1" *-- "*" CaseNote
    Case "1" *-- "*" Task
    ContractTarget --> Measure
```

`Encounter` has no client field. The connection is always an `EncounterLink`, whether the person was known at the time or recognised months later. That keeps both histories truthful: what was recorded, and who connected it afterwards.

---

## 7. Data

```mermaid
erDiagram
    PROGRAM ||--o{ MEMBERSHIP : has
    USER ||--o{ MEMBERSHIP : holds
    PROGRAM ||--o{ SHIFT : runs
    SHIFT ||--o{ ENCOUNTER : contains
    AREA ||--o{ ENCOUNTER : located_in
    ENCOUNTER ||--o{ SERVICE_GIVEN : provides
    ENCOUNTER ||--o{ ENCOUNTER_REVISION : corrected_by
    ENCOUNTER ||--o{ ENCOUNTER_LINK : linked_by
    CLIENT ||--o{ ENCOUNTER_LINK : receives
    CLIENT ||--|{ CONSENT : gives
    CLIENT ||--o{ CASE : has
    PROGRAM ||--o{ CASE : owns
    CASE ||--o{ CASE_NOTE : contains
    CASE ||--o{ TASK : plans
    CASE ||--o{ REFERRAL : makes
    MEASURE ||--o{ CONTRACT_TARGET : used_by
    PROGRAM ||--o{ CONTRACT_TARGET : commits_to

    ENCOUNTER {
        uuid id PK
        bigint shift_id FK
        bigint area_id FK
        bigint recorded_by_id FK
        timestamptz recorded_at
        timestamptz received_at
        char content_hash
        varchar note
        varchar client_hint
    }
    ENCOUNTER_LINK {
        bigint id PK
        uuid encounter_id FK
        bigint client_id FK
        varchar origin
        bigint linked_by_id FK
        timestamptz linked_at
        timestamptz undone_at
    }
    CLIENT {
        bigint id PK
        varchar display_name
        varchar search_name
        date birth_date
        varchar status
        bigint merged_into_id FK
    }
    CONSENT {
        bigint id PK
        bigint client_id FK
        varchar scope
        varchar method
        timestamptz given_at
        timestamptz withdrawn_at
    }
    CASE_NOTE {
        bigint id PK
        bigint case_id FK
        text body
        boolean restricted
    }
    AUDIT_ENTRY {
        bigint id PK
        bigint user_id
        varchar action
        varchar object_type
        varchar object_id
        timestamptz occurred_at
    }
```

The central tables, simplified:

```sql
CREATE TABLE encounter (
    id              uuid PRIMARY KEY,          -- created on the phone
    shift_id        bigint      NOT NULL,
    area_id         bigint      NOT NULL,
    recorded_by_id  bigint      NOT NULL,
    recorded_at     timestamptz NOT NULL,
    received_at     timestamptz NOT NULL DEFAULT now(),
    content_hash    char(64)    NOT NULL,
    note            varchar(500) NOT NULL DEFAULT '',
    client_hint     varchar(100) NOT NULL DEFAULT ''
);

CREATE TABLE encounter_link (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    encounter_id  uuid        NOT NULL REFERENCES encounter (id),
    client_id     bigint      NOT NULL,
    origin        varchar(12) NOT NULL CHECK (origin IN ('recorded', 'recognised', 'imported')),
    linked_by_id  bigint      NOT NULL,
    linked_at     timestamptz NOT NULL DEFAULT now(),
    undone_at     timestamptz
);

-- An encounter belongs to one client at a time. Undone links stay as history.
CREATE UNIQUE INDEX one_active_link_per_encounter
    ON encounter_link (encounter_id) WHERE undone_at IS NULL;
```

`client_hint` holds what the worker typed about a known client while offline, such as a nickname. It is cleared when someone confirms or discards the match.

---

## 8. Recording in the field

### 8.1 The screen

One screen, large buttons, readable at night:

1. **Area:** suggested from the phone's position, changed with one tap.
2. **What was given:** socks, food, water, naloxone, a ride, a conversation.
3. **Who:** "Anonymous" is already selected.
4. **Save.**

Below that, optional and closed: referral, note, follow-up. Buttons are at least 48 pixels high, and nothing depends on colour alone. The app shows how many records are waiting, so that nobody wonders whether the work was saved.

### 8.2 The position never leaves the phone

The app carries the map of areas. It compares the position with that map **on the phone**, keeps the name of the area and forgets the coordinates. The server cannot leak what it never received.

### 8.3 A phone that can write but cannot read

A stolen phone must not reveal who sleeps where. Each saved encounter is sealed with the **server's public key**. Only the server has the private key, so the phone itself cannot open the record again.

```ts
const encode = (value: unknown) => new TextEncoder().encode(JSON.stringify(value));

/** Encrypts an encounter so that only the server can read it. */
export async function seal(encounter: Encounter, serverKey: CryptoKey): Promise<SealedEncounter> {
  const contentKey = await crypto.subtle.generateKey({ name: "AES-GCM", length: 256 }, true, ["encrypt"]);
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const id = new TextEncoder().encode(encounter.id);

  const content = await crypto.subtle.encrypt(
    // The id travels outside the envelope. Authenticating it prevents swapping two records.
    { name: "AES-GCM", iv, additionalData: id },
    contentKey,
    encode(encounter),
  );
  const rawKey = await crypto.subtle.exportKey("raw", contentKey);
  const wrappedKey = await crypto.subtle.encrypt({ name: "RSA-OAEP" }, serverKey, rawKey);

  return { id: encounter.id, iv, content, wrappedKey };
}
```

The price is clear: once saved, a record can be corrected only in the office or online. It is a good trade, and R05 already asks for corrections to leave a trace.

Client profiles are not stored on the phone either. Offline, the worker types a hint, and the match is confirmed after the sync.

### 8.4 Sync

```mermaid
sequenceDiagram
    autonumber
    participant P as Phone
    participant W as web
    participant D as PostgreSQL

    P->>W: POST /api/sync (sealed records)
    W->>W: opens and validates each one
    W->>D: INSERT ... ON CONFLICT (id) DO NOTHING
    W--xP: connection lost
    Note over P: nothing is deleted without an answer
    P->>W: the same records again
    W->>D: already there
    W-->>P: saved, for each id
    P->>P: removes the confirmed records
```

Each record gets its own answer, so one invalid record does not hold back the others:

| Answer | Meaning | The phone |
|---|---|---|
| `saved` | Stored now or before | Removes it |
| `rejected` | Cannot be accepted as it is. Kept on the server for a supervisor | Removes it and warns |
| no answer | Unknown | Keeps it and tries again |

```python
def store(encounter: EncounterData, *, user: User) -> SyncResult:
    """Saves an encounter once, however many times the phone sends it (R03)."""
    created = Encounter.objects.bulk_create(
        [encounter.to_model(recorded_by=user)], ignore_conflicts=True
    )
    stored = Encounter.objects.get(pk=encounter.id)

    if stored.content_hash != encounter.content_hash or stored.recorded_by_id != user.id:
        return quarantine(encounter, reason="Same id, different content", user=user)

    return SyncResult.saved(encounter.id)
```

The hash covers the content of the encounter, not its envelope, because sealing the same record twice produces different bytes.

### 8.5 Wrong clocks

The phone sends its current time with each sync. If it differs from the server's by more than 5 minutes, the times of that batch are corrected by the difference, and both values are kept.

---

## 9. Case management

### 9.1 From stranger to client

```mermaid
sequenceDiagram
    autonumber
    participant C as Person
    participant W as Case manager
    participant L as Lantern

    C->>W: "You gave me a blanket last week"
    W->>C: explains what would be kept and who can see it
    C-->>W: agrees
    W->>L: records the consent and creates the profile
    W->>L: looks for anonymous encounters by area and date
    W->>C: confirms which ones were theirs
    W->>L: links the encounters
```

The search never suggests "this could be the same person" for anonymous encounters. That would turn anonymity into a delay. The person is the source.

### 9.2 Roles

| Role | Encounters | Profiles | Restricted notes | Reports |
|---|---|---|---|---|
| Outreach worker | Own shifts | Name and basic needs, own programs | No | Own work |
| Case manager | Own programs | Own programs | Own cases | Own programs |
| Program manager | Own programs | Own programs | Own programs | Own programs |
| Executive | Totals only | No | No | All programs, totals |
| Administrator | No | No | No | No |

The administrator manages users and lists but cannot read cases. Technical power over the system is not a reason to see people's lives.

Every query for clients goes through one method, `Client.objects.visible_to(user)`. A test fails if a view reads clients in any other way.

### 9.3 Duplicates

A command compares names, spellings and birth dates, and builds a list of possible duplicates. A person compares both profiles side by side and chooses. The merged profile keeps its data and points to the one that remains, so the merge can be undone.

### 9.4 Life cycle of a case

```mermaid
stateDiagram-v2
    [*] --> OPEN: consent recorded
    OPEN --> ACTIVE: case manager assigned
    ACTIVE --> ON_HOLD: contact lost
    ON_HOLD --> ACTIVE: contact again
    ACTIVE --> CLOSED: outcome recorded
    ON_HOLD --> CLOSED: 90 days, reviewed by a person
    CLOSED --> ACTIVE: reopened
```

"Contact lost" is not a failure to hide. It has its own state, so that the follow-up is visible.

---

## 10. Measures and reports

### 10.1 One definition

| Kind of measure | Counts | Anonymous |
|---|---|---|
| `encounters` | Encounters, each one once | Included |
| `services` | Units given | Included |
| `distinct_clients` | People with an active link in the period | **Never included** |
| `outcomes` | Cases closed with a given outcome | Not applicable |

```sql
SELECT count(DISTINCT coalesce(c.merged_into_id, c.id)) AS distinct_clients
FROM encounter e
JOIN shift s          ON s.id = e.shift_id
JOIN encounter_link l ON l.encounter_id = e.id AND l.undone_at IS NULL
JOIN client c         ON c.id = l.client_id
WHERE s.program_id = $1
  AND s.service_date BETWEEN $2 AND $3;
```

A merge always points to a profile that is not merged itself, so there are no chains to follow.

A linked encounter can change a past total. That is correct, but a funder may already have received the old one. For that reason, a report that is sent is **frozen**: it keeps its figures and date, and later differences are shown beside it.

### 10.2 Hiding small groups

"One person served in Eastgate" may identify someone. Hiding only that cell is not enough, because the total would reveal it.

```python
THRESHOLD = 10


def protect(counts: dict[str, int]) -> tuple[dict[str, int | None], int | None]:
    """Hides counts from 1 to 9 (R17). None means "fewer than can be shown"."""
    hidden = {key for key, value in counts.items() if 0 < value < THRESHOLD}

    # The total minus the visible cells gives the sum of the hidden ones.
    # Hide the next smallest cells until that sum reveals nothing small.
    others = sorted((value, key) for key, value in counts.items() if value >= THRESHOLD)
    while hidden and others and (
        len(hidden) == 1 or sum(counts[key] for key in hidden) < THRESHOLD
    ):
        hidden.add(others.pop(0)[1])

    cells = {key: None if key in hidden else value for key, value in counts.items()}
    total = sum(counts.values())
    safe = not hidden or (len(hidden) > 1 and sum(counts[key] for key in hidden) >= THRESHOLD)
    return cells, total if safe else None
```

This protects one table at a time. Several tables about the same people, compared with each other, can still reveal something. Exports for third parties are therefore reviewed by a person, and the documentation says so.

### 10.3 Reports without a developer

An authorised user chooses a measure, up to two groupings (program, area, service, month, staff member) and filters. The result can be saved, shared with a role and exported to CSV or Excel. Free text never enters a report, and cells that begin like a formula are exported as text.

---

## 11. Migration from spreadsheets

```mermaid
flowchart LR
    file["CSV file"] --> staging["staging<br/>rows as they came"]
    staging --> map["mapping<br/>columns and values"]
    map --> check["validation"]
    check --> preview["preview<br/>nothing saved yet"]
    preview -->|"a manager approves"| load["load"]
    check -->|"problems"| fix["list of errors<br/>by row"]
    fix --> staging
```

| Rule | Reason |
|---|---|
| The original row is kept in staging | Any figure can be traced to its source |
| Loading the same file twice changes nothing | Imports are repeated until they are right |
| Rows with problems are listed, never guessed | A wrong date is worse than a missing one |
| Each load is a batch that can be undone | Until someone edits its records |
| Totals are compared with the spreadsheet | The manager signs off on numbers, not on a feeling |
| Old profiles without consent are imported as restricted | Consent cannot be invented afterwards |

After the migration is signed off, staging is deleted, because it holds personal data.

---

## 12. Security and privacy

| Risk | Treatment |
|---|---|
| Lost or stolen phone | Records are sealed and no profiles are stored. The supervisor blocks the device. Records not yet synced are lost, and the supervisor sees when the last sync happened |
| Weak or shared passwords | Argon2, checks against common passwords, limited attempts and a second factor (TOTP) for office roles |
| Session left open | 30 minutes without activity in the office. In the field, the session lasts for the shift, up to 14 hours |
| Curious colleague | R11, R12 and R14. Managers review the access log |
| Request forged from another site | Django's CSRF protection, `SameSite` cookies |
| Sensitive notes in a stolen backup | Restricted notes are encrypted by the application, with a key kept outside the database |
| Personal data in logs or error pages | Logs hold identifiers only. Tests check that names do not appear |
| Export leaving the building | Recorded, limited by role, marked with who exported and when |
| Demand from authorities for data | Out of the software's reach. Collecting less, as in R01 and R06, is the best protection |

### Rules that may apply

Health privacy law, protections for substance use treatment records, for survivors of domestic violence and for minors, funder requirements and state law may all apply. Which ones do depends on the programs. **A lawyer has to answer that before real data is used.** Lantern offers the mechanisms: consent, roles, restriction, audit and removal.

---

## 13. Quality attributes

These are targets, to be measured during implementation.

| Attribute | Scenario | Measure |
|---|---|---|
| **Usability** | Worker records an anonymous encounter with gloves on | Under 60 seconds, at most 5 taps |
| **Availability** | No signal for a whole shift | Every encounter saved and synced later |
| **Integrity** | The connection fails in the middle of a sync | No encounter lost or duplicated |
| **Confidentiality** | A phone is stolen with 40 records waiting | None can be read |
| **Correctness** | Two managers calculate the same measure | The same number |
| **Performance** | Quarterly report over 50,000 encounters | Under 2 seconds |
| **Footprint** | The whole environment | At most 384 MB of memory |

---

## 14. Decisions

| # | Decision | Alternative and why not |
|---|---|---|
| 1 | **Installable web app** | Native apps need two codebases and app stores. One limit is accepted: some phones delete data of web apps that are not used, so syncing at the end of each shift is part of the routine |
| 2 | **Django with server-rendered pages** | A separate front end doubles the work for screens made of forms and tables. Only the field app needs to run by itself |
| 3 | **Sealing with a public key** | A key protected by a PIN could be broken by trying every PIN |
| 4 | **Area calculated on the phone** | Storing coordinates would allow maps of where people sleep |
| 5 | **Link as its own record** | A client field in the encounter would erase the history of who connected it and when |
| 6 | **Encounters are added, not edited, by the phone** | It removes sync conflicts entirely, the hardest problem of offline apps |
| 7 | **Reports inside the application** | A BI tool such as Metabase is more powerful, but adds a service and would need its own copy of the access rules |
| 8 | **Merging decided by people** | A wrong merge exposes one person's history to another |

Decisions that are hard to reverse get a full record in `docs/adr/`.

---

## 15. Worked example

The city of **Lakeport** and everyone in it are fictional.

### 15.1 Tuesday, 19 January 2027, 22:00: a cold night

Rosa and Theo start a shift at −12 °C. Rosa's phone has no signal for most of the night.

| | Count |
|---|---|
| Encounters | **38** |
| Anonymous | 24 |
| With a known client | 14, for 12 different people (two were seen twice) |

At 04:00, near the office, the phone finds a connection and sends 38 records. The server saves them, but the answer is lost. The phone sends all 38 again and receives 38 confirmations. **The database has 38 encounters, not 76.** All of them count on 19 January, including those after midnight (R04).

### 15.2 The effect on the contract

The first-quarter contract asks for 600 encounters and 240 distinct people. Of the 12 people seen, 5 had not been seen in the quarter.

| Measure | Before | After the shift | Target | Progress |
|---|---|---|---|---|
| Encounters | 374 | 374 + 38 = **412** | 600 | 68.7% |
| Distinct clients | 175 | 175 + 5 = **180** | 240 | 75.0% |

The 24 anonymous encounters appear in the first line and not in the second (R16).

### 15.3 Wednesday: someone comes in

A man visits the office. He received a blanket at the Old Rail Yard the night before and wants help with housing. The case manager explains what would be recorded, he agrees, and she creates his profile. Together they identify his encounter, and she links it.

| Measure | Before | After | Why |
|---|---|---|---|
| Encounters | 412 | **412** | The encounter already existed |
| Distinct clients | 180 | **181** | Now it is known who he is |

### 15.4 What leadership sees

| Area | Real count | Shown to the executive role |
|---|---|---|
| Harbor | 16 | 16 |
| Mill District | 11 | 11 |
| Old Rail Yard | 7 | fewer than 10 |
| Eastgate | 4 | fewer than 10 |
| **Total** | **38** | **38** |

### 15.5 The old spreadsheets

| Step | Result |
|---|---|
| Rows read | 4,180 |
| Valid | 3,912 |
| With problems, listed by row | 268 |
| Profiles found | 640 |
| Possible duplicate pairs | 57 |
| Confirmed by a person | 49 |
| Different people after all | 8 |
| **Profiles in use** | 640 − 49 = **591** |

Without a person in the loop, 8 people would have had their histories mixed with someone else's.

---

## 16. Tests

| # | Scenario | Expected |
|---|---|---|
| F01 | Anonymous encounter without a connection | Saved on the phone, no name asked |
| F02 | App reopened offline | It opens, and the queue is intact |
| F03 | Queue read directly from the phone's storage | No readable content |
| F04 | Two sealed records with their identifiers swapped | Refused |
| F05 | The same batch sent three times | Each encounter once |
| F06 | One invalid record among ten | Nine saved, one kept for review |
| F07 | Same identifier with different content | Kept for review, original intact |
| F08 | Coordinates in the traffic or in the database | None |
| F09 | Encounter at 01:30 in a shift that began at 22:00 | Counted on the first day |
| F10 | Phone clock 3 hours ahead | Time corrected, both values kept |
| F11 | Blocked device | Refused |
| C01 | Profile without consent | Refused |
| C02 | Link, then undo | History kept, total goes back |
| C03 | Two active links for one encounter | Refused by the database |
| C04 | Consent withdrawn | New links refused |
| C05 | Merge, then undo | Both profiles as before |
| C06 | Merge into a profile already merged | Points to the final profile |
| A01 | Each role on each page | Matches the table in section 9.2 |
| A02 | Client of another program, by direct address | `404`, the same as one that does not exist |
| A03 | Restricted note read by a colleague | Refused, attempt recorded |
| A04 | Profile opened | Audit entry |
| A05 | Name of a client in the logs | None |
| P01 | Same measure in dashboard, report and export | Same number |
| P02 | Anonymous encounters | Not in distinct clients |
| P03 | Any table, with its total | No hidden count can be calculated |
| P04 | Export with a cell beginning with `=` | Exported as text |
| P05 | Link made after a report was frozen | Report unchanged, difference shown |
| M01 | Same file imported twice | No change the second time |
| M02 | Batch undone | Only its records removed |
| M03 | Impossible date | Listed with row and column |
| E01 | Example of section 15 | 412 encounters, 181 clients |
| E02 | A whole shift in the browser, offline and back | Passes on a phone size |
| E03 | Accessibility check of every screen | No serious violation |

Rules such as F05, C03 and P03 are also tested with generated data (`hypothesis`), because the bad cases are the ones nobody thinks of.

---

## 17. Repository structure

```
lantern-outreach/
├── README.md
├── docker-compose.yml
├── .env.example
├── .githooks/                  commit message check
├── pyproject.toml
├── manage.py
├── lantern/
│   ├── settings.py
│   ├── organization/
│   ├── outreach/
│   ├── clients/
│   ├── casework/
│   ├── reporting/
│   └── migration/
├── field/                      TypeScript field app
│   ├── src/
│   │   ├── form/
│   │   ├── areas/              position to area, on the phone
│   │   ├── sealing/
│   │   ├── queue/              IndexedDB
│   │   ├── sync/
│   │   └── service-worker.ts
│   └── e2e/                    Playwright
├── tests/
└── docs/
    ├── adr/
    ├── field-guide.md          one page, for outreach workers
    └── administrator-guide.md
```

---

## 18. Docker

```yaml
name: lantern

services:
  postgres:
    image: postgres:17-alpine
    command: ["postgres", "-c", "shared_buffers=32MB", "-c", "max_connections=20"]
    environment:
      POSTGRES_DB: lantern
      POSTGRES_USER: lantern
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
    volumes:
      - postgres-data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U lantern -d lantern"]
      interval: 5s
      timeout: 3s
      retries: 20
    deploy:
      resources:
        limits: { memory: 128m }

  migrate:
    build: .
    image: lantern-web
    command: ["python", "manage.py", "migrate", "--noinput"]
    environment: &app-env
      DATABASE_URL: postgres://lantern:${POSTGRES_PASSWORD}@postgres:5432/lantern
      DJANGO_SECRET_KEY: ${DJANGO_SECRET_KEY}
      DJANGO_ALLOWED_HOSTS: localhost
      NOTES_KEY: ${NOTES_KEY}
      SEALING_KEY_FILE: /run/secrets/sealing_key
    secrets: [sealing_key]
    depends_on:
      postgres: { condition: service_healthy }
    restart: "no"

  web:
    build: .
    image: lantern-web
    environment: *app-env
    secrets: [sealing_key]
    ports:
      - "127.0.0.1:8000:8000"
    depends_on:
      migrate: { condition: service_completed_successfully }
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request as r; r.urlopen('http://localhost:8000/health/', timeout=2)"]
      interval: 10s
      timeout: 3s
      retries: 10
    restart: unless-stopped
    deploy:
      resources:
        limits: { memory: 256m }

secrets:
  sealing_key:
    file: ./secrets/sealing-key.pem

volumes:
  postgres-data:
```

`.env.example`:

```dotenv
POSTGRES_PASSWORD=change-me
# openssl rand -hex 32
DJANGO_SECRET_KEY=
# openssl rand -base64 32 | tr '+/' '-_'
NOTES_KEY=

# The private key that opens field records is a file, not a variable:
#   mkdir -p secrets && chmod 700 secrets
#   openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out secrets/sealing-key.pem
#   chmod 644 secrets/sealing-key.pem    (the container user has to read it; the folder stays closed)
```

The image is built in stages, compiles the field app and runs without root. `secrets/` is ignored by Git. Losing the private key means losing the records that are still on the phones, so it belongs in the backup plan, separate from the database.

A web app works offline only on `localhost` or HTTPS. Trying it on a real phone therefore needs a certificate, explained in the administrator guide.

---

## 19. Pilot and handover

Software for the street is approved on the street.

| Week | Activity | Continue if |
|---|---|---|
| 1 | Two workers use it beside the current form | Median time under 60 seconds |
| 2 | One whole program, office included | No record lost, totals match |
| 3 | Corrections from what was learned | The team prefers it to the old form |
| 4 | Old forms closed for new records, kept for reading | The program manager signs |

If week 2 fails, the old forms are still there. Nothing is switched off before week 4.

The handover is complete when, **without help**, someone from the organisation can add a user, block a phone, change the list of services, build a report, undo an import and restore a backup.

---

## 20. Conventions

| Topic | Rule |
|---|---|
| **Language** | Everything in English: screens, code, comments, documentation, commits and pull requests |
| **Words** | Respectful: "client", "person", "experiencing homelessness" |
| **Licences** | Only free and open source tools |
| **Local and light** | Runs on one computer, with a memory limit on every container |
| **Types** | `mypy` in Python and `strict` in TypeScript |
| **Data** | Only fictional people in tests, examples and screenshots |
| **Secrets** | Never committed |
| **Dependencies** | Each new one is justified in the commit that adds it |

---

## 21. Branches

**`main` contains only what works.** Every task starts in its own branch and stays in validation until it is proven.

| Prefix | For |
|---|---|
| `feat/` | New behaviour |
| `fix/` | Correction |
| `docs/` | Documentation |
| `chore/` | Tools and configuration |
| `experiment/` | Ideas that may be discarded |

A branch reaches `main` when:

1. all checks pass, on top of the latest `main`;
2. the behaviour was tried by hand, and offline when it concerns the field app;
3. the documentation matches;
4. the repository owner approves and merges.

An idea that did not work is closed without merging, with the reason written down.

---

## 22. Commits

**Each finished task or feature produces its own commit.** The history should tell how the project was built.

| Rule | In practice |
|---|---|
| **One subject per commit** | Two subjects are two commits |
| **Commit while working** | When each piece is ready, never by dividing a finished project afterwards |
| **Always in a working state** | Types, lint and tests pass in every commit |
| **Tests travel with the behaviour** | In the same commit |
| **Clear message** | Imperative, up to 72 characters. The body explains why, when it is not obvious |
| **One author** | The repository owner. No co-author lines and no "generated by" signatures, in commits or pull requests |
| **No squash** | Branches are merged with **rebase**, so every commit reaches `main` |

A hook refuses a message that breaks the rules on length or authorship:

```sh
#!/bin/sh
# .githooks/commit-msg
if [ "$(head -n 1 "$1" | wc -m)" -gt 73 ]; then
  echo "The first line must have at most 72 characters." >&2
  exit 1
fi
if grep -qiE '^(co-authored-by|[a-z-]+-session):|generated (with|by) ' "$1"; then
  echo "Remove the co-author or generated-by line." >&2
  exit 1
fi
```

```bash
git config core.hooksPath .githooks          # once, after cloning
gh pr merge --rebase --delete-branch         # to merge
```

The same check runs on every pull request, for clones where the hook was not enabled.

**Size.** The project should have **at least 40 distinct commits**. The plan has 64, and corrections found during validation come on top. The number comes from working in small steps, not from splitting what only makes sense whole.

---

## 23. Implementation plan

Each heading is a branch. Each line is a commit.

**First commit, straight to `main`**

1. `Describe the project before building it`

**`chore/foundation`**

2. `Set the commit rules and their hook`
3. `Start the Django project with strict checks`
4. `Run PostgreSQL with Docker Compose`
5. `Check every pull request on GitHub`
6. `Compare buying, extending and building`
7. `Record the first architecture decisions`

**`feat/organization`**

8. `Sign in with Argon2 passwords`
9. `Require a second factor for office roles`
10. `Create programs and memberships by role`
11. `Manage areas and types of service`
12. `Open and close shifts`
13. `Record who did what in an audit log`

**`feat/encounters`**

14. `Store encounters and the services given`
15. `Count encounters on the day the shift began`
16. `Correct an encounter with a revision`
17. `List the encounters of a shift`

**`feat/field-app`**

18. `Start the field app in TypeScript`
19. `Record an anonymous encounter in one screen`
20. `Find the area on the phone, without sending the position`
21. `Open the app without a connection`
22. `Seal each encounter with the server's public key`
23. `Keep sealed encounters in a queue on the phone`

**`feat/sync`**

24. `Open sealed encounters on the server`
25. `Save each synced encounter once`
26. `Keep rejected encounters for a supervisor`
27. `Send the queue when the connection returns`
28. `Correct times from phones with a wrong clock`
29. `Block a lost phone`
30. `Test a whole shift offline and back`

Tagged **`v0.1.0`**: outreach works by itself.

**`feat/clients`**

31. `Require consent to create a client profile`
32. `Show each client only to their programs`
33. `Search clients by approximate name`
34. `Link an encounter to a client who agrees`
35. `Undo a link and keep its history`
36. `Confirm clients named while offline`
37. `Respect the withdrawal of consent`

**`feat/duplicates`**

38. `Suggest profiles that may be the same person`
39. `Merge two profiles after comparing them`
40. `Undo a merge`

**`feat/casework`**

41. `Open a case and assign a case manager`
42. `Write case notes`
43. `Encrypt restricted notes and limit who reads them`
44. `Plan goals and follow-up tasks`
45. `Follow referrals to other organisations`
46. `Close a case with its outcome`
47. `Show each case manager their day`

Tagged **`v0.2.0`**: cases replace the separate files.

**`feat/reporting`**

48. `Define each measure once`
49. `Track contract targets by program`
50. `Show the dashboard with filters`
51. `Hide small groups from people without access`
52. `Build and save reports without a developer`
53. `Export reports to CSV and Excel safely`
54. `Freeze a report that was sent to a funder`

**`feat/migration`**

55. `Read spreadsheets into a staging area`
56. `Map columns and list the problems of each row`
57. `Preview an import before saving it`
58. `Load an approved import, and only once`
59. `Undo an import`

**`chore/handover`**

60. `Create a demonstration with fictional data`
61. `Check the accessibility of every screen`
62. `Test the backup by restoring it`
63. `Write the guides for the field and the office`
64. `Rewrite the README as a short setup guide`

Tagged **`v1.0.0`**. The last commit moves this specification to `docs/specification.md`.

| Branch | Ready when |
|---|---|
| `feat/encounters` | F09 passes |
| `feat/field-app` | F01 to F03 and F08 pass |
| `feat/sync` | F04 to F07, F10, F11, E02 pass |
| `feat/clients` | C01 to C04, A02, A04, A05 pass |
| `feat/duplicates` | C05, C06 pass |
| `feat/casework` | A01, A03 pass |
| `feat/reporting` | P01 to P05 pass |
| `feat/migration` | M01 to M03 pass |
| `chore/handover` | E01, E03 pass |

---

## 24. References

**Prices and platforms** (consulted on 29 December 2026)

- Salesforce for Nonprofits, FY27 pricing guide: https://www.salesforce.com/en-us/wp-content/uploads/sites/4/Industry%20-%20Nonprofit/FY27_Pricing_Guide_Salesforce_for_Nonprofits.pdf
- Salesforce Power of Us, free licences: https://www.salesforce.com/nonprofit/pricing/
- Casebook, plans: https://casebook.net/pricing/
- CharityTracker, plans on Capterra: https://www.capterra.com/p/132388/CharityTracker/pricing/
- Bonterra Apricot, price on request, on Capterra: https://www.capterra.com/compare/123342-200357/Bonterra-Case-Management-vs-Casebook-Platform
- CiviCRM case management: https://civicrm.org/features/case-management
- CiviMobile, offline work: https://civicrm.org/node/7037

**The field**

- National Alliance to End Homelessness, Data Collection and Management for Street Outreach Providers: https://endhomelessness.org/wp-content/uploads/2025/02/NAEH_Data-Collection-and-Management-for-Street-Outreach-Providers.pdf
- CoC Program HMIS Manual, FY 2026: https://community-services.unl.edu/sites/unl.edu.cas.ccfl.community-services/files/media/file/FY%202026%20CoC-Program-HMIS-Manual.pdf

**Techniques**

- Django: https://docs.djangoproject.com/
- HTMX: https://htmx.org/docs/
- Web Crypto API: https://developer.mozilla.org/en-US/docs/Web/API/Web_Crypto_API
- IndexedDB: https://developer.mozilla.org/en-US/docs/Web/API/IndexedDB_API
- OWASP Application Security Verification Standard: https://owasp.org/www-project-application-security-verification-standard/
- WCAG 2.2: https://www.w3.org/TR/WCAG22/
- EVANS, Eric. *Domain-Driven Design*. Addison-Wesley, 2003.
- BASS, L.; CLEMENTS, P.; KAZMAN, R. *Software Architecture in Practice*, 4th ed. Addison-Wesley, 2021.
