from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
import datetime
import pdb


class ProductServiceRequisition(models.Model):
    """
    This model is responsible for product and service requisition related data and workflows.

    """
    _name = 'requisition.product.service'
    _order = 'id'
    _description = 'This model is used for product and service requisition management.'

    def _default_employee(self):
        return self.env['hr.employee'].search([('user_id', '=', self.env.user.id)], limit=1)

        # requisition_line_ids = fields.One2many('requisition.line','prod_serv_requisition_id', string='Requisition Line')

    requisition_id = fields.Many2one('requisition.master', ondelete='cascade', )
    requisition_reference = fields.Char(related="requisition_id.name")
    requester_operating_unit = fields.Many2one('operating.unit', related="requisition_id.requester_operating_unit",
                                               string='Requesting Operating Unit')

    employee_id = fields.Many2one('hr.employee', 'Requisitioner', related='requisition_id.employee_id')
    company_id = fields.Many2one('res.company', 'Company', default=lambda self: self.env.company, index=True,
                                 readonly=True)
    requisition_type = fields.Selection(related='requisition_id.requisition_type', string='Requisition Type')

    item_type = fields.Selection(related='requisition_id.item_type', string='Item Type')

    product_id = fields.Many2one('product.product', 'Item', required=True)
    default_code = fields.Char(related='product_id.default_code', string="Internal Reference")
    description = fields.Many2many(related='product_id.product_template_variant_value_ids', string="Description")
    product_qty = fields.Float('Requesting Quantity', digits='Product Unit of Measure', default=1, required=True)
    budget_qty = fields.Float('Budget Quantity', digits='Product Unit of Measure')
    periodic_budget_qty = fields.Float('Periodic Budget Quantity', digits='Product Unit of Measure')
    rem_budget_qty = fields.Float('Remaining Budget Quantity', digits='Product Unit of Measure',
                                  compute='compute_rem_budget_qty', store=True)
    remaining_qty = fields.Float('Remaining Quantity', digits='Product Unit of Measure',
                                 compute='_compute_remaining_qty', store=True)
    received_qty = fields.Float('Received Qty', digits='Product Unit of Measure',
                                compute='_compute_qty_delivered', store=True, recursive=True)
    consumed_qty = fields.Float(string="Consumed Qty", compute="_compute_consumed_qty")
    purchase_order_qty = fields.Float(string='Purchase Order Quantity', compute='_check_purchase_order_qty', domain= [('requisition_type', '=', 'master')],
                                      default=0.0)  # Field to store purchase order quantity
    budget_received_qty = fields.Float('Budget Received Qty')
    product_uom_id = fields.Many2one('uom.uom', string='UoM', required=True)
    delivery_date = fields.Date(string='Receiving Date')
    reason = fields.Char(string="Reason")
    purchase_line_ids = fields.One2many('purchase.order.line', 'custom_requisition_line_id', string='Purchase lines')
    move_ids = fields.One2many('stock.move', 'requisition_line_id', string='Stock Moves')
    master_requisition_operating_unit_id = fields.Many2one('operating.unit', related='requisition_id.requester_operating_unit', string='Master Requisition Operating Unit')
    master_requisition_line_id = fields.Many2one('requisition.product.service', string='Master Requisition Line Id',
                                                 domain="[('product_id', '=', product_id), ('requisition_type', '=', 'use'), ('requisition_id.state', 'in', ('approved', 'closed')), ('qty_in_hand', '>', 0), ('requisition_id.requester_operating_unit', '=', master_requisition_operating_unit_id)]")
    requisition_line_ids = fields.One2many('requisition.product.service', 'master_requisition_line_id',
                                           string='Requisition Line Ids',
                                           help='Requisition Line Ids that belongs to a master requisition line id')
    budget_requisition_line_id = fields.Many2one('requisition.product.service', string='Budget Requisition Line Id')
    budget_requisition_line_ids = fields.One2many('requisition.product.service', 'budget_requisition_line_id',
                                                  string='Budget Requisition Line Ids')
    qty_in_hand = fields.Float(string='Quantity In Hand', digits='Product Unit of Measure')
    brand_id = fields.Many2one('product.brand', string='Brand')
    purpose = fields.Char('Purpose')
    # product_domain_ids = fields.Binary(string='Product Domain Ids', compute='compute_product_domain_ids')
    money_requisition_line_ids = fields.One2many('requisition.money', 'master_requisition_product_line_id',
                                                 string='Money Requisition Lines')
    on_hand_qty = fields.Float(string='On Hand Quantity (Project)', digits='Product Unit of Measure', compute="_get_project_on_hand_qty")
    overall_received_qty = fields.Float(string='Overall Received Quantity (Project)', digits='Product Unit of Measure', compute="_get_overall_received_qty")

    @api.depends('received_qty')
    def _compute_consumed_qty(self):
        for rec in self:
            rec.consumed_qty = rec.received_qty

    @api.depends('requisition_id.requester_operating_unit')
    def _get_overall_received_qty(self):
        for rec in self:
            # received_qty = sum(self.env['stock.move.line'].search([('product_id', '=', rec.product_id.id),  ('state', '=', 'done'),('location_dest_id','=',rec.requisition_id.requester_operating_unit.warehouse_id.id)]).mapped('qty_done'))
            received_qty = sum(
                self.env['stock.move.line'].search([
                    ('product_id', '=', rec.product_id.id),
                    ('state', '=', 'done'),
                    ('location_dest_id', '=', rec.requisition_id.requester_operating_unit.warehouse_id.lot_stock_id.id)
                ]).mapped('qty_done')
            )
            rec.overall_received_qty = received_qty

    @api.depends('requisition_id.requester_operating_unit')
    def _get_project_on_hand_qty(self):
        for rec in self:
            available_qty = self.env['stock.quant'].search([('product_id', '=', rec.product_id.id),
                                                            ('location_id', '=', rec.requisition_id.requester_operating_unit.warehouse_id.lot_stock_id.id)]).quantity
            rec.on_hand_qty = available_qty

    # @api.depends("master_requisition_line_id","product_qty",'purchase_line_ids')
    # def _check_purchase_order_qty(self):
    #     for line in self:
    #
    #                     qty = line.product_qty
    #                     line.purchase_order_qty = qty if qty else 0.00

    @api.depends("master_requisition_line_id", "purchase_line_ids")
    def _check_purchase_order_qty(self):
        for line in self:
            # Initialize the purchase order quantity to zero
            total_qty = 0.0

            # Iterate over related purchase lines and sum their quantities
            for purchase_line in line.purchase_line_ids:
                if purchase_line.order_id.state != 'cancel':
                    total_qty += purchase_line.product_qty  # Summing up the product quantities from the related purchase line IDs

            # Set the total quantity as the purchase order quantity
            line.purchase_order_qty = total_qty


    @api.constrains("master_requisition_line_id", "product_qty")
    def _check_product_line(self):
        for line in self:
            if line.requisition_type in ('inventory', 'purchase') and line.master_requisition_line_id:
                actual_remaining = line.master_requisition_line_id.product_qty - sum(line.master_requisition_line_id.requisition_line_ids.filtered(lambda l: l.requisition_id.state != 'cancel' and l.requisition_type in ('purchase', 'inventory') and l.id != line.id).mapped('product_qty'))
                if round(line.product_qty, 5) > round(actual_remaining, 5):
                    raise ValidationError(
                        _(
                            "The whole quantity of requisition line can't be greater than the remaining quantity of the master requisition line."
                        )
                    )

    # @api.depends('item_type')
    # def compute_product_domain_ids(self):
    #     for rec in self:
    #         if rec.requisition_id.item_type == "service":
    #             domain = [
    #                 ('detailed_type', '=', 'service'),
    #             ]
    #         elif rec.requisition_id.item_type == "product":
    #             domain = [
    #                 ('detailed_type', 'in', ['consu', 'product']),
    #             ]
    #         else:
    #             domain = []
    #
    #         rec.product_domain_ids = self.env['product.product'].search(domain).ids

    @api.onchange('product_id')
    def onchange_product_id(self):
        for rec in self:
            rec.product_uom_id = rec.product_id.uom_id.id if rec.product_id else False
            if rec.product_id.brand_id:
                rec.brand_id = rec.product_id.brand_id.id
            elif rec.product_id.product_tmpl_id:
                rec.brand_id = rec.product_id.product_tmpl_id.brand_id.id
            else:
                rec.brand_id = False

    @api.onchange('product_id')
    def onchange_product(self):
        for rec in self:
            rec.master_requisition_line_id = False

    # def action_open_quants(self):
    #     return self.product_id.action_open_quants()

    @api.depends('move_ids.state', 'move_ids.scrapped', 'move_ids.product_uom_qty', 'move_ids.product_uom',
                 'purchase_line_ids.qty_received', 'requisition_line_ids.received_qty',
                 'budget_requisition_line_ids.received_qty')
    def _compute_qty_delivered(self):
        print('Calculating Received Qty')
        for line in self:
            # TODO: maybe one day, this should be done in SQL for performance sake
            if line.requisition_type == 'budget':
                line.received_qty = sum(l.received_qty for l in line.budget_requisition_line_ids)
            elif line.requisition_type == 'use':
                line.received_qty = sum(l.received_qty for l in line.requisition_line_ids)
            elif line.requisition_type == 'inventory':
                qty = 0.0
                outgoing_moves, incoming_moves = line._get_outgoing_incoming_moves()
                for move in outgoing_moves:
                    if move.state != 'done':
                        continue
                    qty -= move.product_uom._compute_quantity(move.product_uom_qty, line.product_uom_id,
                                                              rounding_method='HALF-UP')
                for move in incoming_moves:
                    if move.state != 'done':
                        continue
                    qty += move.product_uom._compute_quantity(move.product_uom_qty, line.product_uom_id,
                                                              rounding_method='HALF-UP')
                line.received_qty = qty
            elif line.requisition_type == 'purchase':
                line.received_qty = sum(purchase_line.qty_received for purchase_line in line.purchase_line_ids)
            else:
                line.received_qty = 0.0

    def action_open_quants(self):
        self.ensure_one()
        action = self.product_id.action_open_quants()
        action['name'] = _('Available Quantity')
        action['context'].update({'create': False, 'edit': False})
        return action

    @api.depends('product_qty', 'received_qty')
    def _compute_remaining_qty(self):
        for rec in self:
            rec.remaining_qty = rec.product_qty - rec.received_qty

    def _get_outgoing_incoming_moves(self):
        outgoing_moves = self.env['stock.move']
        incoming_moves = self.env['stock.move']

        moves = self.move_ids.filtered(
            lambda r: r.state != 'cancel' and not r.scrapped and self.product_id == r.product_id)

        for move in moves:
            if move.location_dest_id.warehouse_id.id == self.requisition_id.requester_operating_unit.warehouse_id.id:
                incoming_moves |= move
            elif move.location_id.warehouse_id.id == self.requisition_id.requester_operating_unit.warehouse_id.id:
                outgoing_moves |= move

        return outgoing_moves, incoming_moves

    @api.model
    def create(self, vals):
        create_note = ''
        if vals.get('product_id'):
            product_name = self.env['product.product'].browse(vals['product_id']).name
            create_note = u'\u2022' + " Product Added. Name: {}, Requesting Qty: {} ".format(product_name,
                                                                                             str(vals.get('product_qty',
                                                                                                          0)))
        result = super(ProductServiceRequisition, self).create(vals)
        if len(create_note) > 0 and result.requisition_id:
            result.requisition_id.message_post(body=create_note)

        return result

    def write(self, vals):
        tracking_notes = []
        if vals.get('product_qty'):
            qty_notes = "\t\t" + u'\u2022' + " Requested Quantity Updated for Product {}".format(
                self.product_id.display_name) + "\n" + str(self.product_qty) + u'\u2192' + str(vals['product_qty'])
            tracking_notes += [qty_notes]
        if vals.get('product_id'):
            product_change_notes = "\t\t" + u'\u2022' + " Product Changed" + "\n" + str(
                self.product_id.name) + u'\u2192' + self.env['product.product'].browse(vals['product_id']).name
            tracking_notes += [product_change_notes]

        result = super(ProductServiceRequisition, self).write(vals)
        for note in tracking_notes:
            self.requisition_id.message_post(body=note)

        return result

    # def unlink(self):
    #     for rec in self:
    #         delete_note = u'\u2022' + "Product Deleted. Name: {}, Requesting Qty: {} ".format(rec.product_id.name, str(rec.product_qty))
    #         rec.requisition_id.message_post(body=delete_note)
    #     return super(ProductServiceRequisition, self).unlink()
    def unlink(self):
        for rec in self:
            if rec.requisition_id.state == 'approved':
                if not self.env.user.has_group('misl_requisition.misl_requisition_admin'):
                    raise ValidationError(_("You don't have access to delete the line in approved stage"))

                if rec.requisition_id.requisition_type == 'purchase' and len(rec.purchase_line_ids) > 0:
                    po_name_string = ','.join([po for po in rec.purchase_line_ids.order_id.mapped('name')])
                    raise ValidationError(
                        "The deleted item {} is used in Purchase Orders({}).Delete this item from the mentioned purchase orders first".format(
                            rec.product_id.name, po_name_string))

                if rec.requisition_id.requisition_type == 'inventory' and len(rec.move_ids) > 0:
                   to_name_string = ','.join([to for to in rec.move_ids.picking_id.mapped('name')])
                   raise ValidationError(
                        "The deleted item {} is used in Transfer Orders({}).Delete this item from the mentioned Transfer first".format(
                            rec.product_id.name, to_name_string))

                if rec.requisition_id.requisition_type == 'use':
                    if len(rec.requisition_line_ids) > 0:
                        req_name_string = ','.join([req for req in rec.requisition_line_ids.requisition_id.mapped('name')])
                        raise ValidationError(
                            "The deleted item {} is used in Other Purchase/Inventory Requisitions({}).Delete this item from the mentioned Requisition first".format(
                                rec.product_id.name, req_name_string))
                    if len(rec.money_requisition_line_ids) > 0:
                        req_name_string = ','.join(
                            [po for po in rec.money_requisition_line_ids.requisition_id.mapped('name')])
                        raise ValidationError(
                            "The deleted item {} is used in Other Money Requisitions({}).Delete this item from the mentioned Requisition first".format(
                                rec.product_id.name, req_name_string))

            delete_note = u'\u2022' + "Product Deleted. Name: {}, Requesting Qty: {} ".format(rec.product_id.name, str(rec.product_qty))
            rec.requisition_id.message_post(body=delete_note)


        return super(ProductServiceRequisition, self).unlink()

    @api.depends('received_qty', 'budget_qty')
    def compute_rem_budget_qty(self):
        for rec in self:
            if rec.requisition_type == 'budget':
                rec.rem_budget_qty = rec.budget_qty - sum(mr.received_qty for mr in rec.budget_requisition_line_ids)
            elif rec.requisition_type == 'use':
                rec.rem_budget_qty = rec.budget_requisition_line_id.rem_budget_qty \
                    if rec.budget_requisition_line_id else 0
            else:
                if rec.master_requisition_line_id:
                    rec.rem_budget_qty = rec.master_requisition_line_id.budget_requisition_line_id.rem_budget_qty \
                        if rec.master_requisition_line_id.budget_requisition_line_id else 0
                else:
                    rec.rem_budget_qty = 0


