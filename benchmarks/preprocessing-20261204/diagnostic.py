import os,json,hashlib,copy
os.environ['OPENDDE_ROOT_DIR']='/assets'
import numpy as np
import torch
from runner.batch_inference import build_predict_config
from opendde.data.inference.featurizer import InferenceFeaturizer
from opendde.utils.seed import seed_everything
CASES=[{'id': '1azm', 'model_input': {'name': '1azm', 'modelSeeds': [101], 'sequences': [{'proteinChain': {'sequence': 'ASPDWGYDDKNGPEQWSKLYPIANGNNQSPVDIKTSETKHDTSLKPISVSYNPATAKEIINVGHSFHVNFEDNDNRSVLKGGPFSDSYRLFQFHFHWGSTNEHGSEHTVDGVKYSAELHVAHWNSAKYSSLAEAASKADGLAVIGVLMKVGEANPKLQKVLDALQAIKTKGKRAPFTNFDPSTLLPSSLDFWTYPGSLTHPPLYESVTWIICKESISVSSEQLAQFRSLLSNVEGDNAVPMQHNNRPTQPLKGRTVRASF', 'count': 1, 'id': ['A']}}, {'ligand': {'ligand': 'CCD_AZM', 'count': 1, 'id': ['L']}}, {'ion': {'ion': 'ZN', 'count': 1, 'id': ['Z']}}]}}, {'id': '1fkj', 'model_input': {'name': '1fkj', 'modelSeeds': [101], 'sequences': [{'proteinChain': {'sequence': 'GVQVETISPGDGRTFPKRGQTCVVHYTGMLEDGKKFDSSRDRNKPFKFMLGKQEVIRGWEEGVAQMSVGQRAKLTISPDYAYGATGHPGIIPPHATLVFDVELLKLE', 'count': 1, 'id': ['A']}}, {'ligand': {'ligand': 'CCD_FK5', 'count': 1, 'id': ['L']}}]}}]
config=build_predict_config(out_dir='/tmp/feature-audit', model_name='opendde_v2',use_msa=False,use_template=False,use_rna_msa=False,device='cpu')
f=InferenceFeaturizer(config)
def fingerprint(value,path='',out=None):
    if out is None: out={}
    if isinstance(value,torch.Tensor): value=value.detach().cpu().numpy()
    if isinstance(value,np.ndarray):
        a=np.ascontiguousarray(value)
        raw=a.tobytes() if not a.dtype.hasobject else json.dumps(a.tolist(),sort_keys=True).encode()
        out[path]={'shape':list(a.shape),'dtype':str(a.dtype),'sha256':hashlib.sha256(raw).hexdigest()}
    elif isinstance(value,dict):
        for k in sorted(value): fingerprint(value[k],path+'/'+str(k),out)
    elif isinstance(value,(list,tuple)):
        for i,v in enumerate(value): fingerprint(v,path+'/'+str(i),out)
    else: out[path]=str(value)
    return out
results=[]
for seed in [101,101,203,101]:
    for case in CASES:
        seed_everything(seed=seed,deterministic=False)
        data,atoms=f.featurize(copy.deepcopy(case['model_input']))
        results.append({'case':case['id'],'seed':seed,'features':fingerprint(data),'atoms':list(zip(atoms.chain_id.tolist(),atoms.res_id.tolist(),atoms.atom_name.tolist()))})
print('AUDIT_JSON='+json.dumps(results,sort_keys=True))
