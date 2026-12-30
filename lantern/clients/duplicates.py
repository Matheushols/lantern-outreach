"""Finding profiles that may be the same person. The decision always belongs to a person."""

from django.db import connection

from lantern.clients.models import ClientStatus

# Similar names, unless the birth dates say otherwise. With the same date, less is enough.
# A day and a month in the wrong order count as the same date.
FIND = """
INSERT INTO clients_duplicatepair (first_id, second_id, similarity, decision)
SELECT a.id, b.id, similarity(a.search_name, b.search_name), ''
FROM clients_client a
JOIN clients_client b ON a.id < b.id AND a.search_name %% b.search_name
WHERE a.status = ANY(%(statuses)s) AND b.status = ANY(%(statuses)s)
  AND CASE
      WHEN a.birth_date = b.birth_date
        OR to_char(a.birth_date, 'YYYYMMDD') = to_char(b.birth_date, 'YYYYDDMM') THEN true
      WHEN a.birth_date IS NULL OR b.birth_date IS NULL
        THEN similarity(a.search_name, b.search_name) >= 0.5
      ELSE false
  END
ON CONFLICT (first_id, second_id) DO NOTHING
"""


def find_duplicates() -> int:
    """Adds new pairs to the list. A pair that was already decided does not come back."""
    with connection.cursor() as cursor:
        cursor.execute(FIND, {"statuses": [ClientStatus.ACTIVE.value]})
        added: int = cursor.rowcount
    return added
