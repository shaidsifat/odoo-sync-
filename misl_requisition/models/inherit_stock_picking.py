from odoo import models, fields, api
from odoo.exceptions import UserError,ValidationError

class StockPicking(models.Model):
    _inherit = 'stock.picking'

    custom_requisition_id = fields.Many2one('requisition.master', 'Requisition', copy=False, ondelete='restrict')
    is_internal = fields.Boolean(default=False)
    requisition_type = fields.Selection(
        related='custom_requisition_id.requisition_type',
        string="Requisition Type",
        store=True
    )
    challan_ref = fields.Char("Challan Ref")
    delivery_vechicle = fields.Char("Delivery Vehicle")
    driver_name = fields.Char("Driver Name")
    phone = fields.Char("Phone Number")
    creator_id = fields.Many2one('res.users', string='Created By', readonly=True, default=lambda self: self.env.user)
    create_time = fields.Datetime(
        string='Created Time',
        readonly=True,
        default=fields.Datetime.now
    )
    confirmed_by_id = fields.Many2one('res.users', string='Confirmed By', readonly=True)
    confirmed_time = fields.Datetime(
        string='Confirmed Time',
        readonly=True
    )
    approved_by_id = fields.Many2one('res.users', string='Passed By', readonly=True, compute='_compute_approved_by_id',store=True)
    approved_time = fields.Datetime(
        string='Approved Time',
        readonly=True
    )
    received_by_id = fields.Many2one('res.users', string='Received By', readonly=True)
    received_time = fields.Datetime(
        string='Received Time',
        readonly=True
    )
    approval_history_ids = fields.One2many('approval.history', 'requisition_id', string='Approval History',
                                            readonly=True)

    scheduled_date = fields.Datetime(
        string='Scheduled Date',
        default=lambda self: fields.Datetime.now()
    )
    picking_type_name = fields.Char(
        related='picking_type_id.name',
        store=True
    )

    # @api.constrains('move_line_ids_without_package')
    # def _validate_done_quantity_on_save(self):
    #     for record in self:
    #         for move_line in record.move_line_ids_without_package:
    #             requisition_line = move_line.move_id.requisition_line_id  # Ensure this relation exists
    #             if requisition_line and move_line.qty_done > requisition_line.product_qty:
    #                 raise ValidationError(
    #                     f"Done Quantity ({move_line.qty_done:.5f}) cannot exceed the Requisition Quantity "
    #                     f"({requisition_line.product_qty:.5f}) for product {move_line.product_id.display_name}."
    #                 )

    def _create_approval_history(self, action_type, from_stage, to_stage):
        for record in self:
            # Ensure a user is present (e.g., the user performing the action)
            user = self.env.user
            self.env['approval_history_ids'].create({
                'date': fields.Datetime.now(),
                'from_stage':  False,
                'to_stage':  False,
                'user_id': user.id,
                'action_type': action_type,
                'requisition_id': record.custom_requisition_id.id if record.custom_requisition_id else False,
            })

    # @api.onchange('location_dest_id')
    # def onchange_dest_operating_unit_id(self):
    #     for rec in self:
    #         requisition = rec.custom_requisition_id
    #         rec.dest_operating_unit_id = requisition.requester_operating_unit.id

    # @api.onchange('location_dest_id')
    # def onchange_dest_operating_unit_id(self):
    #     for rec in self:
    #         if rec.custom_requisition_id:  # Ensure requisition exists
    #             rec.dest_operating_unit_id = rec.custom_requisition_id.requester_operating_unit.id
    #         else:
    #             rec.dest_operating_unit_id = False  # Reset if no requisition

    # @api.model
    # def create(self, vals):
    #     if vals.get('custom_requisition_id'):
    #         requisition = self.env['requisition.master'].browse(vals['custom_requisition_id'])
    #         vals['dest_operating_unit_id'] = requisition.requester_operating_unit.id
    #
    #     return super(StockPicking, self).create(vals)

    @api.model
    def create(self, vals):
        res = super(StockPicking, self).create(vals)
        if vals.get('custom_requisition_id'):
            requisition = self.env['requisition.master'].browse(vals['custom_requisition_id'])
            res['dest_operating_unit_id'] = requisition.requester_operating_unit.id
            res['scheduled_date'] = fields.Datetime.now()
        return res

    # noinspection PyUnresolvedReferences
    @api.onchange('custom_requisition_id')
    def onchange_requisition_id(self):
        for rec in self:
            rec.scheduled_date = fields.Datetime.now()
            if rec.custom_requisition_id:
                requisition = rec.custom_requisition_id
                rec.picking_type_id = requisition.requester_operating_unit.warehouse_id.int_type_id.id
                rec.origin = requisition.name
                rec.is_internal = True if requisition.requisition_type == 'inventory' else False
                rec.location_dest_id = requisition.requester_operating_unit.warehouse_id.int_type_id.default_location_dest_id.id
                rec.dest_operating_unit_id = requisition.requester_operating_unit.id
                rec.scheduled_date = fields.Datetime.now()
                stock_moves = []
                for prod_line in requisition.prod_serv_requisition_id:
                    line_vals = {
                        'product_id': prod_line.product_id.id,
                        'product_uom_qty': prod_line.product_qty - prod_line.received_qty,
                        'product_uom': prod_line.product_uom_id.id,
                        'date': requisition.date_required,
                        'name': prod_line.product_id.name,
                        'company_id': requisition.company_id,
                        'location_id': requisition.requester_operating_unit.warehouse_id.int_type_id.default_location_src_id.id,
                        'location_dest_id': requisition.requester_operating_unit.warehouse_id.int_type_id.default_location_dest_id.id,
                        'requisition_line_id': prod_line.id
                    }
                    stock_moves.append(line_vals)

                rec.move_ids_without_package = [(6, 0, [])]
                rec.move_ids_without_package = [(0, 0, dict_item) for dict_item in stock_moves]

            else:
                rec.custom_requisition_id = False
                rec.move_ids_without_package = [(6, 0, [])]
                rec.picking_type_id = False
                rec.origin = None
                rec.location_dest_id = False
                rec.scheduled_date = fields.Datetime.now()
                rec.location_id = False

    def action_confirm(self):
        # Call the original confirm method
        res = super(StockPicking, self).action_confirm()
        for rec in self:
            requisition = rec.custom_requisition_id
            rec.dest_operating_unit_id = requisition.requester_operating_unit.id
        # Set confirmed_by_id
        # self.confirmed_by_id = self.env.user
        return res

    # def button_approve_source_destination(self):
    #     # Custom method for source-destination approval
    #     if not self.confirmed_by_id:
    #         # raise UserError('The transfer must be confirmed before approval.')
    #         pass
    #     self.approved_by_id = self.env.user

    def button_validate(self):
        # Custom method for receiving the transfer
        # if not self.approved_by_id:
            # raise UserError('The transfer must be approved before receiving.')
            # pass
        res = super(StockPicking, self).button_validate()
        self.received_by_id = self.env.user
        self.received_time = fields.Datetime.now()
        for rec in self:
            for line in rec.move_ids_without_package:
                if line.picking_id.picking_type_id.code == 'internal':
                    line.internal_move_total = line.product_id.standard_price * line.quantity_done
        # p = self._create_approval_history('approval','confirmed_by','approval')
        return res



    @api.depends('custom_requisition_id.approval_history_ids')
    def _compute_approved_by_id(self):
        for record in self:
            if record.custom_requisition_id and record.custom_requisition_id.approval_history_ids:
                # Assuming the last approval in the history should be used
                record.approved_by_id = record.custom_requisition_id.approval_history_ids[-1].user_id
                record.approved_time = fields.Datetime.now()
            else:
                record.approved_by_id = False
