# Person 5 | Dashboard implementation and demonstration

## Before editing

Check the active branch, local changes and existing teacher/admin routes and templates. Locate the existing access checks, data model, activity catalogue and progress queries. Mark each item below as working, partial or missing. Use synthetic demo records only.

## Acceptance checklist

- [ ] Teacher sees the total and list of children they may access. An empty list displays zero and a useful message.
- [ ] Teacher opens a profile, edits permitted learning fields and sees the changes after reload. Keep account credentials under user management.
- [ ] Teacher selects an existing activity and child, saves an assignment and sees it in both teacher and child views. Reject invalid IDs and unauthorised requests on the server.
- [ ] Report shows activity, attempt, score and completion time when available. Check against a saved attempt. Distinguish a zero score from no attempts and keep different children's records separate.
- [ ] Admin can reach Person 1's account controls, view system information and overall progress, and add or update learning content. Verify updates appear in the catalogue after reload.
- [ ] Verify the Assignment 1 settings flows with Person 3. Test child preferences, teacher adjustments and administrator defaults. Record unavailable dependencies.
- [ ] Check that logged-out users and children cannot open protected dashboards and teachers cannot perform admin actions. Test direct requests as well as navigation.

## Modularity demonstration

1. Record the baseline commit and run Picture Matching and Number Counting, or the team's equivalent two exercises.
2. With Person 2, add Word Recognition through the shared activity manager. Use the existing registration mechanism. If missing, agree on one shared listing and launch interface.
3. Confirm it appears in the teacher selector without adding a new dashboard conditional. Assign it, complete it as the child, then retrieve the result as the teacher.
4. Rerun both original activities. Show changed files against the baseline and explain which interfaces stayed stable. Adding a content record alone does not demonstrate a new exercise type.

## Evidence log

Fill in only after execution. Save the tested commit, device and browser alongside screenshots or clips.

| Check | Expected | Observed | Evidence |
| --- | --- | --- | --- |
| Role boundaries | Unauthorised access denied | Pending | — |
| Assignment | Correct child receives activity | Pending | — |
| Completion | Stored result matches report | Pending | — |
| Administration | Content change persists | Pending | — |
| Extension | Third activity works through shared interface | Pending | — |
| Regression | Original two exercises still work | Pending | — |
