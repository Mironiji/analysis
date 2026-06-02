/*
metrics.sql

SQL-запросы для продуктового анализа Avito-like классифайда.

Предполагается, что CSV загружены в таблицы:
- users
- listings
- events
- contacts
- transactions

Основная воронка:
view_listing -> add_to_favorite -> contact_seller -> deal_completed
*/

-- 1. Количество событий по этапам воронки
SELECT
    event_type,
    COUNT(*) AS events_count,
    COUNT(DISTINCT user_id) AS users_count
FROM events
GROUP BY event_type
ORDER BY
    CASE event_type
        WHEN 'view_listing' THEN 1
        WHEN 'add_to_favorite' THEN 2
        WHEN 'contact_seller' THEN 3
        WHEN 'deal_completed' THEN 4
    END;


-- 2. Воронка по уникальным пользователям
WITH funnel AS (
    SELECT
        COUNT(DISTINCT CASE WHEN event_type = 'view_listing' THEN user_id END) AS view_users,
        COUNT(DISTINCT CASE WHEN event_type = 'add_to_favorite' THEN user_id END) AS favorite_users,
        COUNT(DISTINCT CASE WHEN event_type = 'contact_seller' THEN user_id END) AS contact_users,
        COUNT(DISTINCT CASE WHEN event_type = 'deal_completed' THEN user_id END) AS deal_users
    FROM events
)
SELECT
    view_users,
    favorite_users,
    contact_users,
    deal_users,
    favorite_users::numeric / NULLIF(view_users, 0) AS view_to_favorite_cr,
    contact_users::numeric / NULLIF(view_users, 0) AS view_to_contact_cr,
    deal_users::numeric / NULLIF(view_users, 0) AS view_to_deal_cr
FROM funnel;


-- 3. Конверсия из просмотра в контакт по категориям
WITH views AS (
    SELECT DISTINCT user_id, listing_id, experiment_group, category, device
    FROM events
    WHERE event_type = 'view_listing'
),
contacts AS (
    SELECT DISTINCT user_id, listing_id, experiment_group
    FROM events
    WHERE event_type = 'contact_seller'
)
SELECT
    v.category,
    COUNT(*) AS listing_views,
    COUNT(c.user_id) AS contacts,
    COUNT(c.user_id)::numeric / NULLIF(COUNT(*), 0) AS contact_conversion
FROM views v
LEFT JOIN contacts c
    ON v.user_id = c.user_id
   AND v.listing_id = c.listing_id
   AND v.experiment_group = c.experiment_group
GROUP BY v.category
ORDER BY contact_conversion DESC;


-- 4. Конверсия по устройствам
WITH views AS (
    SELECT DISTINCT user_id, listing_id, experiment_group, device
    FROM events
    WHERE event_type = 'view_listing'
),
contacts AS (
    SELECT DISTINCT user_id, listing_id, experiment_group
    FROM events
    WHERE event_type = 'contact_seller'
)
SELECT
    v.device,
    COUNT(*) AS listing_views,
    COUNT(c.user_id) AS contacts,
    COUNT(c.user_id)::numeric / NULLIF(COUNT(*), 0) AS contact_conversion
FROM views v
LEFT JOIN contacts c
    ON v.user_id = c.user_id
   AND v.listing_id = c.listing_id
   AND v.experiment_group = c.experiment_group
GROUP BY v.device
ORDER BY contact_conversion DESC;


-- 5. A/B-тест: contact conversion
WITH views AS (
    SELECT DISTINCT user_id, listing_id, experiment_group
    FROM events
    WHERE event_type = 'view_listing'
),
contacts AS (
    SELECT DISTINCT user_id, listing_id, experiment_group
    FROM events
    WHERE event_type = 'contact_seller'
)
SELECT
    v.experiment_group,
    COUNT(*) AS views,
    COUNT(c.user_id) AS contacts,
    COUNT(c.user_id)::numeric / NULLIF(COUNT(*), 0) AS contact_conversion
FROM views v
LEFT JOIN contacts c
    ON v.user_id = c.user_id
   AND v.listing_id = c.listing_id
   AND v.experiment_group = c.experiment_group
GROUP BY v.experiment_group
ORDER BY v.experiment_group;


-- 6. Дневная динамика view-to-contact conversion
WITH daily_views AS (
    SELECT
        DATE(event_time) AS dt,
        COUNT(*) AS views
    FROM events
    WHERE event_type = 'view_listing'
    GROUP BY DATE(event_time)
),
daily_contacts AS (
    SELECT
        DATE(event_time) AS dt,
        COUNT(*) AS contacts
    FROM events
    WHERE event_type = 'contact_seller'
    GROUP BY DATE(event_time)
)
SELECT
    v.dt,
    v.views,
    COALESCE(c.contacts, 0) AS contacts,
    COALESCE(c.contacts, 0)::numeric / NULLIF(v.views, 0) AS view_to_contact_rate
FROM daily_views v
LEFT JOIN daily_contacts c
    ON v.dt = c.dt
ORDER BY v.dt;


-- 7. Retention продавцов: вернулся ли продавец с новым объявлением в следующем месяце
WITH seller_months AS (
    SELECT DISTINCT
        seller_id,
        DATE_TRUNC('month', created_at) AS month
    FROM listings
),
seller_retention AS (
    SELECT
        sm.seller_id,
        sm.month,
        CASE WHEN next_sm.seller_id IS NOT NULL THEN 1 ELSE 0 END AS retained_next_month
    FROM seller_months sm
    LEFT JOIN seller_months next_sm
        ON sm.seller_id = next_sm.seller_id
       AND next_sm.month = sm.month + INTERVAL '1 month'
)
SELECT
    month,
    COUNT(*) AS active_sellers,
    AVG(retained_next_month) AS next_month_retention
FROM seller_retention
GROUP BY month
ORDER BY month;


-- 8. Пример оконной функции: топ категорий по конверсии в каждом городе
WITH views AS (
    SELECT DISTINCT user_id, listing_id, experiment_group, city, category
    FROM events
    WHERE event_type = 'view_listing'
),
contacts AS (
    SELECT DISTINCT user_id, listing_id, experiment_group
    FROM events
    WHERE event_type = 'contact_seller'
),
category_city_metrics AS (
    SELECT
        v.city,
        v.category,
        COUNT(*) AS views,
        COUNT(c.user_id) AS contacts,
        COUNT(c.user_id)::numeric / NULLIF(COUNT(*), 0) AS contact_conversion
    FROM views v
    LEFT JOIN contacts c
        ON v.user_id = c.user_id
       AND v.listing_id = c.listing_id
       AND v.experiment_group = c.experiment_group
    GROUP BY v.city, v.category
),
ranked AS (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY city
            ORDER BY contact_conversion DESC
        ) AS rn
    FROM category_city_metrics
)
SELECT *
FROM ranked
WHERE rn <= 3
ORDER BY city, rn;


-- 9. Индексы, которые могли бы ускорить такие запросы в PostgreSQL
CREATE INDEX IF NOT EXISTS idx_events_event_type_time
    ON events(event_type, event_time);

CREATE INDEX IF NOT EXISTS idx_events_user_listing_group
    ON events(user_id, listing_id, experiment_group);

CREATE INDEX IF NOT EXISTS idx_events_category_device
    ON events(category, device);

CREATE INDEX IF NOT EXISTS idx_listings_seller_created_at
    ON listings(seller_id, created_at);
