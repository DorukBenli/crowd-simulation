"""Optional dynamic queue feedback for agents on the same required first leg."""
import numpy as np

def queue18(director,codes,*,spacing=.5,service=2.,seed=18,**task):
    # FCFS for staggered departures with the same leg, speed and flow seed.
    # The service time occupies the beginning of the planned dwell.
    if not 0<service<=10 or spacing<0 or not np.isfinite([spacing,service]).all():
        raise ValueError("Invalid spacing or service duration")
    if set(task)&{"leg","wait","draw","stays"}:
        raise ValueError("Use the common initial leg and let the queue determine waits")
    sites=task.get("sites",("10","07"))
    origin=task.get("anchors",("04","05P"))[0]
    config=dict(seed=task.get("route_seed",73),pressure=task.get("pressure",0.))
    hour=task.get("hour",12.)
    if origin in sites or origin not in director.roads.names or not set(sites)<=set(director.roads.names):
        raise ValueError("Use a supported origin distinct from both sites")
    arrival=np.array([director.roads.walk(origin,x,**config) for x in sites])
    available=np.zeros(2)
    rows=[]
    for i,z in enumerate(codes):
        depart=i*spacing
        wait=np.maximum(available-depart-arrival,0.).tolist()
        row=director.plan(z,**{**task,"hour":(hour+depart/60)%24,"wait":wait,"draw":seed+i})
        if row["feasible"] and row["choice"]>0:
            j=(row["choice"]-1)//2
            event=row["events"][1]
            assert event["node"]==sites[j] and np.isclose(event["arrival"],arrival[j])
            start=depart+event["arrival"]+event["wait"]
            assert start+1e-6>=available[j]
            available[j]=start+service
        rows.append(dict(depart=depart,plan=row))
    return rows
