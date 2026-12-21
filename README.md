# RolloverForge
Run `python run_monthly.py` and enter the actual monthly expiry trading date as DD-MM-YYYY.

The first integrated version downloads, extracts and cleans:
- FO Market Activity (not FO UDiFF Bhavcopy)
- CM UDiFF Common Bhavcopy Final
- CM Bhavcopy PR archive for index data

Important: NSE's report API is undocumented and its archive selectors may change.
The selectors are centralized in `config/source_config.py`. Inspect real downloaded
CSV schemas before trusting the cleaners. The FO cleaner intentionally fails visibly
if the Market Activity CSV schema differs from the configured aliases.

Master updates are disabled by default. Do not enable until trade-date identity,
cleaned schemas, master keys and historical upsert behaviour are verified.
TGT, RANK, support/resistance and rollover percentage formula definitions remain
unconfirmed and are therefore not fabricated in the report-column helpers.
