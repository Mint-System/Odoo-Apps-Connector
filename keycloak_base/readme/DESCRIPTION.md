Synchronises contact data between Odoo and Keycloak.

Changes in Odoo are pushed to Keycloak with a service account. Changes in
Keycloak are received on the route `/keycloak/sync/user` and written to the
linked contact.
