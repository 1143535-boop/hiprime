"""Exact host Pauli group: i**phase X**x Z**z, low bit is qubit zero."""
from __future__ import annotations
from dataclasses import dataclass
from itertools import combinations, product
from .heterogeneous_runtime import QuantumReferenceAdapter, DomainResult, DomainRequest

MAX_QUBITS = 4096


@dataclass(frozen=True)
class Pauli:
    n: int
    x: int = 0
    z: int = 0
    phase: int = 0

    def __post_init__(self):
        if type(self.n) is not int or not 1 <= self.n <= MAX_QUBITS:
            raise ValueError('qubit count must be 1..4096')
        if any(type(m) is not int or m < 0 or m.bit_length() > self.n for m in (self.x, self.z)):
            raise ValueError('invalid support mask')
        if type(self.phase) is not int or not 0 <= self.phase < 4:
            raise ValueError('phase must be 0..3')

    @classmethod
    def supports(cls, n, x=(), z=(), phase=0):
        cls(n)
        def mask(indices):
            value = 0
            for i in indices:
                if type(i) is not int or not 0 <= i < n:
                    raise ValueError('support index out of range')
                value ^= 1 << i
            return value
        return cls(n, mask(x), mask(z), phase)

    def _compatible(self, other):
        if not isinstance(other, Pauli) or self.n != other.n:
            raise ValueError('Pauli dimensions must agree')

    def multiply(self, other):
        self._compatible(other)
        return Pauli(self.n, self.x ^ other.x, self.z ^ other.z,
                     (self.phase + other.phase + 2 * (self.z & other.x).bit_count()) % 4)

    def commutes(self, other):
        self._compatible(other)
        return ((self.x & other.z).bit_count() + (self.z & other.x).bit_count()) % 2 == 0

    def adjoint(self):
        return Pauli(self.n, self.x, self.z, (-self.phase + 2 * (self.x & self.z).bit_count()) % 4)

    def to_dict(self):
        return {'qubits': self.n, 'x': hex(self.x), 'z': hex(self.z), 'phase': self.phase}

    @classmethod
    def from_dict(cls, value):
        if type(value) is not dict or set(value) != {'qubits', 'x', 'z', 'phase'}:
            raise ValueError('expected qubits, x, z, phase')
        masks = []
        for k in ('x', 'z'):
            s = value[k]
            if type(s) is not str or len(s) > 1026 or not s.startswith('0x') or not s[2:] or any(c not in '0123456789abcdef' for c in s[2:]):
                raise ValueError('mask must be lowercase hexadecimal with 0x prefix')
            masks.append(int(s, 16))
        return cls(value['qubits'], *masks, value['phase'])


def bcc_classes():
    """Fixed 3^3 periodic A/B graph; independent all-pairs edge construction."""
    coords = list(product(range(3), repeat=3))
    vertices = [(s, *p) for s in range(2) for p in coords]
    edges = []
    for u, p in enumerate(coords):
        candidates = []
        for j, q in enumerate(coords):
            delta = tuple((a-b) % 3 for a,b in zip(p,q))
            if set(delta) <= {0, 1}:
                candidates.append((delta, 27+j))
        edges.extend((u,v) for _,v in sorted(candidates))
    neighbors = [dict() for _ in vertices]
    for e,(u,v) in enumerate(edges):
        neighbors[u][v] = e
        neighbors[v][u] = e
    if len(edges) != 216 or any(len(row) != 8 for row in neighbors):
        raise AssertionError('BCC graph cardinality')
    V,E = len(vertices),len(edges)
    n = 3*V+2*E
    def m(a,v): return 2*v+a
    def l(a,e): return 2*V+2*e+a
    def h(v): return 2*V+2*E+v
    def p(x=(),z=()): return Pauli.supports(n,x,z)
    gauss = [p([h(v), *(l(a,e) for e in neighbors[v].values())], [m(a,v)]) for a in range(2) for v in range(V)]
    terms = {k: [] for k in ('same','cross','higgs_bond','electric','plaquette','two_edge')}
    for e,(u,v) in enumerate(edges):
        terms['higgs_bond'].append(p(z=[h(u),l(0,e),l(1,e),h(v)]))
        for a in range(2):
            terms['same'].append(p([m(a,u),m(a,v)],[l(a,e)]))
            terms['electric'].append(p([l(a,e)]))
            for i,j in ((u,v),(v,u)):
                terms['cross'].append(p([m(a,i),m(1-a,j)],[l(a,e),h(j)]))
    for mid, row in enumerate(neighbors):
        for u,v in combinations(row,2):
            for a in range(2):
                term = p([m(a,u),m(a,v)],[l(a,row[u]),l(a,row[v])])
                terms['two_edge'].extend((term,term))  # both orientations, as in source
    for u,v in combinations(range(27),2):
        for i,j in combinations(sorted(neighbors[u].keys() & neighbors[v].keys()),2):
            face = (neighbors[u][i],neighbors[u][j],neighbors[v][i],neighbors[v][j])
            for a in range(2):
                terms['plaquette'].append(p(z=[l(a,e) for e in face]))
    return vertices,edges,gauss,terms


