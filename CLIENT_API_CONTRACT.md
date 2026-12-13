# AMVGG public API — schema 3.0, Ride Potion only

- `currency`: {"base":"Ride Potion","units_per_ride_potion":{"Ride Potion":1}}.
- `base_value` / `forms[form]`: original per-item displayed RP prices. Never add these rounded display values for an offer total.
- `ride_potion_calculation_value` / `ride_potion_calculation_forms[form]`: unrounded RP numbers.
- `ride_potion_calculation_value_decimal` / `ride_potion_calculation_forms_decimal[form]`: exact RP decimal strings from the source Number's round-trip decimal and source scale.
- `calculation.source_scale`: original calculation factor. To reproduce original browser aggregation, divide each exact RP decimal by that scale using exact decimal arithmetic, convert the quotient to IEEE-754 Number once, sum in original selection order, multiply once by scale, then apply the RP display formatter. Do not use rounded RP or binary division of an already-rounded Number to recover source operands. No additional user-facing currency is exported.
- Formatter: if 0 < x < 0.025, use min(6,max(2,ceil(-log10(x))+1)) decimal places with Number.toFixed; otherwise Number((Math.round(x*20)/20).toFixed(2)).

Retain category, ID, twelve forms, provenance, demand, timestamps, ambiguity controls and crosswalk. Unknown is not zero. Never substitute a different form or provider. Percent and W/F/L thresholds are not independently verified original UI behavior.

Conditional requests: use ETag with a cached complete body; 304 reuses body and updates freshness metadata; reject rollback and do not treat stale as fresh. API-key authentication is unchanged. Schema 2.1 clients must migrate. The Worker accepts legacy data during migration, but does not roll back to legacy after schema 3.0 is accepted. The internal capture and original oracle are retained for independent verification.
