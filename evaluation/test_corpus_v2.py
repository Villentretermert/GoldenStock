"""The larger development set never absorbs the independent reserve."""
import copy
import json
import pytest
from evaluation.corpus import CURRENT_MANIFEST, MANIFEST, V2_TARGET, verify


def current():
    return json.loads(CURRENT_MANIFEST.read_bytes())


def test_current_inventory_has_thirty_working_files_plus_separate_reserve():
    data=current()
    result=verify(data)
    assert result['development']==30 and result['originals']==30
    assert result['reserved_documents_listed']==0
    assert data['reserved_per_issuer']=={'jpm':2,'hsbc':2,'nu':2}
    assert data['target']==V2_TARGET
    assert verify(json.loads(MANIFEST.read_bytes()))['development']==24


@pytest.mark.parametrize('change',['target','count','parent','baseline','schema'])
def test_v2_rejects_reduced_scope_and_rewritten_history(change):
    data=copy.deepcopy(current())
    if change=='target':data['target']['development_facts']=400
    elif change=='count':data['documents'].pop()
    elif change=='parent':data['parent_manifest_sha256']='0'*64
    elif change=='baseline':data['documents'][0]['title']='Altered frozen title'
    else:data['schema']='gs004-public-inventory-v3'
    with pytest.raises(ValueError):verify(data)
