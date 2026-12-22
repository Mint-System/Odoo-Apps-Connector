import hmac
import logging
import socket
import time

import requests

from odoo import _, fields, models
from odoo.exceptions import AccessDenied, ValidationError

_logger = logging.getLogger(__name__)

TIMEOUT = 15


class KeycloakSyncError(Exception):
    pass


def container_ip():
    """
    Return the IPv4 address this host is reached on, or an empty string.
    """
    try:
        addresses = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
    except OSError:
        return ""
    return addresses[0][4][0] if addresses else ""


def resolve_ip(host):
    """
    Return the IPv4 address of a host name, or an empty string.
    """
    if not host:
        return ""
    try:
        return socket.getaddrinfo(host, None, socket.AF_INET)[0][4][0]
    except OSError:
        return ""


class KeycloakClient(models.AbstractModel):
    """Keycloak Admin REST client used by the sync.

    It authenticates with a service account (client credentials) and only
    reads and updates users.
    """

    _name = "keycloak.sync"
    _description = "Keycloak Sync Client"

    # Access token shared by all workers of this process.
    _token_cache = {"key": None, "token": None, "expires": 0.0}

    def _param(self, key, default=""):
        return self.env["ir.config_parameter"].sudo().get_param(key, default)

    def _set_param(self, key, value):
        self.env["ir.config_parameter"].sudo().set_param(key, value)

    def _api_url(self):
        api_url = self._param("keycloak_sync.api_url")
        if api_url:
            return api_url.rstrip("/")
        # The token URL carries the base address, derive it from the realm part.
        return self._param("keycloak_sync.token_url").split("/realms/")[0].rstrip("/")

    def _token(self):
        """
        Return a valid service account access token.
        """
        token_url = self._param("keycloak_sync.token_url")
        client_id = self._param("keycloak_sync.client_id")
        client_secret = self._param("keycloak_sync.client_secret")
        if not (token_url and client_id and client_secret):
            raise KeycloakSyncError(_("The Keycloak service account is not configured."))

        cache = self._token_cache
        key = f"{token_url}|{client_id}"
        if cache["key"] == key and cache["token"] and cache["expires"] > time.time() + 30:
            return cache["token"]

        try:
            response = requests.post(
                token_url,
                data={
                    "grant_type": "client_credentials",
                    "client_id": client_id,
                    "client_secret": client_secret,
                },
                timeout=TIMEOUT,
            )
        except requests.exceptions.RequestException as error:
            raise KeycloakSyncError(_("Keycloak is not reachable: %s", error)) from error
        if response.status_code != 200:
            raise KeycloakSyncError(_("Keycloak rejected the service account: %s", response.text[:200]))

        body = response.json()
        cache.update(key=key, token=body["access_token"], expires=time.time() + body.get("expires_in", 60))
        return cache["token"]

    def _request(self, method, path, payload=None):
        realm = self._param("keycloak_sync.realm")
        url = f"{self._api_url()}/admin/realms/{realm}/users{path}"
        for attempt in range(2):
            try:
                response = requests.request(
                    method,
                    url,
                    json=payload,
                    headers={"Authorization": f"Bearer {self._token()}"},
                    timeout=TIMEOUT,
                )
            except requests.exceptions.RequestException as error:
                raise KeycloakSyncError(_("Keycloak is not reachable: %s", error)) from error
            # Retry once with a fresh token when it expired.
            if response.status_code == 401 and attempt == 0:
                self._token_cache["expires"] = 0
                continue
            break
        if response.status_code == 404:
            return None
        if response.status_code >= 400:
            raise KeycloakSyncError(
                _(
                    "Keycloak %(method)s %(path)s failed: %(status)s %(body)s",
                    method=method,
                    path=path,
                    status=response.status_code,
                    body=response.text[:300],
                )
            )
        return response

    def read_user(self, user_id):
        response = self._request("GET", f"/{user_id}")
        return response.json() if response is not None else None

    def write_user(self, user_id, values):
        self._request("PUT", f"/{user_id}", values)

    def webhook_url(self):
        """
        Address under which Keycloak reaches the webhook route.
        The database is part of the query so the route binds without a session.
        """
        public = (self._param("keycloak_sync.webhook_public_url") or "").rstrip("/")
        if public:
            base = public
        else:
            host = self._param("keycloak_sync.odoo_host") or container_ip()
            if not host:
                return ""
            port = self._param("keycloak_sync.odoo_port", "8069")
            base = f"http://{host}:{port}"
        return f"{base}/keycloak/sync/user?db={self.env.cr.dbname}"

    def keycloak_host(self):
        """Source address the webhook is accepted from.

        The caller is Keycloak on the shared network, so the address is
        resolved from the configured host name unless it is set explicitly.
        """
        configured = self._param("keycloak_sync.keycloak_host")
        if configured:
            return configured
        return resolve_ip(self._param("keycloak_sync.keycloak_name", "keycloak"))

    # Synchronisation

    def sync_partner(self, partner):
        """
        Push the pending values of a contact to Keycloak.
        """
        payload = {}
        if partner.keycloak_sync_firstname:
            payload.update({"firstName": partner.firstname or "", "lastName": partner.lastname or ""})
        if partner.keycloak_sync_email:
            payload["email"] = partner.email or ""
        if not payload:
            return False
        if not partner.keycloak_id:
            raise KeycloakSyncError(_("The contact %s is not linked to a Keycloak user.", partner.display_name))

        partner.with_context(keycloak_sync=True).write(
            {
                "keycloak_sync_firstname": False,
                "keycloak_sync_email": False,
                "keycloak_sync_pushed_at": fields.Datetime.now(),
            }
        )
        self.write_user(partner.keycloak_id, payload)
        return True

    def sync_pending(self):
        """
        Queue a push for every contact with pending changes.
        """
        if self._param("keycloak_sync.enabled", "False") != "True":
            return 0

        partners = (
            self.env["res.partner"]
            .sudo()
            .search(["|", ("keycloak_sync_firstname", "=", True), ("keycloak_sync_email", "=", True)])
        )
        for partner in partners:
            partner.with_delay(description="Keycloak: push %s" % partner.display_name).keycloak_sync_push()
        return len(partners)

    def find_partner(self, user_id, login=None):
        """
        Return the contact of a Keycloak user, linked by subject or login.
        """
        users = self.env["res.users"].sudo()
        user = users.search([("oauth_uid", "=", user_id)], limit=1)
        if not user and login:
            # A user that exists in both systems before the link was written.
            user = users.search([("login", "=", login)], limit=1)
            if user:
                user.write({"oauth_uid": user_id})
        return user.partner_id

    def partner_values(self, partner, payload):
        """Return the changed contact values of a Keycloak user payload.

        A changed value is flagged for the push, so Keycloak receives what
        Odoo stores and the webhook does not echo the change back.
        """
        values = {}
        email = (payload.get("email") or "").strip()
        if email and email.lower() != (partner.email or "").lower():
            values.update({"email": email, "keycloak_sync_email": True})

        names = (payload.get("first_name") or "", payload.get("last_name") or "")
        if names != (partner.firstname or "", partner.lastname or ""):
            values.update(
                {
                    "firstname": names[0],
                    "lastname": names[1],
                    "keycloak_sync_firstname": True,
                }
            )
        return values

    def apply_user(self, payload):
        """
        Apply a Keycloak user payload to the linked Odoo contact.
        """
        user_id = payload.get("user_id")
        if not user_id:
            raise ValidationError(_("The payload has no user id."))

        partner = self.find_partner(user_id, payload.get("user_name"))
        if not partner:
            return {"status": "unbound", "user_id": user_id}

        values = self.partner_values(partner, payload)
        if values:
            partner.write(values)
        status = "updated" if values else "unchanged"
        return {"status": status, "partner_id": partner.id, "changed": sorted(values)}

    def verify_webhook(self, request):
        """Authorise the webhook by key and by source address.

        The webhook has no signature, so the request must come from the
        Keycloak container and carry the shared key.
        """
        expected_key = self._param("keycloak_sync.webhook_key")
        if not expected_key:
            raise AccessDenied(_("The Keycloak webhook is not configured."))

        provided_key = request.httprequest.headers.get("Authorization", "")
        if not hmac.compare_digest(provided_key, expected_key):
            raise AccessDenied(_("Invalid webhook key."))

        allowed = self.keycloak_host()
        remote = request.httprequest.remote_addr or ""
        # Without a resolved address the source cannot be verified, reject.
        if not allowed or remote != allowed:
            _logger.warning("Rejected Keycloak webhook from %s", remote)
            raise AccessDenied(_("Invalid webhook source."))
        return remote
