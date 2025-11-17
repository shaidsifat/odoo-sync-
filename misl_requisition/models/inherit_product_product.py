from odoo import models, fields, api
from odoo.exceptions import UserError

class InheritProduct(models.Model):
    _inherit = 'product.product'

    total_received_qty = fields.Float(
        string="Total Received Qty",
        compute="_compute_total_received_qty",
        store=False  # Not stored in the database, calculated on the fly
    )

    def _compute_total_received_qty(self):
            for product in self:
                stock_moves = self.env['stock.move'].search([
                    ('product_id', '=', product.id),
                    ('state', '=', 'done'),
                    ('picking_type_id.code', '=', 'incoming')
                ])
                product.total_received_qty = sum(stock_moves.mapped('quantity_done'))





