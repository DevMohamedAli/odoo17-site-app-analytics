# Site and App Analytics

Odoo 17 module. First-party analytics for a shop whose website or mobile app is separate from Odoo (headless).
Your website backend writes raw events into PostgreSQL; every night Odoo turns them into visits and small daily
summaries that you read with Odoo's own pivot, graph and list views, utm records and the Dashboards app.

## What it does

- On install it creates the raw table `site_analytics_event` (partitioned by month) and `site_analytics_visitor`.
  Your backend is the only writer (plain SQL `INSERT`); Odoo never exposes them over HTTP.
- A nightly job (00:30 UTC) for the last 3 days:
  - builds **visits** (`site.analytics.session`) from the events of each session: time on the site from heartbeats
    (at most 60 s per beat, 4 h per visit), page and product views, cart adds and removes, checkout, searches,
    landing page, device, app or web;
  - works out the source and medium from utm parameters, the ad click id or the referrer (google, facebook,
    instagram, whatsapp, tiktok, organic, social, referral, direct) and links them to standard `utm.source`,
    `utm.medium`, `utm.campaign` records (created when missing);
  - gives each confirmed order the last visit of the same customer in the 7 days before it, and fills the order's
    source / medium / campaign **only when they are empty**;
  - writes daily summaries per site segment, member, product and search term;
  - creates the next months' partitions, drops raw months older than the retention, and pauses heartbeats when the
    raw table passes a size cap (resumes under 80 %).
- Two live lists: members whose time on the site in the last 30 days fell under half of the 30 days before, and
  abandoned carts (signed-in visits of the last 7 days with cart adds and no confirmed order since).
- A smart button on the contact form: minutes on the site in the last 30 days, opening the member's daily activity.

## Features

- Menus: Overview (site activity, purchase funnel, sales by source, Dashboards), Members (activity, falling activity,
  abandoned carts, visits), Products and search, Links and campaigns (Link Tracker short links and QR, utm).
- «Refresh the figures now» (managers): yesterday and today so far.
- Two groups: **User** (read) and **Administrator** (also refresh).

## Screenshots

![Site activity](site_app_analytics/static/description/screenshot_1.png)
![Purchase funnel](site_app_analytics/static/description/screenshot_2.png)
![Member activity](site_app_analytics/static/description/screenshot_3.png)

## Installation

1. Put the folder `site_app_analytics` in your addons path.
2. Update the apps list and install **Site and App Analytics**.
3. Give users a role in **Settings > Users** (category «Site analytics»).

## Configuration

System parameters (**Settings > Technical > System Parameters**):

| Key | Default | Meaning |
|---|---|---|
| `site_app_analytics.raw_months` | 13 | Months of raw events kept |
| `site_app_analytics.max_raw_gb` | 5 | Size cap of the raw table in GB |
| `site_app_analytics.heartbeat_paused` | 0 | Set to 1 by Odoo when the cap is passed; your website should stop sending heartbeats while it is 1 |
| `site_app_analytics.own_domains` | *(empty)* | Comma-separated domains of your own site (e.g. `shop.example.com`). A referrer on them counts as a direct visit. |
| `site_app_analytics.raw_mb` | - | Written by Odoo: current size of the raw table in MB |

### Writing events

`site_analytics_event` columns: `ts` (timestamptz), `fid` (uuid of the browser / device), `sid` (uuid of the visit),
`partner_id` (contact id when signed in), `n` (event name), `p` (page path), `pid` (product.product id), `value`,
`qty`, `d` (jsonb details), `dev` (`m` mobile, `t` tablet, `d` desktop), `app` (boolean).

Event names read by the rollup: `session_start` (`d`: `ref` referrer host, `src`, `med`, `cmp` utm values, `click`
`g`/`f` for an ad click, `land` landing page), `page_view`, `view_item`, `add_to_cart`, `remove_from_cart`,
`view_cart`, `begin_checkout`, `search` (`d`: `term`, `results`), `heartbeat` (`d`: `s` seconds since the last one).
`site_analytics_visitor` (`fid`, `first_ts`, `last_ts`, `partner_id`, `linked_ts`) links an anonymous device to a
contact once it signs in, so its earlier visits count for that member.

