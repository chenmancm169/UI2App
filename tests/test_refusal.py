"""Explicit refusal is scored separately from service failures; no API calls."""
from contextlib import ExitStack,redirect_stdout
import io,json,sys,tempfile
from pathlib import Path
from types import SimpleNamespace as N
from unittest import TestCase
from unittest.mock import Mock,patch
import httpx
from openai import BadRequestError,AuthenticationError

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'benchmark'))
from support.llm import chat,ProviderRefusal
import pipeline
from run_all import summarize


class RefusalTests(TestCase):
    def test_stream_refusal_and_content_filter(self):
        for refusal,finish in [('refused',None),(None,'content_filter')]:
            client=Mock();client.chat.completions.create.return_value=[N(choices=[N(delta=N(content=None,refusal=refusal),finish_reason=finish)],usage=None)]
            with self.assertRaises(ProviderRefusal):chat(client,'model',[],stage='gen')
            client.chat.completions.create.assert_called_once()

    def test_structured_refusal_is_not_retried(self):
        response=httpx.Response(400,request=httpx.Request('POST','https://example.test'))
        client=Mock();client.chat.completions.create.side_effect=BadRequestError('blocked',response=response,body={'error':{'code':'content_policy_violation'}})
        with self.assertRaises(ProviderRefusal):chat(client,'model',[],stage='plan')
        client.chat.completions.create.assert_called_once()

    def test_auth_and_network_errors_are_not_refusals(self):
        response=httpx.Response(401,request=httpx.Request('POST','https://example.test'))
        for error in [AuthenticationError('unauthorized',response=response,body={'code':'invalid_api_key'}),TimeoutError('network')]:
            client=Mock();client.chat.completions.create.side_effect=error
            with self.assertRaises(type(error)):chat(client,'model',[],retries=1)

    def test_pipeline_refusal_yields_complete_zero_result(self):
        with tempfile.TemporaryDirectory() as temp,ExitStack() as stack:
            root=Path(temp);app='01_fashion-ecommerce';inputs=root/'inputs';inputs.mkdir();(inputs/'manifest.json').write_text('{"screenshots": [{"filename":"img.png"}]}')
            ref=root/'ref.jsonl';ref.write_text(''.join(json.dumps({'app_id':app,'item_id':f'C{i:02}','ref_appl':True,'ref_scope':'S1'})+'\n' for i in range(1,8)))
            stack.enter_context(patch.dict(pipeline.PROJECTS,{app:{'screenshot_dir':inputs}},clear=True))
            for name in ['preflight','get_client','log_attempt']:stack.enter_context(patch.object(pipeline,name))
            stack.enter_context(patch.object(pipeline,'SOURCES_DIR',root/'sources'))
            stack.enter_context(patch.object(pipeline,'run_generation',side_effect=ProviderRefusal('explicit refusal','plan')))
            judge=stack.enter_context(patch('iis.evaluate.run_judge'))
            with redirect_stdout(io.StringIO()):result=pipeline.run_pipeline(app,'synthetic',existing_run_dir=root/'run',reference_path=ref)
            judge.assert_not_called()
            self.assertFalse(result['exec_at3']);self.assertEqual(result['vfs_at3'],0);self.assertEqual(result['iis'],0)
            self.assertEqual(result['exec_fail_info']['category'],'provider_rejection')
            self.assertEqual(result['iis_status'],'exec_failed')
            row={'success':True,'exec_at1':False,'exec_at3':False,'vfs':result['vfs_at3'],'iis':result['iis']}
            self.assertEqual(summarize([row])['means']['iis'],0)
