from functools import partial
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver


class Employee(models.Model):
    class Gender(models.TextChoices):
        FEMALE = 'f', 'Женский'
        MALE = 'm', 'Мужской'

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='employee_profile',
        null=True,
        blank=True,
        verbose_name='Учётная запись',
    )
    full_name = models.CharField('ФИО без учётной записи', max_length=200, blank=True)
    patronymic = models.CharField('Отчество', max_length=150, blank=True)
    gender = models.CharField('Пол', max_length=1, choices=Gender.choices, blank=True)
    description = models.TextField('Описание', blank=True)
    email = models.EmailField('Рабочая почта', unique=True)
    position = models.CharField('Должность', max_length=120)
    workplace = models.OneToOneField(
        'workplaces.Workplace',
        on_delete=models.SET_NULL,
        related_name='employee',
        null=True,
        blank=True,
        verbose_name='Рабочее место',
    )
    skills = models.ManyToManyField('Skill', through='EmployeeSkill', verbose_name='Навыки')

    class Meta:
        ordering = ('full_name', 'id')
        verbose_name = 'сотрудник'
        verbose_name_plural = 'сотрудники'

    def __str__(self):
        if self.user and (self.user.first_name or self.user.last_name):
            return ' '.join(filter(None, (self.user.last_name, self.user.first_name, self.patronymic)))
        return self.full_name or (self.user.get_username() if self.user else f'Сотрудник {self.pk}')


class Skill(models.Model):
    name = models.CharField('Название', max_length=120, unique=True)

    class Meta:
        ordering = ('name',)
        verbose_name = 'навык'
        verbose_name_plural = 'навыки'

    def __str__(self):
        return self.name


class EmployeeSkill(models.Model):
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, verbose_name='Сотрудник')
    skill = models.ForeignKey(Skill, on_delete=models.CASCADE, verbose_name='Навык')
    level = models.PositiveSmallIntegerField(
        'Уровень', validators=[MinValueValidator(1), MaxValueValidator(10)]
    )

    class Meta:
        verbose_name = 'навык сотрудника'
        verbose_name_plural = 'навыки сотрудников'
        constraints = [
            models.UniqueConstraint(fields=('employee', 'skill'), name='unique_employee_skill'),
            models.CheckConstraint(condition=models.Q(level__gte=1, level__lte=10), name='skill_level_1_to_10'),
        ]

    def __str__(self):
        return f'{self.skill} ({self.level}/10)'


def employee_photo_path(instance, filename):
    return f'employees/{instance.employee_id}/{uuid4().hex}{Path(filename).suffix.lower()}'


class EmployeePhoto(models.Model):
    employee = models.ForeignKey(
        Employee, on_delete=models.CASCADE, related_name='photos', verbose_name='Сотрудник'
    )
    image = models.ImageField('Изображение', upload_to=employee_photo_path)
    position = models.PositiveIntegerField('Порядковый номер', default=1, validators=[MinValueValidator(1)])

    class Meta:
        ordering = ('position', 'pk')
        verbose_name = 'фотография сотрудника'
        verbose_name_plural = 'фотографии сотрудников'

    def __str__(self):
        return f'{self.employee} · фото {self.position}'


@receiver(post_delete, sender=EmployeePhoto)
def delete_employee_photo_file(sender, instance, using, **kwargs):
    if instance.image:
        transaction.on_commit(partial(instance.image.storage.delete, instance.image.name), using=using, robust=True)
