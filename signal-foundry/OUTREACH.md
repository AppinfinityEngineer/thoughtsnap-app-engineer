# Production pilot

The customer product is email. `/admin` is staff-only. No customer account or payment flow is added.

## Import the first real batch

Use `data/prospects_first_batch.csv`, which intentionally contains a header only:

```csv
company_name,company_number,website,email,coverage_regions,source_url,service_categories,notes
```

The first six columns are required; `service_categories` and `notes` are optional. Separate regions and category codes within a cell with semicolons. Category codes: `all`, `commercial`, `education`, `healthcare`, `windows`, `specialist`, `hospitality`, `janitorial`, `facilities`. Do not import example companies into production. Imported records start unapproved. A source URL and explicit evidence of corporate status and inbox ownership are required before approval.

In Prospects, confirm coverage and services, run matching, and verify the company. Companies House uses `COMPANIES_HOUSE_API_KEY` when configured and caches successful checks for 24 hours. If unavailable, an administrator must explicitly record independent corporate evidence. Registry verification never automatically approves outreach. Named addresses, uncertain/unincorporated businesses and suppressed recipients cannot be sent this release.

Open campaign `2026-12-05_Cleaning_Founding_Pilot_01`, refresh candidates, review the actual notice and proof-first copy, manually approve the prospect and approve selected messages. A changed/expired notice or changed preferences invalidates message approval. Proof-first is the default; the original introductory template remains available as a secondary choice.

## Enable the Microsoft 365 sender

Railway's free hosting blocks SMTP. Set these service variables for HTTPS Microsoft Graph sending:

```dotenv
EMAIL_PROVIDER=graph
GRAPH_TENANT_ID=<Microsoft Entra tenant ID>
GRAPH_CLIENT_ID=<application client ID>
GRAPH_CLIENT_SECRET=<application secret VALUE>
SMTP_FROM_EMAIL=hello@thoughtsnaplabs.com
SMTP_FROM_NAME=Thought Snap Labs | TenderSignal
OUTREACH_TEST_EMAIL=hello@thoughtsnaplabs.com
SEND_ENABLED=false
CUSTOMER_DIGEST_SEND_ENABLED=false
OUTREACH_MAX_PER_RUN=20
MIN_OUTREACH_DAYS_TO_DEADLINE=7
```

`OUTREACH_TEST_EMAIL` can be omitted to use the sender address. Store credentials only in Railway secret settings. Grant the application Microsoft Graph `Mail.Send` with administrator consent and restrict its mailbox access to the intended sender using Microsoft-supported mailbox scoping. See [Graph sendMail](https://learn.microsoft.com/en-us/graph/api/user-sendmail?view=graph-rest-1.0) and [mail permission scoping](https://learn.microsoft.com/en-us/graph/permissions-reference#mail-send). Do not put the hosted admin password in GitHub Actions.

From the campaign, run the explicit production internal test. This operation sends only to the configured internal address while the prospect-send switch stays off. It requires a real live qualifying tender, uses the real proof-first template and unsubscribe link, and checks the public privacy/unsubscribe routes. A successful provider response records `TEST_SEND_PASS`; acceptance does not establish inbox delivery. A passed or uncertain attempt is not repeated automatically. Missing configuration records `TEST_SEND_FAIL` without transmission. Changes to provider credentials, sender, test recipient, public URL or template require a new gate result.

Only after the test passes, set `SEND_ENABLED=true`, deploy the variable change, and use **Send approved**. Customer recurring digests remain separately disabled until `CUSTOMER_DIGEST_SEND_ENABLED=true`. The first pilot campaign has a durable maximum of 20 attempts, including uncertain attempts. There is also a database uniqueness constraint against sending one prospect the same opportunity through two campaigns. `SENDING` or `UNKNOWN` outcomes must be reconciled with the provider; do not blindly retry them.

The weekday GitHub Actions refresh is a separate process. To activate paid recurring email there later, also configure repository secrets `TENDERSIGNAL_GRAPH_TENANT_ID`, `TENDERSIGNAL_GRAPH_CLIENT_ID`, `TENDERSIGNAL_GRAPH_CLIENT_SECRET` and variables `TENDERSIGNAL_EMAIL_PROVIDER=graph`, `TENDERSIGNAL_SEND_ENABLED=true`, `TENDERSIGNAL_CUSTOMER_DIGEST_SEND_ENABLED=true`. Keep them disabled during this first outreach pilot. For an agreed paid customer, turn off the Customer's trial flag and enable its digest with the requested frequency; no payment is taken by this application.

SMTP remains supported for environments that allow it. Its settings are `EMAIL_PROVIDER=smtp`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_SECURITY`, and the same sender/test variables. Do not enable SMTP on this free Railway host.

## Free requests and recurring digests

Landing-page requests preserve service and size preferences. In **Free-match requests**, create a trial profile, preview up to three qualifying opportunities, approve the exact preview, then send. No weak matches are added to reach three. Trial profiles do not receive recurring digests or become paid customers automatically. A proof-first opportunity already sent to that address is excluded from its free/customer digest; an initial cold example leaves up to two free matches.

Canonical opportunities use source/OCID identities, buyer plus explicit procurement reference where available, and a conservative cross-source fingerprint. Distinct lots remain separate. Raw releases, old matches and old delivery claims are retained. Canonical customer matches are unique by customer and opportunity; current data updates the existing recommendation. Exact delivery postcodes take precedence over broad procurement tags; unknown geography earns no points. The offline location map is intentionally conservative and is not an exhaustive postcode directory.

Marketing suppression always takes priority and is checked again immediately before provider handoff. Use **Replied no** for objections. The anonymous unsubscribe endpoint accepts GET and one-click POST. Internal-test tokens record a route check; real prospect tokens immediately add permanent marketing suppression. No tracking pixels are used. See the [ICO's business-to-business guidance](https://ico.org.uk/for-organisations/direct-marketing-and-privacy-and-electronic-communications/business-to-business-marketing/); this release does not claim compliance certification.
