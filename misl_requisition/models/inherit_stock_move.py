from odoo import models, fields, api
from odoo.exceptions import ValidationError

class StockMove(models.Model):
    _inherit = 'stock.move'

    requisition_line_id = fields.Many2one('requisition.product.service', string='Requisition Line No')
    internal_move_total = fields.Float(string='Total Value',)




    # @api.constrains('quantity_done')
    # def _check_quantity_done(self):
    #     for record in self:
    #         if record.requisition_line_id and record.quantity_done > record.requisition_line_id.product_qty:
    #             raise ValidationError(
    #                 f"Done Quantity ({record.quantity_done}) cannot exceed the Requisition Quantity "
    #                 f"({record.requisition_line_id.product_qty}) for Requisition Line {record.requisition_line_id.name}."
    #             )
