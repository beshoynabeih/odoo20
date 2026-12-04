from odoo import api, fields, models


class LmsLocation(models.Model):
    _name = 'lms.location'
    _description = 'Laundry Location (Villa / Room / Unit)'
    _inherit = ['mail.thread']
    _order = 'partner_id, name'

    name = fields.Char(required=True, tracking=True)
    location_type = fields.Selection([
        ('villa', 'Villa'),
        ('room', 'Room'),
        ('chalet', 'Chalet'),
        ('unit', 'Unit'),
        ('other', 'Other'),
    ], default='villa', required=True)
    partner_id = fields.Many2one('res.partner', 'Customer', required=True, index=True,
                                 domain=[('lms_customer', '=', True)], tracking=True)
    owner_id = fields.Many2one('res.partner', 'Owner', tracking=True)
    department_id = fields.Many2one('lms.department', 'Department')
    route_id = fields.Many2one('lms.route', 'Route', tracking=True)
    barcode = fields.Char(copy=False)
    address = fields.Char()
    notes = fields.Text()
    active = fields.Boolean(default=True)
    order_count = fields.Integer(compute='_compute_order_count')

    _barcode_uniq = models.Constraint('UNIQUE(barcode)', 'The location barcode must be unique.')

    @api.depends('partner_id.name')
    def _compute_display_name(self):
        for loc in self:
            loc.display_name = f'{loc.partner_id.name} / {loc.name}' if loc.partner_id else loc.name

    @api.model
    def _search_display_name(self, operator, value):
        if operator in ('ilike', 'not ilike', '=', '!=') and value:
            domain = ['|', ('name', operator, value), ('partner_id.name', operator, value)]
            if operator.startswith('not') or operator == '!=':
                domain = ['&', ('name', operator, value), ('partner_id.name', operator, value)]
            return domain
        return super()._search_display_name(operator, value)

    def _compute_order_count(self):
        data = self.env['lms.order']._read_group([('location_id', 'in', self.ids)], ['location_id'], ['__count'])
        counts = {loc.id: count for loc, count in data}
        for loc in self:
            loc.order_count = counts.get(loc.id, 0)

    def action_view_orders(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('lms.action_lms_order')
        action['domain'] = [('location_id', '=', self.id)]
        action['context'] = {'default_location_id': self.id, 'default_partner_id': self.partner_id.id}
        return action
