from odoo import fields, models


class LmsDepartment(models.Model):
    _name = 'lms.department'
    _description = 'Laundry Department / Cost Center'
    _order = 'sequence, name'

    name = fields.Char(required=True, translate=True)
    code = fields.Char()
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    color = fields.Integer()
