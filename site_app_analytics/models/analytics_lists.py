from odoo import fields, models, tools


class SiteAnalyticsFading(models.Model):
    """Members whose time on the site this 30 days fell under half of the 30 days before (and had >= 5 minutes then)."""
    _name = 'site.analytics.fading'
    _description = 'Members with falling activity'
    _auto = False
    _order = 'drop_pct desc'

    partner_id = fields.Many2one('res.partner', 'Member', readonly=True)
    minutes_now = fields.Float('Minutes, last 30 days', readonly=True, digits=(12, 1))
    minutes_prev = fields.Float('Minutes, previous 30 days', readonly=True, digits=(12, 1))
    drop_pct = fields.Float('Drop %', readonly=True, digits=(5, 0))
    last_visit = fields.Date('Last visit', readonly=True)
    orders_now = fields.Integer('Orders, last 30 days', readonly=True)
    orders_prev = fields.Integer('Orders, previous 30 days', readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute("""
            CREATE VIEW %s AS
            WITH m AS (
                SELECT partner_id,
                       sum(seconds) FILTER (WHERE date > current_date - 30) AS s_now,
                       sum(seconds) FILTER (WHERE date <= current_date - 30 AND date > current_date - 60) AS s_prev,
                       sum(orders) FILTER (WHERE date > current_date - 30) AS o_now,
                       sum(orders) FILTER (WHERE date <= current_date - 30 AND date > current_date - 60) AS o_prev,
                       max(date) FILTER (WHERE sessions > 0) AS last_visit
                FROM site_analytics_daily_member WHERE date > current_date - 60 GROUP BY partner_id)
            SELECT partner_id AS id, partner_id, round(COALESCE(s_now, 0) / 60.0, 1) AS minutes_now,
                   round(s_prev / 60.0, 1) AS minutes_prev,
                   round(100 - 100.0 * COALESCE(s_now, 0) / s_prev) AS drop_pct, last_visit,
                   COALESCE(o_now, 0) AS orders_now, COALESCE(o_prev, 0) AS orders_prev
            FROM m WHERE s_prev >= 300 AND COALESCE(s_now, 0) < s_prev * 0.5
        """ % self._table)


class SiteAnalyticsAbandoned(models.Model):
    """Signed-in visits of the last 7 days that added to cart, with no confirmed order of that member since."""
    _name = 'site.analytics.abandoned'
    _description = 'Abandoned carts'
    _auto = False
    _order = 'start_ts desc'

    partner_id = fields.Many2one('res.partner', 'Member', readonly=True)
    session_id = fields.Many2one('site.analytics.session', 'Visit', readonly=True)
    start_ts = fields.Datetime('Visit time', readonly=True)
    adds = fields.Integer('Added to cart', readonly=True)
    checkouts = fields.Integer('Checkout started', readonly=True)
    source_id = fields.Many2one('utm.source', 'Source', readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute("""
            CREATE VIEW %s AS
            SELECT DISTINCT ON (s.partner_id) s.id AS id, s.partner_id, s.id AS session_id, s.start_ts, s.adds,
                   s.checkouts, s.source_id
            FROM site_analytics_session s
            WHERE s.partner_id IS NOT NULL AND s.adds > 0 AND s.start_ts > (now() AT TIME ZONE 'UTC') - interval '7 days'
              AND s.start_ts < (now() AT TIME ZONE 'UTC') - interval '24 hours'
              AND NOT EXISTS (SELECT 1 FROM sale_order so WHERE so.partner_id = s.partner_id
                              AND so.state IN ('sale', 'done') AND so.date_order >= s.start_ts)
            ORDER BY s.partner_id, s.start_ts DESC
        """ % self._table)
