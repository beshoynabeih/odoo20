from datetime import timedelta

from odoo import api, fields, models


class LmsMachine(models.Model):
    _name = 'lms.machine'
    _description = 'Laundry Machine'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name'

    name = fields.Char(required=True, tracking=True)
    code = fields.Char()
    machine_type = fields.Selection([
        ('washer', 'Washer'),
        ('dryer', 'Dryer'),
        ('ironer', 'Ironer / Flatwork'),
        ('press', 'Press'),
        ('other', 'Other'),
    ], default='washer', required=True)
    capacity_kg = fields.Float('Capacity (kg)')
    brand = fields.Char()
    serial = fields.Char('Serial No.')
    purchase_date = fields.Date()
    state = fields.Selection([
        ('working', 'Working'),
        ('maintenance', 'Under Maintenance'),
        ('down', 'Out of Service'),
    ], default='working', required=True, tracking=True)
    maintenance_interval = fields.Integer('Maintenance Every (days)', default=90)
    last_maintenance = fields.Date(compute='_compute_maintenance', store=True)
    next_maintenance = fields.Date(compute='_compute_maintenance', store=True)
    reading_ids = fields.One2many('lms.machine.reading', 'machine_id', 'Readings')
    maintenance_ids = fields.One2many('lms.maintenance', 'machine_id', 'Maintenance')
    last_counter = fields.Float('Last Counter', compute='_compute_last_counter')
    active = fields.Boolean(default=True)
    notes = fields.Text()

    @api.depends('maintenance_ids.date', 'maintenance_ids.state', 'maintenance_interval')
    def _compute_maintenance(self):
        for machine in self:
            done = machine.maintenance_ids.filtered(lambda m: m.state == 'done').sorted('date', reverse=True)
            machine.last_maintenance = done[:1].date
            base = machine.last_maintenance or machine.purchase_date
            machine.next_maintenance = base + timedelta(days=machine.maintenance_interval) \
                if base and machine.maintenance_interval else False

    def _compute_last_counter(self):
        for machine in self:
            machine.last_counter = machine.reading_ids.sorted('date', reverse=True)[:1].counter


class LmsMachineReading(models.Model):
    _name = 'lms.machine.reading'
    _description = 'Machine Reading'
    _order = 'date desc, id desc'

    machine_id = fields.Many2one('lms.machine', required=True, ondelete='cascade', index=True)
    date = fields.Datetime(default=fields.Datetime.now, required=True)
    counter = fields.Float('Hour / Cycle Counter')
    cycles = fields.Integer('Cycles')
    load_kg = fields.Float('Load (kg)')
    water_m3 = fields.Float('Water (m³)')
    power_kwh = fields.Float('Power (kWh)')
    user_id = fields.Many2one('res.users', 'By', default=lambda self: self.env.user)
    note = fields.Char()


class LmsMaintenance(models.Model):
    _name = 'lms.maintenance'
    _description = 'Machine Maintenance'
    _inherit = ['mail.thread']
    _order = 'date desc, id desc'

    machine_id = fields.Many2one('lms.machine', required=False, ondelete='cascade', index=True, tracking=True)
    name = fields.Char('Subject', required=True)
    maintenance_type = fields.Selection([
        ('preventive', 'Preventive'),
        ('corrective', 'Corrective / Repair'),
    ], default='preventive', required=True)
    date = fields.Date(default=fields.Date.context_today, required=True)
    technician = fields.Char()
    cost = fields.Monetary()
    currency_id = fields.Many2one('res.currency', default=lambda self: self.env.company.currency_id)
    state = fields.Selection([
        ('todo', 'To Do'),
        ('progress', 'In Progress'),
        ('done', 'Done'),
    ], default='todo', required=True, tracking=True)
    description = fields.Text()

    def action_start(self):
        self.write({'state': 'progress'})
        # self.machine_id.state = 'maintenance'
        return True

    def action_done(self):
        self.write({'state': 'done'})
        # self.machine_id.state = 'working'
        return True
