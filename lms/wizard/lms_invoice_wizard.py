from datetime import date

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError





class LmsInvoiceWizard(models.TransientModel):
    _name = 'lms.invoice.wizard'
    _description = 'Create Consolidated Invoices'

    @api.model
    def _first_of_last_month(self):
        return date.today().replace(day=1) - relativedelta(months=1)

    period_from = fields.Date(required=True, default=_first_of_last_month)
    period_to = fields.Date(required=True, default=lambda self: date.today().replace(day=1) - relativedelta(days=1))
    partner_ids = fields.Many2many('res.partner', string='Customers', domain=[('lms_customer', '=', True)],
                                   help='Leave empty to invoice every customer with uninvoiced orders.')
    split_by_department = fields.Boolean('One Invoice per Department')
    auto_post = fields.Boolean('Confirm Invoices')


    def action_create(self):
        self.ensure_one()
        Order = self.env['lms.order']
        domain = [
            ('state', '!=', 'cancel'), ('invoice_id', '=', False), ('amount_total', '!=', 0),
            ('date_received', '>=', fields.Datetime.to_datetime(self.period_from)),
            ('date_received', '<', fields.Datetime.to_datetime(self.period_to + relativedelta(days=1))),
        ]
        if self.partner_ids:
            domain.append(('partner_id', 'child_of', self.partner_ids.ids))
        orders = Order.search(domain)
        if not orders:
            raise UserError(_('No uninvoiced orders found for this period.'))
        groups = {}
        for order in orders:
            key = (order.partner_id.commercial_partner_id,
                   order.department_id if self.split_by_department else self.env['lms.department'])
            groups.setdefault(key, Order)
            groups[key] |= order
        invoices = self.env['lms.invoice']
        for (partner, department), group_orders in groups.items():
            invoice = invoices.create({
                'partner_id': partner.id,
                'department_id': department.id,
                'period_from': self.period_from,
                'period_to': self.period_to,
            })
            group_orders.invoice_id = invoice
            invoice._rebuild_lines()
            invoices |= invoice
        if self.auto_post:
            invoices.action_post()
        action = self.env['ir.actions.act_window']._for_xml_id('lms.action_lms_invoice')
        action['domain'] = [('id', 'in', invoices.ids)]
        return action
