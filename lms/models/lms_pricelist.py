from odoo import api, fields, models


class LmsPricelist(models.Model):
    _name = 'lms.pricelist'
    _description = 'Laundry Price List / Contract'
    _inherit = ['mail.thread']
    _order = 'name'

    name = fields.Char(required=True, tracking=True)
    contract_ref = fields.Char('Contract Reference')
    date_start = fields.Date('Valid From', tracking=True)
    date_end = fields.Date('Valid Until', tracking=True)
    active = fields.Boolean(default=True)
    currency_id = fields.Many2one('res.currency', default=lambda self: self.env.company.currency_id, required=True)
    line_ids = fields.One2many('lms.pricelist.line', 'pricelist_id', 'Prices', copy=True)
    partner_ids = fields.One2many('res.partner', 'lms_pricelist_id', 'Customers')
    notes = fields.Text()

    def _get_price(self, product, service, date=None):
        """Price for one piece of ``product`` with ``service``.

        Lookup order: exact (item, service) line, then (item, no service) line
        multiplied by the service factor, then item base price * factor.
        """
        factor = service.price_factor if service else 1.0
        if service and service.is_rewash:
            return 0.0
        for pricelist in self:
            if date and ((pricelist.date_start and date < pricelist.date_start)
                         or (pricelist.date_end and date > pricelist.date_end)):
                continue
            lines = pricelist.line_ids.filtered(lambda l: l.product_id == product)
            exact = lines.filtered(lambda l: l.service_id == service)[:1]
            if exact:
                return exact.price
            generic = lines.filtered(lambda l: not l.service_id)[:1]
            if generic:
                return generic.price * factor
        return product.lst_price * factor


class LmsPricelistLine(models.Model):
    _name = 'lms.pricelist.line'
    _description = 'Laundry Price List Line'
    _order = 'pricelist_id, product_id, service_id'

    pricelist_id = fields.Many2one('lms.pricelist', required=True, ondelete='cascade', index=True)
    product_id = fields.Many2one('product.product', 'Item', required=True,
                                 domain=[('lms_type', '=', 'linen')])
    service_id = fields.Many2one('lms.service', 'Service',
                                 help='Leave empty to apply to every service (scaled by the service price factor).')
    price = fields.Monetary('Price per Piece', required=True)
    currency_id = fields.Many2one(related='pricelist_id.currency_id')

    _line_uniq = models.Constraint('UNIQUE(pricelist_id, product_id, service_id)',
                                   'Each item/service can only appear once per price list.')
