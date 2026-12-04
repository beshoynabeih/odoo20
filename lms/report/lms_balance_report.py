from odoo import fields, models, tools


class LmsBalanceReport(models.Model):
    _name = 'lms.balance.report'
    _description = 'Customer Balance & Aging'
    _auto = False
    _order = 'date_due'

    invoice_id = fields.Many2one('lms.invoice', 'Invoice', readonly=True)
    partner_id = fields.Many2one('res.partner', 'Customer', readonly=True)
    date = fields.Date('Invoice Date', readonly=True)
    date_due = fields.Date('Due Date', readonly=True)
    currency_id = fields.Many2one('res.currency', readonly=True)
    amount_total = fields.Monetary('Total', readonly=True)
    amount_paid = fields.Monetary('Paid', readonly=True)
    amount_residual = fields.Monetary('Outstanding', readonly=True)
    days_overdue = fields.Integer('Days Overdue', readonly=True)
    aging = fields.Selection([
        ('0_current', 'Not Due'),
        ('1_30', '1-30 days'),
        ('2_60', '31-60 days'),
        ('3_90', '61-90 days'),
        ('4_older', '90+ days'),
    ], 'Aging', readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"""
            CREATE OR REPLACE VIEW {self._table} AS (
                SELECT inv.id AS id,
                       inv.id AS invoice_id,
                       inv.partner_id,
                       inv.date,
                       inv.date_due,
                       inv.currency_id,
                       inv.amount_total,
                       inv.amount_paid,
                       inv.amount_residual,
                       GREATEST(CURRENT_DATE - COALESCE(inv.date_due, inv.date), 0) AS days_overdue,
                       CASE
                           WHEN CURRENT_DATE <= COALESCE(inv.date_due, inv.date) THEN '0_current'
                           WHEN CURRENT_DATE - COALESCE(inv.date_due, inv.date) <= 30 THEN '1_30'
                           WHEN CURRENT_DATE - COALESCE(inv.date_due, inv.date) <= 60 THEN '2_60'
                           WHEN CURRENT_DATE - COALESCE(inv.date_due, inv.date) <= 90 THEN '3_90'
                           ELSE '4_older'
                       END AS aging
                  FROM lms_invoice inv
                 WHERE inv.state = 'posted' AND inv.amount_residual > 0
            )
        """)
