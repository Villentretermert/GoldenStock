"""Synthetic reference/scoring regressions and immutable policy upgrades."""
import json
import pytest
from sqlalchemy import select,func
from sqlalchemy.orm import Session
from test_workspace import workspace
from test_ai_lab import dataset_payload,create,launch,finish,review_all,label
from test_lab_exchange import draft,workbook,preview,confirm,BASE
from goldenstock.models import AIRun,LabDataset,LabExperiment,LabExchange,LabImport,Extraction
from goldenstock.lab_scoring import validate_reference,counts,digest,encode,POLICY,LEGACY_POLICY


@pytest.mark.parametrize('source,quote,token',[
    ('Profit 120','Profit 120','12'),('Profit 120','Profit 12','12'),
    ('Loss (120)','Loss (120)','120'),('Loss (120)','120','120'),
    ('ROE 12.5%','ROE 12.5%','12.5'),('ROE 12.5%','12.5','12.5'),
    ('Profit - 120','Profit - 120','120'),('Profit +120','+120','120'),
    ('Assets 1,200','Assets 1,200','200'),('Ratio 1.25','Ratio 1.25','25'),
    ('120 elsewhere; Profit 12','Profit 12','120'),
])
def test_partial_reference_and_prediction_never_match(source,quote,token):
    evidence=dict(id='e',text=source)
    wrong=dict(label(evidence),quote=quote,number_text=token)
    with pytest.raises(ValueError): validate_reference('proposals',[wrong],[evidence])
    with pytest.raises(ValueError): counts('proposals',[wrong],{'proposals':[wrong]},[evidence])
    scores=counts('proposals',[],{'proposals':[wrong]},[evidence])
    assert scores['predicted']==1 and scores['matched']==scores['citations']==0
    # Explicit v1 history retains the original meaning, including this old defect.
    assert counts('proposals',[wrong],{'proposals':[wrong]},[evidence],policy=LEGACY_POLICY)['matched']==1


@pytest.mark.parametrize('source,quote,token',[
    ('Assets 1,200','Assets 1,200','1,200'),('Loss (120)','Loss (120)','(120)'),
    ('ROE 12.5%','ROE 12.5%','12.5%'),('Profit −120','Profit −120','−120'),
    ('Profit +120','Profit +120','+120'),('Loss (12.5%)','Loss (12.5%)','(12.5%)'),
    ('120; 12','12','12'),('Assets 1,200.50','1,200.50','1,200.50'),
])
def test_exact_reference_and_prediction(source,quote,token):
    evidence=dict(id='e',text=source);gold=dict(label(evidence),quote=quote,number_text=token)
    assert validate_reference('proposals',[gold],[evidence])==[gold]
    result=counts('proposals',[gold],{'proposals':[gold]},[evidence])
    assert result['matched']==result['citations']==1


def test_prediction_must_quote_its_own_number_even_when_gold_is_valid():
    evidence=dict(id='e',text='Profit 120; other 12')
    gold=dict(label(evidence),number_text='12',quote='other 12')
    wrong=dict(gold,quote='Profit 120')
    result=counts('proposals',[gold],{'proposals':[wrong]},[evidence])
    assert result['expected']==result['predicted']==1 and result['matched']==result['citations']==0
    malformed=dict(gold,number_text='not numeric')
    assert counts('proposals',[gold],{'proposals':[malformed]},[evidence])['matched']==0
    with pytest.raises(ValueError): counts('proposals',[gold],{},[evidence],policy='unknown')


def synthetic_source(app,payload,text,token,quote=None):
    with Session(app.state.engine) as db,db.begin():
        row=db.scalar(select(Extraction));data=json.loads(row.payload)
        data['items'][0]['text']=text;row.payload=json.dumps(data)
    payload['cases'][0]['expected'][0].update(number_text=token,quote=quote or text)


@pytest.mark.parametrize('text,token',[
    ('Profit 120','12'),('Loss (120)','120'),('ROE 12.5%','12.5')])
def test_api_and_xlsx_reject_partial_reference_atomically(workspace,text,token):
    app,connect=workspace;client=connect();payload=dataset_payload(client,app)
    synthetic_source(app,payload,text,token)
    assert client.post('/api/v1/lab/datasets',json=payload).status_code==422
    key=draft(client,payload)
    preview(client,workbook(client,key,payload['cases'][0]['expected']),422)
    with Session(app.state.engine) as db:
        assert db.scalar(select(func.count()).select_from(LabDataset))==0
        assert db.scalar(select(func.count()).select_from(LabImport))==0


