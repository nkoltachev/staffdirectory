# Staff Directory Application Specification

## Purpose and scope

The Staff Directory is a read-only Django web application for browsing
employees, departments, and rooms. It stores directory data in PostgreSQL and
renders HTML pages for browser requests. There is no public JSON API, database
access from the browser, authentication, or web-based editing interface.

## Architecture

```mermaid
flowchart LR
    Browser["Browser<br/>HTML, CSS, JavaScript"]
    WSGI["Django WSGI application"]
    URLs["URL configuration"]
    Views["Directory views<br/>request handling and SQL"]
    Templates["Django templates"]
    Static["Static assets<br/>CSS and JavaScript"]
    DB["PostgreSQL<br/>staff_directory"]
    Migrations["Django migrations"]

    Browser <-->|"HTTP requests / HTML responses"| WSGI
    WSGI --> URLs --> Views
    Views -->|"parameterized SQL"| DB
    DB -->|"rows"| Views
    Views --> Templates
    Templates -->|"rendered HTML"| WSGI
    WSGI -->|"HTML response"| Browser
    Browser -->|"requests static files"| Static
    Migrations -->|"create/update schema"| DB
```

The application entry point is `staff_system.wsgi`. Django routes requests to
the `directory` application, whose views execute SQL and render templates.
Models and migrations define and evolve the PostgreSQL schema. The static
JavaScript enhances list-page search and row navigation; the server-rendered
HTML remains usable without JavaScript.

## Browser-to-server wire model

The browser-to-server interface is standard HTTP, not a custom socket
protocol. In local development the base URL is `http://127.0.0.1:8000/`;
deployments should use HTTPS and an organization-controlled access boundary.
The browser never connects directly to PostgreSQL.

### Request and response contract

| Browser action | HTTP request | Request body | Successful response |
| --- | --- | --- | --- |
| Open a list or submit search without JavaScript | `GET /employees/`, `GET /departments/`, or `GET /rooms/`, optionally with `?q=<URL-encoded text>` | Empty | `200 OK`, rendered HTML document |
| Live-search a list | `GET` to the same list URL with the current `q` query parameter, via `fetch()` | Empty | `200 OK`, the same complete rendered HTML document as normal navigation |
| Open an entity detail | `GET /employees/<id>/`, `GET /departments/<id>/`, or `GET /rooms/<id>/` | Empty | `200 OK`, rendered HTML document |
| Open the site root | `GET /` | Empty | Redirect to the employee list |
| Request a missing detail ID | `GET` to a detail route | Empty | `404 Not Found` |

Requests use query strings for search; the browser URL-encodes the value of
`q`. The server reads it from Django's `request.GET`, trims surrounding
whitespace, and binds it as a SQL parameter. No directory route accepts a
write request or a request payload. The application does not define a JSON
API, WebSocket protocol, or custom request headers.

Example request (the exact browser-generated headers can vary):

```http
GET /employees/?q=alex%20smith HTTP/1.1
Host: 127.0.0.1:8000
Accept: text/html
```

The response is a server-rendered HTML page, including its document shell and
the results section. It is not JSON. An illustrative response shape is:

```http
HTTP/1.1 200 OK
Content-Type: text/html; charset=utf-8

<!doctype html>
<html lang="en">
  ...
</html>
```

For live search, JavaScript sends that same GET request with `fetch()`, parses
the returned HTML, and replaces only the current page's results section. It
updates the address-bar query using the History API; it does not request a
separate fragment endpoint. A failed fetch displays an inline error and leaves
the previous results in place. Without JavaScript, the search form performs a
normal GET navigation, so the complete page is rendered again.

Static CSS and JavaScript are separate browser requests for files under the
configured static URL. In deployment, a production static-file server or
hosting service should serve collected assets. Application page traffic is
handled by Django's WSGI application.

```mermaid
sequenceDiagram
    actor User
    participant Browser
    participant Django as Django web server
    participant View as Directory view
    participant DB as PostgreSQL
    participant Template as Django template

    User->>Browser: Open a directory page or submit search
    Browser->>Django: GET /employees/?q=...
    Django->>View: Resolve URL and dispatch request
    View->>DB: Execute parameterized SELECT
    DB-->>View: Return directory rows
    View->>Template: Render page with rows and search query
    Template-->>Django: HTML document
    Django-->>Browser: HTTP response (HTML)
    Browser-->>User: Display directory page
```

List routes are `GET /employees/`, `GET /departments/`, and `GET /rooms/`.
Search is sent as the optional `q` query parameter; search results are
shareable as normal URLs. Detail routes are
`GET /employees/<id>/`, `GET /departments/<id>/`, and `GET /rooms/<id>/`.
Unknown detail IDs return HTTP 404. The root route redirects to the employee
list.

On list pages, JavaScript debounces search input and uses `fetch()` against the
same URL with the updated `q` parameter. The server still returns a complete
HTML page; the script extracts the results section and replaces it in the
current document. If JavaScript is unavailable, the GET search form submits
normally and loads the full page. There is no JSON request/response contract.

Navigation uses ordinary links. Shared links and browser history contain the
current search query. Search is case-insensitive, and `%` and `_` are treated
as literal input rather than SQL wildcards.

## PostgreSQL usage and data model

The application uses Django's PostgreSQL database backend with the `psycopg`
driver. Connection settings are read from `PGDATABASE`, `PGUSER`,
`PGPASSWORD`, `PGHOST`, and `PGPORT`. The project `.env` file is loaded for
local development; existing process environment variables take precedence.
Credentials must remain outside source control.

The default database name is `staff_directory`; the defaults for host and port
are `localhost` and `5432`. The application role must be able to connect to
the database and read the directory tables. Django migrations create and
update the schema.

```mermaid
erDiagram
    DEPARTMENT ||--o{ EMPLOYEE : employs
    ROOM ||--o{ EMPLOYEE : assigned_to

    DEPARTMENT {
        BIGINT id PK
        VARCHAR name UK
    }
    ROOM {
        BIGINT id PK
        VARCHAR name UK
    }
    EMPLOYEE {
        BIGINT id PK
        VARCHAR first_name
        VARCHAR last_name
        VARCHAR phone
        BIGINT department_id FK
        BIGINT room_id FK
    }
```

The corresponding PostgreSQL tables are `directory_department`,
`directory_room`, and `directory_employee`. IDs are `BIGINT` primary keys.
Department and room names are unique. Each employee references exactly one
department and one room. Departments do not store room assignments: a
department's rooms are derived from its employees, and a room's departments
are likewise derived from its employees. Phone numbers are stored as text on
employees to preserve formatting, extensions, and leading zeros.

Directory views issue SQL through Django's `connection.cursor()`. User-supplied
search text and record IDs are bound as query parameters; they are not
interpolated into SQL. The models and migrations define the schema, while the
ORM is used for command-line data entry and test fixtures rather than page
queries. Django's `PROTECT` relationship behavior prevents deleting referenced
departments and rooms through ORM operations; database foreign keys also
protect referential integrity.

To initialize or update a local database, configure the PostgreSQL environment
variables (or `.env`) and run:

```powershell
.\.venv\Scripts\python.exe manage.py migrate
```

## Operational and security notes

- The directory is read-only through its web interface.
- It has no application authentication. Keep it on a trusted network or behind
  the organization's authentication and access controls.
- For deployment, disable Django debug mode, set a strong secret key and
  allowed hosts, use HTTPS and a production WSGI server, and keep PostgreSQL
  credentials in environment variables or a Git-ignored `.env` file.
- PostgreSQL is the application's configured database. SQLite is used only by
  the optional offline test settings and does not replace PostgreSQL
  integration validation.
