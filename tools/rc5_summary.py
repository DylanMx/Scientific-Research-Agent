"""Recompute aggregate automatic ceilings. Human judgments and prompts are private."""
import math
def wilson(k,n):
    z=1.959963984540054
    a=k/n+z*z/(2*n)
    b=z*math.sqrt(k*(n-k)/n**3+z*z/(4*n*n))
    return [(a+i*b)/(1+z*z/n) for i in (-1,1)]
def report(label,cells,n):
    both,only_first,only_second,neither=cells
    if sum(cells)!=n or any(type(v)!=int or v<0 for v in cells):
        raise ValueError('cohort')
    for method,k in zip(label,[both+only_first,both+only_second]):
        print(method,k,n,wilson(k,n))
        if method=='Graph' and k*5<4*n:
            print('TARGET_MISSED at automatic ceiling')
    m=only_first+only_second
    if m:
        print('Exploratory exact McNemar',min(1,2*sum(math.comb(m,i) for i in range(min(only_first,only_second)+1))/2**m))
if __name__=='__main__':
    report(['Manual','Graph'],[11,0,1,4],16)
    report(['LLM only','Standard RAG'],[0,3,2,3],8)
    print('Required documents, all present',7,7,wilson(7,7))
    print('Historical T, owner confirmed with AI assistance. Corrected strict counts: Manual 11/16, Graph 12/16, B0 1/8, B1 2/8.')
