# ADR 0002: One self-referencing `locations` table keyed by LGD code
Status: accepted. States differ in names and depth (Prakhand, Taluka, Mandal), so one table with `level`, `local_label`, an
`ltree` path and denormalised `state_id/district_id/block_id` replaces eight tables. Posts and issues copy their ancestor ids
so area filters are indexed lookups. Boundary polygons are optional because many villages and wards have no public polygon.
Consequence: level-specific rules live in the service layer and in CHECK constraints, not in table shape.
