import csv, hashlib, json, math, secrets
from datetime import timedelta
from functools import wraps
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST, require_GET
from ml.inference import FEATURES, predict
from .models import Device, Reading, SMSLog, RelayCommand, Area, AgriculturalOfficer

def error(message, status=400): return JsonResponse({'error':message},status=status)

@require_GET
def health(request):
    """Unauthenticated LAN connectivity check; exposes no user/device data."""
    response = JsonResponse({
        'ok': True,
        'service': 'poultry-monitor',
        'server_time': timezone.now().isoformat(),
    })
    response['Cache-Control'] = 'no-store'
    return response

def digest(key): return hashlib.sha256(key.encode()).hexdigest()
def parse_body(request):
    try:
        data = json.loads(request.body)
        if not isinstance(data,dict): raise ValueError()
        return data
    except (ValueError, UnicodeError): return None

def device_auth(view):
    @wraps(view)
    def wrapper(request,*args,**kwargs):
        key = request.headers.get('X-Device-Key','')
        if not 20 <= len(key) <= 128: return error('Invalid device key',401)
        device = Device.objects.filter(key_hash=digest(key),enabled=True).first()
        if device is None: return error('Invalid device key',401)
        return view(request,device,*args,**kwargs)
    return wrapper

def register(request):
    if request.user.is_authenticated: return redirect('dashboard')
    form = UserCreationForm(request.POST or None)
    if request.method=='POST' and form.is_valid():
        user=form.save(); login(request,user); return redirect('dashboard')
    return render(request,'registration/register.html',{'form':form})

@login_required
@require_GET
def dashboard(request):
    devices = request.user.devices.order_by('id')
    device = devices.filter(pk=request.GET.get('device')).first() if str(request.GET.get('device','')).isdigit() else devices.first()
    return render(request,'monitoring/dashboard.html',{'devices':devices,'device':device})

@login_required
@require_POST
def add_device(request):
    name=request.POST.get('name','').strip()
    if not 1 <= len(name) <= 80: return HttpResponse('Device name must be 1–80 characters.',status=400)
    key=secrets.token_urlsafe(32)
    device=Device.objects.create(owner=request.user,name=name,key_hash=digest(key),key_prefix=key[:8])
    response=render(request,'monitoring/key.html',{'device':device,'key':key})
    response['Cache-Control']='no-store'; return response

@login_required
@require_POST
def rotate_key(request,pk):
    device=get_object_or_404(Device,pk=pk,owner=request.user)
    key=secrets.token_urlsafe(32)
    with transaction.atomic():
        Device.objects.filter(pk=pk).update(key_hash=digest(key),key_prefix=key[:8],last_seen=None,relay1=None,relay2=None,relay_enabled=False)
        device.commands.filter(status='pending').update(status='superseded',completed_at=timezone.now())
    response=render(request,'monitoring/key.html',{'device':device,'key':key})
    response['Cache-Control']='no-store'; return response

def parse_time(value):
    if value is None or value=='': return None
    if not isinstance(value,str): raise ValueError('Invalid timestamp')
    dt=parse_datetime(value)
    if dt is None: raise ValueError('Invalid timestamp')
    return timezone.make_aware(dt) if timezone.is_naive(dt) else dt

def number(value,lo,hi,integer=False,nullable=False):
    if nullable and value is None: return None
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not lo<=value<=hi or not math.isfinite(value): raise ValueError('Sensor value out of range')
    if integer and not isinstance(value,int): raise ValueError('Integer required')
    return value

def boolean(value):
    if type(value) is not bool: raise ValueError('Boolean required')
    return value

@csrf_exempt
@require_POST
@device_auth
def telemetry(request,device):
    data=parse_body(request)
    if data is None: return error('Invalid JSON')
    try:
        values={k:number(data[k],-40,80,nullable=True) if k.startswith('temperature') else number(data[k],0,100,nullable=True) if k.startswith('humidity') else number(data[k],0,4095,integer=True) for k in FEATURES}
        for n in (1,2):
            valid=boolean(data[f'dht{n}_valid'])
            t,h=f'temperature{n}_c',f'humidity{n}_percent'
            if valid and (values[t] is None or values[h] is None): raise ValueError('Valid DHT requires both readings')
            if not valid: values[t]=values[h]=None
            values[f'dht{n}_valid']=valid
        stamp=parse_time(data.get('timestamp'))
        uptime=number(data.get('uptime_ms',0),0,4294967295,integer=True)
        enabled=boolean(data.get('relay_enabled',False))
        r1=boolean(data['relay1']) if enabled else None
        r2=boolean(data['relay2']) if enabled else None
    except (KeyError,ValueError,OverflowError) as exc: return error(str(exc))
    label,confidence=predict(values)
    with transaction.atomic():
        reading=Reading.objects.create(device=device,timestamp=stamp,uptime_ms=uptime,prediction=label,confidence=confidence,**values)
        Device.objects.filter(pk=device.pk).update(last_seen=timezone.now(),relay1=r1,relay2=r2,relay_enabled=enabled)
    return JsonResponse({'ok':True,'reading_id':reading.pk,'prediction':label})

