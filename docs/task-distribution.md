# Assignment 2 | Team responsibilities

Source: supplied five-person plan in Pasted text.txt. Person 5 is Fariys. The numbering below follows that plan, independent of the report cover order.

| Person | Work and boundary | Evidence to collect |
| --- | --- | --- |
| 1 · Security | Login, logout, registration, password verification, sessions, role checks and account management | Valid and invalid login, logged-out access and direct requests to restricted routes |
| 2 · Usability | Child Dashboard, two or more activities, clear instructions, large controls, navigation, visual feedback and completion handoff | Show a child completing both exercises and receiving feedback |
| 3 · Accessibility | Saved font size, dyslexia-friendly text, colour options, audio guidance and feedback across activities | Change preferences, reopen an activity and verify persistence |
| 4 · Performance | Record attempts, calculate scores, present results and expose learning history. Optional offline retry with deduplication | Measure local feedback separately from server latency and retrieve a saved result |
| 5 · Modularity and extensibility | Teacher and Administrator Dashboards, assignments, progress reporting, content controls and integration | Demonstrate a new activity and rerun existing flows |

## Person 5 handoffs

- Person 1 supplies account actions and role checks. Person 5 links these into the admin interface and reuses the protections. Preserve working dashboard code.
- Person 2 supplies the activity catalogue and exercises. Agree how assignment records reach the child and how administrators update content.
- Person 3 supplies settings storage and application. Connect teacher overrides and admin defaults where supported.
- Person 4 supplies scores and history. Agree on child, activity and attempt identifiers, score semantics and completion timestamps before building reports.
- The Assignment 1 Reward module has no named owner in this division. Check existing code and confirm responsibility with the group before adding reward logic.

Use one shared schema. Agree on function or endpoint names, test each component, integrate through reviewed pull requests and run a joint end-to-end test before recording the demo. All five members participate in integration testing.
