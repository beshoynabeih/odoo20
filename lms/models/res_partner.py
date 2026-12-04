from odoo import api, fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    lms_customer = fields.Boolean('Laundry Customer', index=True)
    lms_customer_type = fields.Selection([
        ('company', 'Company'),
        ('owner', 'Owner'),
        ('individual', 'Individual'),
    ], string='Laundry Customer Type')
    lms_pricelist_id = fields.Many2one('lms.pricelist', 'Laundry Price List')
    lms_department_id = fields.Many2one('lms.department', 'Default Department')
    lms_route_id = fields.Many2one('lms.route', 'Delivery Route')
    lms_payment_days = fields.Integer('Payment Terms (days)', default=30)
    lms_credit_limit = fields.Monetary('Credit Limit', currency_field='lms_currency_id')
    lms_location_ids = fields.One2many('lms.location', 'partner_id', 'Locations')
    lms_currency_id = fields.Many2one('res.currency', compute='_compute_lms_currency_id')

    lms_order_count = fields.Integer('Orders', compute='_compute_lms_stats')
    lms_total_invoiced = fields.Monetary('Total Invoiced', compute='_compute_lms_stats', currency_field='lms_currency_id')
    lms_total_paid = fields.Monetary('Total Paid', compute='_compute_lms_stats', currency_field='lms_currency_id')
    lms_balance = fields.Monetary('Balance', compute='_compute_lms_stats', currency_field='lms_currency_id')
    user_id = fields.Many2one('res.users', string="Responsible")

    def _compute_lms_currency_id(self):
        for partner in self:
            partner.lms_currency_id = self.env.company.currency_id

    @api.depends_context('company')
    def _compute_lms_stats(self):
        orders = dict(self.env['lms.order']._read_group(
            [('partner_id', 'in', self.ids), ('state', '!=', 'cancel')], ['partner_id'], ['__count']))
        invoiced = dict(self.env['lms.invoice']._read_group(
            [('partner_id', 'in', self.ids), ('state', '=', 'posted')], ['partner_id'], ['amount_total:sum']))
        paid = dict(self.env['lms.payment']._read_group(
            [('partner_id', 'in', self.ids), ('state', '=', 'posted')], ['partner_id'], ['amount:sum']))
        for partner in self:
            partner.lms_order_count = orders.get(partner, 0)
            partner.lms_total_invoiced = invoiced.get(partner, 0.0)
            partner.lms_total_paid = paid.get(partner, 0.0)
            partner.lms_balance = partner.lms_total_invoiced - partner.lms_total_paid

    def _lms_action(self, xmlid, extra_context=None):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(xmlid)
        action['domain'] = [('partner_id', '=', self.id)]
        action['context'] = dict(default_partner_id=self.id, **(extra_context or {}))
        return action

    def action_lms_orders(self):
        return self._lms_action('lms.action_lms_order')

    def action_lms_invoices(self):
        return self._lms_action('lms.action_lms_invoice')

    def action_lms_payments(self):
        return self._lms_action('lms.action_lms_payment')

    def action_lms_statement(self):
        self.ensure_one()
        return self.env.ref('lms.action_report_lms_statement').report_action(self)
