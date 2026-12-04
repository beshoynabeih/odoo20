from odoo import _, api, fields, models
from odoo.exceptions import UserError

STAGES = [
    ('receiving', 'Receiving'),
    # ('sorting', 'Sorting'),
    # ('washing', 'Washing'),
    # ('drying', 'Drying'),
    # ('ironing', 'Ironing'),
    # ('qc', 'Quality Control'),
    # ('packing', 'Packing'),
    ('ready', 'Ready for Delivery'),
    ('delivered', 'Delivered'),
]
STAGE_KEYS = [key for key, _label in STAGES]


class LmsOrder(models.Model):
    _name = 'lms.order'
    _description = 'Laundry Order'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date_received desc, id desc'

    name = fields.Char('Order No.', required=True, copy=False, readonly=True, default='New', index='trigram')
    partner_id = fields.Many2one('res.partner', 'Customer', required=True, tracking=True, index=True,
                                 domain=[('lms_customer', '=', True)])
    location_id = fields.Many2one('lms.location', 'Location / Villa', tracking=True,
                                  domain="[('partner_id', '=', partner_id)]")
    owner_id = fields.Many2one('res.partner', 'Owner', compute='_compute_from_location', store=True, readonly=False)
    department_id = fields.Many2one('lms.department', 'Department', compute='_compute_from_location',
                                    store=True, readonly=False)
    route_id = fields.Many2one('lms.route', 'Route', compute='_compute_from_location', store=True, readonly=False)
    pricelist_id = fields.Many2one('lms.pricelist', 'Price List', compute='_compute_pricelist_id',
                                   store=True, readonly=False)
    date_received = fields.Datetime('Received On', default=fields.Datetime.now, required=True, tracking=True)
    date_due = fields.Datetime('Due On')
    date_delivered = fields.Datetime('Delivered On', readonly=True, copy=False)
    stage = fields.Selection(STAGES, default='receiving', required=True, tracking=True, copy=False,
                             group_expand=True, index=True)
    state = fields.Selection([
        ('open', 'In Progress'),
        ('done', 'Delivered'),
        ('cancel', 'Cancelled'),
    ], compute='_compute_state', store=True, index=True)
    cancelled = fields.Boolean(copy=False, tracking=True)
    is_express = fields.Boolean('Express', tracking=True)
    priority = fields.Selection([('0', 'Normal'), ('1', 'Urgent')], default='0')
    bag_count = fields.Integer('Bags', default=1)
    line_ids = fields.One2many('lms.order.line', 'order_id', 'Items', copy=True)
    currency_id = fields.Many2one('res.currency', default=lambda self: self.env.company.currency_id, required=True)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company, required=True)
    amount_total = fields.Monetary('Total', compute='_compute_totals', store=True)
    qty_total = fields.Float('Pieces', compute='_compute_totals', store=True)
    qty_damaged = fields.Float('Damaged', compute='_compute_totals', store=True)
    qty_missing = fields.Float('Missing', compute='_compute_totals', store=True)
    qty_rewash = fields.Float('Rewash', compute='_compute_totals', store=True)
    qty_delivered = fields.Float('Delivered Pieces', compute='_compute_totals', store=True)
    has_issue = fields.Boolean('Has Issues', compute='_compute_totals', store=True)
    invoice_id = fields.Many2one('lms.invoice', 'Invoice', readonly=True, copy=False, tracking=True, index=True)
    invoice_state = fields.Selection([
        ('to_invoice', 'To Invoice'),
        ('invoiced', 'Invoiced'),
        ('no', 'Nothing to Invoice'),
    ], compute='_compute_invoice_state', store=True)
    received_by_id = fields.Many2one('res.users', 'Received By', default=lambda self: self.env.user)
    delivered_to = fields.Char('Delivered To', tracking=True)
    notes = fields.Text()
    color = fields.Integer()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('lms.order') or 'New'
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('stage') == 'delivered' and 'date_delivered' not in vals:
            vals['date_delivered'] = fields.Datetime.now()
        return super().write(vals)

    @api.depends('location_id', 'partner_id')
    def _compute_from_location(self):
        for order in self:
            loc = order.location_id
            order.owner_id = loc.owner_id or order.owner_id
            order.department_id = loc.department_id or order.partner_id.lms_department_id or order.department_id
            order.route_id = loc.route_id or order.partner_id.lms_route_id or order.route_id

    @api.depends('partner_id')
    def _compute_pricelist_id(self):
        for order in self:
            order.pricelist_id = order.partner_id.commercial_partner_id.lms_pricelist_id or order.partner_id.lms_pricelist_id

    @api.depends('cancelled', 'stage')
    def _compute_state(self):
        for order in self:
            order.state = 'cancel' if order.cancelled else ('done' if order.stage == 'delivered' else 'open')

    @api.depends('line_ids.subtotal', 'line_ids.qty', 'line_ids.qty_damaged', 'line_ids.qty_missing',
                 'line_ids.qty_rewash', 'line_ids.qty_delivered')
    def _compute_totals(self):
        for order in self:
            lines = order.line_ids
            order.amount_total = sum(lines.mapped('subtotal'))
            order.qty_total = sum(lines.mapped('qty'))
            order.qty_damaged = sum(lines.mapped('qty_damaged'))
            order.qty_missing = sum(lines.mapped('qty_missing'))
            order.qty_rewash = sum(lines.mapped('qty_rewash'))
            order.qty_delivered = sum(lines.mapped('qty_delivered'))
            order.has_issue = bool(order.qty_damaged or order.qty_missing or order.qty_rewash)

    @api.depends('invoice_id', 'state', 'amount_total')
    def _compute_invoice_state(self):
        for order in self:
            if order.invoice_id and order.invoice_id.state != 'cancel':
                order.invoice_state = 'invoiced'
            elif order.state == 'cancel' or not order.amount_total:
                order.invoice_state = 'no'
            else:
                order.invoice_state = 'to_invoice'

    @api.onchange('is_express')
    def _onchange_is_express(self):
        express = self.env['lms.service'].search([('is_express', '=', True)], limit=1)
        if self.is_express and express:
            for line in self.line_ids:
                line.service_id = express

    # ------------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------------
    def _check_editable(self):
        for order in self:
            if order.cancelled:
                raise UserError(_('Order %s is cancelled.', order.name))

    def action_next_stage(self):
        self._check_editable()
        for order in self:
            if order.stage == 'delivered':
                continue
            if order.stage == 'receiving' and not order.line_ids:
                raise UserError(_('Add the received items to order %s first.', order.name))
            next_stage = STAGE_KEYS[STAGE_KEYS.index(order.stage) + 1]
            if next_stage == 'delivered':
                order.action_deliver()
            else:
                order.stage = next_stage
        return True

    def action_previous_stage(self):
        self._check_editable()
        for order in self:
            idx = STAGE_KEYS.index(order.stage)
            if idx and order.stage != 'delivered':
                order.stage = STAGE_KEYS[idx - 1]
        return True

    def action_deliver(self):
        self._check_editable()
        self.write({'stage': 'delivered'})
        return True

    def action_cancel(self):
        if self.filtered(lambda o: o.invoice_id and o.invoice_id.state == 'posted'):
            raise UserError(_('You cannot cancel an order that is on a confirmed invoice.'))
        self.write({'cancelled': True})
        return True

    def action_reopen(self):
        self.write({'cancelled': False})
        return True

    def action_send_rewash(self):
        """Create a free follow-up order with the rewash quantities."""
        self.ensure_one()
        lines = self.line_ids.filtered('qty_rewash')
        if not lines:
            raise UserError(_('Set a rewash quantity on at least one line.'))
        rewash = self.env['lms.service'].search([('is_rewash', '=', True)], limit=1)
        new_order = self.copy({
            'line_ids': [(0, 0, {
                'product_id': line.product_id.id,
                'service_id': (rewash or line.service_id).id,
                'qty': line.qty_rewash,
                'price_unit': 0.0,
            }) for line in lines],
            'notes': _('Rewash of %s', self.name),
            'date_received': fields.Datetime.now(),
        })
        self.message_post(body=_('Rewash order %s created.', new_order._get_html_link()))
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'lms.order',
            'res_id': new_order.id,
            'view_mode': 'form',
        }

    def action_print_receipt(self):
        return self.env.ref('lms.action_report_lms_order_receipt').report_action(self)

    def action_print_labels(self):
        return self.env.ref('lms.action_report_lms_order_labels').report_action(self)

    def action_view_invoice(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'lms.invoice',
            'res_id': self.invoice_id.id,
            'view_mode': 'form',
        }

    def _bag_labels(self):
        self.ensure_one()
        count = max(self.bag_count, 1)
        return [{'index': i, 'count': count, 'code': f'{self.name}-{i}'} for i in range(1, count + 1)]