class ManpowerRequisition(models.Model):
    """
    This model is responsible for manpower requisition related data and workflows.

    """
    _name = 'requisition.manpower'
    _order = 'id'
    _description = 'manpower requisition'

    def _default_employee(self):
        return self.env['hr.employee'].search([('user_id', '=', self.env.user.id)], limit=1)

    requisition_line_ids = fields.One2many('requisition.line', 'manpower_requisition_id', string='Requisition Line')
    requisition_id = fields.Many2one('requisition.master', ondelete='cascade')
    requisition_reference = fields.Char(related="requisition_id.name")
    requester_operating_unit = fields.Many2one('operating.unit', related="requisition_id.requester_operating_unit",
                                               string='Requester Operating Unit')

    employee_id = fields.Many2one('hr.employee', 'Requisitioner', default=lambda self: self._default_employee(),
                                  required=True)
    company_id = fields.Many2one('res.company', 'Company', default=lambda self: self.env.company, index=True,
                                 readonly=True)
    requisition_type = fields.Selection(related='requisition_id.requisition_type', string='Requisition Type')

    item_type = fields.Selection([
        ('product', 'Product/Goods'),
        ('service', 'Service'),
        ('manpower', 'Manpower'),
        ('money', 'Money'),
    ], related='requisition_id.item_type', string='Item Type')

    job_id = fields.Many2one("hr.job", required=True)
    no_of_employees = fields.Integer("No of Employees", required=True)
    deadline = fields.Date(string='Deadline', required=True)
    reason = fields.Char(string="Reason")

    hours = fields.Float(string='Man Hours')
    purpose = fields.Char('Purpose')
    available_employee_lpc = fields.Integer(compute='_compute_available_employee_lpc',
                                            string='No. of Available Employees')

    @api.depends('job_id')
    def _compute_available_employee_lpc(self):
        for rec in self:
            rec.available_employee_lpc = len(self.env['hr.employee'].sudo().search([('job_id', '=', rec.job_id.id),
                                                                                    ('operating_unit_id.type', '=',
                                                                                     'lpc')]))

    def action_open_lpc_employee(self):
        action = {
            'name': _('Available Employees'),
            'view_mode': 'tree,form',
            'res_model': 'hr.employee',
            'type': 'ir.actions.act_window',
            'context': {'create': False, 'edit': False, 'search_default_lpc': 1},
            'domain': [('job_id', '=', self.job_id.id)],
        }

        return action


