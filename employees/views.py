from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Prefetch
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache

from .models import Employee, EmployeePhoto


def employee_cards():
    return Employee.objects.select_related('user').prefetch_related(
        'skills', Prefetch('photos', queryset=EmployeePhoto.objects.all()[:1], to_attr='cover_photos')
    )


def home(request):
    employees = employee_cards().filter(hired_on__isnull=False).order_by('-hired_on', '-pk')[:4]
    return render(request, 'home.html', {'employees': employees, 'employee_count': Employee.objects.count()})


def employee_list(request):
    page = Paginator(employee_cards(), 10).get_page(request.GET.get('page'))
    return render(request, 'employees/list.html', {'employees': page, 'page': page})


@never_cache
@login_required
def employee_detail(request, pk):
    employees = Employee.objects.select_related('user', 'workplace').prefetch_related('employeeskill_set__skill', 'photos')
    employee = get_object_or_404(employees, pk=pk)
    photos = list(employee.photos.all())
    return render(request, 'employees/detail.html', {
        'employee': employee,
        'cover': photos[0] if photos else None,
        'gallery': photos[1:],
    })


@never_cache
@login_required
def employee_photo(request, name):
    photo = get_object_or_404(EmployeePhoto, image=name)
    return photo_response(photo)


@never_cache
def employee_cover(request, pk):
    photo = EmployeePhoto.objects.filter(employee_id=pk).first()
    if photo is None:
        raise Http404
    return photo_response(photo)


def photo_response(photo):
    try:
        image = photo.image.open('rb')
    except FileNotFoundError as error:
        raise Http404 from error
    response = FileResponse(image)
    if not response['Content-Type'].startswith('image/') or response['Content-Type'] == 'image/svg+xml':
        response['Content-Type'] = 'application/octet-stream'
    response['X-Content-Type-Options'] = 'nosniff'
    return response
