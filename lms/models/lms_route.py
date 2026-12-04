from odoo import _, api, fields, models
from odoo.exceptions import UserError


class LmsRoute(models.Model):
    _name = 'lms.route'
    _description = 'Pickup & Delivery Route'
    _order = 'sequence, name'

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    driver_id = fields.Many2one('res.users', 'Default Driver')
    vehicle = fields.Char()
    location_ids = fields.One2many('lms.location', 'route_id', 'Locations')
    partner_ids = fields.One2many('res.partner', 'lms_route_id', 'Customers')
    days = fields.Char('Days', help='e.g. Sun / Tue / Thu')
    active = fields.Boolean(default=True)
    notes = fields.Text()


class LmsTrip(models.Model):
    _name = 'lms.trip'
    _description = 'Pickup / Delivery Trip'
    _inherit = ['mail.thread']
    _order = 'date desc, id desc'

    name = fields.Char(required=True, copy=False, readonly=True, default='New')
    trip_type = fields.Selection([('pickup', 'Pickup'), ('delivery', 'Delivery')],
                                 default='delivery', required=True)
    route_id = fields.Many2one('lms.route', 'Route', tracking=True)
    driver_id = fields.Many2one('res.users', 'Driver', compute='_compute_driver_id', store=True,
                                readonly=False, tracking=True)
    date = fields.Date(default=fields.Date.context_today, required=True)
    state = fields.Selection([
        ('draft', 'Planned'),
        ('progress', 'On the Road'),
        ('done', 'Done'),
        ('cancel', 'Cancelled'),
    ], default='draft', required=True, tracking=True)
    stop_ids = fields.One2many('lms.trip.stop', 'trip_id', 'Stops', copy=True)
    stop_count = fields.Integer(compute='_compute_stop_count')
    notes = fields.Text()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('lms.trip') or 'New'
        return super().create(vals_list)

    @api.depends('route_id')
    def _compute_driver_id(self):
        for trip in self:
            trip.driver_id = trip.route_id.driver_id or trip.driver_id

    @api.depends('stop_ids')
    def _compute_stop_count(self):
        for trip in self:
            trip.stop_count = len(trip.stop_ids)

    def action_load_stops(self):
        """Delivery: ready orders on the route. Pickup: every location of the route."""
        for trip in self:
            if not trip.route_id:
                raise UserError(_('Select a route first.'))
            existing_orders = trip.stop_ids.order_id
            commands = []
            if trip.trip_type == 'delivery':
                orders = self.env['lms.order'].search([
                    ('route_id', '=', trip.route_id.id), ('stage', '=', 'ready'), ('cancelled', '=', False),
                ]) - existing_orders
                commands = [(0, 0, {
                    'partner_id': o.partner_id.id, 'location_id': o.location_id.id,
                    'order_id': o.id, 'bag_count': o.bag_count,
                }) for o in orders]
            else:
                existing_locs = trip.stop_ids.location_id
                for loc in trip.route_id.location_ids - existing_locs:
                    commands.append((0, 0, {'partner_id': loc.partner_id.id, 'location_id': loc.id}))
                for partner in trip.route_id.partner_ids.filtered(lambda p: not p.lms_location_ids):
                    if partner not in trip.stop_ids.partner_id:
                        commands.append((0, 0, {'partner_id': partner.id}))
            trip.stop_ids = commands
        return True

    def action_start(self):
        self.write({'state': 'progress'})
        return True

    def action_done(self):
        for trip in self:
            trip.stop_ids.filtered(lambda s: s.state == 'pending').write({'state': 'skipped'})
        self.write({'state': 'done'})
        return True

    def action_cancel(self):
        self.write({'state': 'cancel'})
        return True

    def action_draft(self):
        self.write({'state': 'draft'})
        return True


class LmsTripStop(models.Model):
    _name = 'lms.trip.stop'
    _description = 'Trip Stop'
    _order = 'trip_id, sequence, id'

    trip_id = fields.Many2one('lms.trip', required=True, ondelete='cascade', index=True)
    trip_type = fields.Selection(related='trip_id.trip_type')
    sequence = fields.Integer(default=10)
    partner_id = fields.Many2one('res.partner', 'Customer', required=True)
    location_id = fields.Many2one('lms.location', 'Location', domain="[('partner_id', '=', partner_id)]")
    order_id = fields.Many2one('lms.order', 'Order')
    bag_count = fields.Integer('Bags')
    state = fields.Selection([
        ('pending', 'Pending'),
        ('done', 'Done'),
        ('failed', 'Failed'),
        ('skipped', 'Skipped'),
    ], default='pending', required=True)
    time_done = fields.Datetime('Done At', readonly=True)
    contact_name = fields.Char('Received / Handed By')
    note = fields.Char()

    def action_done(self):
        for stop in self:
            stop.write({'state': 'done', 'time_done': fields.Datetime.now()})
            if stop.trip_type == 'delivery' and stop.order_id and stop.order_id.stage != 'delivered':
                stop.order_id.write({'delivered_to': stop.contact_name})
                stop.order_id.action_deliver()
        return True

    def action_failed(self):
        self.write({'state': 'failed', 'time_done': fields.Datetime.now()})
        return True

    def action_create_order(self):
        """Pickup stop: open a new order prefilled with the stop customer/location."""
        self.ensure_one()
        if not self.order_id:
            self.order_id = self.env['lms.order'].create({
                'partner_id': self.partner_id.id,
                'location_id': self.location_id.id,
                'bag_count': self.bag_count or 1,
            })
            self.action_done()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'lms.order',
            'res_id': self.order_id.id,
            'view_mode': 'form',
        }
