"""Five-plate plan using paired rotors. Durations are planning assumptions."""
if __package__:
    from .resources import Job, schedule
else:
    from resources import Job, schedule


def five_plates():
    jobs = [Job("Warm rotor", 95, ("Hettich",)), Job("Initialize incubator", 2, ("STX",)),
            Job("Initialize loader", 4, ("VSpin",))]
    # A pair occupies its rotor throughout loading, spinning and unloading.
    # Reader and STX transfers are serialized within each pair. A subsequent
    # pair starts after its predecessor returns; no buffer nests are assumed.
    previous = None
    for plates in (("P1", "P2"), ("P3", "P4"), ("P5",)):
        label = " and ".join(plates)
        deps = ("Warm rotor", "Initialize incubator") + ((previous,) if previous else ())
        load = f"Load Hettich {label}"
        spin = f"Settle {label}"
        jobs += [Job(load, 65, ("arm","STX","Hettich"), deps), Job(spin, 150, ("Hettich",), (load,))]
        last = spin
        reads = []
        for plate in plates:
            transfer = f"Transfer {plate} to reader"
            read = f"First read {plate}"
            store = f"Return {plate} to slot"
            jobs += [Job(transfer, 25, ("Hettich","arm","reader"), (last,)), Job(read, 8, ("reader",), (transfer,), (spin,150,450)),
                     Job(store, 20, ("reader","arm","STX"), (read,))]
            last = store
            reads.append(read)
        if len(plates) == 1:
            staging = "Transfer counterweight from Hettich to VSpin bucket 2"
            jobs.append(Job(staging, 35, ("Hettich","arm","VSpin"), (last,"Initialize loader")))
            last = staging
        quick = f"Quick spin {label}"
        stage = f"Load VSpin {label}"
        jobs += [Job(stage, 55, ("STX","arm","VSpin"), (last,"Initialize loader"), (reads[0],430,550)),
                 Job(quick, 40, ("VSpin",), (stage,))]
        last = quick
        for plate, anchor in zip(plates, reads):
            unload = f"Unload {plate} to reader"
            read = f"Second read {plate}"
            store = f"Store finished {plate}"
            jobs += [Job(unload, 25, ("arm","VSpin","reader"), (last,)), Job(read, 8, ("reader",), (unload,), (anchor,540,660)),
                     Job(store, 20, ("reader","arm","STX"), (read,))]
            last = store
        if len(plates) == 1:
            jobs.append(Job("Return counterweight to IN_1", 25, ("arm","VSpin"), (last,)))
            last = "Return counterweight to IN_1"
        previous = last
    return jobs


if __name__ == "__main__":
    jobs = five_plates()
    for name, (start, end) in schedule(jobs).items():
        print(f"{start:7.1f}–{end:7.1f}  {name}")
