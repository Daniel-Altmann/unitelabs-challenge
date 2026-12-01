import asyncio
import importlib.util
import json
from contextlib import closing
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'webapp'), str(ROOT / 'scripts'), str(ROOT / 'shared' / 'src')]
import live
import studio_run
from requests import ConnectionError
from shared.utils.lights_out import settings


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(live, 'DB', Path(tmp) / 'plans.db'))
        with closing(live.connection()) as conn, conn:
            conn.execute("INSERT INTO plans VALUES ('old','{}','submitted','known-id','sent')")
            conn.execute("INSERT INTO plans VALUES ('next','{}','preview',NULL,'ready')")

    def test_confirmed_earlier_completion_clears_the_lock(self):
        with patch.object(live, 'availability', return_value=''), \
             patch.object(live, 'invoke', return_value=json.dumps({'status':'COMPLETED'})) as fetch, \
             patch.object(live.threading, 'Thread') as worker:
            live.start('next')
            fetch.assert_called_once_with('studio_run.py','snapshot','known-id',timeout=90)
            worker.assert_called_once()
        self.assertEqual(live.status('old')['status'], 'completed')

    def test_unreachable_or_still_running_remote_retains_lock(self):
        with patch.object(live, 'availability', return_value=''), patch.object(live.threading, 'Thread') as worker:
            for response in (ConnectionError('offline'), json.dumps({'status':'RUNNING'})):
                with patch.object(live, 'invoke', side_effect=[response]), self.assertRaises(ValueError):
                    live.start('next')
            worker.assert_not_called()
        self.assertEqual(live.status('old')['status'], 'submitted')

    def test_failed_step_is_recovered_from_log_and_persisted(self):
        progress = {'index':8,'total':18,'kind':'spin','device':'VSpin','state':'started'}
        api = Mock()
        api.get.side_effect = [{'status':'FAILED'},[{'id':'1','loggedAt':'now','message':'STUDIO_STEP ' + json.dumps(progress)}]]
        snapshot = studio_run.snapshot(api, 'known-id')
        with patch.object(live, 'invoke', return_value=json.dumps(snapshot)):
            data = live.status('old', refresh=True)
        self.assertEqual(data['status'], 'failed')
        self.assertEqual(live.status('old')['progress'], progress)
        self.assertIn('8/18 begonnen', live.status('old')['detail'])

    def test_known_barcode_form_remains_visible_if_log_request_fails(self):
        api = Mock()
        api.get.side_effect = [{'status':'PAUSED'}, {'input':{'node':{'schema':{'properties':{'barcode':{}}}}}}, ConnectionError('offline')]
        self.assertEqual(studio_run.snapshot(api, 'run')['form']['field'], 'barcode')
        api.post.assert_not_called()

    def test_explicit_rejection_and_uncertain_submission_are_distinct(self):
        for code, expected in ((403, 'deploy_error'), (500, 'unknown')):
            with self.subTest(code=code):
                rejection = subprocess.CalledProcessError(1, 'run', stderr=f'POST /workflows/wf/runs failed: {code} error')
                with patch.object(live, 'invoke', side_effect=['deployed', rejection]):
                    live.execute('next', {})
                self.assertEqual(live.status('next')['status'], expected)

    def test_only_certainly_unsent_answers_release_claim(self):
        api = Mock()
        api.get.side_effect = ConnectionError('status offline')
        with self.assertRaises(studio_run.OperatorReadError):
            studio_run.answer(api, 'run', 'step', 'barcode', 'P1')
        api.post.assert_not_called()
        with patch.object(live, 'invoke', side_effect=[subprocess.CalledProcessError(5, 'test'), '']):
            with self.assertRaisesRegex(ValueError, 'keine Antwort gesendet'):
                live.operator_answer('old', 'step','barcode','P1')
            live.operator_answer('old', 'step', 'barcode', 'P1')

    def test_step_is_acknowledged_only_after_device_success(self):
        def identity(**kwargs):
            return lambda function: function
        logger = Mock()
        sdk = Mock(phase=identity, workflow=identity, get_logger=lambda: logger)
        cell4 = Mock(**{name:AsyncMock() for name in ('initialize','transfer','load_bucket','unload_bucket','spin')})
        cell4.spin.side_effect = RuntimeError('Stopped')
        modules = {'unitelabs.sdk':sdk, 'shared.steps.cell4':cell4,
                   'shared.steps.bioshake':Mock(mix_plate=AsyncMock()),
                   'shared.steps.reader':Mock(extend_carrier=AsyncMock(),retract_carrier=AsyncMock(),read_plate=AsyncMock()),
                   'shared.utils.wash_phases':Mock(), 'shared.utils.operator_input':Mock()}
        path = ROOT / 'w04-lights-out/src/w04_lights_out/workflow.py'
        spec = importlib.util.spec_from_file_location('workflow_under_test', path)
        workflow = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, modules):
            spec.loader.exec_module(workflow)
            with self.assertRaisesRegex(RuntimeError, 'Stopped'):
                asyncio.run(workflow.phase_process(settings()))
        events = [json.loads(c.args[0].removeprefix('STUDIO_STEP ')) for c in logger.info.call_args_list]
        self.assertEqual((events[-1]['index'], events[-1]['state'], events[-1]['device']), (8, 'started', 'VSpin'))
        self.assertEqual([e['index'] for e in events if e['state']=='done'], list(range(1,8)))
        cell4.spin.assert_awaited_once()
        cell4.unload_bucket.assert_not_awaited()
