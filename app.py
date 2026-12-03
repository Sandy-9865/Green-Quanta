"""GreenQuanta local API and simulation server."""
from __future__ import annotations
import json, os, random, sqlite3, time
from contextlib import contextmanager
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).parent
WEB = ROOT / "web"
DB = Path(os.getenv("GREENQUANTA_DB_PATH", "/tmp/greenquanta.db" if os.getenv("VERCEL") else ROOT / "greenquanta.db"))
NODES = {
 "A":{"name":"North Gate","x":90,"y":72}, "B":{"name":"Civic Square","x":275,"y":55},
 "C":{"name":"River Junction","x":470,"y":102}, "D":{"name":"Market Loop","x":120,"y":235},
 "E":{"name":"Central Exchange","x":320,"y":210}, "F":{"name":"Garden District","x":510,"y":245},
 "G":{"name":"South Terminal","x":215,"y":385}, "H":{"name":"University East","x":430,"y":390},
 "I":{"name":"Harbor Link","x":600,"y":135}}
ROADS = [
 ("R01","Northline", "A","B",4.2,34,.28),("R02","Riverway", "B","C",5.0,42,.44),("R03","Civic Arc", "A","D",3.6,29,.18),
 ("R04","Market Street", "D","E",3.2,26,.62),("R05","Exchange Blvd", "B","E",3.0,25,.38),("R06","Eastbank Road", "C","F",3.8,31,.55),
 ("R07","Garden Link", "E","F",4.1,33,.22),("R08","South Loop", "D","G",4.5,36,.31),("R09","University Ave", "E","G",3.4,28,.47),
 ("R10","Campus Way", "E","H",4.6,37,.16),("R11","Terminal Road", "G","H",3.0,24,.25),("R12","Harbor Spur", "F","I",3.3,27,.69),
 ("R13","Crosswind", "C","I",3.1,25,.20),("R14","Greenway", "B","D",5.8,46,.12),("R15","Crescent Road", "F","H",5.4,44,.35),
 ("R16","Canal Street", "C","E",4.4,35,.33),("R17","Old Town Cut", "A","E",6.2,50,.71),("R18","Park Connector", "D","F",8.0,60,.09)]
state={r[0]:{"congestion":r[6],"blocked":False,"volume":int(15+r[6]*30)} for r in ROADS}
history=[]
WEIGHTS={"time":.34,"congestion":.24,"fuel":.22,"co2":.20}

@contextmanager
def db_connect():
 conn=sqlite3.connect(DB);conn.row_factory=sqlite3.Row
 try:
  yield conn
  conn.commit()
 except Exception:
  conn.rollback();raise
 finally:conn.close()

def init_db():
 with db_connect() as conn:
  conn.executescript("""CREATE TABLE IF NOT EXISTS road_state(road_id TEXT PRIMARY KEY, congestion REAL NOT NULL, blocked INTEGER NOT NULL, volume INTEGER NOT NULL);
  CREATE TABLE IF NOT EXISTS optimization_runs(id INTEGER PRIMARY KEY, at TEXT NOT NULL, origin TEXT NOT NULL, destination TEXT NOT NULL, route TEXT NOT NULL, fitness REAL NOT NULL);
  CREATE TABLE IF NOT EXISTS sensor_readings(id INTEGER PRIMARY KEY, sensor_id TEXT NOT NULL, road_id TEXT NOT NULL, vehicle_count INTEGER NOT NULL, density REAL NOT NULL, timestamp TEXT NOT NULL, received_at TEXT NOT NULL);""")
  rows=conn.execute("SELECT road_id,congestion,blocked,volume FROM road_state").fetchall()
  for row in rows:
   if row["road_id"] in state:state[row["road_id"]].update(congestion=row["congestion"],blocked=bool(row["blocked"]),volume=row["volume"])
  history.extend(dict(at=r["at"],origin=r["origin"],destination=r["destination"],route=json.loads(r["route"]),fitness=r["fitness"]) for r in conn.execute("SELECT at,origin,destination,route,fitness FROM optimization_runs ORDER BY id DESC LIMIT 30"))

def persist_road(road_id):
 with db_connect() as conn:
  r=state[road_id];conn.execute("INSERT INTO road_state VALUES(?,?,?,?) ON CONFLICT(road_id) DO UPDATE SET congestion=excluded.congestion,blocked=excluded.blocked,volume=excluded.volume",(road_id,r["congestion"],int(r["blocked"]),r["volume"]))

