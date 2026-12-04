from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    lms_type = fields.Selection([
        ('linen', 'Linen Item'),
        ('supply', 'Supply'),
    ], string='Laundry Type', index=True,
        help='Linen items are washed for customers, supplies are consumed by the laundry.')
    lms_min_qty = fields.Float('Minimum Stock', help='Alert when supply stock drops below this quantity.')


class ProductProduct(models.Model):
    _inherit = 'product.product'

    lms_qty_on_hand = fields.Float('On Hand', compute='_compute_lms_qty_on_hand', digits='Product Unit')
    lms_below_min = fields.Boolean('Low Stock', compute='_compute_lms_qty_on_hand', search='_search_lms_below_min')

    def _compute_lms_qty_on_hand(self):
        data = self.env['lms.supply.move']._read_group(
            [('product_id', 'in', self.ids), ('state', '=', 'done')],
            ['product_id'], ['signed_qty:sum'])
        qty_map = {product.id: qty for product, qty in data}
        for product in self:
            product.lms_qty_on_hand = qty_map.get(product.id, 0.0)
            product.lms_below_min = product.lms_type == 'supply' and product.lms_qty_on_hand < product.lms_min_qty

    def _search_lms_below_min(self, operator, value):
        if operator not in ('=', '!=') or not isinstance(value, bool):
            return NotImplemented
        supplies = self.search([('lms_type', '=', 'supply')])
        low = supplies.filtered('lms_below_min')
        positive = (operator == '=') == value
        return [('id', 'in' if positive else 'not in', low.ids)]