def bcc_certificate():
    vertices,edges,gauss,terms = bcc_classes()
    checks = 0
    for kind,items in terms.items():
        for i,p in enumerate(items):
            for j,g in enumerate(gauss):
                if not p.commutes(g):
                    raise ValueError(f'noncommuting {kind} term {i} Gauss {j}')
                checks += 1
    return {'vertices':len(vertices),'edges':len(edges),'qubits':gauss[0].n,
            'gauss_generators':len(gauss),'classes':{k:len(v) for k,v in terms.items()},
            'pairwise_term_gauss_checks':checks,'scope':'enumerated abstract Pauli classes; not full JW Hamiltonian or physical QPU'}


def execute(request):
    if type(request) is not dict or type(request.get('op')) is not str:
        raise ValueError('request must contain string op')
    op = request['op']
    if op == 'bcc594' and set(request) == {'op'}:
        result = bcc_certificate()
    elif op in {'multiply','commutes'} and set(request) == {'op','left','right'}:
        a,b = (Pauli.from_dict(request[k]) for k in ('left','right'))
        result = a.multiply(b).to_dict() if op == 'multiply' else a.commutes(b)
    elif op == 'adjoint' and set(request) == {'op','value'}:
        result = Pauli.from_dict(request['value']).adjoint().to_dict()
    else:
        raise ValueError('unknown operation or incorrect request fields')
    return {'schema':'PRIME_SYMBOLIC_PAULI_R1','ok':True,'op':op,'result':result}


def request_file(path):
    import json
    def unique(pairs):
        result = {}
        for k,v in pairs:
            if k in result: raise ValueError(f'duplicate JSON key: {k}')
            result[k] = v
        return result
    try:
        with path.open('rb') as stream:
            data = stream.read(262145)
        if len(data) > 262144: raise ValueError('request exceeds 262144 bytes')
        return execute(json.loads(data,object_pairs_hook=unique))
    except (OSError,ValueError,RecursionError) as exc:
        return {'schema':'PRIME_SYMBOLIC_PAULI_R1','ok':False,'diagnostic':str(exc)}


class SymbolicQuantumAdapter(QuantumReferenceAdapter):
    """Opt-in GPC10 extension; existing linear qubit operations delegate unchanged."""
    def execute(self, request: DomainRequest) -> DomainResult:
        if request.operation != 'pauli.evaluate':
            return super().execute(request)
        if len(request.transfers) != 1 or request.transfers[0].mode != 'read':
            return DomainResult(False, diagnostics=[{'code':'PAULI_REQUIRES_READ_REQUEST'}])
        try:
            result = execute(request.transfers[0].value)
        except ValueError as exc:
            return DomainResult(False, diagnostics=[{'code':'PAULI_BAD_REQUEST','message':str(exc)}])
        return DomainResult(True,value=result,trace=['quantum.symbolic:host'],effects=[])
