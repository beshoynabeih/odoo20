from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class LmsInvoice(models.Model):
    _name = 'lms.invoice'
    _description = 'Laundry Invoice'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'

    name = fields.Char('Number', required=True, copy=False, readonly=True, default='Draft', index='trigram')
    partner_id = fields.Many2one('res.partner', 'Customer', required=True, tracking=True, index=True,
                                 domain=[('lms_customer', '=', True)])
    date = fields.Date('Invoice Date', default=fields.Date.context_today, required=True, tracking=True)
    date_due = fields.Date('Due Date', compute='_compute_date_due', store=True, readonly=False)
    period_from = fields.Date('Period From')
    period_to = fields.Date('Period To')
    department_id = fields.Many2one('lms.department', 'Department',
                                    help='Only include orders of this department (leave empty for all).')
    state = fields.Selection([
        ('draft', 'Draft'),
        ('posted', 'Confirmed'),
        ('cancel', 'Cancelled'),
    ], default='draft', required=True, tracking=True, copy=False)
    payment_state = fields.Selection([
        ('not_paid', 'Not Paid'),
        ('partial', 'Partially Paid'),
        ('paid', 'Paid'),
    ], compute='_compute_amounts', store=True)
    order_ids = fields.One2many('lms.order', 'invoice_id', 'Orders')
    line_ids = fields.One2many('lms.invoice.line', 'invoice_id', 'Lines', copy=True)
    payment_ids = fields.One2many('lms.payment', 'invoice_id', 'Payments')
    currency_id = fields.Many2one('res.currency', default=lambda self: self.env.company.currency_id, required=True)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company, required=True)
    discount_amount = fields.Monetary('Discount')
    tax_percent = fields.Float('VAT %', default=lambda self: self.env.company.lms_tax_percent)
    amount_untaxed = fields.Monetary('Subtotal', compute='_compute_amounts', store=True)
    amount_tax = fields.Monetary('VAT', compute='_compute_amounts', store=True)
    amount_total = fields.Monetary('Total', compute='_compute_amounts', store=True, tracking=True)
    amount_paid = fields.Monetary('Paid', compute='_compute_amounts', store=True)
    amount_residual = fields.Monetary('Remaining', compute='_compute_amounts', store=True)
    qty_total = fields.Float('Total Pieces', compute='_compute_amounts', store=True)
    order_count = fields.Integer(compute='_compute_order_count')
    notes = fields.Text()

    @api.depends('date', 'partner_id')
    def _compute_date_due(self):
        for inv in self:
            if inv.date:
                inv.date_due = inv.date + timedelta(days=inv.partner_id.lms_payment_days or 0)

    @api.depends('line_ids.subtotal', 'line_ids.qty', 'discount_amount', 'tax_percent',
                 'payment_ids.amount', 'payment_ids.state')
    def _compute_amounts(self):
        for inv in self:
            untaxed = sum(inv.line_ids.mapped('subtotal')) - inv.discount_amount
            inv.amount_untaxed = untaxed
            inv.amount_tax = inv.currency_id.round(untaxed * inv.tax_percent / 100.0)
            inv.amount_total = untaxed + inv.amount_tax
            inv.qty_total = sum(inv.line_ids.mapped('qty'))
            inv.amount_paid = sum(inv.payment_ids.filtered(lambda p: p.state == 'posted').mapped('amount'))
            inv.amount_residual = inv.amount_total - inv.amount_paid
            if inv.currency_id.compare_amounts(inv.amount_paid, 0) <= 0:
                inv.payment_state = 'not_paid'
            elif inv.currency_id.compare_amounts(inv.amount_residual, 0) <= 0:
                inv.payment_state = 'paid'
            else:
                inv.payment_state = 'partial'

    def _compute_order_count(self):
        for inv in self:
            inv.order_count = len(inv.order_ids)

    # ------------------------------------------------------------------
    def _orders_domain(self):
        self.ensure_one()
        domain = [
            ('partner_id', 'child_of', self.partner_id.commercial_partner_id.id),
            ('state', '!=', 'cancel'),
            ('invoice_id', '=', False),
            ('amount_total', '!=', 0),
        ]
        if self.period_from:
            domain.append(('date_received', '>=', fields.Datetime.to_datetime(self.period_from)))
        if self.period_to:
            domain.append(('date_received', '<', fields.Datetime.to_datetime(self.period_to + timedelta(days=1))))
        if self.department_id:
            domain.append(('department_id', '=', self.department_id.id))
        return domain

    def action_load_orders(self):
        """Attach every uninvoiced order of the customer in the period and rebuild lines."""
        for inv in self:
            if inv.state != 'draft':
                raise UserError(_('Only draft invoices can be updated.'))
            orders = self.env['lms.order'].search(inv._orders_domain())
            orders.invoice_id = inv
            inv._rebuild_lines()
        return True

    def _rebuild_lines(self):
        """One line per (item, service, unit price), summing all attached orders."""
        for inv in self:
            grouped = {}
            for line in inv.order_ids.line_ids:
                key = (line.product_id.id, line.service_id.id, line.price_unit)
                grouped.setdefault(key, 0.0)
                grouped[key] += line.qty - line.qty_missing
            commands = [(5, 0, 0)]
            for (product_id, service_id, price), qty in sorted(grouped.items()):
                if qty:
                    commands.append((0, 0, {
                        'product_id': product_id,
                        'service_id': service_id,
                        'qty': qty,
                        'price_unit': price,
                    }))
            inv.line_ids = commands

    def action_remove_orders(self):
        for inv in self:
            if inv.state != 'draft':
                raise UserError(_('Only draft invoices can be updated.'))
            inv.order_ids.invoice_id = False
            inv.line_ids = [(5, 0, 0)]
        return True

    def action_post(self):
        for inv in self:
            if inv.state != 'draft':
                continue
            if not inv.line_ids:
                raise UserError(_('The invoice has no lines.'))
            vals = {'state': 'posted'}
            if inv.name == 'Draft':
                vals['name'] = self.env['ir.sequence'].next_by_code('lms.invoice') or 'Draft'
            inv.write(vals)
        return True

    def action_cancel(self):
        for inv in self:
            if inv.payment_ids.filtered(lambda p: p.state == 'posted'):
                raise UserError(_('Cancel the payments of %s first.', inv.name))
        self.order_ids.invoice_id = False
        self.write({'state': 'cancel'})
        return True

    def action_draft(self):
        self.write({'state': 'draft'})
        return True

    def action_register_payment(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Register Payment'),
            'res_model': 'lms.payment',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_partner_id': self.partner_id.id,
                'default_invoice_id': self.id,
                'default_amount': self.amount_residual,
                'lms_post_on_save': True,
            },
        }

    def action_view_orders(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('lms.action_lms_order')
        action['domain'] = [('invoice_id', '=', self.id)]
        action['context'] = {}
        return action

    def action_print(self):
        return self.env.ref('lms.action_report_lms_invoice').report_action(self)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        if self.filtered(lambda i: i.state == 'posted'):
            raise UserError(_('You cannot delete a confirmed invoice. Cancel it first.'))


class LmsInvoiceLine(models.Model):
    _name = 'lms.invoice.line'
    _description = 'Laundry Invoice Line'
    _order = 'invoice_id, sequence, id'

    invoice_id = fields.Many2one('lms.invoice', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    product_id = fields.Many2one('product.product', 'Item', domain=[('lms_type', '=', 'linen')])
    service_id = fields.Many2one('lms.service', 'Service')
    name = fields.Char('Description', compute='_compute_name', store=True, readonly=False)
    qty = fields.Float('Quantity', default=1.0)
    price_unit = fields.Monetary('Unit Price')
    subtotal = fields.Monetary(compute='_compute_subtotal', store=True)
    currency_id = fields.Many2one(related='invoice_id.currency_id')

    @api.depends('product_id', 'service_id')
    def _compute_name(self):
        for line in self:
            parts = [p for p in (line.product_id.name, line.service_id.name) if p]
            line.name = ' - '.join(parts) or line.name

    @api.depends('qty', 'price_unit')
    def _compute_subtotal(self):
        for line in self:
            line.subtotal = line.qty * line.price_unit


class ResCompany(models.Model):
    _inherit = 'res.company'

    lms_tax_percent = fields.Float('Laundry VAT %', default=14.0)
