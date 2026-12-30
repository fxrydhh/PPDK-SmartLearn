# Assignment 2 integration

Run `python -m unittest discover -s tests` from the repository root in the Flask environment.
Start the prototype with `python app.py`. Each worktree uses its own database/smartlearn.db.

## Storage and upgrades

Back up an existing SQLite database with the application stopped before deployment.
On startup the tracker adds nullable detail and identity columns to learning_progress.
It imports activity_results once per source ID and leaves the source rows and original
star values untouched. Historical tracker entries without tap counts display a dash.
There is no shared identity between pre-integration tables, so records with similar
scores or timestamps remain separate. Never run the previous writer alongside this version.

A play has one completion_id. Keep this ID unchanged on retries. The unique index
scopes it to the child and activity. New plays get new IDs. The player sends the
first-try score separately from total correct and incorrect taps. The tracker
awards 3 stars at 80%, 2 at 50%, and 1 otherwise. Only the best per activity counts
toward the total. New offline queues are child-specific. Old browser queues have
no owner or play ID and are left untouched for manual reconciliation.

## Demonstration

1. As Administrator, link a teacher and child under Classroom access.
   Add an activity using a registered exercise, then edit its instructions.
2. As Teacher, select the child and activity and assign it.
3. As Child, open the assigned card, finish the rounds and select See My Score.
4. As Teacher, open Reports and generate the child's printable history.
   Compare the percentage, attempts and stars with the child view.

Content variations reuse the registered round builder and player. To add a new
exercise type, register its definition in learning/activity_manager.py and supply
the corresponding player rendering for any new round format. The teacher and
report routes consume the catalogue without per-exercise branches.
