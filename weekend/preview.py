def steps_for(plan):
    steps = []
    mix = plan["mix"]
    if "robot" in plan:
        robot = plan["robot"]
        steps.append(f"Scan sample at {robot['sample_in']} and verify balanced counterweight at {robot['counter_in']}. Resolve taught poses and home the arm.")
    if mix:
        steps.append(f"Seat sample in BioShake, clamp, mix at {mix['rpm']} rpm for {mix['seconds']} s, then release.")
    if "spin" in plan:
        spin = plan["spin"]
        steps.extend([f"Scan barcode and weigh both plates. Accept up to {spin['tolerance_g']} g difference over {spin['attempts']} weighings.",
                      f"Load opposite rotor positions. Close the door, spin at {spin['rcf']} × g for {spin['seconds']} s at speed, then unload at standstill."])
    if "robot" in plan:
        steps.append(f"Use Access2 to load opposite VSpin buckets. Spin at {robot['rpm']} rpm for {robot['seconds']} s.")
    if "guided" in plan:
        return steps + ["Collect barcode, initials, well range and lid status. Repeat lid check or stop.",
                        "Extend the carrier for loading, retract and measure the selected 48 or 96 wells at 492 nm.",
                        "Confirm removal and check for spills. Record cleaning confirmation before retracting and reporting."]
    steps += ["Extend the reader carrier and transfer the identified plate. Retract before measuring 96 wells at 492 nm."]
    if "calibration" in plan:
        cfg = plan["calibration"]
        steps.append(f"Wait {cfg['delay_s']} s and read again. Ask which read to use when standard disagreement exceeds {cfg['agreement_pct']}%. Fit the curve and report 30 duplicate sample estimates.")
    steps.append("Return both plates to their output nests and record each move." if "robot" in plan else "Return the sample to the operator and retract the empty carrier.")
    if plan["threshold"] is not None:
        steps.append(f"Report the measured mean, list wells above {plan['threshold']} OD and pass only if that list is empty.")
    return steps
