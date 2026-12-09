-- User email addresses are stored in lower case (and trimmed) from now on.
-- Converts existing addresses. An address is left as it is if another account
-- already has the same address in another case - merge those by hand.
-- The same is done automatically by tools/apply_schema_updates.py.
-- Safe to run more than once.
UPDATE users u
   SET email = lower(trim(u.email))
 WHERE u.email <> lower(trim(u.email))
   AND NOT EXISTS (
         SELECT 1 FROM users o
          WHERE o.id <> u.id
            AND lower(trim(o.email)) = lower(trim(u.email))
       );

-- Lists the accounts that could not be converted (same address, different case)
SELECT id, email, last_name, first_name, login_count
  FROM users
 WHERE lower(trim(email)) IN (
         SELECT lower(trim(email)) FROM users GROUP BY lower(trim(email)) HAVING count(*) > 1
       )
 ORDER BY lower(trim(email)), id;
