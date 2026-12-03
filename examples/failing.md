## Landing page tracking check

**FAIL** · 1 of 1 cases failed.

| Case | Check | Result | Detail |
| --- | --- | --- | --- |
| broken | navigation | pass | Loaded HTML at /landing/broken. |
| broken | dataLayer | fail | "generate\_lead" fired after the click with missing or different fields: form\_id. |
| broken | tags | fail | utm\_campaign is missing at HTTP hop 2 (/landing/broken). |

HTTP navigation

- **broken** · /go/broken (302) → /landing/broken (200)
