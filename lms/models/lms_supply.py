from odoo import api, fields, models


class LmsSupplyMove(models.Model):
    _name = 'lms.supply.move'
    _description = 'Supply Stock Movement'
    _order = 'date desc, id desc'

    date = fields.Date(default=fields.Date.context_today, required=True)
    product_id = fields.Many2one('product.product', 'Supply', required=True,
                                 domain=[('lms_type', '=', 'supply')])
    uom_id = fields.Many2one(related='product_id.uom_id')
    move_type = fields.Selection([
        ('in', 'Purchase / Receive'),
        ('out', 'Consumption'),
        ('adjust', 'Inventory Adjustment'),
    ], default='out', required=True)
    qty = fields.Float('Quantity', required=True, help='For adjustments use a negative quantity to decrease stock.')
    signed_qty = fields.Float(compute='_compute_signed', store=True)
    unit_cost = fields.Monetary('Unit Cost', compute='_compute_unit_cost', store=True, readonly=False)
    total_cost = fields.Monetary('Total Cost', compute='_compute_signed', store=True)
    currency_id = fields.Many2one('res.currency', default=lambda self: self.env.company.currency_id)
    state = fields.Selection([('draft', 'Draft'), ('done', 'Done')], default='done', required=True)
    machine_id = fields.Many2one('lms.machine', 'Machine')
    user_id = fields.Many2one('res.users', 'By', default=lambda self: self.env.user)
    note = fields.Char()

    @api.depends('product_id')
    def _compute_unit_cost(self):
        for move in self:
            move.unit_cost = move.product_id.standard_price

    @api.depends('qty', 'move_type', 'unit_cost')
    def _compute_signed(self):
        for move in self:
            move.signed_qty = -abs(move.qty) if move.move_type == 'out' else (
                abs(move.qty) if move.move_type == 'in' else move.qty)
            move.total_cost = abs(move.signed_qty) * move.unit_cost
