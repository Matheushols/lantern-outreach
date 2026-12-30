# Administrator guide

For whoever looks after Lantern in the office. The commands run in the folder of the project, in a terminal (on Windows, Git Bash).

> Before any data about real people: a privacy lawyer and a security professional have to review the installation. See section 12 of the [specification](specification.md#12-security-and-privacy).

## Tasks of every week

| Task | Who | Where |
|---|---|---|
| Add a user | Administrator | **Administration → Users and roles**. The temporary password appears once, and the person changes it when they sign in |
| Someone leaves | Administrator | Their page, untick **Can sign in** |
| Forgotten password or new phone for the codes | Administrator | Their page, **Give a temporary password** or **Reset the second factor** |
| Change the list of services, areas, partners or outcomes | Administrator | **Administration**. Untick **In use** to retire something: old records keep it |
| **Block a lost phone** | Program manager | **Phones → Block** |
| Records that could not be accepted | Program manager | **Records to review** |
| Names typed in the street | Case manager | **Clients → Confirm names from phones** |
| Possible duplicate profiles | Program manager | **Clients → Possible duplicates** |
| Who opened what | Program manager | **Access log** |

An office role (executive or administrator) and a role in a program exclude each other. Administrators see no clients.

## Reports

**Reports → Build a report**: choose what to count, up to two groupings and a period. Save it to use it again. "Last month" always means the month before the day it is opened.

- **Excel** and **CSV** hide counts from 1 to 9, and any others that would reveal them. Read the file before sending it: several tables compared with each other can still say too much.
- **Freeze what is sent** keeps the figures. Later differences appear beside them.

## Old spreadsheets

1. Save the spreadsheet as CSV, with one row for each encounter and the names of the columns in the first row.
2. **Imports → Upload**. Nothing is saved as an encounter yet.
3. Say which column is which, and how dates are written. Then say what each old word means.
4. Read the problems. Correct the file and upload it again, or leave those rows out.
5. Compare the preview with the spreadsheet, type how many rows it has, and approve.
6. Compare the reports. Then **sign off**, or **Undo this import**.

An import can be undone until it is signed off, while nobody has worked on its records. The same row imported twice counts once. The people it creates are visible only to program managers, because the old files have no consent.

## Backup

```bash
bash scripts/backup.sh         # one file in backups/
bash scripts/test-backup.sh    # restores the last one beside the real database and checks it
bash scripts/restore.sh backups/lantern-2027-01-20-030000.dump
```

`restore.sh` checks the file first and keeps the replaced database with another name.

**Three things have to be kept, and not in the same place:**

| What | If it is lost |
|---|---|
| The files in `backups/`, copied to another machine | Everything since the last copy |
| `.env`, which has `NOTES_KEY` | Restricted notes can never be read again, and every second factor has to be reset |
| `secrets/sealing-key.pem` | The records still waiting on the phones |

Whoever has a backup and the keys together can read everything. Encrypt the copies that leave the building. Nothing deletes old backups: decide for how long to keep them, because a person who asked to be erased is still in them.

Every night, for example with `cron`:

```cron
0 3 * * *  cd /srv/lantern && bash scripts/backup.sh
30 3 * * * cd /srv/lantern && docker compose exec -T web python manage.py find_duplicates
0 4 * * 0  cd /srv/lantern && bash scripts/test-backup.sh
```

## Installing for real use

1. Follow the [quick start](../README.md#quick-start), **without `load_demo`**, and with new keys in `.env`.
2. Create the first administrator, who creates everyone else:

   ```bash
   docker compose exec web python manage.py create_administrator maria "Maria Example"
   ```

3. Publish it behind HTTPS, as below. Phones refuse to work offline without it.

### HTTPS

Lantern listens only on the machine itself, at port 8000. A reverse proxy receives the visitors. [Caddy](https://caddyserver.com) is free and obtains the certificate alone. Its whole configuration:

```
lantern.example.org {
    reverse_proxy 127.0.0.1:8000
}
```

In `.env`, then `docker compose up -d`:

```dotenv
DJANGO_ALLOWED_HOSTS=localhost,lantern.example.org
DJANGO_HTTPS=1
```

The proxy must replace the `X-Forwarded-Proto` header sent by visitors. Caddy does. With `DJANGO_HTTPS=1`, signing in through `http://localhost:8000` stops working, on purpose.

### Trying it on a real phone, without a certificate

`localhost` is the exception to the HTTPS rule. With an Android phone connected by USB and debugging enabled:

```bash
adb reverse tcp:8000 tcp:8000
```

Then open `http://localhost:8000/field/` on the phone.

## Updating

```bash
bash scripts/backup.sh
git pull
docker compose up -d --build --wait
```

## If something is wrong

```bash
docker compose ps
docker compose logs web --tail 50                          # has no names and no contents
docker compose exec web python manage.py check_data        # counts, and whether the keys fit
```
