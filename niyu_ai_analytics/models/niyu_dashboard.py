# -*- coding: utf-8 -*-
from odoo import models, fields, api
import uuid

class NiyuDashboard(models.Model):
    _name = 'niyu.dashboard'
    _description = 'Niyu AI Dashboard'
    _order = 'name'

    name = fields.Char(
        string='Dashboard Name',
        required=True,
        help="A user-friendly name for this dashboard."
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('published', 'Published'),
        ],
        string='Status',
        required=True,
        default='draft',
        copy=False,
        help="Draft: In configuration by the user. \n"
             "Published: Live and viewable in the showcase."
    )

    layout_json = fields.Json(
        string='Layout Information',
        default=dict,
        help="Stores the complete grid layout object from the presentation layer."
    )
    
    widget_ids = fields.One2many(
        'niyu.widget',
        'dashboard_id',
        string='Widgets',
        help="All widgets (KPIs, charts) belonging to this dashboard."
    )
    user_prompt_history = fields.Text(
        string='AI Prompt History',
        readonly=True,
        copy=False,
        help="A log of all user prompts used to build and refine this dashboard."
    )
    user_id = fields.Many2one(
        'res.users',
        string='Owner',
        required=True,
        default=lambda self: self.env.user,
        index=True,
        help="The user who owns and created this dashboard."
    )

    # --- Sharing ---
    share_enabled = fields.Boolean(string="Public Share", default=False)
    share_token = fields.Char(readonly=True, copy=False)
    share_url_internal = fields.Char(string="Internal Preview URL", compute="_compute_share_urls", readonly=True)
    share_url_public = fields.Char(string="Public URL", compute="_compute_share_urls", readonly=True)

    # Helper: absolute URL join
    def _abs(self, path: str) -> str:
        base = self.env['ir.config_parameter'].sudo().get_param('web.base.url') or ''
        return (base.rstrip('/') + '/' + path.lstrip('/'))

    @api.depends('share_enabled', 'share_token')
    def _compute_share_urls(self):
        Action = self.env.ref('niyu_ai_analytics.niyu_dashboard_showcase_action', raise_if_not_found=False)
        action_id = Action.id if Action else False
        db = self.env.cr.dbname
        for rec in self:
            # Internal (keeps Odoo navbar) – add db param so it opens without DB ambiguity
            rec.share_url_internal = action_id and rec._abs(f"web?db={db}#action={action_id}&dashboard_id={rec.id}") or False
            # Public (tokenized)
            if rec.share_enabled and rec.share_token:
                rec.share_url_public = rec._abs(f"niyu/dashboard/share/{rec.share_token}?db={db}")
            else:
                rec.share_url_public = False

    def action_preview(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.client',
            'tag': 'niyu_ai_analytics.ReactDashboardWrapper',
            'target': 'current',
            'context': {'dashboard_id': self.id},
        }

    def action_rotate_share_token(self):
        """Rotate public link (requires sharing ON)."""
        for rec in self:
            if rec.share_enabled:
                rec.share_token = uuid.uuid4().hex
        return True

    def write(self, vals):
        res = super().write(vals)
        # Auto-generate token when enabling sharing
        for rec in self:
            if rec.share_enabled and not rec.share_token:
                rec.share_token = uuid.uuid4().hex
        return res
    
    def action_open_studio(self):
        """Open the OWL BuilderStudio for this dashboard (prefilled)."""
        self.ensure_one()
        return {
            'type': 'ir.actions.client',
            'tag': 'niyu_ai_analytics.studio',     # matches your registry tag
            'target': 'current',
            'name': f"AI Studio — {self.name}",
            'context': {'dashboard_id': self.id},  # <<— critical: pass ID to the component
        }