class MoneyRequisition(models.Model):
    """
    This model is responsible for money requisition related data and workflows.

    """
    _name = 'requisition.money'
    _order = 'id'
    _description = 'This model is used for money requisition management.'

    def _default_employee(self):
        return self.env['hr.employee'].search([('user_id', '=', self.env.user.id)], limit=1)

    requisition_line_ids = fields.One2many('requisition.line', 'money_requisition_id', string='Requisition Line')
    requester_operating_unit = fields.Many2one('operating.unit', related="requisition_id.requester_operating_unit",
                                               string='Requester Operating Unit')
    requisition_id = fields.Many2one('requisition.master', ondelete='cascade')
    requisition_reference = fields.Char(related="requisition_id.name")
    expense_config_id = fields.Many2one('expense.config', string="Expense", required=True)
    product_id = fields.Many2one('product.product', string='Product')
    product_qty = fields.Float('Product Qty')
    product_uom = fields.Many2one('uom.uom', string='UOM')
    expense_type = fields.Selection(related='expense_config_id.expense_type', store=True)

    employee_id = fields.Many2one('hr.employee', 'Requisitioner', default=lambda self: self._default_employee(),
                                  required=True)
    company_id = fields.Many2one('res.company', 'Company', default=lambda self: self.env.company, index=True,
                                 readonly=True)
    requisition_type = fields.Selection(related='requisition_id.requisition_type', string='Requisition Type')

    item_type = fields.Selection([
        ('product', 'Product/Goods'),
        ('service', 'Service'),
        ('manpower', 'Manpower'),
        ('money', 'Money'),
    ], related='requisition_id.item_type', string='Item Type')

    amount = fields.Float(string='Amount', required=True, digits=(16, 5))
    approved_amount = fields.Float(string='Approved Amount')
    line_state = fields.Selection([
        ('approved', 'Approved'),
        ('refused', 'Refused'),
    ], string='State', readonly=1)
    # expense_type = fields.Char(string='Expense Sector', required=True)
    reason = fields.Char(string="Reason")
    purpose = fields.Char('Purpose', required=True)
    master_requisition_line_id = fields.Many2one('requisition.money', 'Master Requisition Line') # master requisition line ID that is money type
    master_requisition_product_line_id = fields.Many2one('requisition.product.service',
                                                         string='Product Master Requisition Line') # master requisition line ID that is Product type
    master_requisition_line_ids = fields.One2many('requisition.money', 'master_requisition_line_id', string='Lines')
    received_money = fields.Float(string='Received Money', compute='_compute_received_money', store=True)
    remaining_amount = fields.Float(string='Remaining Amount', compute='_compute_remaining_amount', store=True)

    @api.depends('master_requisition_line_ids.amount', 'item_type', 'requisition_type',
                 'master_requisition_line_ids.line_state')
    def _compute_received_money(self):
        for rec in self:
            if rec.item_type == 'money' and rec.requisition_type == 'use':
                rec.received_money = sum(
                    line.amount for line in rec.master_requisition_line_ids if line.line_state == 'approved')

            else:
                rec.received_money = 0

    @api.depends('amount', 'received_money', 'item_type', 'requisition_type')
    def _compute_remaining_amount(self):
        for rec in self:
            if rec.item_type == 'money' and rec.requisition_type == 'use':
                rec.remaining_amount = rec.amount - rec.received_money

            else:
                rec.remaining_amount = 0

    def money_approve(self):
        for rec in self:
            if rec.line_state != 'approved':
                rec.sudo().write({"line_state": "approved"})
                message = "{} approved by {}. Amount: {}".format(rec.expense_config_id.name, self.env.user.name,
                                                                 rec.amount)
                rec.requisition_id.message_post(body=message)

    def money_refuse(self):
        for rec in self:
            if rec.line_state != 'refused':
                rec.sudo().write({"line_state": "refused"})
                message = "{} refused by {}. Amount: {}".format(rec.expense_config_id.name, self.env.user.name,
                                                                rec.amount)
                rec.requisition_id.message_post(body=message)

    def write(self, vals):
        tracking_notes = []
        if vals.get('amount'):
            message = "\t\t" + u'\u2022' + " Requested Amount Updated for Expense {}".format(
                self.expense_config_id.name) + "\n" + str(self.amount) + u'\u2192' + str(vals['amount'])
            tracking_notes += [message]

        if vals.get('expense_config_id'):
            message = "\t\t" + u'\u2022' + " Expense Name Changed" + "\n" + str(
                self.expense_config_id.name) + u'\u2192' + self.env['expense.config'].browse(
                vals['expense_config_id']).name
            tracking_notes += [message]

        result = super(MoneyRequisition, self).write(vals)
        for note in tracking_notes:
            self.requisition_id.message_post(body=note)

        return result

# class RequisitionPurpose(models.Model):
#     _name = 'requisition.purpose'
#
#     name = fields.Char('Name', size=32)
