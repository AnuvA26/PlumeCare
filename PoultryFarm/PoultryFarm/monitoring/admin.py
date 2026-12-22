from django.contrib import admin
from .models import Device, Reading, SMSLog, RelayCommand, Area, AgriculturalOfficer
admin.site.site_header = 'Poultry Farm Administration'
admin.site.site_title = 'Poultry Farm Admin'
@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ('name','owner','key_prefix','enabled','last_seen','relay_enabled')
    readonly_fields = ('key_prefix','created_at','last_seen','relay1','relay2','relay_enabled')
    exclude = ('key_hash',)
    def has_add_permission(self,request): return False
@admin.register(Area)
class AreaAdmin(admin.ModelAdmin):
    list_display = ('division','district','upazila','union')
    search_fields = ('division','district','upazila','union')
@admin.register(AgriculturalOfficer)
class OfficerAdmin(admin.ModelAdmin):
    list_display = ('name','designation','area','phone','active')
    list_filter = ('active','area__division','area__district')
    search_fields = ('name','office','phone','area__upazila')
class LogAdmin(admin.ModelAdmin):
    def has_add_permission(self,request): return False
    def has_change_permission(self,request,obj=None): return False
@admin.register(Reading)
class ReadingAdmin(LogAdmin):
    list_display = ('device','received_at','temperature1_c','humidity1_percent','prediction')
    list_filter = ('device',)
@admin.register(SMSLog)
class SMSAdmin(LogAdmin):
    list_display = ('device','status','received_at','message')
    list_filter = ('status',)
@admin.register(RelayCommand)
class RelayAdmin(LogAdmin):
    list_display = ('device','channel','state','status','created_at')
