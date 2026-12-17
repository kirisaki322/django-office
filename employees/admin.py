from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User

from .models import Employee, EmployeePhoto, EmployeeSkill, Skill


class EmployeeInline(admin.StackedInline):
    model = Employee
    fields = ('patronymic', 'gender', 'email', 'position', 'hired_on', 'workplace', 'description')
    extra = 0


admin.site.unregister(User)


@admin.register(User)
class UserWithEmployeeAdmin(UserAdmin):
    inlines = [EmployeeInline]


class EmployeeSkillInline(admin.TabularInline):
    model = EmployeeSkill
    extra = 0


class EmployeePhotoInline(admin.TabularInline):
    model = EmployeePhoto
    extra = 0


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = ('__str__', 'email', 'position', 'hired_on', 'workplace')
    search_fields = ('full_name', 'user__first_name', 'user__last_name', 'patronymic', 'email', 'position')
    list_select_related = ('user', 'workplace')
    inlines = [EmployeeSkillInline, EmployeePhotoInline]


@admin.register(Skill)
class SkillAdmin(admin.ModelAdmin):
    search_fields = ('name',)


@admin.register(EmployeeSkill)
class EmployeeSkillAdmin(admin.ModelAdmin):
    list_display = ('employee', 'skill', 'level')
    list_select_related = ('employee__user', 'skill')
