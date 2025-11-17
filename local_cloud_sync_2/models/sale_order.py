from odoo import models, api
import json
from datetime import datetime, date

def _json_safe(data):
    """Recursively convert datetimes/dates to strings for JSON serialization."""
    if isinstance(data, datetime):
        return data.strftime("%Y-%m-%d %H:%M:%S")
    elif isinstance(data, date):
        return data.strftime("%Y-%m-%d")
    elif isinstance(data, dict):
        return {k: _json_safe(v) for k, v in data.items()}
    elif isinstance(data, list):
        return [_json_safe(v) for v in data]
    return data

class SaleOrder(models.Model):
    _inherit = 'sale.order'

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for record in records:
            self.env['sync.log'].create({
                'model': record._name,
                'sale_order': record.name,  # ✅ Store SO number
                'record_id': record.id,
                'operation': 'create',
                'payload': json.dumps(_json_safe(vals_list)),
                'status': 'done',
            })
        return records

    def write(self, vals):
        res = super().write(vals)
        for record in self:
            self.env['sync.log'].create({
                'model': record._name,
                'sale_order': record.name,  # ✅ Store SO number
                'record_id': record.id,
                'operation': 'write',
                'payload': json.dumps(_json_safe(vals)),
                'status': 'done',
            })
        return res

    def unlink(self):
        for record in self:
            self.env['sync.log'].create({
                'model': record._name,
                'sale_order': record.name,  # ✅ Store SO number
                'record_id': record.id,
                'operation': 'unlink',
                'payload': '{}',  # No payload for delete
                'status': 'done',
            })
        return super().unlink()