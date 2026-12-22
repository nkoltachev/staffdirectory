from django.core.management.base import BaseCommand
from django.db import transaction

from directory.models import Department, Employee, Room


class Command(BaseCommand):
    help = "Add a small demo directory without deleting existing records."

    @transaction.atomic
    def handle(self, *args, **options):
        office, _ = Room.objects.get_or_create(name="Office 101")
        lab, _ = Room.objects.get_or_create(name="Lab 202")
        engineering, _ = Department.objects.get_or_create(name="Engineering")
        operations, _ = Department.objects.get_or_create(name="Operations")
        for first, last, department, room, phone in [
            ("Alice", "Adams", engineering, lab, "+1-555-1001"),
            ("Ben", "Brown", operations, office, "+1-555-1002"),
            ("Clara", "Chen", engineering, lab, "+1-555-1003"),
        ]:
            Employee.objects.get_or_create(
                first_name=first,
                last_name=last,
                department=department,
                room=room,
                phone=phone,
            )
        self.stdout.write(self.style.SUCCESS("Demo directory is ready."))
