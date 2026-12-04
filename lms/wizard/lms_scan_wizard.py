from odoo import _, fields, models
from odoo.exceptions import UserError

from ..models.lms_order import STAGES


class LmsScanWizard(models.TransientModel):
    _name = 'lms.scan.wizard'
    _description = 'Scan Order Barcode'

    barcode = fields.Char('Scan Order / Bag Barcode')
    mode = fields.Selection([
        ('next', 'Move to Next Stage'),
        ('set', 'Set Stage'),
        ('open', 'Open Order'),
    ], default='next', required=True)
    stage = fields.Selection(STAGES, 'Stage')
    last_message = fields.Char(readonly=True)

    def _find_order(self):
        code = (self.barcode or '').strip()
        if not code:
            raise UserError(_('Scan or type a barcode.'))
        Order = self.env['lms.order']
        order = Order.search([('name', '=', code)], limit=1)
        if not order and '-' in code:
            # bag label: <order name>-<bag index>
            order = Order.search([('name', '=', code.rsplit('-', 1)[0])], limit=1)
        if not order:
            raise UserError(_('No order found for barcode "%s".', code))
        return order

    def action_apply(self):
        self.ensure_one()
        order = self._find_order()
        if self.mode == 'open':
            return {'type': 'ir.actions.act_window', 'res_model': 'lms.order',
                    'res_id': order.id, 'view_mode': 'form'}
        if self.mode == 'next':
            order.action_next_stage()
        else:
            if not self.stage:
                raise UserError(_('Choose the stage to set.'))
            if self.stage == 'delivered':
                order.action_deliver()
            else:
                order._check_editable()
                order.stage = self.stage
        stage_label = dict(STAGES)[order.stage]
        self.write({'barcode': False, 'last_message': _('%(order)s → %(stage)s', order=order.name, stage=stage_label)})
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
                'view_mode': 'form', 'target': 'new', 'name': _('Scan')}
