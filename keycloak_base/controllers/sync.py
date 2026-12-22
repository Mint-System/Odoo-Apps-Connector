import logging

import odoo
from odoo import http
from odoo.http import request
from odoo.modules.registry import Registry

_logger = logging.getLogger(__name__)


class KeycloakSyncController(http.Controller):
    """Receive the user changes that Keycloak sends after a profile update.

    The route answers before a database is selected, so it opens the registry
    itself. The request is authorised by the shared key and the source
    address, see ``keycloak.sync.verify_webhook``.
    """

    def _unauthorized(self, error):
        _logger.info("Rejected Keycloak webhook: %s", error)
        return request.make_json_response({"error": "unauthorized"}, status=403)

    @http.route(
        "/keycloak/sync/user",
        type="http",
        auth="public",
        methods=["POST"],
        csrf=False,
        save_session=False,
    )
    def user(self, **_kwargs):
        dbname = request.session.db or odoo.tools.config["db_name"]
        if not dbname:
            return request.make_json_response({"error": "no_database"}, status=500)

        try:
            payload = request.get_json_data()
        except ValueError:
            return request.make_json_response({"error": "invalid_payload"}, status=400)
        if not isinstance(payload, dict):
            return request.make_json_response({"error": "invalid_payload"}, status=400)

        with Registry(dbname).cursor() as cr:
            client = odoo.api.Environment(cr, odoo.SUPERUSER_ID, {})["keycloak.sync"]
            try:
                client.verify_webhook(request)
            except Exception as error:  # AccessDenied and configuration errors
                return self._unauthorized(error)

            try:
                result = client.apply_user(payload)
            except Exception as error:  # a bad payload must not break the Keycloak request
                _logger.exception("Keycloak sync failed for user %s", payload.get("user_id"))
                return request.make_json_response({"error": str(error)}, status=422)

        _logger.info(
            "Keycloak webhook %s for user %s: %s",
            result["status"],
            payload.get("user_id"),
            {key: payload.get(key) for key in ("email", "first_name", "last_name")},
        )
        _logger.info("Keycloak webhook result: %s", result)
        return request.make_json_response(result)

    @http.route("/keycloak/sync/ping", type="http", auth="public", methods=["GET"], csrf=False)
    def ping(self, **_kwargs):
        """
        Check that Keycloak reaches the route, used by the setup.
        """
        dbname = request.session.db or odoo.tools.config["db_name"]
        if not dbname:
            return request.make_json_response({"error": "no_database"}, status=500)
        with Registry(dbname).cursor() as cr:
            try:
                odoo.api.Environment(cr, odoo.SUPERUSER_ID, {})["keycloak.sync"].verify_webhook(request)
            except Exception as error:
                return self._unauthorized(error)
        return request.make_json_response({"status": "ok"})
