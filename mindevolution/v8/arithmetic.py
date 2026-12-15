"""Exact integer-coefficient regression, with no floating-point tolerance."""
from fractions import Fraction

def polynomial(points,degree):
    """Fit on degree+1 distinct abscissae, then require exact agreement.

    Return ascending integer coefficients, or None. Conflicting duplicate
    abscissae and rank-deficient fits are rejected. Degree <= 3.
    """
    if type(degree) is not int or not 1<=degree<=3:
        raise ValueError("degree outside supported range")
    unique={}
    for x,y in points:
        if type(x) is not int or type(y) is not int: return None
        if x in unique and unique[x]!=y: return None
        unique[x]=y
    n=degree+1
    if len(unique)<n: return None
    samples=sorted(unique.items())[:n]
    matrix=[[Fraction(x**j) for j in range(n)]+[Fraction(y)] for x,y in samples]
    for j in range(n):
        pivot=next((k for k in range(j,n) if matrix[k][j]),None)
        if pivot is None: return None
        matrix[j],matrix[pivot]=matrix[pivot],matrix[j]
        p=matrix[j][j]
        matrix[j]=[v/p for v in matrix[j]]
        for k in range(n):
            if k==j: continue
            p=matrix[k][j]
            matrix[k]=[a-p*b for a,b in zip(matrix[k],matrix[j])]
    coeffs=[row[-1] for row in matrix]
    if any(c.denominator!=1 or abs(c)>10**12 for c in coeffs): return None
    out=tuple(int(c) for c in coeffs)
    if any(sum(c*x**j for j,c in enumerate(out))!=y for x,y in unique.items()): return None
    while len(out)>1 and out[-1]==0:
        out=out[:-1]
    return out