def persist_run(item):
 with db_connect() as conn:
  conn.execute("INSERT INTO optimization_runs(at,origin,destination,route,fitness) VALUES(?,?,?,?,?)",(item["at"],item["origin"],item["destination"],json.dumps(item["route"]),item["fitness"]))
  conn.execute("DELETE FROM optimization_runs WHERE id NOT IN (SELECT id FROM optimization_runs ORDER BY id DESC LIMIT 1000)")

init_db()

def network():
 return {"nodes":NODES,"roads":[{"id":i,"name":n,"from":a,"to":b,"distance_km":d,"base_minutes":t,**state[i]} for i,n,a,b,d,t,_ in ROADS]}

def metrics(path):
 edges=[]
 for a,b in zip(path,path[1:]):
  edge=next((r for r in network()["roads"] if {r["from"],r["to"]}=={a,b}),None)
  if not edge or edge["blocked"]: return None
  edges.append(edge)
 dist=sum(e["distance_km"] for e in edges)
 mins=sum(e["base_minutes"]*(1+1.35*e["congestion"]**2) for e in edges)
 congestion=sum(e["congestion"]*e["distance_km"] for e in edges)/max(dist,.001)
 # Transparent demo assumptions: 7.2 L/100 km adjusted by congestion; 2.31 kg CO2/L.
 fuel=dist*.072*(1+.38*congestion)
 co2=round(fuel,3)*2.31
 return {"nodes":path,"roads":[e["id"] for e in edges],"distance_km":round(dist,2),"time_min":round(mins,1),"congestion":round(congestion,3),"fuel_l":round(fuel,3),"co2_kg":round(co2,3)}

def score(m,w):
 # Normalize against conservative route reference values, clamp to keep rare detours bounded.
 terms={"time":min(m["time_min"]/90,1.5),"congestion":m["congestion"],"fuel":min(m["fuel_l"]/3,1.5),"co2":min(m["co2_kg"]/7,1.5)}
 return round(sum(terms[k]*w[k] for k in terms),6),terms

def paths(src,dst,limit=500):
 adj={n:[] for n in NODES}
 for r in network()["roads"]:
  if not r["blocked"]:
   adj[r["from"]].append((r["to"],r["id"]));adj[r["to"]].append((r["from"],r["id"]))
 found=[]; stack=[(src,[src])]
 while stack and len(found)<limit:
  cur,p=stack.pop()
  if cur==dst: found.append(p);continue
  for nxt,_ in adj[cur]:
   if nxt not in p: stack.append((nxt,p+[nxt]))
 return found

def dijkstra(src,dst,w):
 # Exact deterministic shortest path for the same additive multi-objective edge cost.
 import heapq
 dist={src:0};prev={};q=[(0,src)]
 while q:
  cost,u=heapq.heappop(q)
  if cost!=dist[u]: continue
  if u==dst: break
  for v,_ in [(r["to"],r["id"]) for r in network()["roads"] if not r["blocked"] and r["from"]==u]+[(r["from"],r["id"]) for r in network()["roads"] if not r["blocked"] and r["to"]==u]:
   m=metrics([u,v]); edge,_=score(m,w); new=cost+edge
   if new<dist.get(v,float("inf")): dist[v]=new;prev[v]=u;heapq.heappush(q,(new,v))
 if dst not in dist: raise ValueError("No valid route connects these locations.")
 p=[dst]
 while p[-1]!=src:p.append(prev[p[-1]])
 p.reverse();m=metrics(p);m["fitness"]=score(m,w)[0];return m

