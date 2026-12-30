from django.db import models


class MeasureKind(models.TextChoices):
    ENCOUNTERS = "encounters", "Encounters"
    SERVICES = "services", "Units given"
    DISTINCT_CLIENTS = "distinct_clients", "Distinct clients"
    OUTCOMES = "outcomes", "Cases closed"


class Dimension(models.TextChoices):
    PROGRAM = "program", "Program"
    AREA = "area", "Area"
    SERVICE = "service", "Type of service"
    MONTH = "month", "Month"
    STAFF = "staff", "Staff member"
