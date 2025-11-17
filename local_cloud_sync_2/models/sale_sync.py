import xmlrpc.client
import logging
from odoo import models, api

_logger = logging.getLogger(__name__)

# ====== REMOTE (destination) ======
REMOTE_URL = "http://136.244.106.228:7070"
REMOTE_DB = "stagingdb_test"
REMOTE_USERNAME = "admin1"
REMOTE_PASSWORD = "$imple123@"

class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _connect_remote(self):
        """Connect to remote Odoo and return uid, models"""
        _logger.info("🔌 Connecting to remote Odoo at %s", REMOTE_URL)
        common = xmlrpc.client.ServerProxy(f"{REMOTE_URL}/xmlrpc/2/common")
        uid = common.authenticate(REMOTE_DB, REMOTE_USERNAME, REMOTE_PASSWORD, {})
        if not uid:
            _logger.error("❌ Remote authentication failed for DB: %s, user: %s", REMOTE_DB, REMOTE_USERNAME)
            raise Exception("Remote authentication failed.")
        _logger.info("✅ Connected to remote Odoo. UID: %s", uid)
        models_rpc = xmlrpc.client.ServerProxy(f"{REMOTE_URL}/xmlrpc/2/object")
        return uid, models_rpc

    def _sync_to_remote(self):
        """Create or update the order in remote server"""
        _logger.info("🚀 Starting sync to remote for orders: %s", self.ids)
        uid, remote_models = self._connect_remote()

        for order in self:
            _logger.info("📦 Syncing order: %s", order.name)
            values = {
                'name': order.name,
                'partner_id': order.partner_id.id if order.partner_id else False,
                'validity_date': str(order.validity_date) if order.validity_date else False,
                'payment_term_id': order.payment_term_id.id if order.payment_term_id else False,
                'date_order': order.date_order.strftime("%Y-%m-%d %H:%M:%S") if order.date_order else False,
                'state': order.state,
                'amount_total': order.amount_total,
            }

            if order.user_id:
                values['user_id'] = order.user_id.id

            _logger.debug("📝 Order header values prepared: %s", values)

            # Check if order exists remotely
            remote_ids = remote_models.execute_kw(
                REMOTE_DB, uid, REMOTE_PASSWORD,
                'sale.order', 'search',
                [[('name', '=', order.name)]]
            )
            _logger.info("🔍 Remote order search result: %s", remote_ids)

            if remote_ids:
                remote_order_id = remote_ids[0]
                _logger.info("✏️ Updating existing remote order ID: %s", remote_order_id)

                # Delete existing remote lines
                remote_line_ids = remote_models.execute_kw(
                    REMOTE_DB, uid, REMOTE_PASSWORD,
                    'sale.order.line', 'search',
                    [[('order_id', '=', remote_order_id)]]
                )
                _logger.info("🗑️ Found %d existing lines to delete", len(remote_line_ids))

                if remote_line_ids:
                    remote_models.execute_kw(
                        REMOTE_DB, uid, REMOTE_PASSWORD,
                        'sale.order.line', 'unlink',
                        [remote_line_ids]
                    )
                    _logger.info("✅ Deleted old remote order lines")

                # Update order header
                remote_models.execute_kw(
                    REMOTE_DB, uid, REMOTE_PASSWORD,
                    'sale.order', 'write',
                    [[remote_order_id], values]
                )
                _logger.info("✅ Updated remote order header")

                # Add fresh lines
                for line in order.order_line:
                    if line.product_id:
                        line_data = {
                            'order_id': remote_order_id,
                            'product_id': line.product_id.id,
                            'product_uom_qty': line.product_uom_qty,
                            'price_unit': line.price_unit,
                        }
                        _logger.debug("➕ Adding remote line: %s", line_data)
                        remote_models.execute_kw(
                            REMOTE_DB, uid, REMOTE_PASSWORD,
                            'sale.order.line', 'create',
                            [line_data]
                        )
                order.message_post(body=f"✏️ Remote order updated (ID: {remote_order_id})")

            else:
                _logger.info("🆕 Creating new remote order: %s", order.name)
                order_lines_data = []
                for line in order.order_line:
                    if line.product_id:
                        order_lines_data.append((0, 0, {
                            'product_id': line.product_id.id,
                            'product_uom_qty': line.product_uom_qty,
                            'price_unit': line.price_unit,
                        }))
                values['order_line'] = order_lines_data
                _logger.debug("📝 New order values with lines: %s", values)

                remote_id = remote_models.execute_kw(
                    REMOTE_DB, uid, REMOTE_PASSWORD,
                    'sale.order', 'create',
                    [values]
                )
                _logger.info("✅ Created remote order with ID: %s", remote_id)
                order.message_post(body=f"✅ Remote order created (ID: {remote_id})")

    @api.model
    def create(self, vals):
        _logger.info("📥 Creating local order with vals: %s", vals)
        order = super().create(vals)
        try:
            order._sync_to_remote()
        except Exception as e:
            _logger.exception("❌ Remote sync failed on create")
            order.message_post(body=f"❌ Remote sync failed: {str(e)}")
        return order

    def write(self, vals):
        _logger.info("✏️ Writing changes to order(s) %s with vals: %s", self.ids, vals)
        res = super().write(vals)
        try:
            self._sync_to_remote()
        except Exception as e:
            _logger.exception("❌ Remote sync failed on write")
            self.message_post(body=f"❌ Remote sync failed: {str(e)}")
        return res
