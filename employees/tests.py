from datetime import timedelta
from io import BytesIO
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from workplaces.models import Workplace

from .models import Employee, EmployeePhoto, EmployeeSkill, Skill


class DirectoryTests(TestCase):
    @classmethod
    def setUpClass(cls):
        media = TemporaryDirectory()
        cls.addClassCleanup(media.cleanup)
        settings = override_settings(MEDIA_ROOT=media.name)
        settings.enable()
        cls.addClassCleanup(settings.disable)
        super().setUpClass()

    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.viewer = users.create_user(username='viewer', password='directory-check-42')
        cls.admin = users.create_superuser(username='admin')
        desk = Workplace.objects.create(desk_number='A-12', office='Офис', room='101')
        today = timezone.localdate()
        cls.employee = Employee.objects.create(
            full_name='Иван Петров', gender=Employee.Gender.MALE,
            email='employee@example.com', position='Аналитик', workplace=desk,
            hired_on=today - timedelta(days=12),
        )
        cls.skill = Skill.objects.create(name='Python')
        cls.skill_grade = EmployeeSkill.objects.create(employee=cls.employee, skill=cls.skill, level=8)
        cls.gallery_photo, _ = cls.create_photo(position=4, color='green')
        cls.cover, cls.cover_bytes = cls.create_photo(position=1, color='blue')
        cls.hires = [
            Employee.objects.create(
                full_name=f'Сотрудник {index:02}', email=f'hire{index}@example.com',
                position='Аналитик', hired_on=today - timedelta(days=index),
            )
            for index in range(10)
        ]
        cls.undated = Employee.objects.create(
            full_name='Дата неизвестна', email='undated@example.com', position='Аналитик',
        )

    @classmethod
    def create_photo(cls, position, color):
        buffer = BytesIO()
        Image.new('RGB', (2, 2), color).save(buffer, format='PNG')
        content = buffer.getvalue()
        photo = EmployeePhoto.objects.create(
            employee=cls.employee, position=position,
            image=SimpleUploadedFile('photo.png', content, content_type='image/png'),
        )
        return photo, content

    def test_public_pages_choose_expected_templates(self):
        for route, template in (
            ('home', 'home.html'), ('employee_list', 'employees/list.html'),
            ('login', 'registration/login.html'),
        ):
            with self.subTest(route=route):
                response = self.client.get(reverse(route))
                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, template)

    def test_home_counts_all_employees_and_shows_four_latest_hires(self):
        response = self.client.get(reverse('home'))
        self.assertEqual(response.context['employee_count'], 12)
        self.assertEqual(list(response.context['employees']), self.hires[:4])

    def test_list_paginates_and_provides_skills_cover_and_tenure(self):
        url = reverse('employee_list')
        first = self.client.get(url).context['page']
        second = self.client.get(url, {'page': 2}).context['page']
        self.assertEqual(first.paginator.count, 12)
        self.assertEqual(len(first.object_list), 10)
        self.assertEqual(len(second.object_list), 2)
        employees = {employee.pk: employee for employee in [*first, *second]}
        self.assertEqual(len(employees), 12)
        card = employees[self.employee.pk]
        self.assertEqual(list(card.skills.all()), [self.skill])
        self.assertEqual(card.cover_photos, [self.cover])
        self.assertEqual(card.tenure_days, 12)
        self.assertIsNone(employees[self.undated.pk].tenure_days)

    def test_guest_must_log_in_for_detail_and_gallery_file(self):
        for url in (reverse('employee_detail', args=[self.employee.pk]), self.gallery_photo.image.url):
            with self.subTest(url=url):
                self.assertRedirects(self.client.get(url), f'{reverse("login")}?next={url}')

    def test_public_cover_serves_only_first_photo(self):
        response = self.client.get(reverse('employee_cover', args=[self.employee.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'image/png')
        try:
            self.assertEqual(b''.join(response.streaming_content), self.cover_bytes)
        finally:
            response.close()
        self.assertEqual(self.client.get(reverse('employee_cover', args=[self.undated.pk])).status_code, 404)

    def test_login_returns_to_detail_and_provides_profile_context(self):
        detail = reverse('employee_detail', args=[self.employee.pk])
        login = self.client.post(reverse('login'), {
            'username': self.viewer.username, 'password': 'directory-check-42', 'next': detail,
        })
        self.assertRedirects(login, detail, fetch_redirect_response=False)
        response = self.client.get(detail)
        self.assertTemplateUsed(response, 'employees/detail.html')
        employee = response.context['employee']
        self.assertEqual(employee, self.employee)
        self.assertEqual(employee.gender, Employee.Gender.MALE)
        self.assertEqual(employee.workplace.desk_number, 'A-12')
        self.assertEqual(employee.tenure_days, 12)
        self.assertEqual(list(employee.employeeskill_set.all()), [self.skill_grade])
        self.assertEqual(self.skill_grade.level, 8)
        self.assertEqual(response.context['cover'], self.cover)
        self.assertEqual(response.context['gallery'], [self.gallery_photo])
        private_file = self.client.get(self.gallery_photo.image.url)
        self.assertEqual(private_file.status_code, 200)
        private_file.close()

    def test_unknown_profile_and_photo_return_404_for_authenticated_user(self):
        self.client.force_login(self.viewer)
        urls = [
            reverse('employee_detail', args=[self.undated.pk + 100]),
            reverse('employee_photo', args=['employees/missing.png']),
        ]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)

    def test_admin_requires_staff_and_logout_requires_post(self):
        admin_url = reverse('admin:index')
        self.client.force_login(self.viewer)
        self.assertRedirects(self.client.get(admin_url), f'{reverse("admin:login")}?next={admin_url}')
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(admin_url).status_code, 200)
        logout = reverse('logout')
        self.assertEqual(self.client.get(logout).status_code, 405)
        self.assertRedirects(self.client.post(logout), reverse('home'))
        self.assertNotIn('_auth_user_id', self.client.session)


class NeighbouringDesksTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.desk1 = Workplace.objects.create(desk_number='1', office='Офис', room='101')
        cls.desk2 = Workplace.objects.create(desk_number='2', office='Офис', room='101')
        cls.desk3 = Workplace.objects.create(desk_number='3', office='Офис', room='101')
        cls.desk4 = Workplace.objects.create(desk_number='4', office='Офис', room='101')

    def test_developers_cannot_sit_on_either_side_of_a_tester(self):
        Employee.objects.create(email='tester@example.com', position='Тестировщик', workplace=self.desk2)
        for desk, title in ((self.desk1, 'Backend-разработчик'), (self.desk3, 'Frontend developer')):
            with self.subTest(desk=desk):
                employee = Employee(email=f'developer{desk.pk}@example.com', position=title, workplace=desk)
                with self.assertRaises(ValidationError) as raised:
                    employee.full_clean()
                self.assertIn('workplace', raised.exception.message_dict)
                with self.assertRaises(ValidationError):
                    employee.save()
                self.assertFalse(Employee.objects.filter(workplace=desk).exists())

    def test_admin_rejects_adding_a_tester_next_to_a_developer(self):
        Employee.objects.create(email='developer@example.com', position='Backend', workplace=self.desk2)
        self.client.force_login(get_user_model().objects.create_superuser(username='admin'))
        response = self.client.post(reverse('admin:employees_employee_add'), {
            'full_name': 'Проверка', 'email': 'tester@example.com', 'position': 'QA Engineer',
            'workplace': self.desk1.pk,
            'employeeskill_set-TOTAL_FORMS': '0', 'employeeskill_set-INITIAL_FORMS': '0',
            'photos-TOTAL_FORMS': '0', 'photos-INITIAL_FORMS': '0',
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn('Конфликт со столом 2', response.context['adminform'].form.errors['workplace'][0])
        self.assertFalse(Employee.objects.filter(email='tester@example.com').exists())

    def test_allows_same_role_and_developer_farther_away(self):
        Employee.objects.create(email='first@example.com', position='QA', workplace=self.desk2)
        Employee.objects.create(email='second@example.com', position='Тестировщик', workplace=self.desk1)
        Employee.objects.create(email='third@example.com', position='Backend', workplace=self.desk4)
        self.assertEqual(Employee.objects.count(), 3)