## Usage

Open **Site analytics**. Use the date filters, group by source, medium, campaign or device, and switch between pivot,
graph and list. Add the pivots to a spreadsheet dashboard from the Dashboards app.

## Dependencies

Odoo 17 Community: `sale`, `utm`, `product`, `link_tracker`, `spreadsheet_dashboard`. PostgreSQL 12 or later
(declarative partitioning).

## Known limitations

- Days and month partitions follow the time zone Africa/Tripoli (UTC+2, no daylight saving), set in
  `models/analytics_service.py` (`TZ`) and in the partition bounds (`+02`).
- The module has no tracking script and no HTTP endpoint: your website backend writes the events.
- Uninstalling drops the raw tables and their data.

## License

LGPL-3. See <https://www.gnu.org/licenses/lgpl-3.0.html>.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## Author

Mohamed Ali Abohsan

---

<div dir="rtl">

# تحليلات الموقع والتطبيق

وحدة لأودو 17. تحليلات من مصدرك أنت لمتجر يعمل موقعه أو تطبيقه بشكل منفصل عن أودو. يكتب خادم موقعك الأحداث الخام في PostgreSQL، وكل ليلة يحوّلها أودو إلى زيارات وملخصات يومية تقرؤها بأدوات أودو نفسها: الجداول المحورية والرسوم والقوائم وسجلات utm ولوحات المعلومات.

## ماذا تفعل

- عند التثبيت تُنشأ الجداول الخام `site_analytics_event` (مقسمة حسب الشهر) و`site_analytics_visitor`. خادم موقعك هو الوحيد الذي يكتب فيها.
- مهمة ليلية لآخر 3 أيام: تبني الزيارات، وتحدد المصدر والوسيط، وتربطها بسجلات utm، وتنسب كل طلب مؤكد لآخر زيارة للعميل نفسه خلال 7 أيام وتملأ مصدر الطلب إن كان فارغًا فقط، وتكتب الملخصات اليومية، وتحذف الأشهر القديمة، وتوقف نبضات الوقت إذا تجاوز الجدول الحد.
- قائمتان: الأعضاء الذين انخفض وقتهم في الموقع إلى أقل من النصف، والسلات المتروكة.
- زر في بطاقة جهة الاتصال يعرض دقائقها في الموقع خلال 30 يومًا.

## صور الشاشة

![نشاط الموقع](site_app_analytics/static/description/screenshot_1.png)
![مسار الشراء](site_app_analytics/static/description/screenshot_2.png)
![نشاط الأعضاء](site_app_analytics/static/description/screenshot_3.png)

## الإعداد

معاملات النظام: مدة الاحتفاظ بالأحداث الخام بالأشهر، والحد الأقصى للحجم بالجيجابايت، ومفتاح إيقاف النبضات، ونطاقات موقعك (`site_app_analytics.own_domains`، فارغ افتراضيًا). وصف أعمدة جدول الأحداث وأسمائها في القسم الإنجليزي.

## الاستخدام

افتح **تحليلات الموقع**، واستعمل فلاتر التاريخ والتجميع حسب المصدر أو الحملة أو الجهاز.

## الاعتماديات

أودو 17 المجتمعي: `sale` و`utm` و`product` و`link_tracker` و`spreadsheet_dashboard`.

## قيود معروفة

- الأيام وأقسام الأشهر بتوقيت طرابلس (UTC+2).
- لا تحتوي الوحدة على سكربت تتبع ولا على نقطة HTTP؛ خادم موقعك يكتب الأحداث.
- إلغاء التثبيت يحذف الجداول الخام وبياناتها.

## الترخيص

LGPL-3.

## المساهمة

راجع [CONTRIBUTING.md](CONTRIBUTING.md).

## المؤلف

محمد علي أبوحصان

</div>

---

<sub>Icon based on [Lucide](https://lucide.dev) (ISC licence). Odoo is a trademark of Odoo S.A.; this module is not affiliated with Odoo S.A.</sub>
