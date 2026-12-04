from odoo import _, api, fields, models
from odoo.exceptions import UserError


class LmsPayment(models.Model):
    _name = 'lms.payment'
    _description = 'Laundry Payment'
    _inherit = ['mail.thread']
    _order = 'date desc, id desc'

    name = fields.Char('Number', required=True, copy=False, readonly=True, default='Draft')
    partner_id = fields.Many2one('res.partner', 'Customer', required=True, tracking=True, index=True,
                                 domain=[('lms_customer', '=', True)])
    invoice_id = fields.Many2one('lms.invoice', 'Invoice', tracking=True, index=True,
                                 domain="[('partner_id', '=', partner_id), ('state', '=', 'posted'), "
                                        "('payment_state', '!=', 'paid')]")
    date = fields.Date(default=fields.Date.context_today, required=True, tracking=True)
    amount = fields.Monetary(required=True, tracking=True)
    method = fields.Selection([
        ('cash', 'Cash'),
        ('bank', 'Bank Transfer'),
        ('cheque', 'Cheque'),
        ('wallet', 'Mobile Wallet / InstaPay'),
    ], default='cash', required=True)
    reference = fields.Char()
    state = fields.Selection([
        ('draft', 'Draft'),
        ('posted', 'Confirmed'),
        ('cancel', 'Cancelled'),
    ], default='draft', required=True, tracking=True, copy=False)
    currency_id = fields.Many2one('res.currency', default=lambda self: self.env.company.currency_id, required=True)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company, required=True)
    received_by_id = fields.Many2one('res.users', 'Received By', default=lambda self: self.env.user)
    notes = fields.Text()

    @api.model_create_multi
    def create(self, vals_list):
        payments = super().create(vals_list)
        if self.env.context.get('lms_post_on_save'):
            payments.action_post()
        return payments

    @api.constrains('amount')
    def _check_amount(self):
        if self.filtered(lambda p: p.amount <= 0):
            raise UserError(_('The payment amount must be positive.'))

    def action_post(self):
        for pay in self:
            if pay.state != 'draft':
                continue
            vals = {'state': 'posted'}
            if pay.name == 'Draft':
                vals['name'] = self.env['ir.sequence'].next_by_code('lms.payment') or 'Draft'
            pay.write(vals)
        return True

    def action_cancel(self):
        self.write({'state': 'cancel'})
        return True

    def action_draft(self):
        self.write({'state': 'draft'})
        return True

    def action_print(self):
        return self.env.ref('lms.action_report_lms_payment').report_action(self)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        if self.filtered(lambda p: p.state == 'posted'):
            raise UserError(_('You cannot delete a confirmed payment. Cancel it first.'))
