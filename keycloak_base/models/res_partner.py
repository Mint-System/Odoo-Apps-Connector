from odoo import api, fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    keycloak_id = fields.Char(
        "Keycloak User ID",
        index=True,
        copy=False,
        help="Subject of the Keycloak user, written by the setup and read by the sync.",
    )
    keycloak_sync_firstname = fields.Boolean(
        "Keycloak Sync Name",
        copy=False,
        help="Set by an incoming webhook, cleared when the change is pushed back.",
    )
    keycloak_sync_email = fields.Boolean(
        "Keycloak Sync Email",
        copy=False,
        help="Set by an incoming webhook, cleared when the change is pushed back.",
    )
    keycloak_sync_pushed_at = fields.Datetime(
        "Keycloak Pushed At",
        copy=False,
        help="When Odoo last pushed, so an older webhook cannot undo a newer local edit.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        partners = super().create(vals_list)
        if self.env.context.get("keycloak_sync"):
            return partners
        # Email a contact once it is linked to Keycloak.
        linked = partners.filtered(lambda partner: partner.email and partner.keycloak_id)
        self._keycloak_queue_push(linked, {"keycloak_sync_email": True})
        return partners

    def write(self, vals):
        result = super().write(vals)
        if self.env.context.get("keycloak_sync"):
            return result
        # Flag every linked contact that holds its own name or email.
        # Clearing a flag or setting the echo must not look like a user change.
        linked = self.filtered("keycloak_id")
        values = {}
        if "firstname" in vals or "lastname" in vals:
            values["keycloak_sync_firstname"] = True
        if "email" in vals:
            values["keycloak_sync_email"] = True
        if values:
            self._keycloak_queue_push(linked, values)
        return result

    def _keycloak_queue_push(self, partners, values):
        """
        Flag the given contacts and queue one push per contact.

        The jobs run after the transaction commits, so a rolled back write
        leaves no job behind. The flags mark the value as changed in Odoo,
        so the webhook does not echo it back.
        """
        if not partners:
            return
        if self.env["keycloak.sync"]._param("keycloak_sync.enabled", "False") != "True":
            return
        partners.with_context(keycloak_sync=True).write(values)
        for partner in partners:
            partner.with_delay(description="Keycloak: push %s" % partner.display_name).keycloak_sync_push()

    def keycloak_sync_push(self):
        """
        Push this contact to Keycloak, run by the job queue.
        """
        self.ensure_one()
        self.env["keycloak.sync"].sync_partner(self)
