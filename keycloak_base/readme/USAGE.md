Link a contact to a Keycloak user by writing the user id (subject) to the
field `Keycloak User ID`, or by setting the OAuth user id of the Odoo user.

A change of the name or the email flags the contact and queues a job that
pushes it to Keycloak right away. The webhook route expects the header `Authorization` with the shared
key and accepts the request from the Keycloak host only.

The configuration lives in Odoo, in the Keycloak settings of the General
Settings page or as `keycloak_sync.*` system parameters. The client secret and
the webhook key are read from the server environment with
`server_environment_ir_config_parameter`:

```ini
[ir.config_parameter]
keycloak_sync.client_secret = ...
keycloak_sync.webhook_key = ...
```

The network parameters have a default and only need to be set when the
containers are not on the same network:

- `keycloak_sync.webhook_public_url`: public Odoo URL that Keycloak calls.
- `keycloak_sync.odoo_host` and `keycloak_sync.odoo_port`: container address
  Odoo is reached on, discovered from the host name when empty.
- `keycloak_sync.keycloak_host`: source address the webhook is accepted from,
  resolved from `keycloak_sync.keycloak_name` when empty.
