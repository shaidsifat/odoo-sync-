from odoo import models, fields, api , _
from odoo.exceptions import ValidationError
from odoo.exceptions import UserError
from odoo.exceptions import ValidationError
from odoo.tools.float_utils import float_compare

class InheritPurchaseOrder(models.Model):
    _order = 'id desc'
    _inherit = 'purchase.order'

    custom_requisition_id = fields.Many2one('requisition.master', string="Requisition Reference", ondelete='restrict')
    operating_unit_id = fields.Many2one('operating.unit', string="Operating Unit")
    master_requisition_id = fields.Many2one('requisition.master', string='Master Requisition', related='custom_requisition_id.master_requisition', store=True, ondelete='restrict')
    money_requisition_id = fields.Many2one('requisition.master', string='Money Requisition', domain=[('requisition_type', '=', 'money')], ondelete='restrict')
    is_po_agreement_id = fields.Boolean(compute='compute_po_agreement_id',store=True)
    is_custom_requisition_id = fields.Boolean(compute='compute_is_custom_requisition_id',store=True,default=False)
    # date_planned = fields.Datetime(
    #     string='Delivery Date', index=True, copy=False,  default=fields.Datetime.now, readonly=False,
    #     help="Delivery date promised by vendor. This date is used to determine expected arrival of products.")

    @api.onchange('order_line', 'master_requisition_id')
    def _check_po_qty_does_not_exceed_master_requisition(self):
        """If a Master Requisition is set, PO qty per product must not exceed the
        requested qty in that Master Requisition.
        """
        for po in self:
            if po.master_requisition_id:
               if  po.custom_requisition_id.prod_serv_requisition_id.purchase_order_qty  >   po.custom_requisition_id.prod_serv_requisition_id.product_qty:
                   raise  ValidationError("You cannot exceed PO QTY per product requisting  qty  in this Master Requisition.")




    def action_view_picking(self):
        res = super(InheritPurchaseOrder, self).action_view_picking()

        for order in self:

            for picking in order.picking_ids:
                if picking.state not in ['done', 'cancel']:  # only update if not completed/cancelled
                    picking.scheduled_date = fields.Datetime.now()

        return res

    def _prepare_picking(self):
        if not self.group_id:
            self.group_id = self.group_id.create({
                'name': self.name,
                'partner_id': self.partner_id.id
            })
        if not self.partner_id.property_stock_supplier.id:
            raise UserError(_("You must set a Vendor Location for this partner %s", self.partner_id.name))
        return {
            'picking_type_id': self.picking_type_id.id,
            'partner_id': self.partner_id.id,
            'user_id': False,
            'date': self.date_order,
            'origin': self.name,
            'location_dest_id': self._get_destination_location(),
            'dest_operating_unit_id': self.operating_unit_id.id,
            'location_id': self.partner_id.property_stock_supplier.id,
            'company_id': self.company_id.id,
            'scheduled_date': fields.Datetime.now()
        }




    @api.depends('custom_requisition_id')
    def compute_is_custom_requisition_id(self):
        for rec in self:
            if rec.custom_requisition_id:
                rec.is_custom_requisition_id = True



    @api.depends('requisition_id')
    def compute_po_agreement_id(self):
        for rec in self:
            if rec.requisition_id:
                 rec.is_po_agreement_id = True


    @api.onchange('custom_requisition_id')
    def onchange_custom_requisition_id(self):
        for rec in self:
            if not rec.requisition_id and rec.custom_requisition_id:
                rec.date_order = fields.Datetime.now()
                line_dict_list = []
                for line in rec.custom_requisition_id.prod_serv_requisition_id:
                    line_vals = {
                        'product_id': line.product_id.id,
                        'product_qty': line.product_qty,
                        'product_uom': line.product_uom_id.id,
                        'name': line.product_id.display_name,
                        'date_planned': fields.Datetime.now(),
                        'custom_requisition_line_id': line.id
                    }
                    line_dict_list.append(line_vals)

                rec.order_line = [(6, 0, [])]

                rec.order_line = [(0, 0, dict_item) for dict_item in line_dict_list]
                rec.picking_type_id = rec.custom_requisition_id.requester_operating_unit.warehouse_id.in_type_id.id
                rec.operating_unit_id = rec.custom_requisition_id.requester_operating_unit.id

    @api.onchange('requisition_id')
    def _onchange_requisition_id(self):
        super(InheritPurchaseOrder, self)._onchange_requisition_id()
        if self.requisition_id:
            self.custom_requisition_id = self.requisition_id.custom_requisition_id
            self.operating_unit_id = self.requisition_id.custom_requisition_id.requester_operating_unit.id

    @api.onchange('operating_unit_id')
    def _onchange_operating_unit_id(self):
        if self.operating_unit_id:
            return {
                'domain': {
                    'project_receiver_name': [('operating_unit_id', '=', self.operating_unit_id.id)]
                }
            }
        else:
            return {
                'domain': {
                    'project_receiver_name': []
                }
            }

    @api.onchange('project_receiver_name')
    def _onchange_project_receiver_name(self):
        if self.project_receiver_name:
            self.project_receiver_contact = self.project_receiver_name.work_phone  # Assuming 'work_phone' is the contact field in hr.employee
        else:
            self.project_receiver_contact = ''


class InheritPurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    custom_requisition_line_id = fields.Many2one('requisition.product.service', string='Requisition Line ID')

    @api.constrains('product_qty', 'custom_requisition_line_id', 'state')
    def _check_order_line(self):
        for record in self:
            if len(record.custom_requisition_line_id) > 0:
                previous_qty = self.env['purchase.order.line'].search(
                    [('custom_requisition_line_id', '=', record.custom_requisition_line_id.id),
                     ('order_id.state', 'in', ('done', 'purchase')), ('id', '!=', record.id)])
                qty_sum = round(sum(i.product_qty for i in previous_qty), 5) + round(record.product_qty, 5)
                if qty_sum > record.custom_requisition_line_id.product_qty:

                    if record.product_id.product_type == 'service' or record.display_type == 'line_section' or record.display_type == 'line_note':
                        print("----add product----------.")
                    if sum(record.custom_requisition_line_id.mapped('product_qty')) == qty_sum:
                        print("----add product-------")
                    if self.custom_requisition_line_id:
                       list =[]
                       for rec in self.custom_requisition_line_id:
                          if  rec.product_id == record.custom_requisition_line_id.product_id:
                               list.append(rec.product_qty)
                       if sum(list) ==  qty_sum:
                           print("---add product ----")
                    else:
                        raise ValidationError(
                            f"The product quantity for '{record.name}' is exceeding from the purchase requisition.")
            elif record.product_id.product_type == 'service' or record.display_type == 'line_section' or record.display_type == 'line_note':
                print("----added product-----.")

            else:
                if record.order_id.custom_requisition_id:
                    if not record.product_id in record.order_id.custom_requisition_id.prod_serv_requisition_id.mapped('product_id'):
                        raise ValidationError(
                            f"'{record.name}' is not found in  the purchase requisition.")

