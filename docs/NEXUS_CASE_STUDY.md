# NEXUS | Enterprise AI workflow platform

NEXUS is a portfolio prototype that combines local language models with Python business rules, PostgreSQL and human approval. A finance workflow illustrates why those boundaries matter.

## A failure that changed the design

In a development run, the model returned AED 350,000 in the expenses field but wrote a malformed amount in its narrative. Another run failed validation because the model changed the submitted expenses. The approval step blocked that result.

I moved financial calculations and observations into Python using Decimal and narrowed the model's job to qualitative recommendations. In a subsequent run, AED 850,000 revenue and AED 595,000 expenses produced AED 255,000 profit and a 30% margin. The task reached the human approval queue. The numerical checks covered the calculations. A reviewer still had to assess the recommendations.

## Monitoring demo

Open [the offline security overview](NEXUS_Security_Demo.html). Select **Sign-in spike** to see why 12 failed attempts out of 20 trigger review. Switch to **Service disruption** to see server errors prioritized, then **No events** to see how missing evidence differs from a measured zero failure rate.

The demonstration uses synthetic inputs and the same Python rules as the API. The API aggregates audit records for a rolling 15-minute window and returns counts and review suggestions. It does not export raw logs. The thresholds are examples and require calibration using representative traffic. The rules cannot identify an attacker, and missing audit records can distort counts.

## Reproduce from the backend folder

```powershell
python -m unittest discover -s tests -p test_security_indicators.py
python build_security_demo.py
python -m pytest tests/test_security_indicators_api.py -q
```

The API checks require the NEXUS authentication fixtures and PostgreSQL audit schema. Use a development database. They exercise anonymous access, four non-admin roles and exact window boundaries using a simulated clock. The API tests use a test identity override and do not validate JWT issuance.

## Portfolio evidence

Show the offline demo, the finance example and an actual test run. Keep tokens, credentials, database dumps, private invoices and raw audit events out of public screenshots. Report only results you reproduced locally.
