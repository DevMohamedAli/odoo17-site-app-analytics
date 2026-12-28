import logging
import re
from datetime import date, datetime, timedelta

import pytz

from odoo import api, fields, models

_logger = logging.getLogger(__name__)
TZ = 'Africa/Tripoli'
PART_RE = re.compile(r'^site_analytics_event_(\d{4})(\d{2})$')
ICP = 'site_app_analytics.'


def _month_add(d, n):
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    return date(y, m + 1, 1)


class SiteAnalyticsService(models.AbstractModel):
    """Raw-table housekeeping + the nightly rollup (see README: event table, sessions, retention, disk cap)."""
    _name = 'site.analytics.service'
    _description = 'Site analytics service'

    # ------------------------------------------------------------------ params
    def _param(self, key, default):
        return self.env['ir.config_parameter'].sudo().get_param(ICP + key, default)

    def _set_param(self, key, value):
        self.env['ir.config_parameter'].sudo().set_param(ICP + key, value)

    def _today(self):
        return datetime.now(pytz.timezone(TZ)).date()

    # -------------------------------------------------------------- partitions
    def _partitions(self):
        self.env.cr.execute("""
            SELECT c.relname FROM pg_inherits i
            JOIN pg_class c ON c.oid = i.inhrelid
            JOIN pg_class p ON p.oid = i.inhparent
            WHERE p.relname = 'site_analytics_event'""")
        out = []
        for (name,) in self.env.cr.fetchall():
            m = PART_RE.match(name)
            if m:
                out.append((date(int(m.group(1)), int(m.group(2)), 1), name))
        return sorted(out)

    def _ensure_partitions(self):
        first = self._today().replace(day=1)
        for k in range(-1, 3):
            start = _month_add(first, k)
            end = _month_add(start, 1)
            name = 'site_analytics_event_%04d%02d' % (start.year, start.month)
            # bounds in local time (UTC+2, see TZ): a month partition holds exactly that local month
            self.env.cr.execute(
                "CREATE TABLE IF NOT EXISTS %s PARTITION OF site_analytics_event "
                "FOR VALUES FROM ('%s 00:00:00+02') TO ('%s 00:00:00+02')" % (name, start, end))

    def _drop_old_partitions(self):
        months = int(self._param('raw_months', '13') or 13)
        cutoff = _month_add(self._today().replace(day=1), -months)
        dropped = []
        for start, name in self._partitions():
            if start < cutoff:
                self.env.cr.execute('ALTER TABLE site_analytics_event DETACH PARTITION %s' % name)
                self.env.cr.execute('DROP TABLE %s' % name)
                dropped.append(name)
        if dropped:
            _logger.info('site_app_analytics: dropped raw partitions %s (retention %s months)', dropped, months)
        return dropped

    def _raw_bytes(self):
        self.env.cr.execute("""
            SELECT COALESCE(sum(pg_total_relation_size(c.oid)), 0) FROM pg_inherits i
            JOIN pg_class c ON c.oid = i.inhrelid JOIN pg_class p ON p.oid = i.inhparent
            WHERE p.relname = 'site_analytics_event'""")
        return int(self.env.cr.fetchone()[0])

    def _size_guard(self):
        cap = float(self._param('max_raw_gb', '5') or 5) * 1024 ** 3
        used = self._raw_bytes()
        paused = self._param('heartbeat_paused', '0') == '1'
        if used > cap and not paused:
            self._set_param('heartbeat_paused', '1')
            _logger.warning('site_app_analytics: raw table %.2f GB > cap %.2f GB: heartbeats paused',
                            used / 1024 ** 3, cap / 1024 ** 3)
        elif used < 0.8 * cap and paused:
            self._set_param('heartbeat_paused', '0')
            _logger.info('site_app_analytics: raw table back under 80%% of the cap: heartbeats resumed')
        self._set_param('raw_mb', str(round(used / 1024 ** 2, 1)))
        return used

    # ------------------------------------------------------------------ rollup
    def _bounds(self, day):
        tz = pytz.timezone(TZ)
        start = tz.localize(datetime.combine(day, datetime.min.time())).astimezone(pytz.utc)
        return start, start + timedelta(days=1)

    def _own_domains_regex(self):
        """Referrers on these domains (setting own_domains, comma-separated) count as direct visits. '' when unset."""
        domains = [d.strip().lower() for d in (self._param('own_domains', '') or '').split(',') if d.strip()]
        return r'(^|\.)(%s)$' % '|'.join(re.escape(d) for d in domains) if domains else ''

    def _build_sessions(self, day):
        s0, s1 = self._bounds(day)
        cr = self.env.cr
        cr.execute("DELETE FROM site_analytics_session WHERE date = %s", (day,))
        cr.execute("""
            WITH firsts AS (
                SELECT sid FROM site_analytics_event
                WHERE ts >= %(s0)s - interval '4 hours' AND ts < %(s1)s
                GROUP BY sid HAVING min(ts) >= %(s0)s),
            ev AS (
                SELECT e.*, COALESCE(e.partner_id, v.partner_id) AS mid
                FROM site_analytics_event e
                JOIN firsts f ON f.sid = e.sid
                LEFT JOIN site_analytics_visitor v ON v.fid = e.fid
                WHERE e.ts >= %(s0)s AND e.ts < %(s1)s + interval '4 hours'),
            st AS (
                SELECT DISTINCT ON (sid) sid, d FROM ev WHERE n = 'session_start' ORDER BY sid, ts),
            agg AS (
                SELECT ev.sid, min(ev.fid::text) AS fid, min(ev.ts) AS t0, max(ev.ts) AS t1, max(ev.mid) AS mid,
                       max(ev.dev) AS dev, bool_or(ev.app) AS app,
                       least(COALESCE(sum(CASE WHEN ev.n = 'heartbeat'
                                               THEN least(greatest(COALESCE((ev.d->>'s')::int, 15), 0), 60) END), 0), 14400) AS secs,
                       count(*) FILTER (WHERE ev.n = 'page_view') AS pv,
                       count(*) FILTER (WHERE ev.n = 'view_item') AS iv,
                       count(*) FILTER (WHERE ev.n = 'add_to_cart') AS adds,
                       count(*) FILTER (WHERE ev.n = 'remove_from_cart') AS rems,
                       count(*) FILTER (WHERE ev.n = 'view_cart') AS carts,
                       count(*) FILTER (WHERE ev.n = 'begin_checkout') AS cos,
                       count(*) FILTER (WHERE ev.n = 'search') AS srch,
                       (array_agg(ev.p ORDER BY ev.ts))[1] AS land
                FROM ev GROUP BY ev.sid),
            src AS (
                SELECT a.*, lower(NULLIF(st.d->>'ref', '')) AS ref, NULLIF(lower(st.d->>'src'), '') AS u_src,
                       NULLIF(lower(st.d->>'med'), '') AS u_med, NULLIF(st.d->>'cmp', '') AS u_cmp,
                       st.d->>'click' AS click, NULLIF(st.d->>'land', '') AS st_land
                FROM agg a LEFT JOIN st ON st.sid = a.sid)
            INSERT INTO site_analytics_session
                (sid, fid, date, start_ts, end_ts, partner_id, dev, app, src_raw, med_raw, cmp_raw, landing,
                 seconds, minutes, page_views, item_views, adds, removes, cart_views, checkouts, searches)
            SELECT s.sid::text, s.fid, %(day)s, s.t0 AT TIME ZONE 'UTC', s.t1 AT TIME ZONE 'UTC', rp.id,
                   CASE WHEN s.dev IN ('m', 't', 'd') THEN s.dev END, COALESCE(s.app, false),
                   left(COALESCE(s.u_src,
                        CASE WHEN s.app THEN 'app'
                             WHEN s.ref IS NULL OR (%(own)s <> '' AND s.ref ~ %(own)s) THEN 'direct'
                             WHEN s.ref ~ '(^|\\.)google\\.' THEN 'google'
                             WHEN s.ref ~ 'facebook|(^|\\.)fb\\.' THEN 'facebook'
                             WHEN s.ref ~ 'instagram' THEN 'instagram'
                             WHEN s.ref ~ 'whatsapp|wa\\.me' THEN 'whatsapp'
                             WHEN s.ref ~ 'tiktok' THEN 'tiktok'
                             ELSE s.ref END), 64),
                   left(COALESCE(s.u_med,
                        CASE WHEN s.click IN ('g', 'f') THEN 'cpc'
                             WHEN s.u_src IS NOT NULL THEN NULL
                             WHEN s.app THEN 'app'
                             WHEN s.ref IS NULL OR (%(own)s <> '' AND s.ref ~ %(own)s) THEN 'direct'
                             WHEN s.ref ~ 'google|bing|yahoo|duckduckgo' THEN 'organic'
                             WHEN s.ref ~ 'facebook|(^|\\.)fb\\.|instagram|tiktok|whatsapp|wa\\.me|(^|\\.)t\\.co$|twitter|(^|\\.)x\\.com$' THEN 'social'
                             ELSE 'referral' END), 64),
                   left(s.u_cmp, 64), left(COALESCE(s.st_land, s.land), 200),
                   s.secs, round(s.secs / 60.0, 1), s.pv, s.iv, s.adds, s.rems, s.carts, s.cos, s.srch
            FROM src s LEFT JOIN res_partner rp ON rp.id = s.mid
            ON CONFLICT (sid) DO NOTHING
        """, {'s0': s0, 's1': s1, 'day': day, 'own': self._own_domains_regex()})
        return cr.rowcount

    def _utm_id(self, model, name, cache):
        if not name:
            return None
        key = (model, name)
        if key not in cache:
            rec = self.env[model].sudo().with_context(active_test=False).search([('name', '=', name)], limit=1)
            if not rec:
                rec = self.env[model].sudo().create({'name': name})
            cache[key] = rec.id
        return cache[key]

    def _map_utm(self, day):
        cr = self.env.cr
        cr.execute("""SELECT DISTINCT src_raw, med_raw, cmp_raw FROM site_analytics_session
                      WHERE date = %s AND source_id IS NULL""", (day,))
        cache = {}
        for src, med, cmp in cr.fetchall():
            cr.execute("""UPDATE site_analytics_session SET source_id = %s, medium_id = %s, campaign_id = %s
                          WHERE date = %s AND src_raw IS NOT DISTINCT FROM %s AND med_raw IS NOT DISTINCT FROM %s
                            AND cmp_raw IS NOT DISTINCT FROM %s""",
                       (self._utm_id('utm.source', src, cache), self._utm_id('utm.medium', med, cache),
                        self._utm_id('utm.campaign', cmp, cache), day, src, med, cmp))

    def _attribute_orders(self, day):
        """Last touch within 7 days -> standard source/medium/campaign of the order, only when empty."""
        s0, s1 = self._bounds(day)
        cr = self.env.cr
        cr.execute("""
            WITH o AS (
                SELECT id, partner_id, date_order FROM sale_order
                WHERE state IN ('sale', 'done') AND date_order >= %(a)s AND date_order < %(b)s),
            pick AS (
                SELECT DISTINCT ON (o.id) o.id AS order_id, s.id AS session_id,
                       s.source_id, s.medium_id, s.campaign_id
                FROM o JOIN site_analytics_session s
                  ON s.partner_id = o.partner_id AND s.start_ts <= o.date_order
                 AND s.start_ts >= o.date_order - interval '7 days'
                ORDER BY o.id, s.start_ts DESC),
            ses AS (
                UPDATE site_analytics_session s SET order_id = pick.order_id
                FROM pick WHERE s.id = pick.session_id RETURNING s.id)
            UPDATE sale_order so SET source_id = pick.source_id,
                   medium_id = COALESCE(so.medium_id, pick.medium_id),
                   campaign_id = COALESCE(so.campaign_id, pick.campaign_id)
            FROM pick
            WHERE so.id = pick.order_id AND so.source_id IS NULL AND pick.source_id IS NOT NULL
        """, {'a': s0.replace(tzinfo=None), 'b': s1.replace(tzinfo=None)})
        return cr.rowcount

    def _build_daily(self, day):
        s0, s1 = self._bounds(day)
        a, b = s0.replace(tzinfo=None), s1.replace(tzinfo=None)
        cr = self.env.cr
        for t in ('site', 'member', 'product', 'search'):
            cr.execute('DELETE FROM site_analytics_daily_%s WHERE date = %%s' % t, (day,))
        cr.execute("""
            INSERT INTO site_analytics_daily_site
                (date, dev, app, source_id, medium_id, campaign_id, visitors, members, sessions, seconds, minutes,
                 page_views, item_views, adds, removes, cart_views, checkouts, searches, orders, revenue)
            SELECT %(day)s, s.dev, s.app, s.source_id, s.medium_id, s.campaign_id,
                   count(DISTINCT s.fid), count(DISTINCT s.partner_id), count(*), sum(s.seconds), round(sum(s.seconds) / 60.0, 1),
                   sum(s.page_views), sum(s.item_views), sum(s.adds), sum(s.removes), sum(s.cart_views),
                   count(*) FILTER (WHERE s.checkouts > 0), sum(s.searches),
                   count(s.order_id), COALESCE(sum(so.amount_total), 0)
            FROM site_analytics_session s LEFT JOIN sale_order so ON so.id = s.order_id
            WHERE s.date = %(day)s
            GROUP BY s.dev, s.app, s.source_id, s.medium_id, s.campaign_id
        """, {'day': day})
        cr.execute("""
            INSERT INTO site_analytics_daily_member
                (date, partner_id, sessions, seconds, minutes, page_views, item_views, adds, checkouts, orders, revenue)
            SELECT %(day)s, x.p, sum(x.ss), sum(x.sec), round(sum(x.sec) / 60.0, 1), sum(x.pv), sum(x.iv), sum(x.ad),
                   sum(x.co), sum(x.ord), sum(x.rev)
            FROM (
                SELECT partner_id AS p, count(*) AS ss, sum(seconds) AS sec, sum(page_views) AS pv, sum(item_views) AS iv,
                       sum(adds) AS ad, count(*) FILTER (WHERE checkouts > 0) AS co, 0 AS ord, 0 AS rev
                FROM site_analytics_session WHERE date = %(day)s AND partner_id IS NOT NULL GROUP BY partner_id
                UNION ALL
                SELECT partner_id, 0, 0, 0, 0, 0, 0, count(*), sum(amount_total)
                FROM sale_order WHERE state IN ('sale', 'done') AND date_order >= %(a)s AND date_order < %(b)s
                GROUP BY partner_id
            ) x JOIN res_partner rp ON rp.id = x.p
            GROUP BY x.p
        """, {'day': day, 'a': a, 'b': b})
        cr.execute("""
            INSERT INTO site_analytics_daily_product (date, product_id, views, adds, removes, sold_qty, sold_amount)
            SELECT %(day)s, x.pid, sum(x.v), sum(x.ad), sum(x.rm), sum(x.q), sum(x.amt)
            FROM (
                SELECT pid, count(*) FILTER (WHERE n = 'view_item') AS v, count(*) FILTER (WHERE n = 'add_to_cart') AS ad,
                       count(*) FILTER (WHERE n = 'remove_from_cart') AS rm, 0 AS q, 0 AS amt
                FROM site_analytics_event
                WHERE ts >= %(s0)s AND ts < %(s1)s AND pid IS NOT NULL AND n IN ('view_item', 'add_to_cart', 'remove_from_cart')
                GROUP BY pid
                UNION ALL
                SELECT l.product_id, 0, 0, 0, sum(l.product_uom_qty), sum(l.price_total)
                FROM sale_order_line l JOIN sale_order so ON so.id = l.order_id
                WHERE so.state IN ('sale', 'done') AND so.date_order >= %(a)s AND so.date_order < %(b)s
                  AND l.product_id IS NOT NULL AND l.display_type IS NULL
                GROUP BY l.product_id
            ) x JOIN product_product pp ON pp.id = x.pid
            GROUP BY x.pid
        """, {'day': day, 's0': s0, 's1': s1, 'a': a, 'b': b})
        cr.execute("""
            INSERT INTO site_analytics_daily_search (date, term, searches, zero_results)
            SELECT %(day)s, left(lower(trim(d->>'term')), 100), count(*), count(*) FILTER (WHERE d->>'results' = '0')
            FROM site_analytics_event
            WHERE ts >= %(s0)s AND ts < %(s1)s AND n = 'search' AND COALESCE(trim(d->>'term'), '') <> ''
            GROUP BY 2
        """, {'day': day, 's0': s0, 's1': s1})

    @api.model
    def rollup_day(self, day):
        if isinstance(day, str):
            day = fields.Date.from_string(day)
        n = self._build_sessions(day)
        self._map_utm(day)
        self._attribute_orders(day)
        self._build_daily(day)
        _logger.info('site_app_analytics: rollup %s: %s sessions', day, n)
        return n

    @api.model
    def _cron_nightly(self):
        self._ensure_partitions()
        today = self._today()
        for k in (3, 2, 1):
            self.rollup_day(today - timedelta(days=k))
            self.env.cr.commit()
        self._drop_old_partitions()
        self._size_guard()

    @api.model
    def action_refresh_today(self):
        """Menu «Refresh now»: yesterday + today so far."""
        self._ensure_partitions()
        today = self._today()
        self.rollup_day(today - timedelta(days=1))
        self.rollup_day(today)
        return {'type': 'ir.actions.client', 'tag': 'reload'}
