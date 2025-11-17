# models/account_payment.py
from odoo import models, fields, api

class AccountPayment(models.Model):
    _inherit = 'account.payment'

    def _track_sync_payment(self, operation):
        for rec in self:
            try:
                data = {
                    field: sanitize_for_json(getattr(rec, field))
                    for field in rec._fields
                }
                self.env['sync.log'].create({
                    'model': rec._name,
                    'record_id': rec.id,
                    'operation': operation,
                    'payload': json.dumps(data),
                    'status': 'success',
                })
            except Exception as e:
                self.env['sync.log'].create({
                    'model': rec._name,
                    'record_id': rec.id,
                    'operation': operation,
                    'payload': '{}',
                    'status': 'failed',
                })

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            self.env['sync.log'].create({
                        'model': rec._name,
                        'record_id': rec.id,
                        'operation': 'create',
                        #'payload': json.dumps(data),
                        'status': 'success',
                    })
        return records

    def write(self, vals):
        res = super().write(vals)
        self._track_sync_payment('update')
        return res
