import re
from functools import partial
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone

from workplaces.models import Workplace


TESTER_TITLE = re.compile(r'\b(?:qa\b|qc\b|sdet\b|test(?:er|ing)?\b|тестиров\w*|тестер\w*)', re.IGNORECASE)
DEVELOPER_TITLE = re.compile(
    r'\b(?:develop\w*|programmer\w*|(?:front|back|full)[\s-]?(?:end|stack)\w*'
    r'|разработ\w*|программист\w*|фронт[еэ]нд\w*|б[еэ]к[еэ]нд\w*|фулст[еэ]к\w*)',
    re.IGNORECASE,
)


def position_group(title):
    if TESTER_TITLE.search(title):
        return 'tester'
    if DEVELOPER_TITLE.search(title):
        return 'developer'
    return None


def desk_coordinates(label):
    match = re.fullmatch(r'(.*?)([0-9]+)', label.strip())
    if match:
        return match[1].casefold(), int(match[2])
    return None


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
    hired_on = models.DateField('Дата приёма на работу', null=True, blank=True)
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

    @property
    def tenure_days(self):
        if self.hired_on is None:
            return None
        return max(0, (timezone.localdate() - self.hired_on).days)

    def check_desk_neighbours(self, workplace, using, *, lock=False):
        group = position_group(self.position)
        coordinates = desk_coordinates(workplace.desk_number)
        if group is None or coordinates is None:
            return
        row, number = coordinates
        location = {'office__iexact': workplace.office, 'room__iexact': workplace.room}
        if lock:
            # Сериализуем назначения в одном кабинете перед чтением соседей.
            desks = Workplace.objects.using(using).filter(**location)
            list(desks.order_by('pk').select_for_update().values_list('pk', flat=True))
        neighbours = (
            Employee.objects.using(using)
            .filter(workplace__in=Workplace.objects.using(using).filter(**location))
            .exclude(pk=self.pk)
            .values_list('workplace__desk_number', 'position')
        )
        for label, title in neighbours:
            other_group = position_group(title)
            other_desk = desk_coordinates(label)
            if other_group and other_group != group and other_desk:
                other_row, other_number = other_desk
                if row == other_row and abs(number - other_number) == 1:
                    raise ValidationError(
                        'Тестировщик и разработчик не могут занимать соседние столы. '
                        'Конфликт со столом %(desk)s.',
                        params={'desk': label},
                    )

    def clean(self):
        super().clean()
        if self.workplace_id:
            try:
                self.check_desk_neighbours(self.workplace, self._state.db)
            except ValidationError as error:
                raise ValidationError({'workplace': error}) from error
            except ObjectDoesNotExist:
                return

    def save(self, *args, **kwargs):
        using = kwargs.get('using') or self._state.db
        with transaction.atomic(using=using):
            if self.workplace_id:
                self.check_desk_neighbours(self.workplace, using, lock=True)
            return super().save(*args, **kwargs)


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
