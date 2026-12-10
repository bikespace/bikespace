# Status Updates blueprint

## Description

This blueprint allows users to track the progress of bicycle parking issues ("submissions") by adding status and comment updates that can be linked to one or more submissions. The status updates link to a table of status options that is customizable.

Any user (including non-logged-in anonymous users) can submit public comment updates, but only moderator users with the appropriate permissions can submit private comment updates or make status updates. Comments or status updates can also receive a moderation flag, which causes them to be removed from public view until the moderation flag is removed. 

Free-text fields are censored for all users with [better-profanity](https://pypi.org/project/better-profanity/). The key tables in this blueprint are also versioned using [sqlalchemy-continuum](https://sqlalchemy-continuum.readthedocs.io/en/latest/).

This blueprint is tightly integrated with the `submissions` blueprint. The "current" status of a Submission is derived from the most recent status update, excluding any updates that have a moderation flag. The `submissions` blueprint also has functionality to list and summarize all the related comment and status updates linked to a Submission.

## Expected use cases

- Status updates: indicate that action has been taken on a submission, that the submission has reached a terminal or resolution status, or to filter out submissions that are tests, of dubious quality, or no longer relevant.
- Public comment updates: allow any user to comment on the state of a submission and report if changes have occurred or if the reported problem still persists.
- Private comment updates: allow moderator users to record private notes as part of helping to resolve a submission, e.g. contact information used for a property owner.