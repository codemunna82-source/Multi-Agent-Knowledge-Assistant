# ADR 0003: Enums stored as VARCHAR with CHECK constraints
Status: accepted. Adding a value to a native PostgreSQL enum needs ALTER TYPE and is awkward inside migrations. VARCHAR plus
a CHECK constraint keeps the database strict and makes adding a status a normal migration.
