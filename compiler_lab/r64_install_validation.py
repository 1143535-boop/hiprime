import json, tempfile, subprocess, sys
from pathlib import Path
from compiler_lab.verified_install import install_signed, _revision_state
from compiler_lab.release_signature import sign_archive
from cryptography.hazmat.primitives import serialization as s
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
def require(condition, message="validation failed"):
 if not condition:
  raise RuntimeError(message)

def run(archive):
 with tempfile.TemporaryDirectory() as d:
  p=Path(d); k=Ed25519PrivateKey.generate(); priv=p/'private'; pub=p/'public'; sig=p/'sig'; state=p/'state'
  priv.write_bytes(k.private_bytes(s.Encoding.PEM,s.PrivateFormat.PKCS8,s.NoEncryption())); pub.write_bytes(k.public_key().public_bytes(s.Encoding.PEM,s.PublicFormat.SubjectPublicKeyInfo))
  archive=Path(archive).resolve(); sign_archive(archive,priv,sig)
  launcher=install_signed(archive,pub,sig,p/'installed',63,revision_state=state)
  print('installed:',subprocess.check_output([str(launcher),'--version'],text=True).strip(),flush=True)
  require(json.loads(state.read_text())=={'minimum_revision':64})
  with _revision_state(state,65) as (_,persist): persist(65)
  try: install_signed(archive,pub,sig,p/'rollback',1,revision_state=state)
  except ValueError as e: require('below trusted minimum' in str(e))
  else: raise AssertionError('rollback accepted')
  require(not (p/'rollback').exists())
  print('rollback rejected',flush=True)
  code='from pathlib import Path; from compiler_lab.verified_install import _revision_state; import sys;\nwith _revision_state(Path(sys.argv[1]),1) as (floor,persist):\n print(floor,flush=True); persist(66)'
  with _revision_state(state,1) as (_,persist):
   child=subprocess.Popen([sys.executable,'-c',code,str(state)],stdout=subprocess.PIPE,text=True)
   try: child.wait(timeout=.5); raise AssertionError('lock not held')
   except subprocess.TimeoutExpired: pass
   persist(67)
  out,_=child.communicate(timeout=10); require(child.returncode==0 and out.strip()=='67',out)
  require(json.loads(state.read_text())=={'minimum_revision':67})
  print('concurrent floor preserved',flush=True)

 from compiler_lab.pcr2_05a_validation import _h, _load
 checks = dict(installation=True, rollback=True, concurrent_floor=True)
 c220, _ = _load('c220_poly_scientific_solver.py')
 result = c220.solve({'schema':'REV64_INSTALL','hypotheses':[_h('H_TRUSTED_STATE',5,(5,1,5,0,5,1)),_h('H_UNCONDITIONAL_ROLLBACK',1,(1,4,1,5,1,5),('external_state_restoration',))], 'experiments':[], 'dependency_nodes':[{'id':'e_pcr202','kind':'evidence','state':'VALID'}]}, Path(__file__).resolve().parents[1])
 selected = [k for k,v in result['status_by_hypothesis'].items() if v == 'SURVIVES']
 checks['selection'] = selected == ['H_TRUSTED_STATE']
 c217, _ = _load('c217_dependency_reasoner.py')
 claim = 'r_trusted_state'
 reason = c217.DependencyReasoner([{'id':k,'kind':'evidence','state':'VALID' if v else 'UNKNOWN'} for k,v in checks.items()]+[{'id':claim,'kind':'claim','deps':list(checks),'rule_valid':True}])
 return dict(status=reason.status(claim), checks=checks, selected=selected, blockers=reason.leaf_blockers(claim), scope='finite Linux trusted state; no external state restoration protection')

if __name__ == '__main__':
 print(json.dumps(run(sys.argv[1]), indent=2))
