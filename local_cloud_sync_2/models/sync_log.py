from odoo import models, fields, api
from odoo.tools import json
import requests
import logging

_logger = logging.getLogger(__name__)

class SyncLog(models.Model):
    _name = 'sync.log'
    _description = 'Synchronization Log'

    model = fields.Char(required=True)
    sale_order = fields.Char(string='Sale order No')
    record_id = fields.Integer(required=True)
    operation = fields.Selection([('create', 'Create'), ('write', 'Write'), ('unlink', 'Delete')], required=True)
    status = fields.Selection([('pending', 'Pending'), ('done', 'Done'), ('failed', 'Failed')], default='pending')
    payload = fields.Text()
    error_message = fields.Text()
    sync_time = fields.Datetime(default=fields.Datetime.now)

    @api.model
    def _run_sync(self):
        headers = {'Authorization': 'Bearer YOUR_TOKEN', 'Content-Type': 'application/json'}
        endpoint = 'http://136.244.106.228:7070/api/receive'

        pending_logs = self.search([('status', '=', 'pending')], limit=100)
        for log in pending_logs:
            try:
                payload = json.loads(log.payload or '{}')
                if not payload:
                    raise ValueError("Payload is empty")

                response = requests.post(endpoint, headers=headers, json={
                    'model': log.model,
                    'data': payload,
                }, timeout=15)

                if response.status_code == 200:
                    log.write({'status': 'done', 'error_message': False})
                else:
                    log.write({'status': 'failed', 'error_message': f"{response.status_code} - {response.text}"})
                    _logger.warning("Sync failed for %s:%s - %s", log.model, log.record_id, response.text)
            except Exception as e:
                log.write({'status': 'failed', 'error_message': str(e)})
                _logger.exception("Exception during sync of %s:%s", log.model, log.record_id)
