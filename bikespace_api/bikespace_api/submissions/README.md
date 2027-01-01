# Submissions blueprint

## Description

This blueprint allows users to report bicycle parking issues that they have observed, as well as other feedback relevant to improving bicycle parking. In this documentation and codebase, these issue reports are often called "submissions". There is a pre-set list of possible issue categories, including an "other" catch-all.

Any user (including non-logged-in anonymous users) can make a submission. Free-text fields are censored for all users with [better-profanity](https://pypi.org/project/better-profanity/). Submissions are also versioned using [sqlalchemy-continuum](https://sqlalchemy-continuum.readthedocs.io/en/latest/).

This blueprint is tightly integrated with the `statuses` blueprint. Status updates from `statuses` are used as the primary mechanism for tracking the lifecycle of a submission, noting efforts to resolve the reported problem, and moderating low-value or junk submissions. The "current" status of a Submission is derived from the most recent status update, excluding any updates that have a moderation flag. Comment updates are used to provide additional updates and observations about a submission during its lifecycle.

## Expected use cases

The pre-set list of issues types:

- "not_provided": No bicycle parking is available near a destination.
- "full": The bicycle parking available is full, preventing additional bikes from being locked at that location.
- "damaged": The bicycle parking is damaged in some way that prevents its use or compromises its security.
- "abandoned": An abandoned bicycle is locked to the bicycle parking, preventing its use by other cyclists. Abandoned bicycles can also be an eyesore and reduce confidence that a location is safe to park.
- "other": Other issues not noted above. Common use cases so far have included providing feedback on the BikeSpace app and noting bicycle parking locations that are not yet shown on the bicycle parking map.