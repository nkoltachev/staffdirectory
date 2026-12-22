# Staff directory

A Python/Django web directory backed by PostgreSQL. Employees are sorted by
last name, then first name; departments and rooms are sorted by name. Each page
has case-insensitive, live search (and a normal GET form when JavaScript is off).

## Data model

- Employee: first name, last name, department, room, phone.
- Department: unique name.
- Room: unique name.

Only employees have a room assignment; departments do not reference rooms.
A room's departments are derived from its employees, with each department
listed once. Referenced rooms and departments cannot be deleted while in use.
Phone numbers belong only to employees, not rooms. They are text so country
codes, extensions and leading zeros are preserved.

**All directory pages execute parameterized SQL through `connection.cursor()`,
not Django ORM queries.** Models/migrations define the schema; the ORM is only
used for command-line data entry and test fixtures. There is no admin or editing
web interface.

## PostgreSQL table schema

All columns are `NOT NULL`. Each `id` is a `BIGINT` identity column generated
by PostgreSQL and is the table's primary key.

### `directory_employee`

| Column | PostgreSQL type | Constraints |
| --- | --- | --- |
| `id` | `BIGINT` | Primary key, identity |
| `first_name` | `VARCHAR(100)` | Required |
| `last_name` | `VARCHAR(100)` | Required |
| `phone` | `VARCHAR(50)` | Required |
| `department_id` | `BIGINT` | Foreign key to `directory_department(id)` |
| `room_id` | `BIGINT` | Foreign key to `directory_room(id)` |

### `directory_department`

| Column | PostgreSQL type | Constraints |
| --- | --- | --- |
| `id` | `BIGINT` | Primary key, identity |
| `name` | `VARCHAR(150)` | Unique |

Departments have no `room_id` column. Their displayed rooms are derived from
employee room assignments, with each room listed once.

### `directory_room`

| Column | PostgreSQL type | Constraints |
| --- | --- | --- |
| `id` | `BIGINT` | Primary key, identity |
| `name` | `VARCHAR(100)` | Unique |

Rooms have no phone column, separate phone table, or room phone summary.
Employee phone numbers remain visible in employee tables and employee details.

### Relationships and deletion

- One department has zero or more employees; each employee has one department.
- One room has zero or more employees; each employee has one room.
- A room's departments are derived through its employees, not a direct foreign key.

Foreign keys are `DEFERRABLE INITIALLY DEFERRED` in PostgreSQL. Django uses
`PROTECT` for employee department/room relationships. This is Django deletion
behavior; direct SQL deletes must also respect the foreign-key constraints.

## Run locally (PowerShell)

Requires Python 3.12+ and a running PostgreSQL server. Create an empty
`staff_directory` database and a role that can create tables in it (for example,
using pgAdmin or PostgreSQL's `createdb` utility).

On this computer PostgreSQL 19 is installed at `D:\USR\PostgreSQL\19`.
To create the database with its tools (you will be prompted for your password):

```powershell
& D:\USR\PostgreSQL\19\bin\createdb.exe -h localhost -U postgres -W staff_directory
```

```powershell
cd D:\Repos\Nikolay\src\DBMS
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

$env:PGDATABASE = "staff_directory"
$env:PGUSER = "postgres"
$env:PGPASSWORD = "your-local-password"
$env:PGHOST = "localhost"
$env:PGPORT = "5432"

.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_demo
.\.venv\Scripts\python.exe manage.py runserver
```

Alternatively, put `PGDATABASE`, `PGUSER`, `PGPASSWORD`, `PGHOST` and `PGPORT`
in the project's `.env` file using `KEY=value` lines. Django loads this file
automatically; existing environment variables take precedence. The local
`.env` is configured for PostgreSQL and excluded from Git. Do not commit or
share it.

Open <http://127.0.0.1:8000/>. Pages are `/employees/`, `/departments/`, and
`/rooms/`; share a filtered page using `?q=search-text`. Search covers all
displayed fields, including full employee names and employee phone numbers.
Room search matches room names only. Department search matches department names and their employees'
room names; matching one room still displays all rooms for that department.
`%` and `_` are literal text,
not SQL wildcards. The demo command is optional and safe to repeat.

Click any list row to open its detail page: `/employees/<id>/`,
`/departments/<id>/`, or `/rooms/<id>/`. The first cell is also a normal link
for keyboard navigation or opening a new tab, including without JavaScript.
In the employee list, department and room names open their corresponding
details; clicking elsewhere in the row opens the employee.
Employee details link to their department and room. Department lists include
clickable rooms, and department details list their distinct rooms and employees.
Room details list departments represented by their employees and assigned
employees. In a department's employee table,
click a room name to open that room; the rest of the row opens the employee.
In a room's employee table, department names open department details instead
of employee details. Related tables also navigate to detail pages.
Departments still have no stored room assignment. Missing records return
HTTP 404. All detail pages use parameterized SQL.

For existing installations, run `manage.py migrate` after updating. Migration
`0002` removes the department's old room assignment; migration `0003` removes
the room-phone table and its stored numbers. Employees (including their phone
numbers and room assignments), departments, and rooms are retained.

To enter real records, use `python manage.py shell` from the virtual environment:

```python
from directory.models import Department, Employee, Room

room = Room.objects.create(name="Office 301")
department = Department.objects.create(name="Finance")
Employee.objects.create(
    first_name="Dana",
    last_name="Smith",
    department=department,
    room=room,
    phone="+1-555-0302",
)
```

## Validation

With PostgreSQL configured, run:

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test directory
```

The database role needs permission to create a test database. For an offline
SQL/view smoke test without PostgreSQL:

```powershell
.\.venv\Scripts\python.exe manage.py test directory --settings=staff_system.test_settings
```

Offline tests use an in-memory SQLite database; they do not replace validation
against PostgreSQL. Application settings always use PostgreSQL.

## Deployment

This is a read-only internal directory, without authentication. Do not expose
staff data publicly; put it behind your organization's access controls.
Before deployment, set `DJANGO_DEBUG=false`, a strong `DJANGO_SECRET_KEY`, and
`DJANGO_ALLOWED_HOSTS` (comma-separated). Use a production WSGI server, HTTPS,
and serve the output of `manage.py collectstatic`. Keep database credentials in
environment variables or the Git-ignored local `.env`, never source control.
