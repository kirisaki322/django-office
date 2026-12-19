from datetime import date

from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view, inline_serializer
from rest_framework import serializers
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


@extend_schema_view(
    list=extend_schema(
        summary='Каталог сотрудников',
        auth=[],
        parameters=[
            OpenApiParameter('skill', str, many=True, description='Имя навыка. Можно передать несколько раз.'),
            OpenApiParameter('min_tenure', int, description='Минимальный стаж в днях.'),
            OpenApiParameter('max_tenure', int, description='Максимальный стаж в днях.'),
        ],
    ),
    retrieve=extend_schema(summary='Карточка сотрудника'),
    create=extend_schema(summary='Добавить сотрудника', description='Только администратор.'),
    update=extend_schema(summary='Заменить данные сотрудника', description='Только администратор.'),
    partial_update=extend_schema(summary='Изменить данные сотрудника', description='Только администратор.'),
    destroy=extend_schema(summary='Удалить сотрудника', description='Только администратор.'),
)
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

    @extend_schema(
        summary='Назначить или освободить стол',
        description='Для смотрителя и администратора. Укажите null, чтобы освободить стол.',
        request=EmployeeMoveSerializer,
        responses=inline_serializer(
            name='EmployeeDeskAssignment',
            fields={'id': serializers.IntegerField(), 'workplace': serializers.IntegerField(allow_null=True)},
        ),
    )
    @action(detail=True, methods=['patch'], url_path='desk')
    def move(self, request, pk=None):
        employee = self.get_object()
        serializer = self.get_serializer(employee, data=request.data)
        serializer.is_valid(raise_exception=True)
        employee = serializer.save()
        return Response({'id': employee.pk, 'workplace': employee.workplace_id})

    @extend_schema(
        summary='Скачать фотографию сотрудника',
        parameters=[OpenApiParameter('photo_id', int, OpenApiParameter.PATH)],
        responses={(200, 'application/octet-stream'): OpenApiTypes.BINARY},
    )
    @action(detail=True, methods=['get'], url_path=r'photos/(?P<photo_id>\d+)')
    def photo(self, request, pk=None, photo_id=None):
        employee = self.get_object()
        response = photo_response(get_object_or_404(employee.photos, pk=photo_id))
        add_never_cache_headers(response)
        return response
