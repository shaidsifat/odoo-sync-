# -*- coding: utf-8 -*-
{
    'name': 'Local-Cloud Sync Engine_2',
    'version': '18.0.1.0.0',
    'category': 'Tools',
    'summary': 'Synchronize data between local and cloud Odoo instances',
    "description": """Local Cloud Sync""",
    'depends': ['base', 'sale', 'account', 'stock'],
    'data': [
        'security/ir.model.access.csv',
        'data/ir_cron.xml',
        'views/sync_dashboard.xml'
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}
