RAW_DDL = [
    """CREATE TABLE IF NOT EXISTS site_analytics_event (
           id bigserial,
           ts timestamptz NOT NULL,
           fid uuid NOT NULL,
           sid uuid NOT NULL,
           partner_id integer,
           n varchar(24) NOT NULL,
           p varchar(200),
           pid integer,
           value numeric(12,2),
           qty integer,
           d jsonb,
           dev char(1),
           app boolean NOT NULL DEFAULT false,
           PRIMARY KEY (id, ts)
       ) PARTITION BY RANGE (ts)""",
    "CREATE INDEX IF NOT EXISTS site_analytics_event_ts ON site_analytics_event (ts)",
    "CREATE INDEX IF NOT EXISTS site_analytics_event_sid ON site_analytics_event (sid)",
    "CREATE INDEX IF NOT EXISTS site_analytics_event_partner ON site_analytics_event (partner_id, ts) WHERE partner_id IS NOT NULL",
    """CREATE TABLE IF NOT EXISTS site_analytics_visitor (
           fid uuid PRIMARY KEY,
           first_ts timestamptz NOT NULL,
           last_ts timestamptz NOT NULL,
           partner_id integer,
           linked_ts timestamptz
       )""",
    "CREATE INDEX IF NOT EXISTS site_analytics_visitor_partner ON site_analytics_visitor (partner_id) WHERE partner_id IS NOT NULL",
]


def post_init_hook(env):
    for sql in RAW_DDL:
        env.cr.execute(sql)
    env['site.analytics.service']._ensure_partitions()


def uninstall_hook(env):
    # raw data belongs to this module only; nothing else reads it
    env.cr.execute("DROP TABLE IF EXISTS site_analytics_event CASCADE")
    env.cr.execute("DROP TABLE IF EXISTS site_analytics_visitor")
