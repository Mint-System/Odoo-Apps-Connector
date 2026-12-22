from odoo import api, models


class ResUsers(models.Model):
    _inherit = "res.users"

    def _keycloak_link_partner(self):
        """
        Write the Keycloak link of this user to the contact holding the email.
        """
        self.ensure_one()
        if not self.oauth_uid:
            return
        values = {"keycloak_id": self.oauth_uid}
        # The contact carries the data for Keycloak; a portal user shares the email.
        if self.partner_id.email != self.email:
            values.update({"email": self.email, "keycloak_sync_email": bool(self.email)})
        self.partner_id.write(values)

    @api.model_create_multi
    def create(self, vals_list):
        users = super().create(vals_list)
        for user in users:
            user._keycloak_link_partner()
        return users

    def write(self, vals):
        link_changed = "oauth_uid" in vals
        result = super().write(vals)
        if self.env.context.get("keycloak_sync"):
            return result
        if link_changed:
            for user in self:
                user._keycloak_link_partner()
        if "email" in vals:
            # The email is stored on the user and on the shared contact.
            self.mapped("partner_id").write({"email": vals["email"]})
        return result
