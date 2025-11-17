from odoo import http
from odoo.http import request

class SyncAPIController(http.Controller):

    @http.route('/api/receive', type='json', auth='token', methods=['POST'])
    def receive_data(self, **data):
        model = data.get('model')
        record_data = data.get('data')
        record_id = record_data.get('id')

        Model = request.env[model].sudo()
        existing = Model.browse(record_id)
        if existing.exists():
            existing.write(record_data)
        else:
            Model.create(record_data)

        return {'status': 'success'}

class SyncController(http.Controller):
        @http.route('/odoo_sync/api', type='json', auth='none', methods=['POST'], csrf=False)
        def sync_api(self, **kwargs):
            """ External API endpoint for receiving sync data """
            try:
                data = request.jsonrequest
                sync_manager = request.env['sync.manager'].sudo().search([('active', '=', True)], limit=1)

                if not sync_manager:
                    return {'status': 'error', 'message': 'No active sync manager configured'}

                # Create sync log record
                log_vals = {
                    'name': data.get('reference', 'SYNC-' + fields.Datetime.now()),
                    'model_name': 'sale.order',
                    'operation': data.get('operation', 'create'),
                    'data_payload': str(data.get('payload', {})),
                }

                log_record = request.env['sync.log'].sudo().create(log_vals)

                # Process immediately or let cron handle it
                if data.get('process_immediately', False):
                    sync_manager.process_pending_records()

                return {'status': 'success', 'sync_log_id': log_record.id}

            except Exception as e:
                return {'status': 'error', 'message': str(e)}