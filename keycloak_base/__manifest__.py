{
    "name": "Keycloak Base",
    "summary": """
        Sync contact data between Odoo and Keycloak.
    """,
    "author": "Mint System GmbH",
    "website": "https://www.mint-system.ch/",
    "category": "Technical",
    "version": "18.0.1.0.0",
    "license": "AGPL-3",
    "depends": [
        "base_setup",
        "contacts",
        "partner_firstname",
        "queue_job",
        "server_environment_ir_config_parameter",
    ],
    "data": [
        "data/ir_cron.xml",
        "security/security.xml",
        "security/ir.model.access.csv",
        "views/res_config_settings_view.xml",
        "views/res_partner_views.xml",
    ],
    # Loaded server-wide, the webhook runs before a database session exists.
    "server_wide": True,
    "installable": True,
    "application": False,
    "auto_install": False,
    "images": ["images/screen.png"],
    "external_dependencies": {
        "python": [
            "requests",
        ],
    },
}
