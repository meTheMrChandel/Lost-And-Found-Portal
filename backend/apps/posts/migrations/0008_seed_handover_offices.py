"""
Seed the campus offices where found items are handed in and collected.

Admins edit, add or deactivate offices from Site Configuration; this is only the starting list.
"""

from django.db import migrations

OFFICES = [
    ("Academic Block Office", "Academic Block"),
    ("Computer Science & Engineering Department Office", "CSE Department"),
    ("Civil Engineering Department Office", "Civil Engineering Department"),
    ("Mechanical Engineering Department Office", "Mechanical Engineering Department"),
    ("Electrical Engineering Department Office", "Electrical Engineering Department"),
    ("Central Library Front Desk", "Central Library"),
    ("Auditorium Office", "Auditorium"),
    ("Lecture Hall Complex Office", "Lecture Hall Complex (LHC)"),
    ("Satluj Hostel Office", "Satluj Hostel"),
    ("Beas Hostel Office", "Beas Hostel"),
    ("Chenab Hostel Office", "Chenab Hostel"),
    ("Brahmaputra Hostel Office", "Brahmaputra Hostel"),
    ("Security Office", "Main Gate"),
]


def seed(apps, schema_editor):
    HandoverOffice = apps.get_model("posts", "HandoverOffice")
    for order, (name, location) in enumerate(OFFICES):
        HandoverOffice.objects.get_or_create(name=name, defaults={"location": location, "order": order})


def unseed(apps, schema_editor):
    HandoverOffice = apps.get_model("posts", "HandoverOffice")
    HandoverOffice.objects.filter(name__in=[name for name, _ in OFFICES]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("posts", "0007_claims_and_handover_offices"),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
