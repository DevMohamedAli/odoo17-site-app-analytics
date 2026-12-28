from odoo import fields, models

from .analytics_session import DEV


class _Daily(models.AbstractModel):
    _name = 'site.analytics.daily.mixin'
    _description = 'Daily summary'
    _log_access = False
    _order = 'date desc'

    date = fields.Date('Day', required=True, index=True)


class SiteAnalyticsDailySite(models.Model):
    _name = 'site.analytics.daily.site'
    _inherit = 'site.analytics.daily.mixin'
    _description = 'Daily site activity'

    dev = fields.Selection(DEV, 'Device')
    app = fields.Boolean('From the app')
    source_id = fields.Many2one('utm.source', 'Source', ondelete='set null')
    medium_id = fields.Many2one('utm.medium', 'Medium', ondelete='set null')
    campaign_id = fields.Many2one('utm.campaign', 'Campaign', ondelete='set null')
    visitors = fields.Integer('Visitors', group_operator='sum')
    members = fields.Integer('Members', group_operator='sum')
    sessions = fields.Integer('Visits')
    seconds = fields.Integer('Time (seconds)')
    minutes = fields.Float('Time (minutes)', digits=(12, 1))
    page_views = fields.Integer('Page views')
    item_views = fields.Integer('Product views')
    adds = fields.Integer('Added to cart')
    removes = fields.Integer('Removed from cart')
    cart_views = fields.Integer('Cart views')
    checkouts = fields.Integer('Visits that reached checkout')
    searches = fields.Integer('Searches')
    orders = fields.Integer('Orders')
    revenue = fields.Float('Revenue', digits=(14, 2))


class SiteAnalyticsDailyMember(models.Model):
    _name = 'site.analytics.daily.member'
    _inherit = 'site.analytics.daily.mixin'
    _description = 'Daily member activity'

    partner_id = fields.Many2one('res.partner', 'Member', required=True, index=True, ondelete='cascade')
    sessions = fields.Integer('Visits')
    seconds = fields.Integer('Time (seconds)')
    minutes = fields.Float('Time (minutes)', digits=(12, 1))
    page_views = fields.Integer('Page views')
    item_views = fields.Integer('Product views')
    adds = fields.Integer('Added to cart')
    checkouts = fields.Integer('Visits that reached checkout')
    orders = fields.Integer('Orders')
    revenue = fields.Float('Revenue', digits=(14, 2))


class SiteAnalyticsDailyProduct(models.Model):
    _name = 'site.analytics.daily.product'
    _inherit = 'site.analytics.daily.mixin'
    _description = 'Daily product activity'

    product_id = fields.Many2one('product.product', 'Product', required=True, index=True, ondelete='cascade')
    views = fields.Integer('Views')
    adds = fields.Integer('Added to cart')
    removes = fields.Integer('Removed from cart')
    sold_qty = fields.Float('Quantity sold', digits=(12, 2))
    sold_amount = fields.Float('Sales amount', digits=(14, 2))


class SiteAnalyticsDailySearch(models.Model):
    _name = 'site.analytics.daily.search'
    _inherit = 'site.analytics.daily.mixin'
    _description = 'Daily searches'

    term = fields.Char('Search term', required=True, index=True)
    searches = fields.Integer('Searches')
    zero_results = fields.Integer('Without results')
