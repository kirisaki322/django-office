from django.contrib import admin

from .models import Workplace


@admin.register(Workplace)
class WorkplaceAdmin(admin.ModelAdmin):
    list_display = ('desk_number', 'office', 'room')
    search_fields = ('desk_number', 'office', 'room')
