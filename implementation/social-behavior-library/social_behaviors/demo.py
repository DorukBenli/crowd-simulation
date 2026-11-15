"""Deterministic synthetic fixtures with authored labels, not human annotations."""
import math


def synthetic_cases():
    cases=[]
    specs=[('dwelling',2,0,False),('waiting',2,0,False),('walking',1,1,False),
           ('walking_together',3,1,False),('gathering',2,0,False),('dispersing',2,0,False),
           ('transitioning',2,1,False),('unknown',1,1,True)]
    for label,n,speed,mixed in specs:
        tracks=[]
        for i in range(n):
            samples=[]
            for t in range(21):
                x=speed*(min(t,10) if mixed else t)
                y=(i-(n-1)/2)*0.8
                if label=='gathering':
                    y=(i-0.5)*(4-0.15*t)
                elif label=='dispersing':
                    y=(i-0.5)*(1+0.15*t)
                samples.append([t,x,y])
            tracks.append({'id':f'synthetic-{i}','samples':samples})
        context={}
        if label=='waiting':
            context={'zone_function':'shuttle_stop','schedule_event':'shuttle_departure','minutes_to_event':5}
        elif label=='transitioning':
            context={'zone_function':'corridor','schedule_event':'class_end','minutes_to_event':0}
        pairs=[[i,j] for i in range(n) for j in range(i+1,n)] if label not in ('gathering','dispersing') else []
        cases.append({'name':label,'label':label,'context':context,'group_pairs':pairs,
                      'data':{'schema_version':1,'units':'m','tracks':tracks}})
    return cases
