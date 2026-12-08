# Adapty Autopilot — New campaigns by role

Opened from `references/autopilot-readiness.md`, `## When no campaign fits`. Creating campaigns is
a write with its own plan and yes; the plan shows the whole structure, the count of negative
keywords and the campaigns they come from. Say first that budget decisions on new campaigns take
longer: they enter the budget calculation no earlier than the first Monday review 10 days after the
start, and budget moves begin after 6 paying users.

## Structure, per country

**Propose all four roles by default, as the dashboard setup builds them:** Generic, Competitor,
Brand and Discovery. Leave out only a role the country already has a running campaign for, and name
the one left out and why. **Generic and Competitor always sit in separate campaigns.** Set the
campaign type on each campaign in the same structure.

- **Generic:** three ad groups by meaning, all exact match: High Intent, Mid Intent, Category.
- **Competitor:** one ad group per competitor, exact match.
- **Brand:** the app's own names, exact match.
- **No broad match outside Discovery.** An active broad keyword makes a Generic or Competitor
  campaign mixed (`mixed_roles` with `broad_keywords` in `candidates`).
- **Discovery:** two ad groups. One with Search Match on and no keywords. One with Search Match off
  and up to 15 broad match terms (high-intent generic terms; with none, only the Search Match ad
  group is created). At campaign level Discovery also gets, as exact match negative keywords, every
  keyword of the country's Brand, Generic and Competitor campaigns: those in the structure being
  created and those the app already has there. So Discovery does not compete with campaigns already
  bidding on those terms and spends only on terms nobody bids on. A term may be a broad keyword and
  an exact negative in Discovery at once; that is right: the exact query goes to the campaign that
  owns the keyword, Discovery keeps the variations.
- Separate campaigns give the budget at least two to move between and keep roles apart.
- **Campaigns are created `PAUSED` unless the user asked to start spending at once.**

## Competitor keywords

- **From a name the user gives:** at most three keywords per name (the name itself, joined or
  spelled apart, and with "app"), exact match, no typos, no translations. When unsure about a name,
  ask for the app's App Store link.
- **In the US,** competitor keywords may also come from the keyword suggester's competitor brands
  (`asa keywords recommend --type competitor`); the three-keyword limit applies to names the user
  gives.
- Show the list to the user before creating anything.

## Duplicates check

Before creating, compare the list with the keywords the app already has in that country:
`asa keywords duplicates --app <asa-app-uuid> --country <cc>` and `asa keywords list`. Over MCP
there is no duplicates tool: compare against `asa_keywords_list` filtered by the app. For each match
name the campaign that holds it and offer:

- **do not create it** (the default);
- **move it:** create in the new campaign and pause the old one;
- **create it anyway.**

New keywords are not on the autopilot yet; they go to `references/autopilot-launch.md` after they
sync.

## The structure to send

`asa campaigns bulk-create --file` (CLI) and `asa_campaigns_bulk_create` with `structure` (MCP) take
one JSON body; the other rules of a bulk operation are in `references/asa-management.md`,
`### Bulk operations`. The shape below is a Generic and a Discovery campaign for one app and country;
Competitor and Brand follow the Generic pattern. The server enforces:

- The organization goes once at the top: `campaign_group_internal_id` (the `internal_id` UUID from
  `asa orgs list`) or `campaign_group_id` (Apple's numeric id).
- **Every ad group needs `start_time`** (`YYYY-MM-DDTHH:MM:SS`); without it the call is refused with
  422 and nothing is created.
- Amounts are objects, `{"amount": "1.20", "currency": "USD"}`, in the account currency.
- `campaign_type` goes in the campaign `payload`; it is an Adapty label, not sent to Apple.
- A keyword bid: the `suggested_start_bid` from `eligibility` when the app has Adapty data,
  otherwise the ad group default bid the user agreed to.

```json
{
  "campaign_group_internal_id": "<organization internal_id>",
  "campaigns": [
    {
      "payload": {
        "name": "<App>_US_Generic",
        "adam_id": 123456789,
        "countries_or_regions": ["US"],
        "daily_budget_amount": {"amount": "50", "currency": "USD"},
        "ad_channel_type": "SEARCH",
        "billing_event": "TAPS",
        "supply_sources": ["APPSTORE_SEARCH_RESULTS"],
        "bidding_strategy": "MANUAL_CPT",
        "status": "PAUSED",
        "campaign_type": "Generic"
      },
      "ad_groups": [
        {
          "payload": {"name": "High Intent", "start_time": "<YYYY-MM-DD>T00:00:00", "pricing_model": "CPC",
                      "default_bid_amount": {"amount": "1", "currency": "USD"},
                      "automated_keywords_opt_in": false, "status": "ENABLED"},
          "keywords": [{"text": "<term>", "match_type": "EXACT", "bid_amount": {"amount": "1", "currency": "USD"}}]
        },
        {"payload": {"name": "Mid Intent", "...": "same fields"}, "keywords": ["...EXACT only"]},
        {"payload": {"name": "Category", "...": "same fields"}, "keywords": ["...EXACT only"]}
      ]
    },
    {
      "payload": {"name": "<App>_US_Discovery", "...": "same fields as Generic", "campaign_type": "Discovery"},
      "negative_keywords": [{"text": "<every Brand, Generic and Competitor term of US>", "match_type": "EXACT"}],
      "ad_groups": [
        {"payload": {"name": "Search Match", "start_time": "<YYYY-MM-DD>T00:00:00", "pricing_model": "CPC",
                     "default_bid_amount": {"amount": "1", "currency": "USD"},
                     "automated_keywords_opt_in": true, "status": "ENABLED"}},
        {"payload": {"name": "Broad", "...": "same fields, automated_keywords_opt_in false"},
         "keywords": [{"text": "<up to 15 generic terms>", "match_type": "BROAD", "bid_amount": {"amount": "1", "currency": "USD"}}]}
      ]
    }
  ]
}
```

The `"..."` entries stand for the repeated fields; send them in full. After the call, read the
operation (`asa campaigns bulk-status`) until `success`, `partial` or `failed` and report failures
by object. Never resubmit a bulk operation because it timed out.
