{
    'name': 'Site and App Analytics',
    'version': '17.0.1.0.0',
    'summary': 'First-party visit analytics for a headless shop: sessions, sources (utm), funnel, daily member and product activity',
    'description': """
Your website / app backend writes raw events into a month-partitioned PostgreSQL table (site_analytics_event).
A nightly job turns them into visits and small daily summaries, maps traffic sources to standard utm records, fills the
source / medium / campaign of confirmed orders when empty, drops old raw months and pauses heartbeats when the raw
table passes a size cap. Reuses utm, Sales Analysis, Link Tracker and the Dashboards app. See README.md.
""",
    'author': 'Mohamed Ali Abohsan',
    'website': 'https://github.com/DevMohamedAli/odoo17-site-app-analytics',
    'license': 'LGPL-3',
    'category': 'Sales',
    'depends': ['sale', 'utm', 'product', 'link_tracker', 'spreadsheet_dashboard'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/ir_config_parameter.xml',
        'data/cron.xml',
        'views/analytics_views.xml',
        'views/res_partner_views.xml',
        'views/menus.xml',
    ],
    'images': ['static/description/banner.png'],
    'post_init_hook': 'post_init_hook',
    'uninstall_hook': 'uninstall_hook',
    'installable': True,
    'application': True,
}
