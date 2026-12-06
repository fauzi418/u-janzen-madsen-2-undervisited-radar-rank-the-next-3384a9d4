O=open
from math import log as l,exp as e
from statistics import median as m
from json import*
from os import*
def p(w):return[(i,l(a))for i,a in enumerate(w)if a>0]
def o(r):
 q=p(r);n=len(q)
 if n<3:return 1.
 a=sum(x for x,y in q)/n;b=sum(y for x,y in q)/n
 return max(1.,e(sum((x-a)*(y-b)for x,y in q)/sum((x-a)**2 for x,y in q)))
def t(w):
 q=p(w);n=len(q)
 if n<3:return 1.
 return max(1.,e(m([(d[1]-c[1])/(d[0]-c[0])for i,c in enumerate(q)for d in q[i+1:]])))
def s(g):
 *_,a,F,_,_,d=g.values()
 if a>=25000:return
 h=len(d)//2
 w=m(d[:h]);x=m(d[h:])
 z=m(d[-3:]);y=min(m(d[-5:]),2*x)if x>0 else z
 if y<=0:return
 k=max(d)
 if k>=3*max(z,1)and d[-1]<.5*k:return
 r=max(1.,min(o(d[-7:]),t(d[-14:]),1.22))
 c=l(y*(sum(map(r.__pow__,range(1,16)))+15*r**15)/(100000-a))
 c+=.45*l(max(F/a*20,.1))
 c+=l(max(z/k,.05))
 c+=.3*l(max(min(d[-1]/max(d[-3],1),3),.05))
 return c-2 if w<=0 else c
v=getenv
i=v('MAKEFUN_INPUT_DIR','/input');u=v('MAKEFUN_OUTPUT_DIR','/output')
f=sorted(x for x in listdir(i)if x.endswith('.in'))
if f:
 d=load(O(i+'/'+f[0]))
 q=sorted([(-b,g['id'])for g in d['games']if(b:=s(g))is not None])
 r=[]if not q or q[0][0]>-.02 else [y for x,y in q if x<=.5][:10]
 makedirs(u,exist_ok=1)
 dump({'ranked':r},O(u+'/'+f[0][:-2]+'out','w'))