def qpso(src,dst,w,pop=28,iterations=60,seed=17):
 """Discrete QPSO: particles are valid simple node paths. A quantum-inspired
 contraction step samples path edits toward pbest/gbest waypoints; Dijkstra
 repairs each waypoint chain into connected, cycle-free path segments."""
 pop=max(6,min(100,int(pop)));iterations=max(10,min(250,int(iterations)));rng=random.Random(seed)
 candidates=paths(src,dst)
 if not candidates: raise ValueError("No valid route connects these locations.")
 def evaluate(p):
  m=metrics(p)
  return (score(m,w)[0],m) if m else (float("inf"),None)
 def repair(anchor,guide):
  # Select a waypoint from guide and splice shortest valid segments through it.
  common=[n for n in guide[1:-1] if n in NODES]
  waypoint=rng.choice(common) if common and rng.random()<.78 else rng.choice(list(NODES))
  if waypoint in (src,dst): waypoint=rng.choice(list(NODES))
  try:
   left=dijkstra(src,waypoint,w)["nodes"];right=dijkstra(waypoint,dst,w)["nodes"]
   joined=left+right[1:]
   # If a splice repeats nodes, use exact graph search to repair instead.
   if len(set(joined))!=len(joined): return dijkstra(src,dst,w)["nodes"]
   return joined
  except ValueError:return dijkstra(src,dst,w)["nodes"]
 particles=[rng.choice(candidates) for _ in range(pop)];pb=list(particles);pbscore=[evaluate(p)[0] for p in pb]
 gidx=min(range(pop),key=lambda i:pbscore[i]);gb=list(pb[gidx]);gbscore=pbscore[gidx];conv=[];start=time.perf_counter()
 for it in range(iterations):
  mbest=set(n for p in pb for n in p);beta=1.0-.5*it/max(iterations-1,1)
  for i,p in enumerate(particles):
   guide=pb[i] if rng.random()<.5 else gb
   # Mean-best membership modulates contraction/expansion; sampling chooses discrete route edits.
   if rng.random()<min(.96,beta*(.55+.45*len(mbest)/len(NODES))): particles[i]=repair(p,guide)
   s,_=evaluate(particles[i])
   if s<pbscore[i]:pb[i]=particles[i];pbscore[i]=s
  gi=min(range(pop),key=lambda i:pbscore[i])
  if pbscore[gi]<gbscore:gb=list(pb[gi]);gbscore=pbscore[gi]
  conv.append(gbscore)
 m=metrics(gb);m["fitness"]=gbscore
 return {"route":m,"convergence":conv,"iterations":iterations,"population":pop,"seed":seed,"elapsed_ms":round((time.perf_counter()-start)*1000,2),"engine":"Discrete quantum-inspired PSO"}

def optimize(payload):
 src=payload.get("origin","A");dst=payload.get("destination","H")
 if src not in NODES or dst not in NODES or src==dst:raise ValueError("Choose two different locations from the network.")
 w={k:float(payload.get("weights",WEIGHTS).get(k,WEIGHTS[k])) for k in WEIGHTS}
 if any(v<0 for v in w.values()) or sum(w.values())<=0:raise ValueError("Objective weights must be non-negative, with a positive total.")
 total=sum(w.values());w={k:v/total for k,v in w.items()}
 baseline=dijkstra(src,dst,w);q=qpso(src,dst,w,payload.get("population",28),payload.get("iterations",60),payload.get("seed",17))
 for m in (baseline,q["route"]):
  m["fitness"],m["contributions"]=score(m,w)
 result={"origin":src,"destination":dst,"weights":w,"dijkstra":baseline,"qpso":q["route"],"convergence":q["convergence"],"iterations":q["iterations"],"population":q["population"],"seed":q["seed"],"elapsed_ms":q["elapsed_ms"],"mode":"SIMULATION"}
 item={"at":datetime.now(timezone.utc).isoformat(),"origin":src,"destination":dst,"route":q["route"]["roads"],"fitness":q["route"]["fitness"]};history.insert(0,item);del history[30:];persist_run(item)
 return result

def validate_sensor(payload):
 required=("sensor_id","road_id","vehicle_count","density","timestamp")
 if any(k not in payload for k in required):raise ValueError("Required fields: sensor_id, road_id, vehicle_count, density, timestamp.")
 if payload["road_id"] not in state:raise ValueError("Unknown road_id.")
 try:d=float(payload["density"]);count=int(payload["vehicle_count"]);datetime.fromisoformat(payload["timestamp"].replace("Z","+00:00"))
 except Exception:raise ValueError("density, vehicle_count, or timestamp is invalid.")
 if not 0<=d<=1 or count<0:raise ValueError("density must be 0..1 and vehicle_count cannot be negative.")
 return {"sensor_id":str(payload["sensor_id"]),"road_id":payload["road_id"],"vehicle_count":count,"density":d,"timestamp":payload["timestamp"]}

