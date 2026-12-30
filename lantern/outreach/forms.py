from typing import Any

from django import forms
from django.db import transaction
from django.db.models import Q

from lantern.organization.models import Area, Partner, ServiceType, User
from lantern.outreach.models import Encounter, EncounterRevision, ServiceGiven


class CorrectionForm(forms.ModelForm[Encounter]):
    reason = forms.CharField(max_length=200, label="Reason for the correction")

    class Meta:
        model = Encounter
        fields = ["area", "note", "referred_to", "needs_follow_up"]
        widgets = {"note": forms.Textarea}

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        given = {line.type_id: line.quantity for line in self.instance.services.all()}
        self.service_types = list(ServiceType.objects.filter(Q(is_active=True) | Q(pk__in=given)))
        # What is out of use is offered only when the encounter already has it.
        for name, model, current in [
            ("area", Area, self.instance.area_id),
            ("referred_to", Partner, self.instance.referred_to_id),
        ]:
            choices = model._default_manager.filter(Q(is_active=True) | Q(pk=current))
            self.fields[name].queryset = choices  # type: ignore[attr-defined]
        for service in self.service_types:
            self.fields[f"service_{service.pk}"] = forms.IntegerField(
                label=service.name,
                min_value=0,
                max_value=99,
                required=False,
                initial=given.get(service.pk, 0),
            )

    def correct(self, author: User) -> EncounterRevision:
        """Keeps the content in force, then replaces it. Both or neither."""
        with transaction.atomic():
            # Reads it again under a lock: someone else may be correcting it too.
            current = Encounter.objects.select_for_update().get(pk=self.instance.pk)
            revision = EncounterRevision.objects.create(
                encounter=current,
                replaced=current.content(),
                reason=self.cleaned_data["reason"],
                author=author,
            )
            self.instance.save(update_fields=self.Meta.fields)
            self.instance.services.all().delete()
            ServiceGiven.objects.bulk_create(
                ServiceGiven(encounter=self.instance, type=service, quantity=quantity)
                for service in self.service_types
                if (quantity := self.cleaned_data[f"service_{service.pk}"])
            )
        return revision
