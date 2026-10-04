-- ============================================================
-- Populate products.image_url and products.description
--
-- The Instacart CSVs carry only product_name/aisle_id/department_id, so both
-- columns land NULL after seeding. image_url points at the backend's generated
-- SVG endpoint (app/services/product_image.py); descriptions are composed from
-- the product's aisle and department. Deterministic and re-runnable.
-- ============================================================

WITH labelled AS (
    SELECT
        p.product_id,
        p.product_name,
        NULLIF(NULLIF(LOWER(d.department), 'missing'), 'other') AS dept,
        NULLIF(NULLIF(LOWER(a.aisle), 'missing'), 'other')      AS aisle
    FROM products p
    LEFT JOIN departments d ON d.department_id = p.department_id
    LEFT JOIN aisles      a ON a.aisle_id      = p.aisle_id
)
UPDATE products p
SET
    image_url = '/api/products/' || p.product_id || '/image',
    description =
        l.product_name
        || ' — '
        || CASE l.product_id % 4
               WHEN 0 THEN 'an everyday favourite in our catalog.'
               WHEN 1 THEN 'a reliable pick for the weekly shop.'
               WHEN 2 THEN 'one of our most-added items.'
               ELSE        'a quality choice at a fair price.'
           END
        || CASE
               WHEN l.aisle IS NOT NULL AND l.dept IS NOT NULL
                   THEN ' Found in the ' || l.aisle || ' aisle of our ' || l.dept || ' department.'
               WHEN l.aisle IS NOT NULL THEN ' Found in the ' || l.aisle || ' aisle.'
               WHEN l.dept  IS NOT NULL THEN ' Part of our ' || l.dept || ' department.'
               ELSE ''
           END
        || CASE l.product_id % 3
               WHEN 0 THEN ' Quality-checked before dispatch, with free returns within 30 days.'
               WHEN 1 THEN ' Stocked fresh and dispatched the same day you order.'
               ELSE        ' Backed by our satisfaction guarantee on every order.'
           END,
    updated_at = NOW()
FROM labelled l
WHERE l.product_id = p.product_id;
