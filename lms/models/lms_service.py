from odoo import fields, models


class LmsService(models.Model):
    _name = 'lms.service'
    _description = 'Laundry Service'
    _order = 'sequence, name'

    name = fields.Char(required=True, translate=True)
    code = fields.Char()
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    price_factor = fields.Float(
        'Price Factor', default=1.0,
        help='Multiplier applied to the item base price when the price list has no '
             'specific price for this service (e.g. Express = 1.5).')
    is_express = fields.Boolean('Express')
    is_rewash = fields.Boolean('Rewash', help='Rewash lines are free of charge by default.')