@csrf_exempt
@require_POST
@device_auth
def sms_status(request,device):
    data=parse_body(request)
    if data is None: return error('Invalid JSON')
    event=data.get('event_id'); msg=data.get('message'); status=data.get('status')
    if not isinstance(event,str) or not 1<=len(event)<=80 or not isinstance(msg,str) or not 1<=len(msg)<=320 or status not in ('submitted','failed','unknown'): return error('Invalid SMS event')
    try: stamp=parse_time(data.get('timestamp'))
    except (ValueError,OverflowError): return error('Invalid timestamp')
    SMSLog.objects.get_or_create(device=device,event_id=event,defaults={'message':msg,'status':status,'timestamp':stamp})
    return JsonResponse({'ok':True})

COMMAND_TTL=timedelta(seconds=30)
def expire(device):
    device.commands.filter(status='pending',created_at__lt=timezone.now()-COMMAND_TTL).update(status='expired',completed_at=timezone.now())
def online(device): return bool(device.enabled and device.last_seen and timezone.now()-device.last_seen<timedelta(seconds=15))

@csrf_exempt
@require_GET
@device_auth
def device_commands(request,device):
    expire(device)
    commands=list(device.commands.filter(status='pending').order_by('id').values('id','channel','state')[:20])
    return JsonResponse({'commands':commands})

@csrf_exempt
@require_POST
@device_auth
def device_ack(request,device):
    data=parse_body(request)
    if data is None: return error('Invalid JSON')
    try:
        pk=number(data['id'],1,2**53-1,integer=True)
        applied=boolean(data['applied']); state=boolean(data['state'])
    except (KeyError,ValueError): return error('Invalid acknowledgement')
    with transaction.atomic():
        cmd=device.commands.filter(pk=pk).first()
        if not cmd: return error('Unknown command',404)
        if cmd.status=='pending':
            status='applied' if applied and state==cmd.state else 'failed'
            updated=device.commands.filter(pk=pk,status='pending').update(status=status,completed_at=timezone.now())
            if updated and status == 'applied': Device.objects.filter(pk=device.pk).update(**{f'relay{cmd.channel}':state})
    return JsonResponse({'ok':True})

@login_required
@require_POST
def relay(request,pk):
    device=get_object_or_404(Device,pk=pk,owner=request.user)
    data=parse_body(request)
    if data is None or type(data.get('channel')) is not int or data['channel'] not in (1,2) or type(data.get('state')) is not bool: return error('Invalid command')
    if not online(device) or not device.relay_enabled: return error('Device offline or relay disabled in firmware',409)
    with transaction.atomic():
        expire(device)
        device.commands.filter(channel=data['channel'],status='pending').update(status='superseded',completed_at=timezone.now())
        cmd=RelayCommand.objects.create(device=device,channel=data['channel'],state=data['state'])
    return JsonResponse({'ok':True,'id':cmd.pk})

@login_required
@require_GET
def latest(request,pk):
    device=get_object_or_404(Device,pk=pk,owner=request.user)
    expire(device)
    keys=FEATURES+['dht1_valid','dht2_valid','received_at','timestamp','prediction','confidence']
    readings=list(device.readings.order_by('-received_at','-pk').values(*keys)[:60])
    sms=list(device.sms_logs.order_by('-received_at').values('message','status','received_at','timestamp')[:15])
    cmds=list(device.commands.order_by('-id').values('channel','state','status','created_at')[:8])
    response=JsonResponse({'online':online(device),'enabled':device.enabled,'relay_enabled':device.relay_enabled,'relay1':device.relay1,'relay2':device.relay2,'latest':readings[0] if readings else None,'history':list(reversed(readings)),'sms':sms,'commands':cmds})
    response['Cache-Control']='no-store'; return response

@login_required
@require_GET
def download(request,pk):
    device=get_object_or_404(Device,pk=pk,owner=request.user)
    fields=['timestamp','received_at','uptime_ms']+FEATURES+['dht1_valid','dht2_valid','prediction','confidence']
    response=HttpResponse(content_type='text/csv'); response['Content-Disposition']='attachment; filename="poultry_readings.csv"'
    writer=csv.writer(response); writer.writerow(fields)
    for row in device.readings.order_by('received_at').values_list(*fields).iterator(): writer.writerow(row)
    return response

@login_required
@require_GET
def officers(request):
    areas=Area.objects.all(); selected=None; results=[]
    area_id=request.GET.get('area','')
    if area_id.isdigit():
        selected=areas.filter(pk=area_id).first()
        if selected:
            results=AgriculturalOfficer.objects.filter(area=selected,active=True).order_by('name')
            if not results.exists() and selected.union:
                results=AgriculturalOfficer.objects.filter(area__division=selected.division,area__district=selected.district,area__upazila=selected.upazila,area__union='',active=True).order_by('name')
    return render(request,'monitoring/officers.html',{'areas':areas,'selected':selected,'officers':results})
