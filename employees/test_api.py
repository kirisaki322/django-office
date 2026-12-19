from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from workplaces.models import Workplace

from .access import CARETAKER_GROUP
from .models import Employee, EmployeeSkill, Skill


class DirectoryAPITests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.visitor = users.create_user(username='visitor', password='office-test-88')
        cls.caretaker = users.create_user(username='caretaker', password='office-test-88')
        cls.caretaker.groups.add(Group.objects.get(name=CARETAKER_GROUP))
        cls.admin = users.create_superuser(username='admin', password='office-test-88')
        cls.tester_desk = Workplace.objects.create(desk_number='1', office='Офис', room='101')
        cls.blocked_desk = Workplace.objects.create(desk_number='2', office='Офис', room='101')
        cls.free_desk = Workplace.objects.create(desk_number='3', office='Офис', room='101')
        Employee.objects.create(email='tester@example.com', position='QA', workplace=cls.tester_desk)
        cls.employee = Employee.objects.create(
            full_name='Иван Петров', email='employee@example.com', position='Backend',
            hired_on=timezone.localdate() - timedelta(days=30),
        )
        cls.python = Skill.objects.create(name='Python')
        EmployeeSkill.objects.create(employee=cls.employee, skill=cls.python, level=8)
        for index in range(10):
            Employee.objects.create(email=f'employee{index}@example.com', position='Аналитик')

    def authenticate(self, account):
        self.client.credentials()
        token = self.client.post(reverse('api:token'), {
            'username': account.username, 'password': 'office-test-88',
        }, format='json')
        self.assertEqual(token.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token.data["access"]}')
        return token.data

    def test_public_catalog_pagination_and_filters(self):
        url = reverse('api:employee-list')
        first = self.client.get(url)
        self.assertEqual(first.data['count'], 12)
        self.assertEqual(len(first.data['results']), 10)
        self.assertEqual(len(self.client.get(url, {'page': 2}).data['results']), 2)
        filtered = self.client.get(url, {'skill': 'python', 'min_tenure': 30, 'max_tenure': 30})
        self.assertEqual([item['id'] for item in filtered.data['results']], [self.employee.pk])
        self.assertEqual(self.client.get(url, {'max_tenure': 29}).data['count'], 0)
        self.assertEqual(self.client.get(url, {'min_tenure': 30, 'max_tenure': 20}).status_code, 400)

    def test_jwt_visitor_can_read_profile_and_refresh_tokens(self):
        detail = reverse('api:employee-detail', args=[self.employee.pk])
        self.assertEqual(self.client.get(detail).status_code, 401)
        tokens = self.authenticate(self.visitor)
        response = self.client.get(detail)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['skill_levels'][0]['level'], 8)
        self.assertEqual(response.data['tenure_days'], 30)
        self.assertEqual(self.client.patch(detail, {'position': 'Другая'}, format='json').status_code, 403)
        refreshed = self.client.post(reverse('api:token_refresh'), {'refresh': tokens['refresh']}, format='json')
        self.assertEqual(refreshed.status_code, 200)
        self.assertIn('access', refreshed.data)

    def test_caretaker_can_move_but_cannot_edit_other_fields(self):
        move = reverse('api:employee-move', args=[self.employee.pk])
        detail = reverse('api:employee-detail', args=[self.employee.pk])
        self.authenticate(self.caretaker)
        self.assertEqual(self.client.delete(detail).status_code, 403)
        self.assertEqual(self.client.patch(move, {
            'workplace': self.free_desk.pk, 'position': 'Аналитик',
        }, format='json').status_code, 400)
        self.assertEqual(self.client.patch(move, {'workplace': self.blocked_desk.pk}, format='json').status_code, 400)
        self.assertEqual(self.client.patch(move, {'workplace': self.free_desk.pk}, format='json').status_code, 200)
        self.employee.refresh_from_db()
        self.assertEqual(self.employee.workplace, self.free_desk)
        self.assertEqual(self.employee.position, 'Backend')
        self.assertEqual(self.client.patch(move, {'workplace': None}, format='json').status_code, 200)

    def test_administrator_can_create_update_move_and_delete(self):
        self.authenticate(self.admin)
        create = self.client.post(reverse('api:employee-list'), {
            'email': 'new@example.com', 'position': 'Backend',
            'skill_levels': [{'skill': self.python.pk, 'level': 6}],
        }, format='json')
        self.assertEqual(create.status_code, 201, create.data)
        employee_id = create.data['id']
        detail = reverse('api:employee-detail', args=[employee_id])
        self.assertEqual(self.client.get(detail).data['skill_levels'][0]['level'], 6)
        invalid = self.client.patch(detail, {'workplace': self.blocked_desk.pk}, format='json')
        self.assertEqual(invalid.status_code, 400)
        valid = self.client.patch(detail, {'workplace': self.free_desk.pk, 'skill_levels': []}, format='json')
        self.assertEqual(valid.status_code, 200, valid.data)
        self.assertEqual(self.client.get(detail).data['desk_number'], '3')
        self.assertEqual(self.client.get(detail).data['skill_levels'], [])
        self.assertEqual(self.client.delete(detail).status_code, 204)
        self.assertFalse(Employee.objects.filter(pk=employee_id).exists())

    def test_web_desk_form_uses_same_roles_and_validator(self):
        url = reverse('move_employee', args=[self.employee.pk])
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.visitor)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.caretaker)
        self.assertEqual(self.client.get(url).status_code, 200)
        invalid = self.client.post(url, {'workplace': self.blocked_desk.pk})
        self.assertIn('workplace', invalid.context['form'].errors)
        valid = self.client.post(url, {'workplace': self.free_desk.pk})
        self.assertRedirects(valid, reverse('employee_detail', args=[self.employee.pk]))


class APIInfrastructureTests(APITestCase):
    def test_swagger_and_openapi_are_public_and_document_filters_and_jwt(self):
        docs = self.client.get(reverse('api:swagger'))
        self.assertContains(docs, 'swagger-ui')
        schema = self.client.get(reverse('api:schema'), HTTP_ACCEPT='application/json').json()
        paths = schema['paths']
        self.assertIn('/api/token/refresh/', paths)
        self.assertIn('/api/employees/{id}/desk/', paths)
        self.assertEqual(schema['components']['securitySchemes']['jwtAuth']['scheme'], 'bearer')
        parameters = {parameter['name'] for parameter in paths['/api/employees/']['get']['parameters']}
        self.assertTrue({'skill', 'min_tenure', 'max_tenure', 'page'}.issubset(parameters))

    def test_cross_origin_preflight_allows_bearer_header_without_cookie_credentials(self):
        url = reverse('api:employee-list')
        request = {
            'HTTP_ORIGIN': 'https://frontend.example',
            'HTTP_ACCESS_CONTROL_REQUEST_METHOD': 'GET',
            'HTTP_ACCESS_CONTROL_REQUEST_HEADERS': 'authorization',
        }
        response = self.client.options(url, **request)
        self.assertEqual(response['Access-Control-Allow-Origin'], '*')
        self.assertIn('authorization', response['Access-Control-Allow-Headers'])
        self.assertNotIn('Access-Control-Allow-Credentials', response)
        self.assertNotIn('Access-Control-Allow-Origin', self.client.get(reverse('home'), **request))

        with self.settings(CORS_ALLOW_ALL_ORIGINS=False, CORS_ALLOWED_ORIGINS=['https://other.example']):
            self.assertNotIn('Access-Control-Allow-Origin', self.client.options(url, **request))
