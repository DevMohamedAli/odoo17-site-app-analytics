import json
import uuid
from datetime import timedelta

from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestRollup(TransactionCase):
    """Raw events of one made-up day go through the nightly rollup."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Service = cls.env['site.analytics.service']
        cls.Service._ensure_partitions()
        cls.env['ir.config_parameter'].sudo().set_param('site_app_analytics.own_domains', 'shop.example.com')
        cls.member = cls.env['res.partner'].create({'name': 'Test Member Analytics'})
        cls.product = cls.env['product.product'].create({'name': 'Test Cream', 'list_price': 40.0})
        cls.day = cls.Service._today() - timedelta(days=1)
        cls.start, _end = cls.Service._bounds(cls.day)

    def _event(self, sid, fid, minute, name, partner=None, d=None, pid=None):
        self.env.cr.execute("""
            INSERT INTO site_analytics_event (ts, fid, sid, partner_id, n, p, pid, d, dev, app)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'm', false)""",
            [self.start + timedelta(hours=10, minutes=minute), fid, sid, partner, name, '/shop', pid,
             json.dumps(d) if d is not None else None])

    def test_rollup_day(self):
        member_sid, fid = str(uuid.uuid4()), str(uuid.uuid4())
        self._event(member_sid, fid, 0, 'session_start', self.member.id, {'ref': 'www.google.com'})
        self._event(member_sid, fid, 1, 'page_view', self.member.id)
        self._event(member_sid, fid, 2, 'view_item', self.member.id, pid=self.product.id)
        self._event(member_sid, fid, 3, 'add_to_cart', self.member.id, pid=self.product.id)
        self._event(member_sid, fid, 4, 'heartbeat', self.member.id, {'s': 30})
        self._event(member_sid, fid, 5, 'heartbeat', self.member.id, {'s': 500})  # one beat counts 60 s at most
        self._event(member_sid, fid, 6, 'search', self.member.id, {'term': ' Cream ', 'results': '0'})
        own_sid = str(uuid.uuid4())
        self._event(own_sid, str(uuid.uuid4()), 20, 'session_start', None, {'ref': 'shop.example.com'})
        self._event(own_sid, str(uuid.uuid4()), 21, 'page_view')

        order = self.env['sale.order'].create({
            'partner_id': self.member.id,
            'order_line': [(0, 0, {'product_id': self.product.id, 'product_uom_qty': 2})]})
        order.action_confirm()
        order.date_order = (self.start + timedelta(hours=11)).replace(tzinfo=None)
        order.source_id = False
        self.env.flush_all()

        self.assertEqual(self.Service.rollup_day(self.day), 2)
        self.env.invalidate_all()
        Session = self.env['site.analytics.session']
        visit = Session.search([('sid', '=', member_sid)])
        self.assertEqual((visit.src_raw, visit.med_raw, visit.source_id.name), ('google', 'organic', 'google'))
        self.assertEqual((visit.partner_id, visit.seconds, visit.page_views, visit.adds), (self.member, 90, 1, 1))
        self.assertEqual(visit.order_id, order)
        self.assertEqual(Session.search([('sid', '=', own_sid)]).src_raw, 'direct', 'own domain is a direct visit')
        self.assertEqual(order.source_id.name, 'google', 'empty order source filled from the last visit')

        site = self.env['site.analytics.daily.site'].search([('date', '=', self.day)])
        self.assertEqual(sum(site.mapped('sessions')), 2)
        self.assertEqual(sum(site.mapped('orders')), 1)
        product = self.env['site.analytics.daily.product'].search([('date', '=', self.day), ('product_id', '=', self.product.id)])
        self.assertEqual((product.views, product.adds, product.sold_qty), (1, 1, 2.0))
        search = self.env['site.analytics.daily.search'].search([('date', '=', self.day)])
        self.assertEqual((search.term, search.searches, search.zero_results), ('cream', 1, 1))
        member = self.env['site.analytics.daily.member'].search([('date', '=', self.day), ('partner_id', '=', self.member.id)])
        self.assertEqual((member.sessions, member.orders), (1, 1))
        self.assertEqual(self.member.site_sessions_30, 1)

        # running it again for the same day gives the same figures
        self.assertEqual(self.Service.rollup_day(self.day), 2)
        self.assertEqual(self.env['site.analytics.daily.site'].search_count([('date', '=', self.day)]), len(site))

    def test_size_guard(self):
        params = self.env['ir.config_parameter'].sudo()
        params.set_param('site_app_analytics.max_raw_gb', '0.000000001')
        self.Service._size_guard()
        self.assertEqual(params.get_param('site_app_analytics.heartbeat_paused'), '1')
        params.set_param('site_app_analytics.max_raw_gb', '5')
        self.Service._size_guard()
        self.assertEqual(params.get_param('site_app_analytics.heartbeat_paused'), '0')
