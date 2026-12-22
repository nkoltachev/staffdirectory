from django.db import connection
from django.http import Http404
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_GET


def _search_pattern(query):
    # Treat LIKE wildcards as literal search text, rather than user operators.
    escaped = query.lower().replace("!", "!!").replace("%", "!%").replace("_", "!_")
    return f"%{escaped}%"


def _fetch(sql, params):
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        columns = [column[0] for column in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]


def _employee_records(where, params):
    return _fetch(
        f"""
        SELECT e.id, e.first_name, e.last_name, e.department_id,
               d.name AS department, e.room_id, r.name AS room, e.phone
        FROM directory_employee e
        JOIN directory_department d ON d.id = e.department_id
        JOIN directory_room r ON r.id = e.room_id
        WHERE {where}
        ORDER BY LOWER(e.last_name), LOWER(e.first_name), e.id
        """,
        params,
    )


def _department_records(where, params):
    return _fetch(
        f"""
        SELECT d.id, d.name
        FROM directory_department d
        WHERE {where}
        ORDER BY LOWER(d.name), d.id
        """,
        params,
    )


def _get_or_404(records, label):
    if not records:
        raise Http404(f"{label} not found.")
    return records[0]


def _table(section, columns, records, fields):
    rows = [[record[field] for field in fields] for record in records]
    return {
        "columns": columns,
        "rows": rows,
        "entries": [
            {
                "cells": [
                    {
                        "field": field,
                        "value": value,
                        "links": record.get(f"{field}_links", []),
                    }
                    for field, value in zip(fields, row)
                ],
                "url": reverse(f"directory:{section}_detail", args=[record["id"]]),
            }
            for record, row in zip(records, rows)
        ],
    }


def _employee_table(records, *, link_rooms=False, link_departments=False):
    table = _table(
        "employees",
        ["First name", "Last name", "Department", "Room", "Phone"],
        records,
        ["first_name", "last_name", "department", "room", "phone"],
    )
    for employee, entry in zip(records, table["entries"]):
        if link_rooms:
            entry["room_url"] = reverse(
                "directory:rooms_detail", args=[employee["room_id"]]
            )
        if link_departments:
            entry["department_url"] = reverse(
                "directory:departments_detail", args=[employee["department_id"]]
            )
    return table


def _render(request, section, title, table, query):
    return render(
        request,
        "directory/list.html",
        {
            "section": section,
            "title": title,
            "table": table,
            "rows": table["rows"],
            "query": query,
        },
    )


@require_GET
def employees(request):
    query = request.GET.get("q", "").strip()
    pattern = _search_pattern(query)
    records = _employee_records(
        """
        LOWER(e.first_name || ' ' || e.last_name) LIKE %s ESCAPE '!'
           OR LOWER(e.last_name || ' ' || e.first_name) LIKE %s ESCAPE '!'
           OR LOWER(d.name) LIKE %s ESCAPE '!'
           OR LOWER(r.name) LIKE %s ESCAPE '!'
           OR LOWER(e.phone) LIKE %s ESCAPE '!'
        """,
        [pattern] * 5,
    )
    return _render(
        request,
        "employees",
        "Employees",
        _employee_table(records, link_rooms=True, link_departments=True),
        query,
    )


@require_GET
def departments(request):
    query = request.GET.get("q", "").strip()
    pattern = _search_pattern(query)
    records = _fetch(
        """
        SELECT d.id, d.name, r.id AS room_id, r.name AS room
        FROM directory_department d
        LEFT JOIN directory_employee e ON e.department_id = d.id
        LEFT JOIN directory_room r ON r.id = e.room_id
        WHERE LOWER(d.name) LIKE %s ESCAPE '!'
           OR EXISTS (
               SELECT 1 FROM directory_employee matching
               JOIN directory_room matching_room ON matching_room.id = matching.room_id
               WHERE matching.department_id = d.id
                 AND LOWER(matching_room.name) LIKE %s ESCAPE '!'
           )
        GROUP BY d.id, d.name, r.id, r.name
        ORDER BY LOWER(d.name), d.id, LOWER(r.name), r.id
        """,
        [pattern] * 2,
    )
    grouped = {}
    for record in records:
        department = grouped.setdefault(
            record["id"],
            {"id": record["id"], "name": record["name"], "rooms_links": []},
        )
        if record["room_id"] is not None:
            department["rooms_links"].append(
                {
                    "label": record["room"],
                    "url": reverse("directory:rooms_detail", args=[record["room_id"]]),
                }
            )
    for department in grouped.values():
        department["rooms"] = ", ".join(
            link["label"] for link in department["rooms_links"]
        )
    return _render(
        request,
        "departments",
        "Departments",
        _table(
            "departments", ["Name", "Rooms"], list(grouped.values()), ["name", "rooms"]
        ),
        query,
    )


@require_GET
def rooms(request):
    query = request.GET.get("q", "").strip()
    pattern = _search_pattern(query)
    records = _fetch(
        """
        SELECT r.id, r.name
        FROM directory_room r
        WHERE LOWER(r.name) LIKE %s ESCAPE '!'
        ORDER BY LOWER(r.name), r.id
        """,
        [pattern],
    )
    table = _table("rooms", ["Name"], records, ["name"])
    return _render(request, "rooms", "Rooms", table, query)


@require_GET
def employee_detail(request, pk):
    employee = _get_or_404(_employee_records("e.id = %s", [pk]), "Employee")
    return render(
        request,
        "directory/employee_detail.html",
        {
            "section": "employees",
            "title": f"{employee['first_name']} {employee['last_name']}",
            "employee": employee,
        },
    )


@require_GET
def department_detail(request, pk):
    department = _get_or_404(_department_records("d.id = %s", [pk]), "Department")
    employees = _employee_records("e.department_id = %s", [pk])
    employee_table = _employee_table(employees, link_rooms=True)
    rooms = {
        employee["room_id"]: {"id": employee["room_id"], "name": employee["room"]}
        for employee in employees
    }
    room_records = sorted(
        rooms.values(), key=lambda room: (room["name"].lower(), room["id"])
    )
    return render(
        request,
        "directory/department_detail.html",
        {
            "section": "departments",
            "title": department["name"],
            "department": department,
            "room_table": _table("rooms", ["Name"], room_records, ["name"]),
            "employee_table": employee_table,
        },
    )


@require_GET
def room_detail(request, pk):
    room = _get_or_404(
        _fetch("SELECT r.id, r.name FROM directory_room r WHERE r.id = %s", [pk]),
        "Room",
    )
    departments = _department_records(
        """
        EXISTS (
            SELECT 1 FROM directory_employee e
            WHERE e.department_id = d.id AND e.room_id = %s
        )
        """,
        [pk],
    )
    employees = _employee_records("e.room_id = %s", [pk])
    employee_table = _employee_table(employees, link_departments=True)
    return render(
        request,
        "directory/room_detail.html",
        {
            "section": "rooms",
            "title": room["name"],
            "room": room,
            "department_table": _table(
                "departments", ["Name"], departments, ["name"]
            ),
            "employee_table": employee_table,
        },
    )
