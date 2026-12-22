from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    module_keycloak_base = fields.Boolean("Sync contacts with Keycloak")
    keycloak_sync_enabled = fields.Boolean(
        "Enabled", config_parameter="keycloak_sync.enabled", help="Push contact changes to Keycloak."
    )
    keycloak_sync_api_url = fields.Char(
        "Keycloak URL", config_parameter="keycloak_sync.api_url", help="Public URL of the Keycloak server."
    )
    keycloak_sync_realm = fields.Char("Realm", config_parameter="keycloak_sync.realm")
    keycloak_sync_client_id = fields.Char("Service Account", config_parameter="keycloak_sync.client_id")
    keycloak_sync_client_secret = fields.Char("Service Account Secret", config_parameter="keycloak_sync.client_secret")
    keycloak_sync_webhook_public_url = fields.Char(
        "Webhook URL",
        config_parameter="keycloak_sync.webhook_public_url",
        help="Public Odoo URL that Keycloak calls. Empty uses the container address on the shared network.",
    )
