from django.db import models

class Employee(models.Model):
    full_name = models.CharField('ФИО', max_length=200)
    email = models.EmailField('Рабочая почта', unique=True)
    position = models.CharField('Должность', max_length=120)
    workplace = models.ForeignKey(
        'workplaces.Workplace',
        on_delete=models.SET_NULL,
        related_name='employees',
        null=True,
        blank=True,
        verbose_name='Рабочее место',
    )

    class Meta:
        ordering = ('full_name', 'id')
        verbose_name = 'сотрудник'
        verbose_name_plural = 'сотрудники'

    def __str__(self):
        return self.full_name
