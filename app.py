import json, os, uuid, boto3
ddb=boto3.resource('dynamodb')
people=ddb.Table(os.environ['PARTICIPANTS_TABLE'])
slots=ddb.Table(os.environ['SCHEDULE_TABLE'])
ADMIN=os.environ['ADMIN_KEY']
def out(code,obj):
 return {'statusCode':code,'headers':{'content-type':'application/json; charset=utf-8','access-control-allow-origin':'*','access-control-allow-headers':'content-type,x-admin-key','access-control-allow-methods':'GET,POST,PUT,OPTIONS'},'body':json.dumps(obj,ensure_ascii=False)}
def scan(t):
 r=t.scan(); a=r.get('Items',[])
 while r.get('LastEvaluatedKey'):
  r=t.scan(ExclusiveStartKey=r['LastEvaluatedKey']); a+=r.get('Items',[])
 return a
def all_schedule():
 ps={p['participantId']:p['name'] for p in scan(people)}
 return [{'slotIndex':int(x['slotIndex']),'participantId':x['participantId'],'participantName':ps.get(x['participantId'],'（登録なし）')} for x in sorted(scan(slots),key=lambda x:int(x['slotIndex']))]
def replace(items):
 for x in scan(slots): slots.delete_item(Key={'slotIndex':x['slotIndex']})
 for x in items: slots.put_item(Item={'slotIndex':int(x['slotIndex']),'participantId':x['participantId']})
def match(ps):
 ps=sorted(ps,key=lambda p:len(p['availableSlots'])); owner={}
 def place(p,seen):
  ordered=sorted(p['availableSlots'],key=lambda s:(sum(s in q['availableSlots'] for q in ps),s))
  for s in ordered:
   if s in seen: continue
   seen.add(s); old=owner.get(s)
   if old is None or place(old,seen): owner[s]=p; return True
  return False
 for p in ps: place(p,set())
 return [{'slotIndex':int(s),'participantId':p['participantId']} for s,p in sorted(owner.items())]
def handler(event,context):
 method=event.get('requestContext',{}).get('http',{}).get('method','GET'); path=event.get('rawPath','/')
 if method=='OPTIONS': return out(200,{'ok':True})
 try:
  if method=='GET' and path.endswith('/participants'):
   return out(200,{'participants':[{'id':p['participantId'],'name':p['name'],'availableSlots':p['availableSlots']} for p in scan(people)]})
  if method=='POST' and path.endswith('/participants'):
   b=json.loads(event.get('body') or '{}'); name=str(b.get('name','')).strip(); ss=sorted(set(int(x) for x in b.get('availableSlots',[])))
   if not name or len(name)>50 or not ss or any(x<0 or x>71 for x in ss): return out(400,{'message':'名前と1〜72個の有効な希望枠を入力してください。'})
   if any(p['name'].casefold()==name.casefold() for p in scan(people)): return out(409,{'message':'この名前は登録済みです。'})
   pid=str(uuid.uuid4()); people.put_item(Item={'participantId':pid,'name':name,'availableSlots':ss}); return out(201,{'ok':True,'id':pid})
  if method=='GET' and path.endswith('/schedule'): return out(200,{'assignments':all_schedule()})
  if path.startswith('/admin/'):
   h=event.get('headers') or {}
   if not ADMIN or (h.get('x-admin-key') or h.get('X-Admin-Key'))!=ADMIN: return out(401,{'message':'主催者キーが違います。'})
   if method=='POST' and path.endswith('/admin/generate'):
    ps=scan(people); a=match(ps); replace(a); return out(200,{'assignments':all_schedule(),'assigned':len(a),'unassigned':max(0,len(ps)-len(a))})
   if method=='PUT' and path.endswith('/admin/schedule'):
    b=json.loads(event.get('body') or '{}'); a=b.get('assignments',[]); known={p['participantId'] for p in scan(people)}
    ss=[int(x['slotIndex']) for x in a]; ids=[x['participantId'] for x in a]
    if any(s<0 or s>71 for s in ss) or len(set(ss))!=len(ss) or len(set(ids))!=len(ids) or any(i not in known for i in ids): return out(400,{'message':'時間または参加者が重複・不正です。'})
    replace(a); return out(200,{'assignments':all_schedule()})
  return out(404,{'message':'APIが見つかりません。'})
 except Exception as e:
  print(repr(e)); return out(500,{'message':'サーバーエラー。CloudWatch Logsを確認してください。'})
