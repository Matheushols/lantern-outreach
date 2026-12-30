"""Starts Lantern with the demonstration, and something on every screen."""

from new_database import prepare, serve

prepare("lantern_office")

from datetime import timedelta  # noqa: E402
from uuid import uuid4  # noqa: E402

from django.utils import timezone  # noqa: E402

from lantern.clients.models import Client, ConsentScope  # noqa: E402
from lantern.clients.profiles import withdraw  # noqa: E402
from lantern.demo.city import build, finish  # noqa: E402
from lantern.migration.checking import check, same_words  # noqa: E402
from lantern.migration.loading import load  # noqa: E402
from lantern.migration.models import ImportBatch  # noqa: E402
from lantern.migration.reading import stage  # noqa: E402
from lantern.organization.models import Shift  # noqa: E402
from lantern.outreach.content import EncounterData  # noqa: E402
from lantern.outreach.models import Encounter  # noqa: E402
from lantern.outreach.sync import NO_CORRECTION, receive, store  # noqa: E402
from lantern.reporting.choices import Dimension, MeasureKind  # noqa: E402
from lantern.reporting.freezing import freeze  # noqa: E402
from lantern.reporting.measures import Question, Scope  # noqa: E402

today = timezone.localdate()
city = build(today - timedelta(days=1), lambda username: "a warm cup of tea")
finish(city)
rosa, ines, paul = (city.users[name] for name in ("rosa", "ines", "paul"))

receive({"id": "damaged", "iv": "", "content": "", "wrappedKey": ""}, rosa, NO_CORRECTION)
unknown = Encounter.objects.filter(shift=city.night).order_by("pk").last()
unknown.client_hint = "Red cap"
unknown.save(update_fields=["client_hint"])
withdraw(Client.objects.order_by("pk")[20], ConsentScope.PROFILE, ines)
tonight = Shift.objects.open().get()
store(EncounterData.read({**city.records[-1], "id": str(uuid4()), "shift": tonight.pk}), rosa)

columns = {"date": "Date", "area": "Zone", "name": "Client"}
for batch in [
    ImportBatch.objects.get(),
    stage(b"Date,Zone,Client\n2025-01-02,Harbor,Ada Moss\n", "2024.csv", city.program, paul),
]:
    batch.mapping = {"columns": columns, "date_format": "%Y-%m-%d"}
    batch.mapping["words"] = same_words(batch)
    batch.save()
    check(batch)
load(batch, 1, paul)

scope = Scope(frozenset({city.program.pk}))
first = today - timedelta(days=20)
question = Question(MeasureKind.ENCOUNTERS, first, today, scope, group_by=(Dimension.AREA,))
freeze(question, "First weeks", "The city", paul)

serve(8766)