def make_legacy(app,dataset_id,experiment_id=None,invalid=False):
    """Build a synthetic pre-upgrade record, preserving its original checksums."""
    with Session(app.state.engine) as db,db.begin():
        dataset=db.get(LabDataset,dataset_id);payload=json.loads(dataset.payload)
        payload['policy']=LEGACY_POLICY
        if invalid: payload['cases'][0]['expected'][0]['number_text']='12'
        dataset.payload=encode(payload);dataset.fingerprint=digest(payload)
        if experiment_id:
            experiment=db.get(LabExperiment,experiment_id);manifest=json.loads(experiment.manifest)
            manifest.update(policy=LEGACY_POLICY,dataset_hash=dataset.fingerprint)
            experiment.manifest=encode(manifest);experiment.manifest_hash=digest(manifest)
            specs=sorted((e['spec'] for e in manifest['entries']),key=lambda spec:spec['profile'])
            experiment.fingerprint=digest(dict(dataset=dataset.fingerprint,specs=specs,policy=LEGACY_POLICY))
            for entry in manifest['entries']:
                run=db.get(AIRun,entry['run_id']);frozen=json.loads(run.input);frozen.pop('lab_policy')
                run.input=encode(frozen)
                if invalid:
                    result=json.loads(run.output);result['proposals'][0]['number_text']='12';run.output=encode(result)
        return dataset.payload


def test_historical_scores_readable_and_unchanged_but_new_runs_require_revision(workspace):
    from goldenstock.ui import mount_ui
    app,connect=workspace;mount_ui(app);client=connect();payload=dataset_payload(client,app)
    synthetic_source(app,payload,'Profit 120','120')
    dataset=create(client,payload);key=launch(client,dataset);finish(app)
    original=make_legacy(app,dataset['id'],key,invalid=True)
    review_all(client,key)
    assert client.post(f'/api/v1/lab/experiments/{key}/reveal').status_code==200
    result=client.get('/api/v1/lab/experiments/'+key).json()
    assert result['historical_policy'] and result['policy']==LEGACY_POLICY
    assert all(c['metrics']['matched']==1 for c in result['comparison'])
    assert 'Historical scores' in client.get('/lab/experiments/'+key).text
    html=client.get('/lab/datasets/'+dataset['id']).text
    assert 'Historical reference' in html and 'data-lab-experiment=' not in html
    assert client.post('/api/v1/lab/experiments',json={'dataset_id':dataset['id']}).status_code==409
    # New explicit review creates v2; the old dataset/experiment are untouched.
    payload['parent_id']=dataset['id'];revised=create(client,payload)
    assert revised['revision']==2 and revised['snapshot']['policy']==POLICY
    assert launch(client,revised)!=key
    assert client.get('/api/v1/lab/experiments/'+key).json()==result
    with Session(app.state.engine) as db: assert db.get(LabDataset,dataset['id']).payload==original


def test_old_queue_never_calls_provider_and_holdout_stays_consumed(workspace):
    app,connect=workspace;client=connect();payload=dataset_payload(client,app,split='holdout')
    dataset=create(client,payload);key=launch(client,dataset);make_legacy(app,dataset['id'],key)
    class NoCall:
        def propose(self,*args): raise AssertionError('Historical run must not execute')
    finish(app,NoCall())
    result=client.get('/api/v1/lab/experiments/'+key).json()
    assert all(r['state']=='failed' and r['error']=='experiment_version_changed' for r in result['runs'])
    for action in ('retry','use-cpu','check-gpu'):
        assert client.post(f'/api/v1/lab/experiments/{key}/{action}').status_code==409
    payload['parent_id']=dataset['id']
    assert client.post('/api/v1/lab/datasets',json=payload).status_code==409
    assert client.post(f'{BASE}/datasets/{dataset["id"]}').status_code==409


def test_old_xlsx_preview_requires_reexport_but_confirmed_receipt_stays_readable(workspace):
    app,connect=workspace;client=connect();payload=dataset_payload(client,app)
    key=draft(client,payload);content=workbook(client,key,payload['cases'][0]['expected'])
    imported=preview(client,content)['id']
    with Session(app.state.engine) as db,db.begin():
        row=db.get(LabImport,imported);candidate=json.loads(row.candidate);candidate.pop('policy')
        row.candidate=encode(candidate);row.candidate_hash=digest(candidate)
    assert confirm(client,imported).status_code==409
    assert client.get(f'{BASE}/imports/{imported}').json()['conflict']
    preview(client,content,409)
    # Emulate an old draft too: a fresh export gets a distinct hash and revalidates.
    with Session(app.state.engine) as db,db.begin():
        row=db.get(LabExchange,key);frozen=json.loads(row.payload);frozen.pop('policy')
        row.payload=encode(frozen);row.fingerprint=digest(frozen)
    new_key=draft(client,payload);assert new_key!=key
    new_import=preview(client,workbook(client,new_key,payload['cases'][0]['expected']))['id']
    saved=confirm(client,new_import).json();assert saved['snapshot']['policy']==POLICY
    make_legacy(app,saved['id'])
    assert confirm(client,new_import).json()['snapshot']['policy']==LEGACY_POLICY


def test_xlsx_upgrade_rechecks_historical_reference(workspace):
    app,connect=workspace;client=connect();payload=dataset_payload(client,app)
    synthetic_source(app,payload,'Profit 120','120');dataset=create(client,payload)
    make_legacy(app,dataset['id'],invalid=True)
    key=client.post(f'{BASE}/datasets/{dataset["id"]}').json()['id']
    preview(client,workbook(client,key),422)
    imported=preview(client,workbook(client,key,payload['cases'][0]['expected']))['id']
    revised=confirm(client,imported).json()
    assert revised['revision']==2 and revised['snapshot']['policy']==POLICY
