# PPDK SmartLearn | Group 7 architecture

Source: G7_ASSIGNMENT1_CSE341 (1).pdf, CKS221/CSE341, Semester 1 2026/27, sections 4.1–4.5. This is the proposed design. Verify the implementation in the current checkout.

## Logical view (§4.1, pp. 4–5)

The platform supports children with different learning and sensory needs at PPDK USM. Six responsibilities appear in the logical view.

| Component | Responsibility | Dashboard connection |
| --- | --- | --- |
| User Management | Authenticate, select role and maintain teacher and child accounts | Reuse session checks and admin account actions |
| Learning Activity | Deliver exercises, evaluate answers and maintain educational content | Teachers assign existing activities and admins maintain the catalogue |
| Accessibility | Apply saved font, colour and audio preferences | Teacher adjusts a child’s settings and admin sets defaults |
| Progress Tracking | Store completed activities, correct and incorrect answers, scores and history | Retrieve per-child results and reports |
| Reward | Award stars, points and badges | Verify the existing completion hook and ownership |
| Teacher Dashboard | Coordinate profiles, assignments and reports | Compose the above capabilities without duplicating them |

## Physical view (§4.2, pp. 6–8)

The three-tier client–server design connects tablets, smartboards and teacher/admin browsers to a central application server over HTTPS. The report describes REST communication, a shared relational database accessed through SQL over TCP/IP, and media storage for resources such as audio guides. A local prototype may co-locate these tiers. Document deployment differences and check the actual database driver before planning changes.

## Process and use cases (§4.3, pp. 9–10 and §4.5, p. 13 onward)

1. Authenticate and route to the child, teacher or administrator menu.
2. A teacher views or updates a child profile, adjusts learning settings and assigns an appropriate activity.
3. The child opens an activity with saved preferences and submits answers. The activity evaluates them, progress records the outcome and rewards are evaluated before the result is displayed.
4. The teacher monitors progress and generates a report. An administrator manages accounts, content, default accessibility settings and overall progress.
5. Return to the role menu after each task and support logout.

## Development view (§4.4, pp. 11–12)

Keep presentation, business logic and data access separate. A template presents a report, dashboard logic checks access and selects a child, and the progress module retrieves the child's history. Keep score calculation with progress and answer evaluation with learning activities.

Map these responsibilities onto existing files. Inspect app.py, authentication/, database/, templates/ and static/ if present. Record actual routes, template names, database keys and missing interfaces. A new framework or separate deployment is unnecessary solely to match the diagram.
