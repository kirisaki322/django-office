from django.contrib import admin

from .models import Workplace


@admin.register(Workplace)
class WorkplaceAdmin(admin.ModelAdmin):
    list_display = ('code', 'office', 'room')
    search_fields = ('code', 'office', 'room')
