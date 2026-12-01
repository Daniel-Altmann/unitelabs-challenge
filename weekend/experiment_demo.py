"""Example records for the offline Experiment Studio workspace."""

from experiments import ExperimentStore


def seed_experiments(store: ExperimentStore) -> None:
    if store.list_experiments():
        return

    def experiment(title, goal, criterion, protocol):
        return store.create_experiment(dict(title=title, goal=goal, success_criterion=criterion, protocol=protocol))["id"]

    def start(experiment_id, summary, plan):
        proposal = store.add_proposal(experiment_id, {
            "summary": summary, "rationale": "Mit denselben Einstellungen lassen sich spätere Messungen vergleichen.",
            "plan": plan, "source": "agent",
        })
        store.decide(experiment_id, proposal["id"], {"decision": "approved", "actor": "Demo-Operator"})
        return store.create_run(experiment_id, {"proposal_id": proposal["id"], "workflow_ref": "Demo · v1"})["id"]

    optics = experiment("Reader-Referenz", "Den Referenzwert einer leeren Platte erfassen.",
                        "Mittelwert liegt unter 0,005 OD.", "Leere Referenzplatte bei 492 nm messen.")
    run = start(optics, "Referenzplatte messen", {"wavelength_nm": 492})
    store.update_run(optics, run, {"status": "completed", "result": {"mean": 0.0012, "wavelength_nm": 492}, "goal_met": True})
    store.close(optics)

    experiment("Messwiederholung", "Die Wiederholbarkeit des Readers prüfen.",
               "Zwei Messungen weichen um höchstens 5 % voneinander ab.",
               "Dieselbe Referenzplatte zweimal mit identischen Einstellungen messen.")

    barcode = experiment("Kontrollplatte erfassen", "Den Barcode der Kontrollplatte mit dem Messlauf verknüpfen.",
                         "Der erfasste Barcode erscheint im Ergebnis.", "Kontrollplatte einsetzen, Barcode erfassen und lesen.")
    run = start(barcode, "Kontrollplatte bei 492 nm lesen", {"wavelength_nm": 492})
    store.request_operator(barcode, run, {
        "prompt": "Setze die Kontrollplatte in den Reader ein und gib den Test-Barcode ein.",
        "input_schema": {"properties": {"barcode": {"type": "string"}}, "required": ["barcode"]},
    })

    wash = experiment("Wash Check", "Prüfen, ob die gewaschene Platte unter dem Grenzwert liegt.",
                      "Kein Well über 0,005 OD.", "60 Sekunden bei 500 rpm mischen. Alle Wells bei 492 nm lesen.")
    run = start(wash, "Platte mischen und alle 96 Wells messen", {"rpm": 500, "seconds": 60, "wavelength_nm": 492})
    store.update_run(wash, run, {"status": "completed", "goal_met": False, "result": {
        "plate": "DEMO-001", "mean": 0.00408, "above_threshold_count": 40, "wavelength_nm": 492, "passed": False,
    }})
    store.add_proposal(wash, {
        "summary": "Separate Kontrollplatte mit denselben Einstellungen messen",
        "rationale": "Im ersten Lauf lagen 40 Wells über dem Grenzwert. Eine separate Kontrolle zeigt, ob das Muster erneut auftritt.",
        "plan": {"rpm": 500, "seconds": 60, "wavelength_nm": 492, "threshold": 0.005},
        "source": "agent", "based_on_run_id": run,
    })