class Handler(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def send(self,status,obj,ctype="application/json"):
  body=obj if isinstance(obj,bytes) else json.dumps(obj).encode()
  self.send_response(status);self.send_header("Content-Type",ctype);self.send_header("Access-Control-Allow-Origin","*");self.send_header("Access-Control-Allow-Headers","Content-Type");self.send_header("Access-Control-Allow-Methods","GET,POST,OPTIONS");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
 def do_OPTIONS(self):self.send(204,b"")
 def do_GET(self):
  path=urlparse(self.path).path
  if path=="/api/v1/health":return self.send(200,{"status":"ok","mode":"SIMULATION","optimizer":"Discrete quantum-inspired PSO"})
  if path=="/api/v1/network":return self.send(200,network())
  if path=="/api/v1/traffic":return self.send(200,{"mode":"SIMULATION","roads":network()["roads"]})
  if path=="/api/v1/optimization/history":return self.send(200,history)
  if path=="/api/v1/sensors":
   with db_connect() as conn:
    rows=conn.execute("SELECT sensor_id,road_id,vehicle_count,density,timestamp,received_at FROM sensor_readings ORDER BY id DESC LIMIT 100").fetchall()
   return self.send(200,{"mode":"SENSOR INPUTS","sensors":[dict(r) for r in rows]})
  if path=="/api/v1/analytics":return self.send(200,{"assumptions":{"fuel_l_per_100km":7.2,"co2_kg_per_l":2.31},"history":history})
  if path=="/" or path in ("/style.css","/app.js") or path.startswith("/web/"):
   asset={"/style.css":"style.css","/app.js":"app.js"}.get(path)
   file=(WEB/"index.html" if path=="/" else WEB/(asset or path.removeprefix("/web/"))).resolve()
   if not file.is_relative_to(WEB.resolve()):return self.send(404,{"error":"Not found"})
   try:return self.send(200,file.read_bytes(),"text/html" if file.suffix==".html" else "text/css" if file.suffix==".css" else "text/javascript")
   except OSError:return self.send(404,{"error":"Not found"})
  return self.send(404,{"error":"Unknown endpoint"})
 def do_POST(self):
  try:payload=json.loads(self.rfile.read(int(self.headers.get("Content-Length",0))) or b"{}")
  except Exception:return self.send(400,{"error":"Request body must be valid JSON."})
  path=urlparse(self.path).path
  try:
   if path=="/api/v1/optimize":return self.send(200,optimize(payload))
   if path=="/api/v1/traffic/simulate":
    road=payload.get("road_id");
    if road not in state: return self.send(404,{"error":"Unknown road id."})
    if "congestion" in payload:state[road]["congestion"]=max(0,min(1,float(payload["congestion"])))
    if "blocked" in payload:state[road]["blocked"]=bool(payload["blocked"])
    persist_road(road)
    return self.send(200,network())
   if path.startswith("/api/v1/roads/") and path.endswith("/status"):
    road=path.split("/")[-2]
    if road not in state:return self.send(404,{"error":"Unknown road id."})
    if "blocked" in payload:state[road]["blocked"]=bool(payload["blocked"])
    if "congestion" in payload:state[road]["congestion"]=max(0,min(1,float(payload["congestion"])))
    if not any(k in payload for k in ("blocked","congestion")):return self.send(422,{"error":"Provide blocked and/or congestion."})
    persist_road(road)
    return self.send(200,{"road":road,**state[road]})
   if path=="/api/v1/network/reset":
    for r in ROADS:state[r[0]]={"congestion":r[6],"blocked":False,"volume":int(15+r[6]*30)}
    with db_connect() as conn:conn.execute("DELETE FROM road_state")
    return self.send(200,network())
   if path=="/api/v1/sensors/traffic":
    reading=validate_sensor(payload)
    state[reading["road_id"]].update(congestion=reading["density"],volume=reading["vehicle_count"])
    persist_road(reading["road_id"])
    with db_connect() as conn:conn.execute("INSERT INTO sensor_readings(sensor_id,road_id,vehicle_count,density,timestamp,received_at) VALUES(?,?,?,?,?,?)",(reading["sensor_id"],reading["road_id"],reading["vehicle_count"],reading["density"],reading["timestamp"],datetime.now(timezone.utc).isoformat()))
    return self.send(202,{"accepted":True,"sensor_id":reading["sensor_id"],"road_id":reading["road_id"],"mode":"SENSOR INPUT RECEIVED"})
   return self.send(404,{"error":"Unknown endpoint"})
  except ValueError as e:return self.send(422,{"error":str(e)})
  except Exception as e:return self.send(500,{"error":str(e)})

if __name__=="__main__":
 host=os.getenv("GREENQUANTA_HOST","0.0.0.0")
 port=int(os.getenv("GREENQUANTA_PORT","8000"));print(f"GreenQuanta simulation server at http://{host}:{port}")
 ThreadingHTTPServer((host,port),Handler).serve_forever()
