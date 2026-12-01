# Workcell Review · jury walkthrough

| Time | On screen | Caption |
| --- | --- | --- |
| 0:00 | Scientist console | A scientist has a plate to check before Monday. The protocol is ready, but the automation engineer is away. |
| 0:12 | Paste Lights out and prepare the plan | Paste a protocol and review how it would run. This robot-assisted example is a predicted rehearsal. |
| 0:26 | Scrub the arm, centrifuge and reader | The arm, plate and device lanes share a playhead. Orange steps show what the agent added and why. |
| 0:43 | Switch to Wash check | The separate Wash check protocol has a completed platform simulation. Its plate moves are manual handoffs. |
| 0:54 | Approve the recorded replay | Approval starts the recorded replay. The live cursor follows events reported by the run record. |
| 1:08 | Operator app | The platform’s form identifies the station, explains the handoff and shows the remaining response window. |
| 1:18 | Injected reader fault and Retry | The operator sees the cause, the simulated idle state and the next step. Retry applies only to the injected demo check. |
| 1:35 | Result and measured wells | The wash check failed. Forty wells exceeded 0.005 OD. The source measurements and the acceptance rule are shown together. |
| 1:45 | Run record | The recorded run ID, model and code hash trace the result. Demo responses and recovery are identified in the history. |
| 1:51 | Trust and readiness | The app shows unverified device states and who to contact when a prompt expires. Physical readiness requires bench verification. |

## Jury Q&A

**What does approval do?** Demo approval opens the recording. In connected mode the reviewed plan passes through the existing team start guard and the assigned-device checks. Scrubbing reads the timeline.

**What happens if the operator never answers?** No reply is synthesized. The workflow retains its timeout behavior and the app shows the escalation path. The recorded demo stops its own replay on timeout.

**What evidence do we have for unattended operation?** The preview exercises the SDK mock, and replay uses timestamped events and measurements from the team’s platform simulation. Physical safety and overnight readiness still require verified device states and staffed escalation.
