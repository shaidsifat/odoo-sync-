# -*- coding: utf-8 -*-
{
    "name": "Requisition Management",
    "summary": """
       Requisition Management.""",
    "description": """
        This module contains requisition related customization with specific workflow.
    """,
    "author": "MISL",
    "website": "",
    "category": "Purchase",
    "version": "0.1",
    "version": "0.1",
    "application": True,
    # any module necessary for this one to work correctly
    "depends": [
        "purchase",
        "hr",
        "uom",
        "stock_account",
        "purchase_stock",
        "purchase_requisition",
        "purchase_requisition_stock",
        "misl_employee_operating_unit",
        "misl_approval",
        "misl_employee_transfer_operating_unit",
        "website_hr_recruitment",
        "website_payment",
        'misl_brand',
        'misl_product',
        "stock"
    ],
    # always loaded
    "data": [
        "security/requisition_approval_security.xml",
        "security/ir.model.access.csv",
        "security/requisition_record_rules.xml",
        "data/approval_type.xml",
        "data/expense_config.xml",
        "views/requisition_views.xml",
        "views/requisition_sequences.xml",
        "views/product_service_requisition_line_view.xml",
        "views/money_requisition_line_view.xml",
        "views/manpower_requisition_line_view.xml",
        "views/expense_config_view.xml",
        "views/approval_config_view.xml",
        "views/requisition_menus.xml",
        "views/res_config.xml",
        "views/inherit_purchase_order_view.xml",
        "views/inherit_stock_picking_view.xml",
        "views/inherit_stock_picking_views.xml",
        "views/inherit_employee_transfer_views.xml",


        "views/requisition_form_format.xml",  
        "report/requisition_form.xml",
        "report/requisition_form_table_layout_template.xml",
        "report/inherit_stock_report_delivery_document.xml",
        
    ],
    "assets": {
            "web.assets_backend": [
                "misl_requisition/static/src/css/custom_style.css",
            ],
        },
    # only loaded in demonstration mode
    "demo": [
        "demo/demo.xml",
    ],
    "license": "LGPL-3",
}
