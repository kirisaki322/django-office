from datetime import date

from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet

from .access import can_manage_employees, can_move_employees
from .serializers import (
    EmployeeCardSerializer, EmployeeDetailSerializer, EmployeeFilters, EmployeeMoveSerializer, EmployeeWriteSerializer,
)
from .views import employee_cards, photo_response


class EmployeePagination(PageNumberPagination):
    page_size = 10


class EmployeeAccess(BasePermission):
    def has_permission(self, request, view):
        if view.action in ('list', 'metadata'):
            return True
        if view.action in ('retrieve', 'photo'):
            return request.user.is_authenticated
        if view.action == 'move':
            return can_move_employees(request.user)
        return can_manage_employees(request.user)


class EmployeeViewSet(ModelViewSet):
    permission_classes = [EmployeeAccess]
    pagination_class = EmployeePagination

    def get_queryset(self):
        queryset = employee_cards()
        if self.action != 'list':
            return queryset.select_related('workplace').prefetch_related('employeeskill_set__skill', 'photos')

        params = self.request.query_params
        filters = EmployeeFilters(data=params)
        filters.is_valid(raise_exception=True)
        for skill in {name.strip() for name in params.getlist('skill') if name.strip()}:
            queryset = queryset.filter(skills__name__iexact=skill)
        minimum = filters.validated_data.get('min_tenure')
        maximum = filters.validated_data.get('max_tenure')
        if minimum is not None or maximum is not None:
            queryset = queryset.filter(hired_on__isnull=False)
            today = timezone.localdate().toordinal()
            if minimum:
                if minimum >= today:
                    return queryset.none()
                queryset = queryset.filter(hired_on__lte=date.fromordinal(today - minimum))
            if maximum is not None and maximum < today:
                queryset = queryset.filter(hired_on__gte=date.fromordinal(today - maximum))
        return queryset.distinct()

    def get_serializer_class(self):
        if self.action == 'list':
            return EmployeeCardSerializer
        if self.action in ('retrieve', 'photo'):
            return EmployeeDetailSerializer
        if self.action == 'move':
            return EmployeeMoveSerializer
        return EmployeeWriteSerializer

    @action(detail=True, methods=['patch'], url_path='desk')
    def move(self, request, pk=None):
        employee = self.get_object()
        serializer = self.get_serializer(employee, data=request.data)
        serializer.is_valid(raise_exception=True)
        employee = serializer.save()
        return Response({'id': employee.pk, 'workplace': employee.workplace_id})

    @action(detail=True, methods=['get'], url_path=r'photos/(?P<photo_id>\d+)')
    def photo(self, request, pk=None, photo_id=None):
        employee = self.get_object()
        response = photo_response(get_object_or_404(employee.photos, pk=photo_id))
        add_never_cache_headers(response)
        return response
