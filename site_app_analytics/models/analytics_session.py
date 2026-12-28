from odoo import fields, models

DEV = [('m', 'Mobile'), ('t', 'Tablet'), ('d', 'Desktop')]


class SiteAnalyticsSession(models.Model):
    """One visit (sid). Filled by the nightly rollup with SQL; never edited by hand."""
    _name = 'site.analytics.session'
    _description = 'Site visit (session)'
    _order = 'start_ts desc'
    _log_access = False

    sid = fields.Char('Session', required=True, index=True)
    fid = fields.Char('Visitor', index=True)
    date = fields.Date('Day', required=True, index=True)
    start_ts = fields.Datetime('Start', required=True)
    end_ts = fields.Datetime('End')
    partner_id = fields.Many2one('res.partner', 'Member', index=True, ondelete='set null')
    dev = fields.Selection(DEV, 'Device')
    app = fields.Boolean('From the app')
    src_raw = fields.Char('Source (raw)')
    med_raw = fields.Char('Medium (raw)')
    cmp_raw = fields.Char('Campaign (raw)')
    landing = fields.Char('Landing page')
    source_id = fields.Many2one('utm.source', 'Source', index=True, ondelete='set null')
    medium_id = fields.Many2one('utm.medium', 'Medium', ondelete='set null')
    campaign_id = fields.Many2one('utm.campaign', 'Campaign', ondelete='set null')
    seconds = fields.Integer('Time (seconds)')
    minutes = fields.Float('Time (minutes)', digits=(10, 1))
    page_views = fields.Integer('Page views')
    item_views = fields.Integer('Product views')
    adds = fields.Integer('Added to cart')
    removes = fields.Integer('Removed from cart')
    cart_views = fields.Integer('Cart views')
    checkouts = fields.Integer('Checkout started')
    searches = fields.Integer('Searches')
    order_id = fields.Many2one('sale.order', 'Attributed order', ondelete='set null')

    _sql_constraints = [('sid_uniq', 'unique(sid)', 'This session already exists.')]
