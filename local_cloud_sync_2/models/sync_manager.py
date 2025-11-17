from odoo import models, fields, api, _
from odoo.exceptions import UserError
import logging
from datetime import datetime
from ..scripts.sync_runner import OdooSync

_logger = logging.getLogger(__name__)


class SyncManager(models.Model):
    _name = 'sync.manager'
    _description = 'Synchronization Manager'
    _order = 'sequence, id'

    # Fields
    name = fields.Char(string='Name', required=True)
    server_url = fields.Char(string='Server URL', required=True, help="Base URL of the target Odoo server")
    db_name = fields.Char(string='Database Name', required=True)
    username = fields.Char(string='Username', required=True)
    password = fields.Char(string='Password', required=True)
    active = fields.Boolean(string='Active', default=True)
    sequence = fields.Integer(string='Sequence', default=10)
    last_sync_date = fields.Datetime(string='Last Sync Date', readonly=True)
    sync_frequency = fields.Selection([
        ('manual', 'Manual'),
        ('5min', 'Every 5 Minutes'),
        ('hourly', 'Hourly'),
        ('daily', 'Daily'),
    ], string='Sync Frequency', default='manual')
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)

    # Constraints
    _sql_constraints = [
        ('name_uniq', 'UNIQUE(name)', 'Synchronization manager name must be unique!'),
    ]

    @api.model
    def process_all_pending(self):
        """ Process pending records for all active sync managers """
        active_managers = self.search([('active', '=', True)])
        results = []
        for manager in active_managers:
            try:
                result = manager.process_pending_records()
                results.append({
                    'manager': manager.name,
                    'result': result
                })
            except Exception as e:
                _logger.error("Error processing sync manager %s: %s", manager.name, str(e))
                results.append({
                    'manager': manager.name,
                    'error': str(e)
                })
        return results

    def process_pending_records(self, batch_size=50):
        """
        Process all pending sync log records in batches

        :param batch_size: Number of records to process in one batch (default: 50)
        :return: Dictionary with processing results
        """
        self.ensure_one()
        SyncLog = self.env['sync.log']

        results = {
            'processed': 0,
            'succeeded': 0,
            'failed': 0,
            'errors': [],
            'start_time': fields.Datetime.now()
        }

        # Get pending records ordered by priority (oldest first)
        domain = [
            ('status', '=', 'pending'),
            ('sync_manager_id', '=', self.id)
        ]

        pending_records = SyncLog.search(domain, order='create_date asc', limit=batch_size)

        if not pending_records:
            _logger