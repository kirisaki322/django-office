from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache

from .models import Employee, EmployeePhoto


def home(request):
    employees = Employee.objects.select_related('user').prefetch_related('skills')[:6]
    return render(request, 'home.html', {'employees': employees})


def employee_list(request):
    employees = Employee.objects.select_related('user').prefetch_related('skills')
    return render(request, 'employees/list.html', {'employees': employees})


@never_cache
@login_required
def employee_detail(request, pk):
    employees = Employee.objects.select_related('user').prefetch_related('employeeskill_set__skill', 'photos')
    employee = get_object_or_404(employees, pk=pk)
    return render(request, 'employees/detail.html', {'employee': employee})


@never_cache
@login_required
def employee_photo(request, name):
    photo = get_object_or_404(EmployeePhoto, image=name)
    try:
        image = photo.image.open('rb')
    except FileNotFoundError as error:
        raise Http404 from error
    response = FileResponse(image)
    if not response['Content-Type'].startswith('image/') or response['Content-Type'] == 'image/svg+xml':
        response['Content-Type'] = 'application/octet-stream'
    response['X-Content-Type-Options'] = 'nosniff'
    return response
