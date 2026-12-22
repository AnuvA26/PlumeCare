import json
from datetime import timedelta
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from .models import Device, Reading, SMSLog, RelayCommand, Area, AgriculturalOfficer
from .views import digest

class IntegrationTests(TestCase):
    def setUp(self):
        U=get_user_model(); self.user=U.objects.create_user('farmer',password='Test-only-password-85!');self.other=U.objects.create_user('other',password='Test-only-password-86!')
        self.key='test-key-'+'a'*40;self.device=Device.objects.create(owner=self.user,name='Barn A',key_hash=digest(self.key),key_prefix=self.key[:8]);self.client.force_login(self.user)
        self.headers={'HTTP_X_DEVICE_KEY':self.key}
        self.data={'temperature1_c':29.5,'humidity1_percent':60,'temperature2_c':30,'humidity2_percent':62,'mq135_1_raw':1000,'mq135_2_raw':1100,'ldr1_raw':1200,'ldr2_raw':1300,'dht1_valid':True,'dht2_valid':True,'uptime_ms':2000,'relay_enabled':True,'relay1':False,'relay2':False}
    def post(self,name,data,args=None,auth=True): return self.client.post(reverse(name,args=args),json.dumps(data),content_type='application/json',**(self.headers if auth else {}))
    @patch('monitoring.views.predict',return_value=('Not trained',None))
    def test_full_telemetry_relay_sms_flow(self,_):
        self.assertEqual(self.post('telemetry',self.data).status_code,200)
        self.assertEqual(Reading.objects.count(),1)
        latest=self.client.get(reverse('latest',args=[self.device.pk])).json();self.assertTrue(latest['online']);self.assertEqual(latest['latest']['temperature1_c'],29.5)
        res=self.post('relay',{'channel':1,'state':True},[self.device.pk],False);self.assertEqual(res.status_code,200);pk=res.json()['id']
        commands=self.client.get(reverse('device_commands'),**self.headers).json()['commands'];self.assertEqual(commands,[{'id':pk,'channel':1,'state':True}])
        self.assertEqual(self.post('device_ack',{'id':pk,'applied':True,'state':True}).status_code,200);self.assertEqual(RelayCommand.objects.get(pk=pk).status,'applied')
        self.device.refresh_from_db();self.assertTrue(self.device.relay1)
        sms={'event_id':'event1','message':'Test only','status':'submitted'}
        self.assertEqual(self.post('sms_status',sms).status_code,200);self.assertEqual(self.post('sms_status',sms).status_code,200);self.assertEqual(SMSLog.objects.count(),1)
        self.assertContains(self.client.get(reverse('download',args=[self.device.pk])),'temperature1_c')
    def test_key_and_owner_isolation(self):
        self.assertEqual(self.post('telemetry',self.data,auth=False).status_code,401)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse('latest',args=[self.device.pk])).status_code,404)
        self.assertEqual(self.post('relay',{'channel':1,'state':True},[self.device.pk],False).status_code,404)
        self.assertEqual(self.client.post(reverse('rotate_key',args=[self.device.pk])).status_code,404)
    @patch('monitoring.views.predict',return_value=('Invalid sensor data',None))
    def test_invalid_readings(self,_):
        self.assertEqual(self.post('telemetry',{**self.data,'mq135_1_raw':4096}).status_code,400)
        self.assertEqual(self.post('telemetry',{**self.data,'temperature1_c':None}).status_code,400)
        self.assertEqual(self.post('telemetry',{**self.data,'dht1_valid':False}).status_code,200)
        self.assertIsNone(Reading.objects.get().temperature1_c)
    def test_expiration_and_disabled_relay(self):
        self.assertEqual(self.post('relay',{'channel':1,'state':True},[self.device.pk],False).status_code,409)
        cmd=RelayCommand.objects.create(device=self.device,channel=1,state=True);RelayCommand.objects.filter(pk=cmd.pk).update(created_at=timezone.now()-timedelta(seconds=31))
        self.assertEqual(self.client.get(reverse('device_commands'),**self.headers).json()['commands'],[]);cmd.refresh_from_db();self.assertEqual(cmd.status,'expired')
    def test_registration_and_rotation(self):
        response=self.client.post(reverse('add_device'),{'name':'Second device'});self.assertEqual(response.status_code,200)
        key=response.context['key'];d=Device.objects.get(name='Second device');self.assertEqual(d.key_hash,digest(key));self.assertNotEqual(key,d.key_hash)
        response=self.client.post(reverse('rotate_key',args=[self.device.pk]));self.assertEqual(response.status_code,200);self.assertEqual(self.post('telemetry',self.data).status_code,401)
    def test_officer_directory_and_templates(self):
        area=Area.objects.create(division='Test division',district='Test district',upazila='Test upazila');AgriculturalOfficer.objects.create(area=area,name='Test officer',designation='Officer',office='Test office',phone='000-test')
        self.assertContains(self.client.get(reverse('officers'),{'area':area.pk}),'Test officer')
        self.assertContains(self.client.get(reverse('dashboard')),'Farm dashboard')
        self.assertEqual(self.client.get('/admin/').status_code,302)
        self.client.logout();self.assertEqual(self.client.get(reverse('dashboard')).status_code,302);self.assertContains(self.client.get(reverse('login')),'Welcome back')
    def test_csrf_for_user_actions(self):
        c=Client(enforce_csrf_checks=True);c.force_login(self.user)
        self.assertEqual(c.post(reverse('add_device'),{'name':'blocked'}).status_code,403)
        self.assertEqual(c.post(reverse('logout')).status_code,403)

    def test_health_endpoint_is_public_and_returns_ok(self):
        response = Client().get('/api/health/')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['ok'])
        self.assertEqual(response.json()['service'], 'poultry-monitor')

