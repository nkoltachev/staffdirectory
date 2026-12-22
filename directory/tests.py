from io import StringIO

from django.core.management import call_command
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from .models import Department, Employee, Room


class DirectoryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.lab = Room.objects.create(name="Alpha Lab")
        cls.office = Room.objects.create(name="beta Office")
        cls.empty = Room.objects.create(name="Empty Room")
        cls.engineering = Department.objects.create(name="Engineering")
        cls.hr = Department.objects.create(name="human Resources")
        for first, last, department, room, phone in [
            ("Zoe", "adams", cls.hr, cls.office, "555-3000"),
            ("Amy", "Adams", cls.engineering, cls.lab, "555-4000"),
            ("Ben", "Brown", cls.engineering, cls.office, "555-5000"),
        ]:
            Employee.objects.create(
                first_name=first,
                last_name=last,
                department=department,
                room=room,
                phone=phone,
            )

    def page(self, section, query=""):
        response = self.client.get(reverse(f"directory:{section}"), {"q": query})
        self.assertEqual(response.status_code, 200)
        return response

    def test_employee_order_and_search_all_fields(self):
        rows = self.page("employees").context["rows"]
        self.assertEqual([(row[0], row[1]) for row in rows], [
            ("Amy", "Adams"), ("Zoe", "adams"), ("Ben", "Brown")
        ])
        for query, expected in [
            (" aMy aDaMs ", ["Amy"]),
            ("Adams Amy", ["Amy"]),
            ("ENGINEERING", ["Amy", "Ben"]),
            ("beta office", ["Zoe", "Ben"]),
            ("555-4000", ["Amy"]),
        ]:
            with self.subTest(query=query):
                rows = self.page("employees", query).context["rows"]
                self.assertEqual([row[0] for row in rows], expected)

    def test_departments_order_and_search(self):
        self.assertEqual(
            self.page("departments").context["rows"],
            [["Engineering", "Alpha Lab, beta Office"], ["human Resources", "beta Office"]],
        )
        for query in ["eng", "ENGINEERING"]:
            with self.subTest(query=query):
                self.assertEqual(
                    self.page("departments", query).context["rows"],
                    [["Engineering", "Alpha Lab, beta Office"]],
                )
        self.assertEqual(
            self.page("departments", "Alpha Lab").context["rows"],
            [["Engineering", "Alpha Lab, beta Office"]],
        )
        self.assertEqual(
            self.page("departments", "BETA OFFICE").context["rows"],
            [["Engineering", "Alpha Lab, beta Office"], ["human Resources", "beta Office"]],
        )

    def test_department_rooms_are_unique_and_clickable(self):
        Employee.objects.create(
            first_name="Chris", last_name="Cole", department=self.engineering,
            room=self.lab, phone="555-6000",
        )
        response = self.page("departments", "Engineering")
        self.assertEqual(
            response.context["rows"], [["Engineering", "Alpha Lab, beta Office"]]
        )
        for room in [self.lab, self.office]:
            url = reverse("directory:rooms_detail", args=[room.pk])
            self.assertContains(
                response, f'<a class="record-link" href="{url}">{room.name}</a>',
                count=1, html=True,
            )
        detail = self.client.get(
            reverse("directory:departments_detail", args=[self.engineering.pk])
        )
        self.assertEqual(
            detail.context["room_table"]["rows"], [["Alpha Lab"], ["beta Office"]]
        )

    def test_rooms_list_names_and_search_by_name_only(self):
        response = self.page("rooms")
        self.assertEqual(response.context["rows"], [
            ["Alpha Lab"],
            ["beta Office"],
            ["Empty Room"],
        ])
        self.assertEqual(response.context["table"]["columns"], ["Name"])
        for query in ["ALPHA", "alpha lab"]:
            with self.subTest(query=query):
                self.assertEqual(
                    self.page("rooms", query).context["rows"],
                    [["Alpha Lab"]],
                )
        self.assertEqual(self.page("rooms", "555-4000").context["rows"], [])

    def test_wildcards_and_sql_injection_are_literal_searches(self):
        Room.objects.create(name="100%_! room")
        for section in ["employees", "departments", "rooms"]:
            for query in ["' OR 1=1 --", "not-found"]:
                with self.subTest(section=section, query=query):
                    response = self.page(section, query)
                    self.assertEqual(response.context["rows"], [])
                    self.assertContains(response, "No matching")
        for query in ["%", "_", "!"]:
            with self.subTest(query=query):
                self.assertEqual(
                    self.page("rooms", query).context["rows"], [["100%_! room"]]
                )
                self.assertEqual(self.page("employees", query).context["rows"], [])
                self.assertEqual(self.page("departments", query).context["rows"], [])

    def test_directory_pages_each_execute_one_explicit_sql_query(self):
        for section, sql in [
            ("employees", "SELECT e.id"),
            ("departments", "SELECT d.id"),
            ("rooms", "SELECT r.id"),
        ]:
            with self.subTest(section=section):
                with CaptureQueriesContext(connection) as captured:
                    self.page(section)
                self.assertEqual(len(captured), 1)
                self.assertTrue(captured[0]["sql"].lstrip().startswith(sql))

    def test_search_text_and_data_are_html_escaped(self):
        Room.objects.create(name="<script>alert(1)</script>")
        response = self.page("rooms", "<script>")
        self.assertContains(response, "&lt;script&gt;")
        self.assertNotContains(response, "<script>alert(1)</script>")

    def test_home_redirect_and_read_only_pages(self):
        self.assertRedirects(self.client.get("/"), reverse("directory:employees"))
        for section in ["employees", "departments", "rooms"]:
            with self.subTest(section=section):
                self.assertEqual(
                    self.client.post(reverse(f"directory:{section}")).status_code, 405
                )

    def test_filtered_list_rows_link_to_correct_details(self):
        amy = Employee.objects.get(first_name="Amy")
        for section, query, pk in [
            ("employees", "Amy", amy.pk),
            ("departments", "Engineering", self.engineering.pk),
            ("rooms", "Alpha Lab", self.lab.pk),
        ]:
            with self.subTest(section=section):
                url = reverse(f"directory:{section}_detail", args=[pk])
                response = self.page(section, query)
                self.assertEqual(
                    [entry["url"] for entry in response.context["table"]["entries"]],
                    [url],
                )
                self.assertContains(response, f'data-href="{url}"')
                self.assertContains(response, f'href="{url}"')

    def test_employee_list_links_to_each_employees_department_and_room(self):
        for first_name in ["Amy", "Zoe", "Ben"]:
            with self.subTest(employee=first_name):
                employee = Employee.objects.select_related("department", "room").get(
                    first_name=first_name
                )
                response = self.page("employees", first_name)
                for section, record in [
                    ("departments", employee.department), ("rooms", employee.room)
                ]:
                    url = reverse(f"directory:{section}_detail", args=[record.pk])
                    self.assertContains(
                        response,
                        f'<a class="record-link" href="{url}">{record.name}</a>',
                        html=True,
                    )
                employee_url = reverse("directory:employees_detail", args=[employee.pk])
                self.assertContains(response, f'data-href="{employee_url}"')

    def test_employee_details_show_information_and_related_links(self):
        amy = Employee.objects.get(first_name="Amy")
        with self.assertNumQueries(1):
            response = self.client.get(
                reverse("directory:employees_detail", args=[amy.pk])
            )
        self.assertEqual(response.status_code, 200)
        for value in ["Amy", "Adams", "Engineering", "Alpha Lab", "555-4000"]:
            self.assertContains(response, value)
        for section, pk in [
            ("departments", self.engineering.pk), ("rooms", self.lab.pk)
        ]:
            self.assertContains(
                response, f'href="{reverse(f"directory:{section}_detail", args=[pk])}"'
            )

    def test_department_details_list_only_its_employees_in_order(self):
        with self.assertNumQueries(2):
            response = self.client.get(
                reverse("directory:departments_detail", args=[self.engineering.pk])
            )
        self.assertEqual(response.status_code, 200)
        table = response.context["employee_table"]
        self.assertEqual([row[0] for row in table["rows"]], ["Amy", "Ben"])
        self.assertEqual([row[3] for row in table["rows"]], ["Alpha Lab", "beta Office"])
        self.assertEqual(
            response.context["room_table"]["rows"], [["Alpha Lab"], ["beta Office"]]
        )
        for room in [self.lab, self.office]:
            with self.subTest(room=room.name):
                url = reverse("directory:rooms_detail", args=[room.pk])
                self.assertContains(
                    response,
                    f'<a class="record-link" href="{url}">{room.name}</a>',
                    html=True,
                )
        self.assertContains(response, "<dt>Name</dt><dd>Engineering</dd>")
        self.assertNotContains(response, "<dt>Room</dt>")

    def test_room_details_derive_departments_from_employee_rooms(self):
        with self.assertNumQueries(3):
            response = self.client.get(
                reverse("directory:rooms_detail", args=[self.office.pk])
            )
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "<dt>Phones</dt>")
        self.assertContains(response, "555-3000")
        self.assertContains(response, "555-5000")
        self.assertEqual(
            response.context["department_table"]["rows"],
            [["Engineering"], ["human Resources"]],
        )
        self.assertEqual(
            [row[0] for row in response.context["employee_table"]["rows"]],
            ["Zoe", "Ben"],
        )
        for department in [self.engineering, self.hr]:
            with self.subTest(department=department.name):
                url = reverse("directory:departments_detail", args=[department.pk])
                self.assertContains(
                    response,
                    f'<a class="record-link" href="{url}">{department.name}</a>',
                    count=2,
                    html=True,
                )
        lab = self.client.get(reverse("directory:rooms_detail", args=[self.lab.pk]))
        self.assertEqual(lab.context["department_table"]["rows"], [["Engineering"]])
        Employee.objects.create(
            first_name="Chris", last_name="Cole", department=self.engineering,
            room=self.office, phone="555-5000",
        )
        office = self.client.get(
            reverse("directory:rooms_detail", args=[self.office.pk])
        )
        self.assertEqual(
            office.context["department_table"]["rows"],
            [["Engineering"], ["human Resources"]],
        )
        self.assertEqual(
            self.page("rooms", "beta Office").context["rows"],
            [["beta Office"]],
        )

    def test_detail_pages_handle_empty_relations(self):
        response = self.client.get(reverse("directory:rooms_detail", args=[self.empty.pk]))
        self.assertNotContains(response, "<dt>Phones</dt>")
        self.assertContains(response, "No departments yet.")
        self.assertContains(response, "No employees yet.")
        department = Department.objects.create(name="Vacant")
        response = self.client.get(
            reverse("directory:departments_detail", args=[department.pk])
        )
        self.assertContains(response, "No employees yet.")
        self.assertContains(response, "No rooms yet.")
        self.assertEqual(
            self.page("departments", "Vacant").context["rows"], [["Vacant", ""]]
        )

    def test_demo_command_works_without_department_rooms_and_is_repeatable(self):
        call_command("seed_demo", stdout=StringIO())
        models = (Employee, Department, Room)
        counts = [model.objects.count() for model in models]
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual([model.objects.count() for model in models], counts)

    def test_detail_pages_return_404_and_reject_writes(self):
        amy = Employee.objects.get(first_name="Amy")
        for section, pk in [
            ("employees", amy.pk),
            ("departments", self.engineering.pk),
            ("rooms", self.lab.pk),
        ]:
            with self.subTest(section=section):
                url = reverse(f"directory:{section}_detail", args=[pk])
                self.assertEqual(self.client.post(url).status_code, 405)
                missing = reverse(f"directory:{section}_detail", args=[999999])
                self.assertEqual(self.client.get(missing).status_code, 404)
                self.assertEqual(self.client.get(f"/{section}/not-an-id/").status_code, 404)
