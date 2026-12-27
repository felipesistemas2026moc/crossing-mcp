"""Synthetic temporal test. No external packages, personal media, filesystem or network."""
import math
import random
import time


def grupo(pesos,seed,role,b):
    rng=random.Random(seed+7919*b)
    w,bias,v=pesos
    err=linear=cubic=0.
    for _ in range(120):
        phase=rng.uniform(-3,3)
        omega=rng.uniform(.05,.8)
        scale=rng.uniform(.014,.15)
        angle=rng.uniform(-3,3)
        shift=rng.uniform(-.08,.08)
        def pos(t):
            u=phase+t*omega
            # Curved limbs in group 1, abrupt ease-out and landing in group 2.
            a=math.sin(u) if role==1 else min(1,max(-1,u))
            z=math.cos(u) if role==1 else abs(math.sin(u*.67))
            return (scale*(math.cos(angle)*a-math.sin(angle)*z)+t*shift,
                    scale*(math.sin(angle)*a+math.cos(angle)*z))
        A,B,Y,C,D=map(pos,(-3,-1,0,1,3))
        f=[[B[j]-A[j],(C[j]-B[j])*.5,D[j]-C[j]] for j in (0,1)]
        mag=max(1e-5,math.sqrt(sum(x*x for row in f for x in row)/3))
        e=[];l=[];c=[]
        for j in (0,1):
            x=[t/mag for t in f[j]+[abs(t) for t in f[1-j]]]
            z=bias.copy()
            for val,row in zip(x,w):
                for k,a in enumerate(row):z[k]+=a*val
            h=[math.tanh(a) for a in z]+x[:3]
            delta=max(-.48,min(.48,sum(a*y[0] for a,y in zip(h,v))))
            diff=(B[j]+C[j])*.5-Y[j]
            l.append(diff);e.append(diff+delta*mag)
            c.append((9*(B[j]+C[j])-A[j]-D[j])/16-Y[j])
        err+=math.hypot(*e)
        linear+=math.hypot(*l)
        cubic+=math.hypot(*c)
    return [round(x/120*1000,6) for x in (err,linear,cubic)]


def medir(lote):
    t=time.process_time()
    rows=[grupo(lote['pesos'],lote['semente'],lote['equipe'],i) for i in range(16)]
    return dict(lote=lote['lote'],blocos=rows,cpu_s=round(time.process_time()-t,6))


if __name__=='__main__':
    import json
    import sys
    print(json.dumps(medir(json.load(sys.stdin))))
