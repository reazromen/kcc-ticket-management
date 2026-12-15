# KCC Ticket Management Integration

## Architecture

- This fork owns the ticket inbox, ticket timeline, agent workspace, SLA engine, assignment rules and customer portal.
- KCC remains the citizen-facing system and the source of truth for existing complaint references, ward detection and citizen identity.
- The KCC backend imports new complaints through `helpdesk.api.kcc.create_from_kcc` using a private server-to-server token. The endpoint is idempotent on `complaint_id`.
- Staff workflow calls use authenticated Frappe sessions. KCC role, department, ward and active state are read from the signed-in Frappe User record; the caller cannot supply or override their own scope.
- No existing KCC complaint rows are migrated or deleted by this integration.

## KCC role mapping

| KCC role | Ticket scope / authority |
|---|---|
| Mayor | City-wide read |
| CEO | City-wide read; department routing; final completion approval |
| Secretary | City-wide read; department routing |
| Department Head | Read own department; assign department staff |
| Department Staff | Read and work only tickets assigned to their account |
| Ward Councillor | Read own ward; request routing |
| Ward Office Staff | Read own ward; request routing |

Configure each staff account in **User → KCC Access Scope**. Set `KCC Account Active` only after assigning the correct role and (where applicable) department or ward. Do not grant KCC users unrestricted Helpdesk Agent Manager or System Manager roles.

## API

### Import a citizen complaint

`POST /api/method/helpdesk.api.kcc.create_from_kcc`

Header: `X-KCC-Token: <secret>`

Body:

```json
{
  "complaint_id": "KCC-LOCAL-REFERENCE",
  "subject": "Streetlight not working",
  "category": "Streetlight",
  "description": "Citizen-submitted complaint text",
  "ward_id": 20,
  "department": "Engineering",
  "phone": "01XXXXXXXXX",
  "source": "Citizen App"
}
```

Configure `kcc_integration_token` in the Frappe site's private `site_config.json` (never commit it). The KCC backend must store the same value in its secret environment/config store. Requests without a configured token are rejected. Repeated `complaint_id` values return the existing ticket rather than creating duplicates.

### Staff endpoints

- `helpdesk.api.kcc.list_tickets`
- `helpdesk.api.kcc.transition(ticket_name, action, ...)`

Supported transitions: `route_request`, `assign_department`, `assign_staff`, `start`, `submit`, `approve`, `rework`, `note`.

Workflow: `received → routing_requested → assigned_to_department → assigned_to_staff → in_progress → awaiting_ceo_approval → approved`; CEO may return submitted work to `rework` for another completion cycle. Every transition adds a ticket timeline comment.

## Database and deployment constraint

The upstream Helpdesk `version-16` branch is selected as the stable candidate. Its supported deployment uses MariaDB 11.8; Helpdesk v16 is not a supported PostgreSQL/PostGIS application. Therefore it must run with its own isolated MariaDB database and volume, separate from KCC's approved PostgreSQL/PostGIS services. Do not point it at KCC's PostgreSQL database. The Frappe framework installation matrix documents MariaDB 11.8 for v16, and PostgreSQL support remains experimental / not supported by Helpdesk v16.

The development Docker Compose in `docker/docker-compose.yml` is not production-safe (development credentials and ports). Do not deploy it publicly. Production deployment must use the supported Frappe production container stack, private database networking, secret-managed credentials, HTTPS, backups and health checks.

## Rollout sequence

1. Deploy an isolated staging Helpdesk v16 stack with MariaDB 11.8 and private-only access.
2. Install this fork and run migrations; configure the integration token in site config.
3. Create KCC staff accounts and verify each role's positive and negative scope tests.
4. Enable KCC complaint forwarding in staging; verify duplicate protection, citizen references, phone-call intake and ticket timeline.
5. Run end-to-end tests for ward routing, CEO/Secretary department assignment, department-head staff assignment, staff completion, CEO approval and rework.
6. Only after acceptance, configure the production service and enable forwarding. Keep the current KCC workflow available as rollback until parity is proven.

## Security notes

- The import token is server-to-server only; never expose it to a browser or mobile app.
- Use a long random secret and rotate it through the secret store.
- KCC staff accounts must use individual credentials and least-privilege roles.
- Ward and department scope is derived server-side from the signed-in User record.
- This fork does not automatically copy existing complaint data; import is opt-in and idempotent.
