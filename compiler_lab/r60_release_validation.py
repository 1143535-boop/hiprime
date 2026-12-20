"""Finite release authentication evidence, with disposable keys only."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from cryptography.hazmat.primitives import serialization as s
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from .release_signature import sign_archive, verify_archive
from .pcr2_05a_validation import _h, _load


def run():
    with TemporaryDirectory() as d:
        p = Path(d)
        key = Ed25519PrivateKey.generate()
        private, public, archive, sig = (p/n for n in ('private','public','archive','signature'))
        private.write_bytes(key.private_bytes(s.Encoding.PEM,s.PrivateFormat.PKCS8,s.NoEncryption()))
        public.write_bytes(key.public_key().public_bytes(s.Encoding.PEM,s.PublicFormat.SubjectPublicKeyInfo))
        archive.write_bytes(b'finite release fixture')
        sign_archive(archive, private, sig)
        original = sig.read_bytes()
        checks = {'valid': verify_archive(archive, public, sig)}
        archive.write_bytes(b'altered')
        checks['archive_tamper'] = not verify_archive(archive, public, sig)
        archive.write_bytes(b'finite release fixture')
        sig.write_bytes(bytes(64))
        checks['signature_tamper'] = not verify_archive(archive, public, sig)
        sig.write_bytes(original)
        public.write_bytes(Ed25519PrivateKey.generate().public_key().public_bytes(s.Encoding.PEM,s.PublicFormat.SubjectPublicKeyInfo))
        checks['wrong_key'] = not verify_archive(archive, public, sig)
    c220,_ = _load('c220_poly_scientific_solver.py')
    selection = c220.solve({'schema':'REV60_RELEASE','hypotheses':[_h('H_PINNED_SIGNATURE',5,(5,1,5,0,5,1)),_h('H_UNSIGNED_HASH',1,(1,4,1,5,1,5),('authentication_failure',))],'experiments':[],'dependency_nodes':[{'id':'e_pcr202','kind':'evidence','state':'VALID' if all(checks.values()) else 'UNKNOWN'}]},Path(__file__).resolve().parents[1])
    selected = [k for k,v in selection['status_by_hypothesis'].items() if v=='SURVIVES']
    checks['selection'] = selected == ['H_PINNED_SIGNATURE']
    c217,_ = _load('c217_dependency_reasoner.py')
    claim = 'r_release_signature'
    reason = c217.DependencyReasoner([{'id':k,'kind':'evidence','state':'VALID' if v else 'UNKNOWN'} for k,v in checks.items()]+[{'id':claim,'kind':'claim','deps':list(checks),'rule_valid':True}])
    return dict(status=reason.status(claim),checks=checks,blockers=reason.leaf_blockers(claim),selected=selected,scope='finite disposable-key authentication; no publisher identity established')


if __name__ == '__main__':
    print(json.dumps(run(),indent=2))