class LmsOrderLine(models.Model):
    _name = 'lms.order.line'
    _description = 'Laundry Order Line'
    _order = 'order_id, sequence, id'

    order_id = fields.Many2one('lms.order', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    product_id = fields.Many2one('product.product', 'Item', required=True,
                                 domain=[('lms_type', '=', 'linen')])
    service_id = fields.Many2one('lms.service', 'Service', required=True,
                                 default=lambda self: self.env['lms.service'].search([], limit=1))
    qty = fields.Float('Received', default=1.0, required=True)
    qty_damaged = fields.Float('Damaged')
    qty_missing = fields.Float('Missing')
    qty_rewash = fields.Float('Rewash')
    qty_delivered = fields.Float('Delivered', compute='_compute_qty_delivered', store=True, readonly=False)
    price_unit = fields.Monetary('Unit Price', compute='_compute_price_unit', store=True, readonly=False)
    subtotal = fields.Monetary(compute='_compute_subtotal', store=True)
    currency_id = fields.Many2one(related='order_id.currency_id')
    note = fields.Char()

    # Related fields for reporting
    partner_id = fields.Many2one(related='order_id.partner_id', store=True)
    stage = fields.Selection(related='order_id.stage', store=True)
    state = fields.Selection(related='order_id.state', store=True)
    date_received = fields.Datetime(related='order_id.date_received', store=True)

    @api.depends('product_id', 'service_id', 'order_id.pricelist_id')
    def _compute_price_unit(self):
        for line in self:
            if not line.product_id:
                line.price_unit = 0.0
                continue
            date = line.order_id.date_received and line.order_id.date_received.date()
            line.price_unit = line.order_id.pricelist_id._get_price(line.product_id, line.service_id, date) \
                if line.order_id.pricelist_id else \
                self.env['lms.pricelist']._get_price(line.product_id, line.service_id, date)

    @api.depends('qty', 'qty_damaged', 'qty_missing')
    def _compute_qty_delivered(self):
        for line in self:
            line.qty_delivered = max(line.qty - line.qty_missing, 0.0)

    @api.depends('qty', 'qty_missing', 'price_unit')
    def _compute_subtotal(self):
        for line in self:
            line.subtotal = (line.qty - line.qty_missing) * line.price_unit

    @api.constrains('qty', 'qty_damaged', 'qty_missing', 'qty_rewash')
    def _check_qty(self):
        for line in self:
            if min(line.qty, line.qty_damaged, line.qty_missing, line.qty_rewash) < 0:
                raise UserError(_('Quantities cannot be negative.'))
            if line.qty_missing + line.qty_damaged > line.qty:
                raise UserError(_('Damaged + missing cannot exceed received quantity (%s).',
                                  line.product_id.display_name))
