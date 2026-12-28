from datetime import timedelta

from odoo import _, fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    site_last_visit = fields.Date('Last site visit', compute='_compute_site_activity', compute_sudo=True)
    site_minutes_30 = fields.Float('Minutes on the site (30 days)', compute='_compute_site_activity',
                                 compute_sudo=True, digits=(12, 1))
    site_sessions_30 = fields.Integer('Site visits (30 days)', compute='_compute_site_activity', compute_sudo=True)

    def _compute_site_activity(self):
        since = fields.Date.today() - timedelta(days=30)
        data = {}
        if self.ids:
            self.env.cr.execute("""
                SELECT partner_id, max(date) FILTER (WHERE sessions > 0),
                       COALESCE(sum(seconds) FILTER (WHERE date > %s), 0),
                       COALESCE(sum(sessions) FILTER (WHERE date > %s), 0)
                FROM site_analytics_daily_member WHERE partner_id IN %s GROUP BY partner_id
            """, (since, since, tuple(self.ids)))
            data = {r[0]: r[1:] for r in self.env.cr.fetchall()}
        for p in self:
            last, secs, ses = data.get(p.id, (False, 0, 0))
            p.site_last_visit = last or False
            p.site_minutes_30 = round(secs / 60.0, 1)
            p.site_sessions_30 = ses

    def action_site_activity(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('site_app_analytics.action_daily_member')
        action['domain'] = [('partner_id', '=', self.id)]
        action['context'] = {'graph_measure': 'minutes', 'search_default_last_90': 1}
        action['name'] = _('Site activity of %s', self.name or '')
        return action
