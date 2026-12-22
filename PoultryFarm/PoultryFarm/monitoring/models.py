from django.conf import settings
from django.db import models
class Device(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='devices')
    name = models.CharField(max_length=80)
    key_hash = models.CharField(max_length=64,unique=True,editable=False)
    key_prefix = models.CharField(max_length=12,editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField(null=True,blank=True)
    enabled = models.BooleanField(default=True)
    relay1 = models.BooleanField(null=True,blank=True)
    relay2 = models.BooleanField(null=True,blank=True)
    relay_enabled = models.BooleanField(default=False)
    def __str__(self): return f'{self.name} ({self.owner})'
class Reading(models.Model):
    device = models.ForeignKey(Device,on_delete=models.CASCADE,related_name='readings')
    received_at = models.DateTimeField(auto_now_add=True,db_index=True)
    timestamp = models.DateTimeField(null=True,blank=True)
    uptime_ms = models.BigIntegerField(default=0)
    temperature1_c = models.FloatField(null=True,blank=True)
    humidity1_percent = models.FloatField(null=True,blank=True)
    temperature2_c = models.FloatField(null=True,blank=True)
    humidity2_percent = models.FloatField(null=True,blank=True)
    mq135_1_raw = models.PositiveSmallIntegerField()
    mq135_2_raw = models.PositiveSmallIntegerField()
    ldr1_raw = models.PositiveSmallIntegerField()
    ldr2_raw = models.PositiveSmallIntegerField()
    dht1_valid = models.BooleanField(default=False)
    dht2_valid = models.BooleanField(default=False)
    prediction = models.CharField(max_length=32,blank=True)
    confidence = models.FloatField(null=True,blank=True)
    class Meta:
        indexes = [models.Index(fields=['device','-received_at'],name='reading_dev_time')]
class SMSLog(models.Model):
    device = models.ForeignKey(Device,on_delete=models.CASCADE,related_name='sms_logs')
    event_id = models.CharField(max_length=80)
    message = models.CharField(max_length=320)
    status = models.CharField(max_length=16,choices=[('submitted','Submitted'),('failed','Failed'),('unknown','Unknown')])
    received_at = models.DateTimeField(auto_now_add=True)
    timestamp = models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['device','event_id'],name='unique_sms_event')]
class RelayCommand(models.Model):
    device = models.ForeignKey(Device,on_delete=models.CASCADE,related_name='commands')
    channel = models.PositiveSmallIntegerField(choices=[(1,'Relay 1'),(2,'Relay 2')])
    state = models.BooleanField()
    status = models.CharField(max_length=16,default='pending',choices=[(s,s.title()) for s in ['pending','applied','failed','expired','superseded']])
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True,blank=True)
class Area(models.Model):
    division = models.CharField(max_length=80)
    district = models.CharField(max_length=80)
    upazila = models.CharField(max_length=80)
    union = models.CharField(max_length=80,blank=True)
    class Meta:
        ordering = ['division','district','upazila','union']
        constraints = [models.UniqueConstraint(fields=['division','district','upazila','union'],name='unique_area')]
    def __str__(self): return ' / '.join(filter(None,[self.division,self.district,self.upazila,self.union]))
class AgriculturalOfficer(models.Model):
    area = models.ForeignKey(Area,on_delete=models.CASCADE,related_name='officers')
    name = models.CharField(max_length=120)
    designation = models.CharField(max_length=120)
    office = models.CharField(max_length=150)
    phone = models.CharField(max_length=30)
    address = models.TextField(blank=True)
    active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)
    def __str__(self): return self.name
