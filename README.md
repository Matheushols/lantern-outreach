# Lantern

Street outreach and case management for a nonprofit that works with people experiencing homelessness.

- **In the street**, outreach workers record encounters on a phone, with or without a connection. Nobody has to give a name.
- **In the office**, case managers follow each person who agreed to it.
- **For the funders**, managers see each program against its contracts, without revealing who anyone is.

Django, PostgreSQL, TypeScript and HTMX. Everything is free, open source and runs on one machine, in 384 MB of memory.

> A study project. The organisation, the city and the people are fictional. It must not hold data about real people without a review by a privacy lawyer and a security professional.

## Quick start

Requires Docker and `openssl` (on Windows, use Git Bash).

```bash
cp .env.example .env      # then fill it in: the commands are in the comments
mkdir -p secrets && chmod 700 secrets
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out secrets/sealing-key.pem
chmod 644 secrets/sealing-key.pem

docker compose up -d --build --wait
docker compose exec web python manage.py load_demo
```

`load_demo` creates a fictional city and one user for each role. It prints their passwords once.

| Address | What |
|---|---|
| <http://localhost:8000/field/> | Field app, for `rosa` or `theo` |
| <http://localhost:8000/> | Cases, reports and administration |

To start again from nothing: `docker compose down --volumes`. **This deletes the database.**

## Guides

- [Field guide](docs/field-guide.md): one page, for outreach workers
- [Administrator guide](docs/administrator-guide.md): users, phones, imports, backup, HTTPS
- [Specification](docs/specification.md): rules, privacy, domain and a worked example
- [Decisions](docs/adr/): what was chosen, and why

## Development

Requires Python 3.13, Node 24 and Docker.

```bash
python -m venv .venv && . .venv/bin/activate    # on Windows: . .venv/Scripts/activate
pip install --group dev -r <(python -c "import tomllib; print('\n'.join(tomllib.load(open('pyproject.toml', 'rb'))['project']['dependencies']))")
(cd field && npm ci && npx playwright install chromium)
git config core.hooksPath .githooks

docker compose -f docker-compose.test.yml up -d --wait    # a database in memory, for tests
bash scripts/check.sh                                     # style, types, module borders and tests
npm --prefix field run e2e                                # browser: offline shifts, accessibility
```
