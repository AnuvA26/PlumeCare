"""Explicit simulated hardware test. Use a separate test device key."""
import argparse, random, time, uuid
import requests
p=argparse.ArgumentParser();p.add_argument('--key',required=True);p.add_argument('--url',default='http://127.0.0.1:8000');p.add_argument('--sms',action='store_true');a=p.parse_args();url=a.url.rstrip('/');s=requests.Session();s.headers['X-Device-Key']=a.key
r=[False,False];start=time.monotonic();sms_done=False
def post(path,data):
    res=s.post(url+path,json=data,timeout=5);res.raise_for_status();return res.json()
while True:
    try:
        data={'temperature1_c':round(random.uniform(26,32),2),'humidity1_percent':round(random.uniform(55,70),2),'temperature2_c':round(random.uniform(26,32),2),'humidity2_percent':round(random.uniform(55,70),2),'mq135_1_raw':random.randint(600,1400),'mq135_2_raw':random.randint(600,1400),'ldr1_raw':random.randint(1000,2500),'ldr2_raw':random.randint(1000,2500),'dht1_valid':True,'dht2_valid':True,'uptime_ms':int((time.monotonic()-start)*1000)%2**32,'relay_enabled':True,'relay1':r[0],'relay2':r[1]}
        print(post('/api/telemetry/',data));res=s.get(url+'/api/device/commands/',timeout=5);res.raise_for_status()
        for c in res.json()['commands']:
            r[c['channel']-1]=c['state'];print('SIMULATED RELAY',c);post('/api/device/ack/',{'id':c['id'],'applied':True,'state':c['state']})
        if a.sms and not sms_done:
            post('/api/sms-status/',{'event_id':uuid.uuid4().hex,'message':'SIMULATED SMS TEST — no actual SMS sent','status':'submitted'});sms_done=True
    except requests.RequestException as e: print(e)
    time.sleep(2)
