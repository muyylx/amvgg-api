# AMVGG — Ride Potion only (schema 3.0)

[Public values.json](https://raw.githubusercontent.com/muyylx/amvgg-api/main/values.json) exports only Ride Potion. All IDs, categories, twelve pet forms and source metadata are retained. `base_value` and `forms` are the original per-item displayed RP prices. The `ride_potion_calculation_*` fields contain unrounded RP prices, and corresponding `*_decimal` strings retain exact decimal values.

Do not sum displayed per-item prices. For original calculator order, recover each source Number by exact decimal division of the corresponding RP decimal by `calculation.source_scale`, sum those Numbers in selection order, multiply once by the scale and apply the original RP formatter. The scale is calculation metadata, not a selectable currency. See CLIENT_API_CONTRACT.md.

The original source capture is retained under `.verification/source-values.json` solely for comparison, anomaly checks and the original-calculator oracle. It is not the public API catalogue. The scheduled workflow validates the capture, runs the original oracle, projects the RP-only catalogue, verifies Worker response bytes and commits all files together.

Manual collection: `python3 scraper.py` then `node publish_rp.mjs`. Publication should use the full verification workflow.
